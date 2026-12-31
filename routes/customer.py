"""Routes pelanggan marketplace: Dashboard, Booking, Pembayaran, Riwayat, Profil."""

import re
import secrets
from datetime import date, datetime
from math import ceil

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from db import bool_val, execute, fetch_all, fetch_one, fetch_val, insert_returning_id, transaction
from helpers import (
    calculate_unit_price,
    can_create_booking,
    check_product_availability,
    compute_end_datetime,
    customer_required,
    get_tenant_setting,
    save_image_upload,
    verify_csrf,
)

customer_bp = Blueprint("customer", __name__, url_prefix="/customer")


@customer_bp.route("/dashboard")
@customer_required
def dashboard():
    uid = int(session["user_id"])
    summary = fetch_one(
        """
        SELECT
            COALESCE(SUM(CASE WHEN status IN ('pending','confirmed','active') THEN 1 ELSE 0 END), 0) AS active_bookings,
            COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed,
            COALESCE(SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END), 0) AS cancelled,
            COUNT(*) AS total
        FROM bookings WHERE user_id = :uid
        """,
        {"uid": uid},
    ) or {"active_bookings": 0, "completed": 0, "cancelled": 0, "total": 0}

    recent = fetch_all(
        """
        SELECT b.*, t.name AS tenant_name, p.amount AS paid_amount, p.status AS pay_status
        FROM bookings b
        JOIN tenants t ON b.tenant_id = t.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE b.user_id = :uid
        ORDER BY b.created_at DESC
        LIMIT 5
        """,
        {"uid": uid},
    )
    return render_template("customer/dashboard.html", summary=summary, recent_bookings=recent)


