"""Routes autentikasi & onboarding SaaS: Login, Logout, Register Customer, Buka Toko."""

import re
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from db import bool_val, fetch_all, fetch_one, insert_returning_id
from helpers import (
    authenticate_user,
    current_role,
    dashboard_url_for_role,
    get_platform_setting,
    is_logged_in,
    register_tenant,
    verify_csrf,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if is_logged_in():
        return redirect(dashboard_url_for_role(current_role()))

    errors = []
    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid. Silakan coba lagi.")
        else:
            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")
            if not email or "@" not in email:
                errors.append("Email tidak valid.")
            elif not password:
                errors.append("Password wajib diisi.")
            else:
                res = authenticate_user(email, password)
                if res["success"]:
                    nxt = session.pop("redirect_after_login", "")
                    if nxt and nxt.startswith("/") and not nxt.startswith("//"):
                        return redirect(nxt)
                    return redirect(dashboard_url_for_role(res["role"]))
                errors.append(res["message"])

    return render_template("auth/login.html", errors=errors)


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("Anda telah keluar.", "success")
    return redirect(url_for("public.index"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if is_logged_in():
        return redirect(dashboard_url_for_role(current_role()))

    errors = []
    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")

            if len(name) < 2:
                errors.append("Nama minimal 2 karakter.")
            if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
                errors.append("Format email tidak valid.")
            if not re.match(r"^[0-9+\-\s]{8,20}$", phone):
                errors.append("Nomor telepon tidak valid.")
            if len(password) < 8:
                errors.append("Password minimal 8 karakter.")
            if password != confirm:
                errors.append("Konfirmasi password tidak cocok.")

            if not errors:
                if fetch_one("SELECT id FROM users WHERE email = :e LIMIT 1", {"e": email}):
                    errors.append("Email sudah terdaftar.")
                else:
                    insert_returning_id(
                        """
                        INSERT INTO users (tenant_id, name, email, phone, password, role, address)
                        VALUES (NULL, :name, :email, :phone, :pw, 'customer', :addr)
                        """,
                        {
                            "name": name,
                            "email": email,
                            "phone": phone,
                            "pw": generate_password_hash(password),
                            "addr": address,
                        },
                    )
                    flash("Akun berhasil dibuat! Silakan masuk.", "success")
                    return redirect(url_for("auth.login"))

    return render_template("auth/register.html", errors=errors)


@auth_bp.route("/register-tenant", methods=["GET", "POST"])
def register_tenant_view():
    if is_logged_in():
        return redirect(dashboard_url_for_role(current_role()))

    plans = fetch_all("SELECT * FROM plans WHERE is_active = :act ORDER BY sort_order ASC", {"act": bool_val(True)})
    selected_plan = request.args.get("plan", type=int) or (int(plans[0]["id"]) if plans else 1)
    trial_days = int(get_platform_setting("trial_days", "14"))
    errors = []

    if request.method == "POST":
        if not verify_csrf():
            errors.append("Permintaan tidak valid.")
        else:
            store_name = request.form.get("store_name", "").strip()
            slug = request.form.get("slug", "").strip()
            owner_name = request.form.get("owner_name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            city = request.form.get("city", "").strip()
            address = request.form.get("address", "").strip()
            plan_id = request.form.get("plan_id", type=int) or selected_plan
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")

            if len(store_name) < 3:
                errors.append("Nama toko minimal 3 karakter.")
            if len(owner_name) < 2:
                errors.append("Nama pemilik minimal 2 karakter.")
            if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
                errors.append("Format email tidak valid.")
            if not re.match(r"^[0-9+\-\s]{8,20}$", phone):
                errors.append("Nomor telepon tidak valid.")
            if len(password) < 8:
                errors.append("Password minimal 8 karakter.")
            if password != confirm:
                errors.append("Konfirmasi password tidak cocok.")

            if not errors:
                res = register_tenant({
                    "store_name": store_name,
                    "slug": slug,
                    "owner_name": owner_name,
                    "email": email,
                    "phone": phone,
                    "city": city,
                    "address": address,
                    "plan_id": plan_id,
                    "business_type": request.form.get("business_type", "camera"),
                    "password": password,
                })
                if res["success"]:
                    authenticate_user(email, password)
                    flash(f"Selamat! Toko '{store_name}' aktif dengan masa trial {trial_days} hari.", "success")
                    return redirect(url_for("admin.dashboard"))
                errors.append(res["message"])

    return render_template(
        "auth/register_tenant.html",
        plans=plans,
        selected_plan=selected_plan,
        trial_days=trial_days,
        errors=errors,
    )
