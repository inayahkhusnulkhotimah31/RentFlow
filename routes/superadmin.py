"""Routes panel Super Admin SaaS: Overview MRR, Tenant, Billing, Paket, Pengaturan Platform."""

from datetime import date, datetime, timedelta
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from db import bool_val, execute, fetch_all, fetch_one, fetch_val, transaction, upsert_setting
from helpers import invalidate_settings_cache, invalidate_tenant_cache, save_image_upload, superadmin_required, verify_csrf

superadmin_bp = Blueprint("superadmin", __name__, url_prefix="/superadmin")


@superadmin_bp.route("/dashboard")
@superadmin_required
def dashboard():
    kpi = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM tenants) AS total_tenants,
            (SELECT COUNT(*) FROM tenants WHERE status = 'active') AS active_tenants,
            (SELECT COUNT(*) FROM tenants WHERE status = 'trial') AS trial_tenants,
            (SELECT COUNT(*) FROM subscriptions WHERE status = 'pending') AS pending_subs,
            (SELECT COALESCE(SUM(amount),0) FROM subscriptions WHERE status = 'active') AS total_saas_revenue,
            (SELECT COALESCE(SUM(p.price_monthly),0) FROM tenants t JOIN plans p ON t.plan_id = p.id WHERE t.status = 'active') AS mrr,
            (SELECT COUNT(*) FROM products WHERE is_active = :act) AS total_products,
            (SELECT COUNT(*) FROM bookings) AS total_bookings,
            (SELECT COUNT(*) FROM users WHERE role = 'customer') AS total_customers
        """,
        {"act": bool_val(True)},
    )
    kpi = {
        "total_tenants": int(kpi["total_tenants"] or 0),
        "active_tenants": int(kpi["active_tenants"] or 0),
        "trial_tenants": int(kpi["trial_tenants"] or 0),
        "pending_subs": int(kpi["pending_subs"] or 0),
        "total_saas_revenue": float(kpi["total_saas_revenue"] or 0),
        "mrr": float(kpi["mrr"] or 0),
        "total_products": int(kpi["total_products"] or 0),
        "total_bookings": int(kpi["total_bookings"] or 0),
        "total_customers": int(kpi["total_customers"] or 0),
    }
    g.nav_counts = {"bookings": 0, "subscriptions": kpi["pending_subs"]}
    rev_rows = fetch_all(
        """
        SELECT SUBSTR(CAST(verified_at AS TEXT), 1, 7) AS ym, SUM(amount) AS total
        FROM subscriptions
        WHERE status = 'active' AND amount > 0 AND verified_at IS NOT NULL
        GROUP BY ym ORDER BY ym ASC LIMIT 6
        """
    )
    plan_dist = fetch_all(
        """
        SELECT p.name, COUNT(t.id) AS total
        FROM plans p LEFT JOIN tenants t ON t.plan_id = p.id
        GROUP BY p.id, p.name ORDER BY p.sort_order ASC
        """
    )
    recent_tenants = fetch_all(
        """
        SELECT t.*, p.name AS plan_name,
               (SELECT COUNT(*) FROM products pr WHERE pr.tenant_id = t.id) AS product_count,
               (SELECT COUNT(*) FROM bookings b WHERE b.tenant_id = t.id) AS booking_count
        FROM tenants t JOIN plans p ON t.plan_id = p.id
        ORDER BY t.created_at DESC LIMIT 6
        """
    )
    pending_subs = fetch_all(
        """
        SELECT s.*, t.name AS tenant_name, p.name AS plan_name
        FROM subscriptions s JOIN tenants t ON s.tenant_id = t.id JOIN plans p ON s.plan_id = p.id
        WHERE s.status = 'pending' ORDER BY s.created_at DESC LIMIT 5
        """
    )
    return render_template(
        "superadmin/dashboard.html",
        kpi=kpi,
        rev_labels=[r["ym"] for r in rev_rows],
        rev_values=[float(r["total"] or 0) for r in rev_rows],
        plan_labels=[r["name"] for r in plan_dist],
        plan_values=[int(r["total"] or 0) for r in plan_dist],
        recent_tenants=recent_tenants,
        pending_subs=pending_subs,
    )


@superadmin_bp.route("/tenants", methods=["GET", "POST"])
@superadmin_required
def tenants():
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("superadmin.tenants"))
        tid = request.form.get("tenant_id", type=int) or 0
        action = request.form.get("action", "")
        if tid:
            if action == "set_status":
                st = request.form.get("status", "")
                if st in ("trial", "active", "suspended", "expired"):
                    execute("UPDATE tenants SET status = :s, updated_at = CURRENT_TIMESTAMP WHERE id = :id", {"s": st, "id": tid})
                    invalidate_tenant_cache(tid)
                    flash(f"Status tenant diubah ke '{st}'.", "success")
            elif action == "change_plan":
                pid = request.form.get("plan_id", type=int) or 0
                if pid:
                    execute("UPDATE tenants SET plan_id = :pid, updated_at = CURRENT_TIMESTAMP WHERE id = :id", {"pid": pid, "id": tid})
                    invalidate_tenant_cache(tid)
                    flash("Paket tenant berhasil diperbarui.", "success")
            elif action == "extend_trial":
                days = max(1, min(90, request.form.get("days", type=int) or 14))
                new_end = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
                execute(
                    "UPDATE tenants SET status = 'trial', trial_ends_at = :te, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                    {"te": new_end, "id": tid},
                )
                invalidate_tenant_cache(tid)
                flash(f"Masa trial diperpanjang {days} hari.", "success")
        return redirect(url_for("superadmin.tenants"))

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()
    where = ["1=1"]
    params = {}
    if search:
        where.append("(LOWER(t.name) LIKE :s1 OR LOWER(t.slug) LIKE :s2 OR LOWER(t.email) LIKE :s3)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like, "s3": like})
    if status:
        where.append("t.status = :st")
        params["st"] = status

    rows = fetch_all(
        f"""
        SELECT t.*, p.name AS plan_name,
               (SELECT COUNT(*) FROM products pr WHERE pr.tenant_id = t.id) AS product_count,
               (SELECT COUNT(*) FROM bookings b WHERE b.tenant_id = t.id) AS booking_count,
               (SELECT COALESCE(SUM(py.amount),0) FROM payments py WHERE py.tenant_id = t.id AND py.status = 'verified') AS store_gmv
        FROM tenants t JOIN plans p ON t.plan_id = p.id
        WHERE {' AND '.join(where)}
        ORDER BY t.created_at DESC
        """,
        params,
    )
    plans = fetch_all("SELECT id, name FROM plans WHERE is_active = :act ORDER BY sort_order ASC", {"act": bool_val(True)})
    return render_template("superadmin/tenants.html", tenants=rows, plans=plans, search=search, status=status)


@superadmin_bp.route("/subscriptions", methods=["GET", "POST"])
@superadmin_required
def subscriptions():
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("superadmin.subscriptions"))
        sub_id = request.form.get("sub_id", type=int) or 0
        action = request.form.get("action", "")
        notes = request.form.get("notes", "").strip()

        sub = fetch_one("SELECT * FROM subscriptions WHERE id = :id AND status = 'pending' LIMIT 1", {"id": sub_id})
        if sub and action in ("verify", "reject"):
            with transaction():
                if action == "verify":
                    days = 365 if sub["billing_cycle"] == "yearly" else 30
                    sd = date.today().isoformat()
                    ed = (date.today() + timedelta(days=days)).isoformat()
                    execute(
                        """
                        UPDATE subscriptions
                        SET status = 'active', start_date = :sd, end_date = :ed,
                            verified_by = :by, verified_at = CURRENT_TIMESTAMP, notes = :n
                        WHERE id = :id
                        """,
                        {"sd": sd, "ed": ed, "by": int(session["user_id"]), "n": notes, "id": sub_id},
                        autocommit=False,
                    )
                    execute(
                        "UPDATE tenants SET plan_id = :pid, status = 'active', trial_ends_at = NULL, updated_at = CURRENT_TIMESTAMP WHERE id = :tid",
                        {"pid": int(sub["plan_id"]), "tid": int(sub["tenant_id"])},
                        autocommit=False,
                    )
                    invalidate_tenant_cache(int(sub["tenant_id"]))
                    flash(f"Invoice {sub['invoice_code']} diverifikasi. Paket tenant aktif!", "success")
                else:
                    execute(
                        "UPDATE subscriptions SET status = 'rejected', verified_by = :by, verified_at = CURRENT_TIMESTAMP, notes = :n WHERE id = :id",
                        {"by": int(session["user_id"]), "n": notes, "id": sub_id},
                        autocommit=False,
                    )
                    flash(f"Invoice {sub['invoice_code']} ditolak.", "success")
        return redirect(url_for("superadmin.subscriptions"))

    status_filter = request.args.get("status", "").strip()
    where = ["1=1"]
    params = {}
    if status_filter:
        where.append("s.status = :st")
        params["st"] = status_filter
    rows = fetch_all(
        f"""
        SELECT s.*, t.name AS tenant_name, p.name AS plan_name
        FROM subscriptions s JOIN tenants t ON s.tenant_id = t.id JOIN plans p ON s.plan_id = p.id
        WHERE {' AND '.join(where)}
        ORDER BY CASE s.status WHEN 'pending' THEN 1 WHEN 'active' THEN 2 ELSE 3 END, s.created_at DESC
        """,
        params,
    )
    return render_template("superadmin/subscriptions.html", subs=rows, status_filter=status_filter)


@superadmin_bp.route("/plans", methods=["GET", "POST"])
@superadmin_required
def plans():
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("superadmin.plans"))
        pid = request.form.get("plan_id", type=int) or 0
        name = request.form.get("name", "").strip()
        if pid and name:
            execute(
                """
                UPDATE plans
                SET name = :n, description = :d, price_monthly = :pm, price_yearly = :py,
                    max_products = :mp, max_bookings_per_month = :mb, max_staff = :ms,
                    is_featured = :feat, is_active = :act
                WHERE id = :id
                """,
                {
                    "n": name,
                    "d": request.form.get("description", "").strip(),
                    "pm": max(0.0, request.form.get("price_monthly", type=float) or 0.0),
                    "py": max(0.0, request.form.get("price_yearly", type=float) or 0.0),
                    "mp": request.form.get("max_products", type=int) if request.form.get("max_products") is not None else 10,
                    "mb": request.form.get("max_bookings_per_month", type=int) if request.form.get("max_bookings_per_month") is not None else 30,
                    "ms": request.form.get("max_staff", type=int) if request.form.get("max_staff") is not None else 2,
                    "feat": bool_val(bool(request.form.get("is_featured"))),
                    "act": bool_val(bool(request.form.get("is_active"))),
                    "id": pid,
                },
            )
            flash(f"Paket '{name}' berhasil diperbarui.", "success")
        return redirect(url_for("superadmin.plans"))

    rows = fetch_all(
        """
        SELECT p.*, (SELECT COUNT(*) FROM tenants t WHERE t.plan_id = p.id) AS tenant_count
        FROM plans p ORDER BY p.sort_order ASC
        """
    )
    return render_template("superadmin/plans.html", plans=rows)


@superadmin_bp.route("/settings", methods=["GET", "POST"])
@superadmin_required
def settings():
    keys = [
        "platform_name", "platform_tagline", "contact_email", "contact_phone",
        "contact_whatsapp", "contact_address", "qris_merchant_name", "qris_nmid", "trial_days",
    ]
    if request.method == "POST":
        if not verify_csrf():
            flash("Permintaan tidak valid.", "error")
            return redirect(url_for("superadmin.settings"))

        uploaded_qris = None
        qris_file = request.files.get("qris_image")
        if qris_file and qris_file.filename:
            ok, res = save_image_upload(qris_file, "qris", "qris_platform")
            if not ok:
                flash(res, "error")
                return redirect(url_for("superadmin.settings"))
            uploaded_qris = res

        remove_qris = request.form.get("remove_qris") == "1"

        with transaction():
            for k in keys:
                upsert_setting("platform_settings", k, request.form.get(k, "").strip(), autocommit=False)
            if uploaded_qris:
                upsert_setting("platform_settings", "qris_image", uploaded_qris, autocommit=False)
            elif remove_qris:
                upsert_setting("platform_settings", "qris_image", "", autocommit=False)

        invalidate_settings_cache()
        flash("Pengaturan platform & QRIS berhasil disimpan.", "success")
        return redirect(url_for("superadmin.settings"))

    rows = {r["key"]: r["value"] for r in fetch_all("SELECT key, value FROM platform_settings")}
    return render_template("superadmin/settings.html", cfg=rows)