@customer_bp.route("/booking", methods=["GET", "POST"])
@customer_required
def booking():
    uid = int(session["user_id"])
    product_id = request.values.get("product_id", type=int) or 0
    start_date = request.values.get("start_date", "")
    end_date = request.values.get("end_date", "")
    qty = max(1, request.values.get("quantity", type=int) or 1)

    if not product_id:
        return redirect(url_for("public.catalog"))

    product = fetch_one(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
               t.name AS tenant_name, t.slug AS tenant_slug
        FROM products p
        JOIN categories c ON p.category_id = c.id
        JOIN tenants t ON p.tenant_id = t.id
        WHERE p.id = :id AND p.is_active = :act AND t.status IN ('active','trial')
        LIMIT 1
        """,
        {"id": product_id, "act": bool_val(True)},
    )
    if not product:
        return redirect(url_for("public.catalog"))

    tenant_id = int(product["tenant_id"])
    allowed, quota_msg = can_create_booking(tenant_id)
    errors = [] if allowed else [quota_msg]
    deposit_pct = float(get_tenant_setting(tenant_id, "deposit_percent", "20"))
    default_delivery = float(get_tenant_setting(tenant_id, "default_delivery_fee", "0"))
    duration_type = request.values.get("duration_type", "24h")
    if duration_type not in ("6h", "12h", "24h", "daily"):
        duration_type = "24h"
    start_time = request.values.get("start_time", "09:00")

    if request.method == "POST" and allowed:
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            notes = request.form.get("notes", "").strip()
            need_delivery = bool(request.form.get("need_delivery"))
            delivery_address = request.form.get("delivery_address", "").strip() if need_delivery else ""
            delivery_fee = default_delivery if need_delivery else 0.0
            today_str = date.today().isoformat()
            if not start_date:
                errors.append("Tanggal mulai wajib diisi.")
            elif start_date < today_str:
                errors.append("Tanggal mulai tidak boleh di masa lalu.")

            if not errors:
                end_date, end_time, days = compute_end_datetime(start_date, start_time, duration_type, end_date)
                chk = check_product_availability(product, start_date, start_time, end_date, end_time, qty)
                if not chk["is_available"]:
                    errors.append(
                        f"Unit tidak tersedia pada jadwal tersebut ({chk['status_label']}). "
                        f"Stok siap sewa tersisa: {chk['available_qty']} unit."
                    )
                else:
                    try:
                        with transaction():
                            unit_price = calculate_unit_price(product, duration_type, days)
                            subtotal = unit_price * qty
                            deposit = round(subtotal * deposit_pct / 100.0)
                            total = subtotal + delivery_fee + deposit
                            code = f"BK{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"

                            booking_id = insert_returning_id(
                                """
                                INSERT INTO bookings (tenant_id, user_id, booking_code, duration_type,
                                                      start_date, start_time, end_date, end_time,
                                                      duration_days, subtotal, delivery_fee, delivery_address,
                                                      deposit, total_amount, source, notes, status)
                                VALUES (:tid, :uid, :code, :dtype, :sd, :st, :ed, :et,
                                        :days, :sub, :dfee, :daddr, :dep, :total, 'online', :notes, 'pending')
                                """,
                                {
                                    "tid": tenant_id, "uid": uid, "code": code, "dtype": duration_type,
                                    "sd": start_date, "st": start_time, "ed": end_date, "et": end_time,
                                    "days": days, "sub": subtotal, "dfee": delivery_fee, "daddr": delivery_address,
                                    "dep": deposit, "total": total, "notes": notes,
                                },
                                autocommit=False,
                            )
                            execute(
                                """
                                INSERT INTO booking_details (booking_id, product_id, quantity, price_per_day, subtotal)
                                VALUES (:bid, :pid, :qty, :ppd, :sub)
                                """,
                                {"bid": booking_id, "pid": product_id, "qty": qty, "ppd": unit_price, "sub": subtotal},
                                autocommit=False,
                            )
                        flash(f"Booking berhasil dibuat! Kode booking: {code}. Jadwal otomatis dikunci.", "success")
                        return redirect(url_for("customer.booking_detail", booking_id=booking_id))
                    except Exception as exc:
                        errors.append(str(exc))

    return render_template(
        "customer/booking.html",
        product=product,
        start_date=start_date,
        start_time=start_time,
        end_date=end_date,
        duration_type=duration_type,
        qty=qty,
        deposit_pct=deposit_pct,
        default_delivery=default_delivery,
        errors=errors,
        today=date.today().isoformat(),
    )


@customer_bp.route("/bookings")
@customer_required
def bookings():
    bid = request.args.get("id", type=int)
    if bid:
        return redirect(url_for("customer.booking_detail", booking_id=bid))

    uid = int(session["user_id"])
    status = request.args.get("status", "").strip()
    where = ["b.user_id = :uid"]
    params = {"uid": uid}
    if status:
        where.append("b.status = :st")
        params["st"] = status

    rows = fetch_all(
        f"""
        SELECT b.*, t.name AS tenant_name, p.amount AS paid_amount, p.status AS pay_status
        FROM bookings b
        JOIN tenants t ON b.tenant_id = t.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE {' AND '.join(where)}
        ORDER BY b.created_at DESC
        """,
        params,
    )
    return render_template("customer/bookings.html", bookings=rows, status=status)


@customer_bp.route("/bookings/<int:booking_id>", methods=["GET", "POST"])
@customer_required
def booking_detail(booking_id: int):
    uid = int(session["user_id"])
    bk = fetch_one(
        """
        SELECT b.*, t.name AS tenant_name, t.slug AS tenant_slug
        FROM bookings b JOIN tenants t ON b.tenant_id = t.id
        WHERE b.id = :id AND b.user_id = :uid LIMIT 1
        """,
        {"id": booking_id, "uid": uid},
    )
    if not bk:
        return redirect(url_for("customer.bookings"))

    if request.method == "POST" and request.form.get("action_cancel"):
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
        elif bk["status"] not in ("pending", "confirmed"):
            flash("Booking tidak dapat dibatalkan.", "error")
        else:
            reason = request.form.get("cancel_reason", "").strip() or "Dibatalkan oleh pelanggan"
            execute(
                """
                UPDATE bookings SET status = 'cancelled', cancelled_at = CURRENT_TIMESTAMP,
                                    cancel_reason = :r, updated_at = CURRENT_TIMESTAMP
                WHERE id = :id AND user_id = :uid
                """,
                {"r": reason, "id": booking_id, "uid": uid},
            )
            flash("Booking berhasil dibatalkan.", "success")
            return redirect(url_for("customer.booking_detail", booking_id=booking_id))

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
    payment = fetch_one(
        "SELECT * FROM payments WHERE booking_id = :bid ORDER BY created_at DESC LIMIT 1",
        {"bid": booking_id},
    )
    timeout_hours = max(1, int(re.sub(r"[^0-9]", "", get_tenant_setting(int(bk["tenant_id"]), "payment_timeout_hours", "2")) or "2"))
    tid = int(bk["tenant_id"])
    tenant_bank = {
        "name": bk["tenant_name"],
        "bank": get_tenant_setting(tid, "bank_name", "").strip(),
        "account": get_tenant_setting(tid, "bank_account", "").strip(),
        "holder": get_tenant_setting(tid, "bank_holder", bk["tenant_name"]).strip() or bk["tenant_name"],
        "whatsapp": get_tenant_setting(tid, "contact_whatsapp", "").strip() or get_tenant_setting(tid, "contact_phone", "").strip(),
    }
    return render_template(
        "customer/booking_detail.html",
        booking=bk,
        items=items,
        payment=payment,
        timeout_hours=timeout_hours,
        tenant_bank=tenant_bank,
    )


@customer_bp.route("/payments", methods=["GET", "POST"])
@customer_required
def payments():
    uid = int(session["user_id"])
    errors = []

    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            booking_id = request.form.get("booking_id", type=int) or 0
            method = request.form.get("method", "").strip()
            raw_amt = re.sub(r"[^0-9.]", "", request.form.get("amount", "0"))
            amount = float(raw_amt) if raw_amt else 0.0

            bk = fetch_one(
                "SELECT * FROM bookings WHERE id = :id AND user_id = :uid AND status IN ('pending','confirmed') LIMIT 1",
                {"id": booking_id, "uid": uid},
            )
            if not bk:
                errors.append("Booking tidak ditemukan atau tidak valid.")
            elif not method:
                errors.append("Metode pembayaran wajib dipilih.")
            elif amount <= 0:
                errors.append("Jumlah pembayaran tidak valid.")
            else:
                ok, result = save_image_upload(request.files.get("proof_image"), "payments", f"pay_{booking_id}")
                if not ok:
                    errors.append(result)
                else:
                    code = f"PAY{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"
                    execute(
                        """
                        INSERT INTO payments (tenant_id, booking_id, payment_code, amount, method, proof_image, status, paid_at)
                        VALUES (:tid, :bid, :code, :amt, :method, :proof, 'pending', CURRENT_TIMESTAMP)
                        """,
                        {
                            "tid": int(bk["tenant_id"]), "bid": booking_id, "code": code,
                            "amt": amount, "method": method, "proof": result,
                        },
                    )
                    flash("Bukti pembayaran berhasil diupload. Menunggu verifikasi admin toko.", "success")
                    return redirect(url_for("customer.booking_detail", booking_id=booking_id))

    selected_id = request.args.get("booking_id", type=int) or 0
    pending_bookings = fetch_all(
        """
        SELECT b.*, t.name AS tenant_name, p.id AS pay_id, p.status AS pay_status
        FROM bookings b
        JOIN tenants t ON b.tenant_id = t.id
        LEFT JOIN payments p ON p.id = (
            SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id AND p2.status != 'rejected'
        )
        WHERE b.user_id = :uid AND b.status IN ('pending','confirmed')
        ORDER BY b.created_at DESC
        """,
        {"uid": uid},
    )
    tenant_banks = {}
    for pb in pending_bookings:
        tid = int(pb["tenant_id"])
        if tid not in tenant_banks:
            tenant_banks[tid] = {
                "name": pb["tenant_name"],
                "bank": get_tenant_setting(tid, "bank_name", "").strip(),
                "account": get_tenant_setting(tid, "bank_account", "").strip(),
                "holder": get_tenant_setting(tid, "bank_holder", pb["tenant_name"]).strip() or pb["tenant_name"],
                "whatsapp": get_tenant_setting(tid, "contact_whatsapp", "").strip() or get_tenant_setting(tid, "contact_phone", "").strip(),
            }

    return render_template(
        "customer/payments.html",
        pending_bookings=pending_bookings,
        tenant_banks=tenant_banks,
        selected_booking_id=selected_id,
        errors=errors,
    )


@customer_bp.route("/history")
@customer_required
def history():
    uid = int(session["user_id"])
    page = max(1, request.args.get("page", type=int) or 1)
    per_page = 10
    offset = (page - 1) * per_page

    total = int(
        fetch_val(
            "SELECT COUNT(*) FROM bookings WHERE user_id = :uid AND status IN ('completed','cancelled','rejected')",
            {"uid": uid},
            0,
        )
    )
    pages = max(1, ceil(total / per_page))
    rows = fetch_all(
        f"""
        SELECT b.*, t.name AS tenant_name, p.amount AS pay_amount, p.status AS pay_status
        FROM bookings b
        JOIN tenants t ON b.tenant_id = t.id
        LEFT JOIN payments p ON p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.booking_id = b.id)
        WHERE b.user_id = :uid AND b.status IN ('completed','cancelled','rejected')
        ORDER BY b.updated_at DESC
        LIMIT {per_page} OFFSET {offset}
        """,
        {"uid": uid},
    )
    return render_template("customer/history.html", history=rows, page=page, pages=pages)


@customer_bp.route("/profile", methods=["GET", "POST"])
@customer_required
def profile():
    uid = int(session["user_id"])
    errors = []

    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            id_card = request.form.get("id_card", "").strip()
            new_pw = request.form.get("new_password", "")
            conf = request.form.get("confirm_password", "")

            if len(name) < 2:
                errors.append("Nama minimal 2 karakter.")
            if new_pw and len(new_pw) < 8:
                errors.append("Password baru minimal 8 karakter.")
            if new_pw and new_pw != conf:
                errors.append("Konfirmasi password tidak cocok.")

            if not errors:
                if new_pw:
                    execute(
                        """
                        UPDATE users SET name = :n, phone = :p, address = :a, id_card = :ic,
                                         password = :pw, updated_at = CURRENT_TIMESTAMP
                        WHERE id = :id
                        """,
                        {"n": name, "p": phone, "a": address, "ic": id_card, "pw": generate_password_hash(new_pw), "id": uid},
                    )
                else:
                    execute(
                        """
                        UPDATE users SET name = :n, phone = :p, address = :a, id_card = :ic,
                                         updated_at = CURRENT_TIMESTAMP
                        WHERE id = :id
                        """,
                        {"n": name, "p": phone, "a": address, "ic": id_card, "id": uid},
                    )
                session["user_name"] = name
                flash("Profil berhasil diperbarui.", "success")
                return redirect(url_for("customer.profile"))

    user = fetch_one("SELECT * FROM users WHERE id = :id LIMIT 1", {"id": uid})
    return render_template("customer/profile.html", user=user, errors=errors)
