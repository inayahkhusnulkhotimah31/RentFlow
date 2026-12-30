"""Routes panel toko tenant (Admin & Staff): seluruh query diisolasi oleh tenant_id."""

import csv
import io
import re
import secrets
from datetime import date, datetime, timedelta
from math import ceil

from flask import Blueprint, Response, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from db import bool_val, execute, fetch_all, fetch_one, fetch_val, insert_returning_id, transaction, upsert_setting
from helpers import (
    DEFAULT_CHECKLISTS,
    admin_required,
    calculate_unit_price,
    can_create_booking,
    can_create_product,
    can_create_staff,
    check_product_availability,
    compute_end_datetime,
    current_tenant_id,
    get_platform_setting,
    get_tenant,
    get_tenant_setting,
    get_tenant_usage,
    invalidate_tenant_cache,
    make_slug,
    owner_required,
    save_image_upload,
    verify_csrf,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    tid = current_tenant_id()
    tenant = get_tenant(tid)
    usage = get_tenant_usage(tid)
    ym = date.today().strftime("%Y-%m")

    kpi_raw = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM products WHERE tenant_id = :tid AND is_active = :act) AS total_products,
            (SELECT COALESCE(SUM(stock),0) FROM products WHERE tenant_id = :tid AND is_active = :act) AS total_stock,
            (SELECT COALESCE(SUM(maintenance_stock),0) FROM products WHERE tenant_id = :tid AND is_active = :act) AS maintenance_stock,
            (SELECT COUNT(*) FROM bookings WHERE tenant_id = :tid AND status = 'pending') AS pending_bookings,
            (SELECT COUNT(*) FROM bookings WHERE tenant_id = :tid AND status IN ('confirmed','active')) AS active_rentals,
            (SELECT COUNT(*) FROM bookings WHERE tenant_id = :tid AND status = 'completed') AS completed,
            (SELECT COUNT(DISTINCT user_id) FROM bookings WHERE tenant_id = :tid) AS total_customers,
            (SELECT COALESCE(SUM(amount),0) FROM payments WHERE tenant_id = :tid AND status = 'verified') AS total_revenue,
            (SELECT COALESCE(SUM(amount),0) FROM payments WHERE tenant_id = :tid AND status = 'verified' AND SUBSTR(CAST(verified_at AS TEXT), 1, 7) = :ym) AS month_revenue
        """,
        {"tid": tid, "act": bool_val(True), "ym": ym},
    )
    total_stock = int(kpi_raw["total_stock"] or 0)
    maint_stock = int(kpi_raw["maintenance_stock"] or 0)
    ready_stock = max(0, total_stock - maint_stock)
    kpi = {
        "total_products": int(kpi_raw["total_products"] or 0),
        "total_stock": total_stock,
        "ready_stock": ready_stock,
        "maintenance_stock": maint_stock,
        "pending_bookings": int(kpi_raw["pending_bookings"] or 0),
        "active_rentals": int(kpi_raw["active_rentals"] or 0),
        "completed": int(kpi_raw["completed"] or 0),
        "total_customers": int(kpi_raw["total_customers"] or 0),
        "total_revenue": float(kpi_raw["total_revenue"] or 0),
        "month_revenue": float(kpi_raw["month_revenue"] or 0),
    }
    g.nav_counts = {"bookings": kpi["pending_bookings"], "subscriptions": 0}

    # Pemeriksaan Jadwal Otomatis hari ini (sesuai slide 1!)
    today_iso = date.today().isoformat()
    all_prods = fetch_all("SELECT * FROM products WHERE tenant_id = :tid AND is_active = :act ORDER BY id ASC LIMIT 6", {"tid": tid, "act": bool_val(True)})
    schedule_checks = []
    for pr in all_prods:
        chk = check_product_availability(pr, today_iso, "09:00", today_iso, "21:00", 1)
        schedule_checks.append({"product": pr, "check": chk})

    rev_rows = fetch_all(
        """
        SELECT SUBSTR(CAST(verified_at AS TEXT), 1, 7) AS ym, SUM(amount) AS total
        FROM payments
        WHERE tenant_id = :tid AND status = 'verified' AND verified_at IS NOT NULL
        GROUP BY ym
        ORDER BY ym ASC
        LIMIT 6
        """,
        {"tid": tid},
    )
    status_rows = fetch_all(
        "SELECT status, COUNT(*) AS n FROM bookings WHERE tenant_id = :tid GROUP BY status",
        {"tid": tid},
    )
    recent_bookings = fetch_all(
        """
        SELECT b.*, u.name AS customer_name, p.amount AS pay_amount, p.status AS pay_status
        FROM bookings b
        JOIN users u ON b.user_id = u.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE b.tenant_id = :tid
        ORDER BY b.created_at DESC
        LIMIT 8
        """,
        {"tid": tid},
    )
    pending_payments = fetch_all(
        """
        SELECT py.*, b.booking_code, u.name AS customer_name
        FROM payments py
        JOIN bookings b ON py.booking_id = b.id
        JOIN users u ON b.user_id = u.id
        WHERE py.tenant_id = :tid AND py.status = 'pending'
        ORDER BY py.created_at DESC
        LIMIT 5
        """,
        {"tid": tid},
    )
    top_products = fetch_all(
        """
        SELECT p.name, p.code, COUNT(bd.id) AS rental_count, SUM(bd.subtotal) AS revenue
        FROM booking_details bd
        JOIN products p ON bd.product_id = p.id
        JOIN bookings b ON bd.booking_id = b.id
        WHERE b.tenant_id = :tid AND b.status NOT IN ('cancelled','rejected')
        GROUP BY p.id, p.name, p.code
        ORDER BY rental_count DESC
        LIMIT 5
        """,
        {"tid": tid},
    )
    return render_template(
        "admin/dashboard.html",
        tenant=tenant,
        usage=usage,
        kpi=kpi,
        chart_labels=[r["ym"] for r in rev_rows],
        chart_revenue=[float(r["total"] or 0) for r in rev_rows],
        status_labels=[r["status"] for r in status_rows],
        status_data=[int(r["n"]) for r in status_rows],
        recent_bookings=recent_bookings,
        pending_payments=pending_payments,
        top_products=top_products,
        schedule_checks=schedule_checks,
    )


# ---------- Products ----------

@admin_bp.route("/products", methods=["GET", "POST"])
@admin_required
def products():
    tid = current_tenant_id()
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.products"))

        if request.form.get("delete_id"):
            del_id = request.form.get("delete_id", type=int)
            used = int(
                fetch_val(
                    "SELECT COUNT(*) FROM booking_details bd JOIN bookings b ON bd.booking_id = b.id WHERE bd.product_id = :id AND b.tenant_id = :tid",
                    {"id": del_id, "tid": tid},
                    0,
                )
            )
            if used > 0:
                flash("Produk tidak dapat dihapus karena memiliki riwayat transaksi. Nonaktifkan saja.", "error")
            else:
                execute("DELETE FROM products WHERE id = :id AND tenant_id = :tid", {"id": del_id, "tid": tid})
                flash("Produk berhasil dihapus.", "success")
            return redirect(url_for("admin.products"))

        if request.form.get("toggle_id"):
            tog_id = request.form.get("toggle_id", type=int)
            row = fetch_one("SELECT is_active FROM products WHERE id = :id AND tenant_id = :tid", {"id": tog_id, "tid": tid})
            if row:
                execute(
                    "UPDATE products SET is_active = :act, updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid",
                    {"act": bool_val(not bool(row["is_active"])), "id": tog_id, "tid": tid},
                )
                flash("Status produk diperbarui.", "success")
            return redirect(url_for("admin.products"))

    search = request.args.get("search", "").strip()
    cat_slug = request.args.get("category", "").strip()
    page = max(1, request.args.get("page", type=int) or 1)
    per_page = 15
    offset = (page - 1) * per_page

    where = ["p.tenant_id = :tid"]
    params = {"tid": tid}
    if search:
        where.append("(LOWER(p.name) LIKE :s1 OR LOWER(p.code) LIKE :s2)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like})
    if cat_slug:
        where.append("c.slug = :cat")
        params["cat"] = cat_slug
    where_sql = " AND ".join(where)

    total = int(fetch_val(f"SELECT COUNT(*) FROM products p JOIN categories c ON p.category_id = c.id WHERE {where_sql}", params, 0))
    pages = max(1, ceil(total / per_page))
    rows = fetch_all(
        f"""
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p JOIN categories c ON p.category_id = c.id
        WHERE {where_sql}
        ORDER BY p.created_at DESC
        LIMIT {per_page} OFFSET {offset}
        """,
        params,
    )
    categories = fetch_all("SELECT * FROM categories WHERE tenant_id = :tid AND is_active = :act ORDER BY name", {"tid": tid, "act": bool_val(True)})
    return render_template(
        "admin/products.html",
        products=rows,
        categories=categories,
        search=search,
        cat_slug=cat_slug,
        page=page,
        pages=pages,
        offset=offset,
        total=total,
    )


@admin_bp.route("/products/create", methods=["GET", "POST"])
@admin_required
def product_create():
    tid = current_tenant_id()
    allowed, msg = can_create_product(tid)
    if not allowed:
        flash(msg, "error")
        return redirect(url_for("admin.subscription"))

    errors = []
    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            name = request.form.get("name", "").strip()
            code = request.form.get("code", "").strip()
            category_id = request.form.get("category_id", type=int) or 0
            description = request.form.get("description", "").strip()
            specs = request.form.get("specifications", "").strip()
            raw_price = re.sub(r"[^0-9.]", "", request.form.get("price_per_day", "0"))
            price = float(raw_price) if raw_price else 0.0
            raw_p6 = re.sub(r"[^0-9.]", "", request.form.get("price_6h", "0"))
            price_6h = float(raw_p6) if raw_p6 else 0.0
            raw_p12 = re.sub(r"[^0-9.]", "", request.form.get("price_12h", "0"))
            price_12h = float(raw_p12) if raw_p12 else 0.0
            raw_stock = request.form.get("stock", "").strip()
            stock_digits = re.sub(r"[^0-9]", "", raw_stock.split(".")[0].split(",")[0])
            stock = int(stock_digits) if stock_digits else 0
            raw_mstk = request.form.get("maintenance_stock", "").strip()
            mstk_digits = re.sub(r"[^0-9]", "", raw_mstk.split(".")[0].split(",")[0])
            maint_stock = max(0, min(stock, int(mstk_digits) if mstk_digits else 0))
            checklist_tpl = request.form.get("checklist_template", "").strip()
            condition = request.form.get("condition", "good")
            featured = bool(request.form.get("featured"))
            is_active = bool(request.form.get("is_active"))

            if not name:
                errors.append("Nama produk wajib diisi.")
            if not code:
                errors.append("Kode produk wajib diisi.")
            if not category_id or not fetch_one("SELECT id FROM categories WHERE id = :id AND tenant_id = :tid", {"id": category_id, "tid": tid}):
                errors.append("Kategori wajib dipilih.")
            if price <= 0:
                errors.append("Harga sewa harus lebih dari 0.")
            if condition not in ("excellent", "good", "fair", "poor"):
                errors.append("Kondisi tidak valid.")
            if not errors and fetch_one("SELECT id FROM products WHERE tenant_id = :tid AND code = :c", {"tid": tid, "c": code}):
                errors.append("Kode produk sudah digunakan di toko Anda.")

            thumbnail = None
            if not errors and request.files.get("thumbnail") and request.files["thumbnail"].filename:
                ok, res = save_image_upload(request.files["thumbnail"], "products", f"prod_{tid}")
                if not ok:
                    errors.append(res)
                else:
                    thumbnail = res

            if not errors:
                slug = f"{make_slug(name)}-{secrets.token_hex(2)}"
                new_id = insert_returning_id(
                    """
                    INSERT INTO products (tenant_id, category_id, code, name, slug, description, specifications,
                                          price_6h, price_12h, price_per_day, stock, maintenance_stock,
                                          checklist_template, condition, is_active, featured, thumbnail)
                    VALUES (:tid, :cid, :code, :name, :slug, :desc, :specs, :p6, :p12, :price, :stock, :mstk, :chk, :cond, :act, :feat, :thumb)
                    """,
                    {
                        "tid": tid, "cid": category_id, "code": code, "name": name, "slug": slug,
                        "desc": description, "specs": specs, "p6": price_6h, "p12": price_12h, "price": price,
                        "stock": stock, "mstk": maint_stock, "chk": checklist_tpl,
                        "cond": condition, "act": bool_val(is_active), "feat": bool_val(featured), "thumb": thumbnail,
                    },
                )
                execute(
                    """
                    INSERT INTO product_conditions (tenant_id, product_id, recorded_by, condition, notes)
                    VALUES (:tid, :pid, :uid, :cond, 'Kondisi awal saat produk ditambahkan')
                    """,
                    {"tid": tid, "pid": new_id, "uid": int(session["user_id"]), "cond": condition},
                )
                flash(f"Produk '{name}' berhasil ditambahkan.", "success")
                return redirect(url_for("admin.products"))

    categories = fetch_all("SELECT * FROM categories WHERE tenant_id = :tid AND is_active = :act ORDER BY name", {"tid": tid, "act": bool_val(True)})
    return render_template("admin/product_form.html", mode="create", product=None, categories=categories, errors=errors)


@admin_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(product_id: int):
    tid = current_tenant_id()
    product = fetch_one("SELECT * FROM products WHERE id = :id AND tenant_id = :tid LIMIT 1", {"id": product_id, "tid": tid})
    if not product:
        flash("Produk tidak ditemukan.", "error")
        return redirect(url_for("admin.products"))

    errors = []
    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            name = request.form.get("name", "").strip()
            code = request.form.get("code", "").strip()
            category_id = request.form.get("category_id", type=int) or 0
            description = request.form.get("description", "").strip()
            specs = request.form.get("specifications", "").strip()
            raw_price = re.sub(r"[^0-9.]", "", request.form.get("price_per_day", "0"))
            price = float(raw_price) if raw_price else 0.0
            raw_p6 = re.sub(r"[^0-9.]", "", request.form.get("price_6h", "0"))
            price_6h = float(raw_p6) if raw_p6 else 0.0
            raw_p12 = re.sub(r"[^0-9.]", "", request.form.get("price_12h", "0"))
            price_12h = float(raw_p12) if raw_p12 else 0.0
            raw_stock = request.form.get("stock", "").strip()
            stock_digits = re.sub(r"[^0-9]", "", raw_stock.split(".")[0].split(",")[0])
            stock = int(stock_digits) if stock_digits else 0
            raw_mstk = request.form.get("maintenance_stock", "").strip()
            mstk_digits = re.sub(r"[^0-9]", "", raw_mstk.split(".")[0].split(",")[0])
            maint_stock = max(0, min(stock, int(mstk_digits) if mstk_digits else 0))
            checklist_tpl = request.form.get("checklist_template", "").strip()
            condition = request.form.get("condition", "good")
            featured = bool(request.form.get("featured"))
            is_active = bool(request.form.get("is_active"))

            if not name:
                errors.append("Nama produk wajib diisi.")
            if not code:
                errors.append("Kode produk wajib diisi.")
            if price <= 0:
                errors.append("Harga sewa harus lebih dari 0.")
            if not errors and fetch_one(
                "SELECT id FROM products WHERE tenant_id = :tid AND code = :c AND id != :id",
                {"tid": tid, "c": code, "id": product_id},
            ):
                errors.append("Kode produk sudah digunakan.")

            thumbnail = product["thumbnail"]
            if not errors and request.files.get("thumbnail") and request.files["thumbnail"].filename:
                ok, res = save_image_upload(request.files["thumbnail"], "products", f"prod_{tid}")
                if not ok:
                    errors.append(res)
                else:
                    thumbnail = res

            if not errors:
                if condition != product["condition"]:
                    execute(
                        """
                        INSERT INTO product_conditions (tenant_id, product_id, recorded_by, condition, notes)
                        VALUES (:tid, :pid, :uid, :cond, 'Kondisi diperbarui oleh admin')
                        """,
                        {"tid": tid, "pid": product_id, "uid": int(session["user_id"]), "cond": condition},
                    )
                execute(
                    """
                    UPDATE products
                    SET category_id = :cid, code = :code, name = :name, description = :desc,
                        specifications = :specs, price_6h = :p6, price_12h = :p12, price_per_day = :price,
                        stock = :stock, maintenance_stock = :mstk, checklist_template = :chk,
                        condition = :cond, is_active = :act, featured = :feat,
                        thumbnail = :thumb, updated_at = CURRENT_TIMESTAMP
                    WHERE id = :id AND tenant_id = :tid
                    """,
                    {
                        "cid": category_id, "code": code, "name": name, "desc": description,
                        "specs": specs, "p6": price_6h, "p12": price_12h, "price": price,
                        "stock": stock, "mstk": maint_stock, "chk": checklist_tpl, "cond": condition,
                        "act": bool_val(is_active), "feat": bool_val(featured), "thumb": thumbnail,
                        "id": product_id, "tid": tid,
                    },
                )
                flash(f"Produk '{name}' berhasil diperbarui.", "success")
                return redirect(url_for("admin.products"))

    categories = fetch_all("SELECT * FROM categories WHERE tenant_id = :tid AND is_active = :act ORDER BY name", {"tid": tid, "act": bool_val(True)})
    return render_template("admin/product_form.html", mode="edit", product=product, categories=categories, errors=errors)


# ---------- Categories ----------

@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_required
def categories():
    tid = current_tenant_id()
    errors = []
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.categories"))
        action = request.form.get("action", "")
        if action == "create":
            name = request.form.get("name", "").strip()
            icon = request.form.get("icon", "box").strip() or "box"
            desc = request.form.get("description", "").strip()
            if not name:
                errors.append("Nama kategori wajib diisi.")
            else:
                try:
                    execute(
                        "INSERT INTO categories (tenant_id, name, slug, icon, description) VALUES (:tid, :n, :s, :i, :d)",
                        {"tid": tid, "n": name, "s": make_slug(name), "i": icon, "d": desc},
                    )
                    flash(f"Kategori '{name}' berhasil ditambahkan.", "success")
                    return redirect(url_for("admin.categories"))
                except Exception:
                    errors.append("Kategori sudah ada atau terjadi kesalahan.")
        elif action == "delete":
            cid = request.form.get("cat_id", type=int) or 0
            if int(fetch_val("SELECT COUNT(*) FROM products WHERE category_id = :id AND tenant_id = :tid", {"id": cid, "tid": tid}, 0)) > 0:
                flash("Kategori tidak dapat dihapus karena memiliki produk.", "error")
            else:
                execute("DELETE FROM categories WHERE id = :id AND tenant_id = :tid", {"id": cid, "tid": tid})
                flash("Kategori dihapus.", "success")
            return redirect(url_for("admin.categories"))
        elif action == "toggle":
            cid = request.form.get("cat_id", type=int) or 0
            row = fetch_one("SELECT is_active FROM categories WHERE id = :id AND tenant_id = :tid", {"id": cid, "tid": tid})
            if row:
                execute("UPDATE categories SET is_active = :act WHERE id = :id AND tenant_id = :tid", {"act": bool_val(not bool(row["is_active"])), "id": cid, "tid": tid})
                flash("Status diperbarui.", "success")
            return redirect(url_for("admin.categories"))

    rows = fetch_all(
        """
        SELECT c.*, COUNT(p.id) AS product_count
        FROM categories c
        LEFT JOIN products p ON p.category_id = c.id AND p.tenant_id = :t1
        WHERE c.tenant_id = :t2
        GROUP BY c.id
        ORDER BY c.name
        """,
        {"t1": tid, "t2": tid},
    )
    return render_template("admin/categories.html", categories=rows, errors=errors)


# ---------- Modul Cek Ketersediaan, Kasir Walk-in & Maintenance ----------

@admin_bp.route("/availability")
@admin_required
def availability():
    tid = current_tenant_id()
    today_iso = date.today().isoformat()
    start_date = request.args.get("start_date", today_iso)
    start_time = request.args.get("start_time", "09:00")
    duration_type = request.args.get("duration_type", "24h")
    end_date_in = request.args.get("end_date", today_iso)
    qty = max(1, request.args.get("quantity", type=int) or 1)

    end_date, end_time, days = compute_end_datetime(start_date, start_time, duration_type, end_date_in)
    prods = fetch_all(
        """
        SELECT p.*, c.name AS category_name
        FROM products p JOIN categories c ON p.category_id = c.id
        WHERE p.tenant_id = :tid AND p.is_active = :act
        ORDER BY p.name ASC
        """,
        {"tid": tid, "act": bool_val(True)},
    )
    results = []
    for p in prods:
        chk = check_product_availability(p, start_date, start_time, end_date, end_time, qty)
        est_price = calculate_unit_price(p, duration_type, days) * qty
        results.append({"product": p, "check": chk, "est_price": est_price})

    return render_template(
        "admin/availability.html",
        results=results,
        start_date=start_date,
        start_time=start_time,
        end_date=end_date,
        end_time=end_time,
        duration_type=duration_type,
        days=days,
        qty=qty,
    )


@admin_bp.route("/bookings/new", methods=["GET", "POST"])
@admin_required
def booking_new():
    """Form Transaksi Kasir / Walk-in / Chat WA (sesuai slide 6, 9, 10)."""
    tid = current_tenant_id()
    allowed, msg = can_create_booking(tid)
    errors = [] if allowed else [msg]
    deposit_pct = float(get_tenant_setting(tid, "deposit_percent", "20"))
    default_delivery = float(get_tenant_setting(tid, "default_delivery_fee", "0"))

    if request.method == "POST" and allowed:
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            product_id = request.form.get("product_id", type=int) or 0
            customer_id = request.form.get("customer_id", type=int) or 0
            new_cust_name = request.form.get("new_customer_name", "").strip()
            new_cust_phone = request.form.get("new_customer_phone", "").strip()
            duration_type = request.form.get("duration_type", "24h")
            if duration_type not in ("6h", "12h", "24h", "daily"):
                duration_type = "24h"
            start_date = request.form.get("start_date", date.today().isoformat())
            start_time = request.form.get("start_time", "09:00")
            end_date_in = request.form.get("end_date", start_date)
            qty = max(1, request.form.get("quantity", type=int) or 1)
            delivery_fee = max(0.0, float(re.sub(r"[^0-9.]", "", request.form.get("delivery_fee", "0")) or 0))
            delivery_address = request.form.get("delivery_address", "").strip()
            notes = request.form.get("notes", "").strip()
            pay_now = bool(request.form.get("mark_paid"))
            pay_method = request.form.get("payment_method", "Tunai / Kasir").strip()

            product = fetch_one("SELECT * FROM products WHERE id = :id AND tenant_id = :tid LIMIT 1", {"id": product_id, "tid": tid})
            if not product:
                errors.append("Pilih unit barang yang valid.")
            if not customer_id and len(new_cust_name) < 2:
                errors.append("Pilih pelanggan atau isi nama pelanggan baru.")

            if not errors:
                end_date, end_time, days = compute_end_datetime(start_date, start_time, duration_type, end_date_in)
                chk = check_product_availability(product, start_date, start_time, end_date, end_time, qty)
                if not chk["is_available"]:
                    errors.append(
                        f"Tidak bisa disimpan! Status unit: {chk['status_label']} "
                        f"(Siap sewa: {chk['ready_stock']}, Terjadwal: {chk['booked_qty']}, Tersisa: {chk['available_qty']})."
                    )
                else:
                    try:
                        with transaction():
                            if not customer_id:
                                gen_email = f"walkin_{secrets.token_hex(4)}@rentflow.local"
                                customer_id = insert_returning_id(
                                    """
                                    INSERT INTO users (tenant_id, name, email, phone, password, role)
                                    VALUES (NULL, :n, :e, :p, :pw, 'customer')
                                    """,
                                    {"n": new_cust_name, "e": gen_email, "p": new_cust_phone, "pw": generate_password_hash(secrets.token_hex(8))},
                                    autocommit=False,
                                )
                            unit_price = calculate_unit_price(product, duration_type, days)
                            subtotal = unit_price * qty
                            deposit = round(subtotal * deposit_pct / 100.0)
                            total = subtotal + delivery_fee + deposit
                            code = f"BK{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"
                            status = "confirmed" if pay_now else "pending"

                            bid = insert_returning_id(
                                """
                                INSERT INTO bookings (tenant_id, user_id, booking_code, duration_type,
                                                      start_date, start_time, end_date, end_time,
                                                      duration_days, subtotal, delivery_fee, delivery_address,
                                                      deposit, total_amount, source, status, notes)
                                VALUES (:tid, :uid, :code, :dtype, :sd, :st, :ed, :et,
                                        :days, :sub, :dfee, :daddr, :dep, :total, 'walkin', :status, :notes)
                                """,
                                {
                                    "tid": tid, "uid": customer_id, "code": code, "dtype": duration_type,
                                    "sd": start_date, "st": start_time, "ed": end_date, "et": end_time,
                                    "days": days, "sub": subtotal, "dfee": delivery_fee, "daddr": delivery_address,
                                    "dep": deposit, "total": total, "status": status, "notes": notes,
                                },
                                autocommit=False,
                            )
                            execute(
                                "INSERT INTO booking_details (booking_id, product_id, quantity, price_per_day, subtotal) VALUES (:bid, :pid, :qty, :up, :sub)",
                                {"bid": bid, "pid": product_id, "qty": qty, "up": unit_price, "sub": subtotal},
                                autocommit=False,
                            )
                            if pay_now:
                                pcode = f"PAY{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"
                                execute(
                                    """
                                    INSERT INTO payments (tenant_id, booking_id, payment_code, amount, method, status, paid_at, verified_at, verified_by, notes)
                                    VALUES (:tid, :bid, :code, :amt, :m, 'verified', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, :vb, 'Pembayaran langsung di kasir')
                                    """,
                                    {"tid": tid, "bid": bid, "code": pcode, "amt": total, "m": pay_method, "vb": int(session["user_id"])},
                                    autocommit=False,
                                )
                        flash(f"Transaksi {code} tersimpan & jadwal otomatis terkunci!", "success")
                        return redirect(url_for("admin.booking_detail", booking_id=bid))
                    except Exception as exc:
                        errors.append(str(exc))

    prods = fetch_all("SELECT * FROM products WHERE tenant_id = :tid AND is_active = :act ORDER BY name", {"tid": tid, "act": bool_val(True)})
    custs = fetch_all("SELECT id, name, email, phone FROM users WHERE role = 'customer' ORDER BY name")
    return render_template(
        "admin/booking_new.html",
        products=prods,
        customers=custs,
        deposit_pct=deposit_pct,
        default_delivery=default_delivery,
        today=date.today().isoformat(),
        pre_product_id=request.args.get("product_id", type=int) or 0,
        pre_start_date=request.args.get("start_date", date.today().isoformat()),
        pre_start_time=request.args.get("start_time", "09:00"),
        pre_duration=request.args.get("duration_type", "24h"),
        errors=errors,
    )


@admin_bp.route("/maintenance", methods=["GET", "POST"])
@admin_required
def maintenance():
    """Modul Maintenance: kunci unit rusak agar otomatis dikecualikan dari stok siap sewa."""
    tid = current_tenant_id()
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.maintenance"))
        action = request.form.get("action", "")
        if action == "start":
            pid = request.form.get("product_id", type=int) or 0
            qty = max(1, request.form.get("unit_qty", type=int) or 1)
            issue = request.form.get("issue", "").strip()
            vendor = request.form.get("vendor", "").strip()
            cost = max(0.0, float(re.sub(r"[^0-9.]", "", request.form.get("cost", "0")) or 0))
            pr = fetch_one("SELECT * FROM products WHERE id = :id AND tenant_id = :tid LIMIT 1", {"id": pid, "tid": tid})
            if not pr or not issue:
                flash("Produk dan deskripsi kerusakan wajib diisi.", "error")
            else:
                ready = max(0, int(pr["stock"]) - int(pr.get("maintenance_stock") or 0))
                if qty > ready:
                    flash(f"Unit siap sewa hanya {ready}. Tidak bisa memasukkan {qty} unit ke maintenance.", "error")
                else:
                    with transaction():
                        execute(
                            "INSERT INTO maintenance_logs (tenant_id, product_id, unit_qty, issue, vendor, cost, status, recorded_by) VALUES (:tid, :pid, :qty, :issue, :vendor, :cost, 'in_progress', :rb)",
                            {"tid": tid, "pid": pid, "qty": qty, "issue": issue, "vendor": vendor, "cost": cost, "rb": int(session["user_id"])},
                            autocommit=False,
                        )
                        execute(
                            "UPDATE products SET maintenance_stock = maintenance_stock + :qty, updated_at = CURRENT_TIMESTAMP WHERE id = :pid AND tenant_id = :tid",
                            {"qty": qty, "pid": pid, "tid": tid},
                            autocommit=False,
                        )
                    flash(f"{qty} unit {pr['name']} dikunci dalam Maintenance (otomatis keluar dari stok siap sewa).", "success")
        elif action == "complete":
            log_id = request.form.get("log_id", type=int) or 0
            final_cost = request.form.get("cost")
            lg = fetch_one("SELECT * FROM maintenance_logs WHERE id = :id AND tenant_id = :tid AND status = 'in_progress' LIMIT 1", {"id": log_id, "tid": tid})
            if lg:
                with transaction():
                    cost_val = float(re.sub(r"[^0-9.]", "", final_cost or str(lg["cost"])) or 0)
                    execute(
                        "UPDATE maintenance_logs SET status = 'completed', cost = :c, completed_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid",
                        {"c": cost_val, "id": log_id, "tid": tid},
                        autocommit=False,
                    )
                    execute(
                        "UPDATE products SET maintenance_stock = CASE WHEN maintenance_stock >= :qty THEN maintenance_stock - :qty ELSE 0 END, updated_at = CURRENT_TIMESTAMP WHERE id = :pid AND tenant_id = :tid",
                        {"qty": int(lg["unit_qty"]), "pid": int(lg["product_id"]), "tid": tid},
                        autocommit=False,
                    )
                flash("Maintenance selesai! Unit kembali ke stok siap sewa.", "success")
        return redirect(url_for("admin.maintenance"))

    prods = fetch_all("SELECT * FROM products WHERE tenant_id = :tid ORDER BY name", {"tid": tid})
    logs = fetch_all(
        """
        SELECT m.*, p.name AS product_name, p.code AS product_code, u.name AS recorded_by_name
        FROM maintenance_logs m
        JOIN products p ON m.product_id = p.id
        LEFT JOIN users u ON m.recorded_by = u.id
        WHERE m.tenant_id = :tid
        ORDER BY CASE m.status WHEN 'in_progress' THEN 1 ELSE 2 END, m.started_at DESC
        """,
        {"tid": tid},
    )
    return render_template("admin/maintenance.html", products=prods, logs=logs)


# ---------- Bookings & Calendar ----------

@admin_bp.route("/bookings")
@admin_required
def bookings():
    tid = current_tenant_id()
    status = request.args.get("status", "").strip()
    search = request.args.get("search", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    page = max(1, request.args.get("page", type=int) or 1)
    per_page = 15
    offset = (page - 1) * per_page

    where = ["b.tenant_id = :tid"]
    params = {"tid": tid}
    if status:
        where.append("b.status = :st")
        params["st"] = status
    if search:
        where.append("(LOWER(b.booking_code) LIKE :s1 OR LOWER(u.name) LIKE :s2 OR LOWER(u.email) LIKE :s3)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like, "s3": like})
    if start_date:
        where.append("b.start_date >= :sd")
        params["sd"] = start_date
    if end_date:
        where.append("b.end_date <= :ed")
        params["ed"] = end_date
    where_sql = " AND ".join(where)

    total = int(fetch_val(f"SELECT COUNT(*) FROM bookings b JOIN users u ON b.user_id = u.id WHERE {where_sql}", params, 0))
    pages = max(1, ceil(total / per_page))
    rows = fetch_all(
        f"""
        SELECT b.*, u.name AS customer_name, u.email AS customer_email,
               p.amount AS pay_amount, p.status AS pay_status
        FROM bookings b
        JOIN users u ON b.user_id = u.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE {where_sql}
        ORDER BY b.created_at DESC
        LIMIT {per_page} OFFSET {offset}
        """,
        params,
    )
    sc_rows = fetch_all("SELECT status, COUNT(*) AS n FROM bookings WHERE tenant_id = :tid GROUP BY status", {"tid": tid})
    status_counts = {r["status"]: int(r["n"]) for r in sc_rows}
    return render_template(
        "admin/bookings.html",
        bookings=rows,
        status_counts=status_counts,
        status=status,
        search=search,
        start_date=start_date,
        end_date=end_date,
        page=page,
        pages=pages,
        total=total,
    )


@admin_bp.route("/bookings/<int:booking_id>", methods=["GET", "POST"])
@admin_required
def booking_detail(booking_id: int):
    tid = current_tenant_id()
    bk = fetch_one(
        """
        SELECT b.*, u.name AS customer_name, u.email, u.phone, u.address
        FROM bookings b JOIN users u ON b.user_id = u.id
        WHERE b.id = :id AND b.tenant_id = :tid LIMIT 1
        """,
        {"id": booking_id, "tid": tid},
    )
    if not bk:
        flash("Booking tidak ditemukan.", "error")
        return redirect(url_for("admin.bookings"))

    rental = fetch_one("SELECT * FROM rentals WHERE booking_id = :bid AND tenant_id = :tid LIMIT 1", {"bid": booking_id, "tid": tid})
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
        else:
            action = request.form.get("action", "")
            transitions = {
                "confirm": ("pending", "confirmed"),
                "reject": ("pending", "rejected"),
                "activate": ("confirmed", "active"),
                "complete": ("active", "completed"),
                "cancel": ("pending", "cancelled"),
            }
            if action in transitions:
                req_st, new_st = transitions[action]
                if bk["status"] != req_st:
                    flash(f"Tidak dapat melakukan aksi ini. Status saat ini: {bk['status']}.", "error")
                else:
                    notes = request.form.get("admin_notes", "").strip()
                    with transaction():
                        execute(
                            "UPDATE bookings SET status = :s, admin_notes = :n, updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid",
                            {"s": new_st, "n": notes, "id": booking_id, "tid": tid},
                            autocommit=False,
                        )
                        if new_st == "active" and not rental:
                            execute(
                                """
                                INSERT INTO rentals (tenant_id, booking_id, pickup_date, pickup_by, due_date, status)
                                VALUES (:tid, :bid, CURRENT_TIMESTAMP, :uid, :due, 'active')
                                """,
                                {"tid": tid, "bid": booking_id, "uid": int(session["user_id"]), "due": str(bk["end_date"])[:10]},
                                autocommit=False,
                            )
                    flash(f"Status booking diubah ke '{new_st}'.", "success")
                    return redirect(url_for("admin.booking_detail", booking_id=booking_id))

    items = fetch_all(
        """
        SELECT bd.*, p.name AS product_name, p.code, c.name AS category_name
        FROM booking_details bd
        JOIN products p ON bd.product_id = p.id
        JOIN categories c ON p.category_id = c.id
        WHERE bd.booking_id = :bid
        """,
        {"bid": booking_id},
    )
    payment = fetch_one("SELECT * FROM payments WHERE booking_id = :bid ORDER BY created_at DESC LIMIT 1", {"bid": booking_id})
    return render_template("admin/booking_detail.html", booking=bk, items=items, payment=payment)


@admin_bp.route("/calendar")
@admin_required
def calendar():
    tid = current_tenant_id()
    rows = fetch_all(
        """
        SELECT b.id, b.booking_code, b.start_date, b.end_date, b.status, u.name AS customer_name
        FROM bookings b JOIN users u ON b.user_id = u.id
        WHERE b.tenant_id = :tid AND b.status IN ('confirmed','active','pending')
        ORDER BY b.start_date
        """,
        {"tid": tid},
    )
    color_map = {"pending": "#F59E0B", "confirmed": "#2563EB", "active": "#10B981"}
    events = []
    for b in rows:
        end_dt = datetime.strptime(str(b["end_date"])[:10], "%Y-%m-%d").date() + timedelta(days=1)
        events.append({
            "id": b["id"],
            "title": f"{b['customer_name']} · {b['booking_code']}",
            "start": str(b["start_date"])[:10],
            "end": end_dt.isoformat(),
            "color": color_map.get(b["status"], "#6B7280"),
            "url": url_for("admin.booking_detail", booking_id=b["id"]),
        })
    return render_template("admin/calendar.html", events=events)


# ---------- Transactions & Payments ----------

@admin_bp.route("/transactions")
@admin_required
def transactions():
    tid = current_tenant_id()
    search = request.args.get("search", "").strip()
    where = ["b.tenant_id = :tid"]
    params = {"tid": tid}
    if search:
        where.append("(LOWER(b.booking_code) LIKE :s1 OR LOWER(u.name) LIKE :s2)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like})
    rows = fetch_all(
        f"""
        SELECT b.*, u.name AS customer_name, p.amount AS pay_amount, p.status AS pay_status, p.method, p.payment_code
        FROM bookings b
        JOIN users u ON b.user_id = u.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE {' AND '.join(where)}
        ORDER BY b.created_at DESC
        LIMIT 50
        """,
        params,
    )
    return render_template("admin/transactions.html", transactions=rows, search=search)


@admin_bp.route("/payments", methods=["GET", "POST"])
@admin_required
def payments():
    tid = current_tenant_id()
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
        else:
            pay_id = request.form.get("pay_id", type=int) or 0
            action = request.form.get("action", "")
            notes = request.form.get("notes", "").strip()
            if pay_id and action in ("verify", "reject"):
                new_status = "verified" if action == "verify" else "rejected"
                with transaction():
                    execute(
                        """
                        UPDATE payments
                        SET status = :s, notes = :n,
                            verified_at = CASE WHEN :s2 = 'verified' THEN CURRENT_TIMESTAMP ELSE NULL END,
                            verified_by = :by, updated_at = CURRENT_TIMESTAMP
                        WHERE id = :id AND tenant_id = :tid AND status = 'pending'
                        """,
                        {"s": new_status, "s2": new_status, "n": notes, "by": int(session["user_id"]), "id": pay_id, "tid": tid},
                        autocommit=False,
                    )
                    if new_status == "verified":
                        bid = fetch_val("SELECT booking_id FROM payments WHERE id = :id AND tenant_id = :tid", {"id": pay_id, "tid": tid})
                        if bid:
                            execute(
                                "UPDATE bookings SET status = 'confirmed', updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid AND status = 'pending'",
                                {"id": int(bid), "tid": tid},
                                autocommit=False,
                            )
                flash(f"Pembayaran berhasil {'diverifikasi' if action == 'verify' else 'ditolak'}.", "success")
        return redirect(url_for("admin.payments"))

    status_filter = request.args.get("status", "").strip()
    search = request.args.get("search", "").strip()
    where = ["py.tenant_id = :tid"]
    params = {"tid": tid}
    if status_filter:
        where.append("py.status = :st")
        params["st"] = status_filter
    if search:
        where.append("(LOWER(b.booking_code) LIKE :q1 OR LOWER(u.name) LIKE :q2)")
        like = f"%{search.lower()}%"
        params.update({"q1": like, "q2": like})
    rows = fetch_all(
        f"""
        SELECT py.*, b.booking_code, b.total_amount, u.name AS customer_name, u.email AS customer_email
        FROM payments py
        JOIN bookings b ON py.booking_id = b.id
        JOIN users u ON b.user_id = u.id
        WHERE {' AND '.join(where)}
        ORDER BY py.created_at DESC
        """,
        params,
    )
    return render_template("admin/payments.html", payments=rows, status_filter=status_filter, search=search)


# ---------- Returns & Product Conditions ----------

@admin_bp.route("/returns", methods=["GET", "POST"])
@admin_required
def returns():
    tid = current_tenant_id()
    if request.method == "POST" and request.form.get("action_return"):
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.returns"))

        rental_id = request.form.get("rental_id", type=int) or 0
        booking_id = request.form.get("booking_id", type=int) or 0
        cond_after = request.form.get("condition_after", "good")
        damage_notes = request.form.get("damage_notes", "").strip()
        accessories_complete = bool(request.form.get("accessories_complete"))
        accessories_notes = request.form.get("accessories_notes", "").strip()
        damage_fee = float(re.sub(r"[^0-9.]", "", request.form.get("damage_fee", "0")) or 0)
        late_fee = float(re.sub(r"[^0-9.]", "", request.form.get("late_fee", "0")) or 0)

        rental = fetch_one("SELECT * FROM rentals WHERE id = :id AND tenant_id = :tid LIMIT 1", {"id": rental_id, "tid": tid})
        if not rental:
            flash("Data penyewaan tidak ditemukan.", "error")
            return redirect(url_for("admin.returns"))

        due = datetime.strptime(str(rental["due_date"])[:10], "%Y-%m-%d").date()
        today = date.today()
        is_late = today > due
        late_days = (today - due).days if is_late else 0

        with transaction():
            execute(
                """
                INSERT INTO returns (tenant_id, rental_id, booking_id, return_date, processed_by,
                                     is_late, late_days, late_fee, damage_notes, damage_fee,
                                     total_extra_fee, condition_after, accessories_complete, accessories_notes, status)
                VALUES (:tid, :rid, :bid, CURRENT_TIMESTAMP, :by, :late, :ldays, :lfee, :dn, :df, :tex, :cond, :ac, :an, 'completed')
                """,
                {
                    "tid": tid, "rid": rental_id, "bid": booking_id, "by": int(session["user_id"]),
                    "late": bool_val(is_late), "ldays": late_days, "lfee": late_fee,
                    "dn": damage_notes, "df": damage_fee, "tex": damage_fee + late_fee,
                    "cond": cond_after, "ac": bool_val(accessories_complete), "an": accessories_notes,
                },
                autocommit=False,
            )
            execute("UPDATE rentals SET status = 'returned', return_date = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid", {"id": rental_id, "tid": tid}, autocommit=False)
            execute("UPDATE bookings SET status = 'completed', updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid", {"id": booking_id, "tid": tid}, autocommit=False)
            prod_id = fetch_val("SELECT product_id FROM booking_details WHERE booking_id = :bid LIMIT 1", {"bid": booking_id})
            if prod_id:
                execute(
                    "INSERT INTO product_conditions (tenant_id, product_id, recorded_by, condition, notes) VALUES (:tid, :pid, :uid, :c, :n)",
                    {"tid": tid, "pid": int(prod_id), "uid": int(session["user_id"]), "c": cond_after, "n": f"Kondisi setelah pengembalian. {damage_notes}"},
                    autocommit=False,
                )
                execute("UPDATE products SET condition = :c, updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid", {"c": cond_after, "id": int(prod_id), "tid": tid}, autocommit=False)

        flash("Pengembalian berhasil dicatat. Booking selesai.", "success")
        return redirect(url_for("admin.returns"))

    fee_per_day = float(get_tenant_setting(tid, "late_fee_per_day", "50000"))
    active_rentals = fetch_all(
        """
        SELECT r.*, b.booking_code, b.start_date, b.end_date, b.total_amount, b.id AS booking_id,
               u.name AS customer_name, u.phone AS customer_phone,
               (SELECT p.checklist_template FROM booking_details bd JOIN products p ON bd.product_id = p.id WHERE bd.booking_id = b.id LIMIT 1) AS checklist_template
        FROM rentals r
        JOIN bookings b ON r.booking_id = b.id
        JOIN users u ON b.user_id = u.id
        WHERE r.tenant_id = :tid AND r.status = 'active'
        ORDER BY r.due_date ASC
        """,
        {"tid": tid},
    )
    today = date.today()
    for r in active_rentals:
        due = datetime.strptime(str(r["due_date"])[:10], "%Y-%m-%d").date()
        r["is_late"] = today > due
        r["late_days"] = (today - due).days if r["is_late"] else 0

    ret_history = fetch_all(
        """
        SELECT rt.*, b.booking_code, u.name AS customer_name
        FROM returns rt
        JOIN bookings b ON rt.booking_id = b.id
        JOIN users u ON b.user_id = u.id
        WHERE rt.tenant_id = :tid
        ORDER BY rt.return_date DESC
        LIMIT 20
        """,
        {"tid": tid},
    )
    return render_template("admin/returns.html", active_rentals=active_rentals, returns=ret_history, fee_per_day=fee_per_day)


@admin_bp.route("/conditions", methods=["GET", "POST"])
@admin_required
def conditions():
    tid = current_tenant_id()
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
        else:
            pid = request.form.get("product_id", type=int) or 0
            cond = request.form.get("condition", "good")
            notes = request.form.get("notes", "").strip()
            if pid and cond in ("excellent", "good", "fair", "poor") and fetch_one("SELECT id FROM products WHERE id = :id AND tenant_id = :tid", {"id": pid, "tid": tid}):
                execute(
                    "INSERT INTO product_conditions (tenant_id, product_id, recorded_by, condition, notes) VALUES (:tid, :pid, :uid, :c, :n)",
                    {"tid": tid, "pid": pid, "uid": int(session["user_id"]), "c": cond, "n": notes},
                )
                execute("UPDATE products SET condition = :c, updated_at = CURRENT_TIMESTAMP WHERE id = :id AND tenant_id = :tid", {"c": cond, "id": pid, "tid": tid})
                flash("Kondisi barang dicatat.", "success")
        return redirect(url_for("admin.conditions"))

    prods = fetch_all("SELECT * FROM products WHERE tenant_id = :tid AND is_active = :act ORDER BY name", {"tid": tid, "act": bool_val(True)})
    histories = fetch_all(
        """
        SELECT pc.*, p.name AS product_name, u.name AS recorded_by_name
        FROM product_conditions pc
        JOIN products p ON pc.product_id = p.id
        LEFT JOIN users u ON pc.recorded_by = u.id
        WHERE pc.tenant_id = :tid
        ORDER BY pc.recorded_at DESC
        LIMIT 50
        """,
        {"tid": tid},
    )
    return render_template("admin/conditions.html", products=prods, histories=histories)


# ---------- Customers ----------

@admin_bp.route("/customers")
@admin_required
def customers():
    tid = current_tenant_id()
    search = request.args.get("search", "").strip()
    where = ["u.role = 'customer'", "EXISTS (SELECT 1 FROM bookings bk WHERE bk.user_id = u.id AND bk.tenant_id = :t1)"]
    params = {"t1": tid, "t2": tid, "t3": tid}
    if search:
        where.append("(LOWER(u.name) LIKE :s1 OR LOWER(u.email) LIKE :s2 OR LOWER(u.phone) LIKE :s3)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like, "s3": like})

    rows = fetch_all(
        f"""
        SELECT u.*,
               (SELECT COUNT(*) FROM bookings WHERE user_id = u.id AND tenant_id = :t2) AS booking_count,
               (SELECT COUNT(*) FROM bookings WHERE user_id = u.id AND tenant_id = :t3 AND status = 'active') AS active_rentals
        FROM users u
        WHERE {' AND '.join(where)}
        ORDER BY u.created_at DESC
        """,
        params,
    )
    return render_template("admin/customers.html", customers=rows, search=search)


# ---------- Reports & CSV Export ----------

@admin_bp.route("/reports")
@admin_required
def reports():
    tid = current_tenant_id()
    today = date.today()
    first_day = today.replace(day=1)
    next_month = (first_day.replace(day=28) + timedelta(days=4)).replace(day=1)
    last_day = next_month - timedelta(days=1)

    start_date = request.args.get("start_date", first_day.isoformat())
    end_date = request.args.get("end_date", last_day.isoformat())

    rev_rows = fetch_all(
        """
        SELECT SUBSTR(CAST(py.verified_at AS TEXT), 1, 10) AS raw_date,
               COUNT(*) AS transactions,
               SUM(py.amount) AS total_revenue
        FROM payments py
        WHERE py.tenant_id = :tid AND py.status = 'verified'
          AND SUBSTR(CAST(py.verified_at AS TEXT), 1, 10) BETWEEN :sd AND :ed
        GROUP BY raw_date
        ORDER BY raw_date ASC
        """,
        {"tid": tid, "sd": start_date, "ed": end_date},
    )

    if request.args.get("export") == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Tanggal", "Jumlah Transaksi", "Total Pendapatan (Rp)"])
        for r in rev_rows:
            writer.writerow([r["raw_date"], r["transactions"], r["total_revenue"]])
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename=laporan-rentflow-{start_date}-sd-{end_date}.csv"},
        )

    booking_stats = fetch_all(
        """
        SELECT status, COUNT(*) AS n, COALESCE(SUM(total_amount),0) AS total
        FROM bookings
        WHERE tenant_id = :tid AND SUBSTR(CAST(created_at AS TEXT), 1, 10) BETWEEN :sd AND :ed
        GROUP BY status
        """,
        {"tid": tid, "sd": start_date, "ed": end_date},
    )
    top_products = fetch_all(
        """
        SELECT p.name, p.code, c.name AS category_name,
               COUNT(bd.id) AS rental_count, SUM(bd.subtotal) AS revenue
        FROM booking_details bd
        JOIN bookings b ON bd.booking_id = b.id
        JOIN products p ON bd.product_id = p.id
        JOIN categories c ON p.category_id = c.id
        WHERE b.tenant_id = :tid AND b.status NOT IN ('cancelled','rejected')
          AND SUBSTR(CAST(b.created_at AS TEXT), 1, 10) BETWEEN :sd AND :ed
        GROUP BY p.id, p.name, p.code, c.name
        ORDER BY rental_count DESC
        LIMIT 10
        """,
        {"tid": tid, "sd": start_date, "ed": end_date},
    )
    total_revenue = sum(float(r["total_revenue"] or 0) for r in rev_rows)
    total_delivery = float(
        fetch_val(
            "SELECT COALESCE(SUM(delivery_fee),0) FROM bookings WHERE tenant_id = :tid AND status NOT IN ('cancelled','rejected') AND SUBSTR(CAST(created_at AS TEXT), 1, 10) BETWEEN :sd AND :ed",
            {"tid": tid, "sd": start_date, "ed": end_date},
            0,
        )
    )
    total_maint_cost = float(
        fetch_val(
            "SELECT COALESCE(SUM(cost),0) FROM maintenance_logs WHERE tenant_id = :tid AND SUBSTR(CAST(started_at AS TEXT), 1, 10) BETWEEN :sd AND :ed",
            {"tid": tid, "sd": start_date, "ed": end_date},
            0,
        )
    )
    total_txs = sum(int(r["transactions"] or 0) for r in rev_rows)
    total_bookings = sum(int(b["n"] or 0) for b in booking_stats)

    return render_template(
        "admin/reports.html",
        start_date=start_date,
        end_date=end_date,
        revenue_data=rev_rows,
        booking_stats=booking_stats,
        top_products=top_products,
        total_revenue=total_revenue,
        total_delivery=total_delivery,
        total_maint_cost=total_maint_cost,
        total_txs=total_txs,
        total_bookings=total_bookings,
    )


# ---------- SaaS: Staff, Subscription, Settings ----------

@admin_bp.route("/staff", methods=["GET", "POST"])
@owner_required
def staff():
    tid = current_tenant_id()
    errors = []
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.staff"))
        action = request.form.get("action", "")
        if action == "create":
            allowed, msg = can_create_staff(tid)
            if not allowed:
                errors.append(msg)
            else:
                name = request.form.get("name", "").strip()
                email = request.form.get("email", "").strip().lower()
                phone = request.form.get("phone", "").strip()
                pw = request.form.get("password", "")
                if len(name) < 2:
                    errors.append("Nama minimal 2 karakter.")
                if "@" not in email:
                    errors.append("Email tidak valid.")
                if len(pw) < 8:
                    errors.append("Password minimal 8 karakter.")
                if not errors and fetch_one("SELECT id FROM users WHERE email = :e", {"e": email}):
                    errors.append("Email sudah digunakan.")
                if not errors:
                    execute(
                        "INSERT INTO users (tenant_id, name, email, phone, password, role) VALUES (:tid, :n, :e, :p, :pw, 'staff')",
                        {"tid": tid, "n": name, "e": email, "p": phone, "pw": generate_password_hash(pw)},
                    )
                    flash(f"Akun staff '{name}' berhasil ditambahkan.", "success")
                    return redirect(url_for("admin.staff"))
        elif action == "toggle":
            uid = request.form.get("user_id", type=int) or 0
            row = fetch_one("SELECT is_active FROM users WHERE id = :id AND tenant_id = :tid AND role = 'staff'", {"id": uid, "tid": tid})
            if row:
                execute("UPDATE users SET is_active = :act WHERE id = :id AND tenant_id = :tid", {"act": bool_val(not bool(row["is_active"])), "id": uid, "tid": tid})
                flash("Status staff diperbarui.", "success")
            return redirect(url_for("admin.staff"))

    members = fetch_all("SELECT * FROM users WHERE tenant_id = :tid AND role IN ('admin','staff') ORDER BY role ASC, created_at ASC", {"tid": tid})
    return render_template("admin/staff.html", members=members, tenant=get_tenant(tid), errors=errors)


@admin_bp.route("/subscription", methods=["GET", "POST"])
@owner_required
def subscription():
    tid = current_tenant_id()
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.subscription"))

        plan_id = request.form.get("plan_id", type=int) or 0
        cycle = "yearly" if request.form.get("billing_cycle") == "yearly" else "monthly"

        plan = fetch_one("SELECT * FROM plans WHERE id = :id AND is_active = :act LIMIT 1", {"id": plan_id, "act": bool_val(True)})
        if not plan:
            flash("Paket tidak ditemukan.", "error")
            return redirect(url_for("admin.subscription"))

        amount = float(plan["price_yearly"] if cycle == "yearly" else plan["price_monthly"])
        method = "QRIS" if amount > 0 else "Paket Gratis"
        proof = None
        if amount > 0:
            qris_image = get_platform_setting("qris_image", "")
            if not qris_image:
                flash("QRIS pembayaran belum dikonfigurasi oleh Admin Platform. Silakan hubungi dukungan RentFlow.", "error")
                return redirect(url_for("admin.subscription"))
            ok, res = save_image_upload(request.files.get("proof_image"), "subscriptions", f"sub_{tid}")
            if not ok:
                flash(res, "error")
                return redirect(url_for("admin.subscription"))
            proof = res

        inv_code = f"INV-SAAS-{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"
        st = "pending" if amount > 0 else "active"
        sd = date.today().isoformat() if st == "active" else None
        ed = (date.today() + timedelta(days=30)).isoformat() if st == "active" else None

        with transaction():
            execute(
                """
                INSERT INTO subscriptions (tenant_id, plan_id, invoice_code, billing_cycle, amount, method, proof_image, status, start_date, end_date, notes)
                VALUES (:tid, :pid, :inv, :cyc, :amt, :meth, :proof, :st, :sd, :ed, :notes)
                """,
                {
                    "tid": tid, "pid": plan_id, "inv": inv_code, "cyc": cycle,
                    "amt": amount, "meth": method, "proof": proof, "st": st,
                    "sd": sd, "ed": ed,
                    "notes": "Pembayaran QRIS menunggu verifikasi Super Admin" if st == "pending" else "Berhasil beralih ke paket gratis",
                },
                autocommit=False,
            )
            if st == "active":
                execute("UPDATE tenants SET plan_id = :pid, status = 'active', updated_at = CURRENT_TIMESTAMP WHERE id = :tid", {"pid": plan_id, "tid": tid}, autocommit=False)
                flash(f"Berhasil beralih ke paket {plan['name']}.", "success")
            else:
                flash(f"Bukti pembayaran QRIS ({inv_code}) terkirim! Menunggu verifikasi Super Admin.", "success")
        return redirect(url_for("admin.subscription"))

    tenant = get_tenant(tid)
    usage = get_tenant_usage(tid)
    plans = fetch_all("SELECT * FROM plans WHERE is_active = :act ORDER BY sort_order ASC", {"act": bool_val(True)})
    history = fetch_all(
        """
        SELECT s.*, p.name AS plan_name
        FROM subscriptions s JOIN plans p ON s.plan_id = p.id
        WHERE s.tenant_id = :tid ORDER BY s.created_at DESC
        """,
        {"tid": tid},
    )
    platform_qris = {
        "merchant_name": get_platform_setting("qris_merchant_name", get_platform_setting("bank_holder", "RentFlow SaaS Indonesia")),
        "nmid": get_platform_setting("qris_nmid", ""),
        "image": get_platform_setting("qris_image", ""),
    }
    return render_template("admin/subscription.html", tenant=tenant, usage=usage, plans=plans, history=history, platform_qris=platform_qris)


@admin_bp.route("/settings", methods=["GET", "POST"])
@owner_required
def settings():
    tid = current_tenant_id()
    keys = [
        "site_name", "site_tagline", "contact_email", "contact_phone", "contact_whatsapp",
        "contact_address", "deposit_percent", "late_fee_per_day", "payment_timeout_hours",
        "bank_name", "bank_account", "bank_holder",
    ]
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("admin.settings"))
        with transaction():
            for k in keys:
                upsert_setting("settings", k, request.form.get(k, "").strip(), tenant_id=tid, autocommit=False)
            site_name = request.form.get("site_name", "").strip()
            if site_name:
                execute(
                    "UPDATE tenants SET name = :n, tagline = :t, phone = :p, address = :a, updated_at = CURRENT_TIMESTAMP WHERE id = :tid",
                    {
                        "n": site_name,
                        "t": request.form.get("site_tagline", "").strip(),
                        "p": request.form.get("contact_phone", "").strip(),
                        "a": request.form.get("contact_address", "").strip(),
                        "tid": tid,
                    },
                    autocommit=False,
                )
                session["tenant_name"] = site_name
        invalidate_tenant_cache(tid)
        flash("Pengaturan toko berhasil disimpan.", "success")
        return redirect(url_for("admin.settings"))

    rows = {r["key"]: r["value"] for r in fetch_all("SELECT key, value FROM settings WHERE tenant_id = :tid", {"tid": tid})}
    return render_template("admin/settings.html", cfg=rows)
