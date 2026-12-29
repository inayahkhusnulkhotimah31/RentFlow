"""Helper autentikasi, otorisasi, CSRF, kuota SaaS, upload gambar, dan format."""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, date
from functools import wraps
from pathlib import Path
from typing import Any
from urllib import error as urlerror, request as urlrequest

from flask import flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import bool_val, execute, fetch_all, fetch_one, fetch_val, insert_returning_id, transaction, upsert_setting

_cfg = Config()

ALLOWED_IMAGE_SIGNATURES = {
    b"\xff\xd8\xff": "jpg",
    b"\x89PNG\r\n\x1a\n": "png",
}

CONDITION_LABELS = {
    "excellent": "Sangat Baik",
    "good": "Baik",
    "fair": "Cukup",
    "poor": "Perlu Perbaikan",
}

CATEGORY_ICON_MAP = {
    "camera": "bi-camera",
    "aperture": "bi-aperture",
    "mic": "bi-mic",
    "speaker": "bi-speaker",
    "tool": "bi-tools",
    "sun": "bi-sun",
}


# ---------- Formatting ----------

def format_rp(amount: Any) -> str:
    try:
        n = int(round(float(amount or 0)))
    except (ValueError, TypeError):
        n = 0
    return f"Rp {n:,}".replace(",", ".")


def format_date_id(val: Any) -> str:
    if not val:
        return "-"
    s = str(val)[:10]
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
        return d.strftime("%d %b %Y")
    except ValueError:
        return s


def format_datetime_id(val: Any) -> str:
    if not val:
        return "-"
    s = str(val)[:16].replace("T", " ")
    try:
        d = datetime.strptime(s, "%Y-%m-%d %H:%M")
        return d.strftime("%d/%m/%y %H:%M")
    except ValueError:
        return s


def make_slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower().strip()).strip("-")
    return s or f"toko-{secrets.token_hex(3)}"


def parse_json_list(val: Any) -> list:
    if not val:
        return []
    try:
        data = json.loads(val)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def parse_json_dict(val: Any) -> dict:
    if not val:
        return {}
    try:
        data = json.loads(val)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def product_image_url(category_slug: str | None, index: int = 0) -> str:
    unsplash = {
        "kamera": ["1516035069371-29a1b244cc32", "1502920917128-1aa500764a44", "1618609255021-1be5df9fcc24", "1544716278-ca5e3f4abd8c"],
        "lensa": ["1535016120720-40c18bc5471b", "1601985705806-6338b1d4c0e0", "1516035069371-29a1b244cc32"],
        "audio": ["1598653125234-9734f9fba574", "1612036782180-6520aea6f871", "1535016120720-40c18bc5471b"],
        "sound-system": ["1598653125234-9734f9fba574", "1545454675-3b6f536d7638", "1618609255021-1be5df9fcc24"],
        "lighting": ["1502920917128-1aa500764a44", "1516035069371-29a1b244cc32"],
        "aksesori": ["1516035069371-29a1b244cc32", "1502920917128-1aa500764a44"],
    }
    pool = unsplash.get(category_slug or "kamera", unsplash["kamera"])
    return f"https://images.unsplash.com/photo-{pool[index % len(pool)]}?w=600&q=75"


# ---------- CSRF ----------

def csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def verify_csrf() -> bool:
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    return bool(sent) and hmac.compare_digest(csrf_token(), sent)


# ---------- Settings (dengan cache memori 60 detik) ----------

_SETTINGS_TTL = 60.0
_platform_cache: tuple[float, dict[str, str]] | None = None
_tenant_settings_cache: dict[int, tuple[float, dict[str, str]]] = {}
_tenant_cache: dict[int, tuple[float, dict[str, Any] | None]] = {}


def invalidate_settings_cache() -> None:
    global _platform_cache
    _platform_cache = None


def invalidate_tenant_cache(tenant_id: int | None = None) -> None:
    if tenant_id is None:
        _tenant_settings_cache.clear()
        _tenant_cache.clear()
    else:
        _tenant_settings_cache.pop(tenant_id, None)
        _tenant_cache.pop(tenant_id, None)


def get_platform_setting(key: str, default: str = "") -> str:
    global _platform_cache
    now = time.monotonic()
    if _platform_cache is None or now - _platform_cache[0] > _SETTINGS_TTL:
        rows = fetch_all("SELECT key, value FROM platform_settings")
        _platform_cache = (now, {r["key"]: str(r["value"]) for r in rows if r.get("value") is not None})
    return _platform_cache[1].get(key, default)


def get_tenant_setting(tenant_id: int, key: str, default: str = "") -> str:
    now = time.monotonic()
    cached = _tenant_settings_cache.get(tenant_id)
    if cached is None or now - cached[0] > _SETTINGS_TTL:
        rows = fetch_all("SELECT key, value FROM settings WHERE tenant_id = :tid", {"tid": tenant_id})
        data = {r["key"]: str(r["value"]) for r in rows if r.get("value") is not None}
        _tenant_settings_cache[tenant_id] = (now, data)
        cached = (now, data)
    return cached[1].get(key, default)


# ---------- Auth & Roles ----------

def is_logged_in() -> bool:
    return bool(session.get("user_id"))


def current_role() -> str:
    return session.get("user_role", "")


def is_super_admin() -> bool:
    return is_logged_in() and current_role() == "super_admin"


def is_admin() -> bool:
    return is_logged_in() and current_role() in ("admin", "staff")


def is_tenant_owner() -> bool:
    return is_logged_in() and current_role() == "admin"


def is_customer() -> bool:
    return is_logged_in() and current_role() == "customer"


def current_tenant_id() -> int | None:
    tid = session.get("tenant_id")
    return int(tid) if tid else None


def dashboard_url_for_role(role: str) -> str:
    if role == "super_admin":
        return url_for("superadmin.dashboard")
    if role in ("admin", "staff"):
        return url_for("admin.dashboard")
    return url_for("customer.dashboard")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            session["redirect_after_login"] = request.full_path if request.query_string else request.path
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)
    return wrapper


def superadmin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not is_super_admin():
            return redirect(dashboard_url_for_role(current_role()))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not is_admin() or not current_tenant_id():
            return redirect(dashboard_url_for_role(current_role()))
        return fn(*args, **kwargs)
    return wrapper


def owner_required(fn):
    @wraps(fn)
    @admin_required
    def wrapper(*args, **kwargs):
        if not is_tenant_owner():
            flash("Halaman ini hanya dapat diakses oleh pemilik toko (Admin).", "error")
            return redirect(url_for("admin.dashboard"))
        return fn(*args, **kwargs)
    return wrapper


def customer_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not is_customer():
            return redirect(dashboard_url_for_role(current_role()))
        return fn(*args, **kwargs)
    return wrapper


def authenticate_user(email: str, password: str) -> dict[str, Any]:
    user = fetch_one(
        """
        SELECT u.*, t.name AS tenant_name, t.slug AS tenant_slug, t.status AS tenant_status
        FROM users u
        LEFT JOIN tenants t ON u.tenant_id = t.id
        WHERE u.email = :e LIMIT 1
        """,
        {"e": email.lower().strip()},
    )
    if not user or not check_password_hash(user["password"], password):
        return {"success": False, "message": "Email atau password salah."}
    if not user["is_active"]:
        return {"success": False, "message": "Akun Anda telah dinonaktifkan. Hubungi admin."}
    if user["role"] in ("admin", "staff") and user["tenant_status"] == "suspended":
        return {"success": False, "message": "Toko Anda sedang ditangguhkan. Hubungi dukungan RentFlow."}

    session.clear()
    session["user_id"] = int(user["id"])
    session["user_name"] = user["name"]
    session["user_email"] = user["email"]
    session["user_role"] = user["role"]
    session["tenant_id"] = int(user["tenant_id"]) if user["tenant_id"] else None
    session["tenant_name"] = user["tenant_name"] or ""
    session["tenant_slug"] = user["tenant_slug"] or ""
    return {"success": True, "role": user["role"]}


# ---------- Tenant & Quota Helpers ----------

def get_tenant(tenant_id: int) -> dict[str, Any] | None:
    now = time.monotonic()
    cached = _tenant_cache.get(tenant_id)
    if cached is not None and now - cached[0] <= _SETTINGS_TTL:
        return cached[1]
    row = fetch_one(
        """
        SELECT t.*, p.code AS plan_code, p.name AS plan_name,
               p.price_monthly, p.price_yearly,
               p.max_products, p.max_bookings_per_month, p.max_staff
        FROM tenants t
        JOIN plans p ON t.plan_id = p.id
        WHERE t.id = :id LIMIT 1
        """,
        {"id": tenant_id},
    )
    _tenant_cache[tenant_id] = (now, row)
    return row


def get_tenant_usage(tenant_id: int) -> dict[str, int]:
    products = int(fetch_val("SELECT COUNT(*) FROM products WHERE tenant_id = :tid", {"tid": tenant_id}, 0))
    ym_prefix = date.today().strftime("%Y-%m")
    bookings_month = int(
        fetch_val(
            "SELECT COUNT(*) FROM bookings WHERE tenant_id = :tid AND SUBSTR(CAST(created_at AS TEXT), 1, 7) = :ym",
            {"tid": tenant_id, "ym": ym_prefix},
            0,
        )
    )
    staff = int(
        fetch_val(
            "SELECT COUNT(*) FROM users WHERE tenant_id = :tid AND role IN ('admin','staff')",
            {"tid": tenant_id},
            0,
        )
    )
    return {"products": products, "bookings_month": bookings_month, "staff": staff}


def is_tenant_operational(tenant: dict[str, Any] | None) -> bool:
    if not tenant:
        return False
    if tenant["status"] == "active":
        return True
    if tenant["status"] == "trial":
        end = tenant.get("trial_ends_at")
        if not end:
            return True
        try:
            end_dt = datetime.strptime(str(end)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
            return end_dt >= datetime.now()
        except ValueError:
            return True
    return False


def can_create_product(tenant_id: int) -> tuple[bool, str]:
    t = get_tenant(tenant_id)
    if not t:
        return False, "Toko tidak ditemukan."
    if not is_tenant_operational(t):
        return False, "Langganan toko Anda tidak aktif. Silakan perpanjang paket di menu Langganan."
    limit = int(t["max_products"])
    if limit == -1:
        return True, ""
    used = get_tenant_usage(tenant_id)["products"]
    if used >= limit:
        return False, f"Batas produk paket {t['plan_name']} tercapai ({used}/{limit}). Upgrade paket untuk menambah produk."
    return True, ""


def can_create_booking(tenant_id: int) -> tuple[bool, str]:
    t = get_tenant(tenant_id)
    if not t:
        return False, "Toko tidak ditemukan."
    if not is_tenant_operational(t):
        return False, "Toko ini sedang tidak menerima booking baru."
    limit = int(t["max_bookings_per_month"])
    if limit == -1:
        return True, ""
    used = get_tenant_usage(tenant_id)["bookings_month"]
    if used >= limit:
        return False, "Kuota booking bulanan toko ini sedang penuh. Silakan hubungi pemilik toko."
    return True, ""


def can_create_staff(tenant_id: int) -> tuple[bool, str]:
    t = get_tenant(tenant_id)
    if not t:
        return False, "Toko tidak ditemukan."
    if not is_tenant_operational(t):
        return False, "Langganan toko Anda tidak aktif."
    limit = int(t["max_staff"])
    if limit == -1:
        return True, ""
    used = get_tenant_usage(tenant_id)["staff"]
    if used >= limit:
        return False, f"Batas akun tim paket {t['plan_name']} tercapai ({used}/{limit}). Upgrade paket untuk menambah staff."
    return True, ""


BUSINESS_TYPE_LABELS = {
    "camera": "Rental Kamera",
    "sound_system": "Rental Sound System",
    "both": "Kamera & Sound System",
}

DURATION_LABELS = {
    "6h": "6 Jam",
    "12h": "12 Jam",
    "24h": "24 Jam",
    "daily": "Harian (Multi-Hari)",
}

DEFAULT_CHECKLISTS = {
    "camera": "Body Kamera, Lensa, Baterai, Charger, Memory Card, Tas",
    "sound_system": "Unit Speaker/Mixer, Kabel Power, Kabel XLR/Audio, Stand, Tas/Flightcase",
    "both": "Unit Utama, Kabel/Charger, Aksesoris Pendukung, Tas/Case",
}


def compute_end_datetime(start_date: str, start_time: str, duration_type: str, end_date_input: str = "") -> tuple[str, str, int]:
    """Hitung tanggal & jam selesai otomatis berdasarkan durasi 6h / 12h / 24h / daily."""
    st = (start_time or "09:00")[:5]
    try:
        start_dt = datetime.strptime(f"{start_date} {st}", "%Y-%m-%d %H:%M")
    except ValueError:
        start_dt = datetime.strptime(f"{start_date} 09:00", "%Y-%m-%d %H:%M")
        st = "09:00"

    if duration_type == "6h":
        end_dt = start_dt + timedelta(hours=6)
        return end_dt.strftime("%Y-%m-%d"), end_dt.strftime("%H:%M"), 1
    if duration_type == "12h":
        end_dt = start_dt + timedelta(hours=12)
        return end_dt.strftime("%Y-%m-%d"), end_dt.strftime("%H:%M"), 1
    if duration_type == "24h":
        end_dt = start_dt + timedelta(hours=24)
        return end_dt.strftime("%Y-%m-%d"), end_dt.strftime("%H:%M"), 1

    # daily (multi-hari)
    try:
        ed = datetime.strptime(end_date_input or start_date, "%Y-%m-%d").date()
    except ValueError:
        ed = start_dt.date()
    if ed < start_dt.date():
        ed = start_dt.date()
    days = (ed - start_dt.date()).days + 1
    return ed.isoformat(), st, days


def calculate_unit_price(product: dict[str, Any], duration_type: str, days: int = 1) -> float:
    """Hitung harga per unit berdasarkan durasi (6j / 12j / 24j / harian)."""
    p24 = float(product.get("price_per_day") or 0)
    p6 = float(product.get("price_6h") or 0)
    p12 = float(product.get("price_12h") or 0)
    if duration_type == "6h":
        return p6 if p6 > 0 else round(p24 * 0.45, -3)
    if duration_type == "12h":
        return p12 if p12 > 0 else round(p24 * 0.7, -3)
    if duration_type == "24h":
        return p24
    return p24 * max(1, int(days))


def _to_dt(d_str: Any, t_str: Any, fallback_time: str = "09:00") -> datetime:
    ds = str(d_str)[:10]
    ts = (str(t_str)[:5] if t_str else fallback_time)
    try:
        return datetime.strptime(f"{ds} {ts}", "%Y-%m-%d %H:%M")
    except ValueError:
        return datetime.strptime(f"{ds} {fallback_time}", "%Y-%m-%d %H:%M")


def check_product_availability(
    product: dict[str, Any],
    start_date: str,
    start_time: str,
    end_date: str,
    end_time: str,
    qty: int = 1,
) -> dict[str, Any]:
    """Cek stok siap sewa (dikurangi maintenance_stock) dan bentrok jadwal akurat hingga jam."""
    total_stock = int(product.get("stock") or 0)
    maint_stock = int(product.get("maintenance_stock") or 0)
    ready_stock = max(0, total_stock - maint_stock)

    req_start = _to_dt(start_date, start_time, "09:00")
    req_end = _to_dt(end_date, end_time, "23:59")
    if req_end <= req_start:
        req_end = req_start + timedelta(hours=1)

    rows = fetch_all(
        """
        SELECT b.booking_code, b.start_date, b.start_time, b.end_date, b.end_time, b.status, bd.quantity
        FROM booking_details bd
        JOIN bookings b ON bd.booking_id = b.id
        WHERE bd.product_id = :pid
          AND b.tenant_id = :tid
          AND b.status IN ('pending','confirmed','active')
        """,
        {"pid": int(product["id"]), "tid": int(product["tenant_id"])},
    )

    booked_qty = 0
    conflicts = []
    for r in rows:
        b_start = _to_dt(r["start_date"], r.get("start_time"), "00:00")
        b_end = _to_dt(r["end_date"], r.get("end_time"), "23:59")
        if b_start < req_end and b_end > req_start:
            booked_qty += int(r["quantity"])
            conflicts.append(r["booking_code"])

    available_qty = max(0, ready_stock - booked_qty)
    if ready_stock == 0:
        status_label = "Maintenance"
    elif available_qty >= qty:
        status_label = "Tersedia"
    else:
        status_label = "Jadwal Bentrok"

    return {
        "total_stock": total_stock,
        "maintenance_stock": maint_stock,
        "ready_stock": ready_stock,
        "booked_qty": booked_qty,
        "available_qty": available_qty,
        "is_available": available_qty >= qty and ready_stock > 0,
        "status_label": status_label,
        "conflicts": conflicts,
    }


def register_tenant(data: dict[str, Any]) -> dict[str, Any]:
    email = data["email"].lower().strip()
    store_name = data["store_name"].strip()
    owner_name = data["owner_name"].strip()
    phone = data.get("phone", "").strip()
    city = data.get("city", "").strip()
    address = data.get("address", "").strip()
    plan_id = int(data.get("plan_id") or 1)
    btype = data.get("business_type", "camera")
    if btype not in ("camera", "sound_system", "both"):
        btype = "camera"
    slug = make_slug(data.get("slug") or store_name)

    if fetch_one("SELECT id FROM users WHERE email = :e LIMIT 1", {"e": email}):
        return {"success": False, "message": "Email sudah terdaftar. Gunakan email lain atau masuk ke akun Anda."}
    if fetch_one("SELECT id FROM tenants WHERE slug = :s LIMIT 1", {"s": slug}):
        return {"success": False, "message": f"URL toko '{slug}' sudah dipakai. Pilih nama URL lain."}

    plan = fetch_one("SELECT * FROM plans WHERE id = :id AND is_active = :act LIMIT 1", {"id": plan_id, "act": bool_val(True)})
    if not plan:
        return {"success": False, "message": "Paket langganan tidak valid."}

    trial_days = max(1, int(get_platform_setting("trial_days", "14")))
    trial_ends = (datetime.now() + timedelta(days=trial_days)).strftime("%Y-%m-%d %H:%M:%S")
    pw_hash = generate_password_hash(data["password"])

    try:
        with transaction():
            tenant_id = insert_returning_id(
                """
                INSERT INTO tenants (plan_id, name, slug, business_type, tagline, email, phone, address, city, status, trial_ends_at)
                VALUES (:pid, :name, :slug, :btype, :tag, :email, :phone, :addr, :city, 'trial', :te)
                """,
                {
                    "pid": plan_id,
                    "name": store_name,
                    "slug": slug,
                    "btype": btype,
                    "tag": f"{BUSINESS_TYPE_LABELS[btype]} profesional di {city or 'Indonesia'}",
                    "email": email,
                    "phone": phone,
                    "addr": address,
                    "city": city,
                    "te": trial_ends,
                },
                autocommit=False,
            )
            insert_returning_id(
                """
                INSERT INTO users (tenant_id, name, email, phone, password, role, address)
                VALUES (:tid, :name, :email, :phone, :pw, 'admin', :addr)
                """,
                {"tid": tenant_id, "name": owner_name, "email": email, "phone": phone, "pw": pw_hash, "addr": address},
                autocommit=False,
            )
            defaults = {
                "site_name": store_name,
                "site_tagline": "Rental peralatan profesional",
                "contact_email": email,
                "contact_phone": phone,
                "contact_whatsapp": phone,
                "contact_address": address,
                "deposit_percent": "20",
                "late_fee_per_day": "50000",
                "default_delivery_fee": "20000",
                "bank_name": "",
                "bank_account": "",
                "bank_holder": store_name,
                "currency_symbol": "Rp",
            }
            for k, v in defaults.items():
                upsert_setting("settings", k, v, tenant_id=tenant_id, autocommit=False)

            default_cat = "Kamera" if btype == "camera" else ("Sound System" if btype == "sound_system" else "Kamera & Sound")
            default_icon = "camera" if btype == "camera" else "speaker"
            execute(
                "INSERT INTO categories (tenant_id, name, slug, icon, description) VALUES (:tid, :cn, :cs, :ci, 'Kategori peralatan utama')",
                {"tid": tenant_id, "cn": default_cat, "cs": make_slug(default_cat), "ci": default_icon},
                autocommit=False,
            )
            inv_code = f"INV-SAAS-{date.today().strftime('%Y%m%d')}{secrets.token_hex(3).upper()}"
            execute(
                """
                INSERT INTO subscriptions (tenant_id, plan_id, invoice_code, billing_cycle, amount, method, status, start_date, end_date, notes)
                VALUES (:tid, :pid, :inv, 'monthly', 0, 'Free Trial', 'active', :sd, :ed, :notes)
                """,
                {
                    "tid": tenant_id,
                    "pid": plan_id,
                    "inv": inv_code,
                    "sd": date.today().isoformat(),
                    "ed": (date.today() + timedelta(days=trial_days)).isoformat(),
                    "notes": f"Masa percobaan gratis {trial_days} hari paket {plan['name']}",
                },
                autocommit=False,
            )
        return {"success": True, "tenant_id": tenant_id, "slug": slug}
    except Exception as exc:
        return {"success": False, "message": f"Gagal mendaftarkan toko: {exc}"}


# ---------- Safe Image Upload (Supabase Storage + local fallback) ----------

_MIME_BY_EXT = {
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


def upload_url(subfolder: str, filename: str | None) -> str:
    """Bangun URL gambar: langsung pakai URL penuh jika dari Supabase Storage, selain itu static lokal."""
    val = (filename or "").strip()
    if not val:
        return ""
    if val.startswith(("http://", "https://")):
        return val
    return url_for("static", filename=f"uploads/{subfolder}/{val}")


def _upload_to_supabase_storage(data: bytes, subfolder: str, filename: str, ext: str) -> tuple[bool, str]:
    supabase_url = _cfg.SUPABASE_URL
    service_key = _cfg.SUPABASE_SERVICE_ROLE_KEY
    bucket = _cfg.SUPABASE_STORAGE_BUCKET
    object_path = f"{subfolder.strip('/')}/{filename}"
    endpoint = f"{supabase_url}/storage/v1/object/{bucket}/{object_path}"

    req = urlrequest.Request(
        endpoint,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {service_key}",
            "apikey": service_key,
            "Content-Type": _MIME_BY_EXT.get(ext, "application/octet-stream"),
            "x-upsert": "true",
        },
    )
    try:
        with urlrequest.urlopen(req, timeout=20) as resp:
            if resp.status not in (200, 201):
                return False, f"Upload ke Supabase Storage gagal (HTTP {resp.status})."
    except urlerror.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore")[:180]
        except Exception:
            pass
        return False, f"Upload ke Supabase Storage gagal (HTTP {exc.code}). {detail}".strip()
    except Exception as exc:
        return False, f"Gagal terhubung ke Supabase Storage: {exc}"

    public_url = f"{supabase_url}/storage/v1/object/public/{bucket}/{object_path}"
    return True, public_url


def save_image_upload(file_storage, subfolder: str, prefix: str = "img") -> tuple[bool, str]:
    if not file_storage or not file_storage.filename:
        return False, "File tidak dipilih."

    header = file_storage.stream.read(16)
    file_storage.stream.seek(0)

    ext = None
    for sig, fext in ALLOWED_IMAGE_SIGNATURES.items():
        if header.startswith(sig):
            ext = fext
            break
    if not ext and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        ext = "webp"
    if not ext:
        return False, "File harus berupa gambar JPG, PNG, atau WEBP."

    raw_bytes = file_storage.stream.read()
    if not raw_bytes:
        return False, "File gambar kosong."
    if len(raw_bytes) > _cfg.MAX_CONTENT_LENGTH:
        max_mb = max(1, _cfg.MAX_CONTENT_LENGTH // (1024 * 1024))
        return False, f"Ukuran gambar melebihi batas {max_mb} MB."

    filename = f"{prefix}_{int(datetime.now().timestamp())}_{secrets.token_hex(6)}.{ext}"

    # Prioritaskan Supabase Storage bila sudah dikonfigurasi (wajib di Vercel)
    if _cfg.has_supabase_storage:
        return _upload_to_supabase_storage(raw_bytes, subfolder, filename, ext)

    # Jika di Vercel tanpa Supabase Storage, jangan biarkan crash OSError read-only filesystem
    if _cfg.IS_VERCEL:
        return False, (
            "Penyimpanan upload belum dikonfigurasi di Vercel. "
            "Set SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, dan SUPABASE_STORAGE_BUCKET di Environment Variables."
        )

    try:
        dest_dir = Path(_cfg.UPLOAD_FOLDER) / subfolder
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / filename).write_bytes(raw_bytes)
    except OSError as exc:
        return False, f"Gagal menyimpan gambar: {exc}"
    return True, filename


def pending_counts_for_nav() -> dict[str, int]:
    """Badge angka untuk sidebar admin & super admin (hindari query berulang)."""
    if hasattr(g, "nav_counts"):
        return g.nav_counts
    counts = {"bookings": 0, "subscriptions": 0}
    ep = request.endpoint or ""
    if ep.startswith("admin.") and is_admin() and current_tenant_id():
        counts["bookings"] = int(
            fetch_val(
                "SELECT COUNT(*) FROM bookings WHERE tenant_id = :tid AND status = 'pending'",
                {"tid": current_tenant_id()},
                0,
            )
        )
    elif ep.startswith("superadmin.") and is_super_admin():
        counts["subscriptions"] = int(
            fetch_val("SELECT COUNT(*) FROM subscriptions WHERE status = 'pending'", default=0)
        )
    g.nav_counts = counts
    return counts


# ---------- Automatic SaaS & Booking Safeguards (throttled 60s) ----------

_SWEEP_TTL = 60.0
_last_sweep_at = 0.0
_sweep_lock = threading.Lock()


def run_maintenance_sweeps(force: bool = False) -> dict[str, int]:
    """Jalankan pengaman otomatis maksimal sekali per 60 detik:
    1. Auto-expire subscription berbayar & trial tenant yang melewati tanggal akhir.
    2. Auto-cancel booking 'pending' yang belum ada bukti bayar melewati batas waktu (default 2 jam).
    """
    global _last_sweep_at
    now = time.monotonic()
    if not force and now - _last_sweep_at < _SWEEP_TTL:
        return {"expired_subs": 0, "expired_tenants": 0, "cancelled_bookings": 0}

    if not _sweep_lock.acquire(blocking=False):
        return {"expired_subs": 0, "expired_tenants": 0, "cancelled_bookings": 0}

    result = {"expired_subs": 0, "expired_tenants": 0, "cancelled_bookings": 0}
    try:
        # Double-check after acquiring lock
        if not force and time.monotonic() - _last_sweep_at < _SWEEP_TTL:
            return result
        _last_sweep_at = time.monotonic()

        with transaction():
            # 1a. Expire active subscriptions past end_date
            result["expired_subs"] = execute(
                """
                UPDATE subscriptions
                SET status = 'expired', updated_at = CURRENT_TIMESTAMP
                WHERE status = 'active'
                  AND end_date IS NOT NULL
                  AND end_date < CURRENT_DATE
                """,
                autocommit=False,
            )

            # 1b. Expire trial tenants past trial_ends_at OR active tenants whose subscription expired
            result["expired_tenants"] = execute(
                """
                UPDATE tenants
                SET status = 'expired', updated_at = CURRENT_TIMESTAMP
                WHERE (
                    status = 'trial'
                    AND trial_ends_at IS NOT NULL
                    AND trial_ends_at < CURRENT_TIMESTAMP
                ) OR (
                    status = 'active'
                    AND EXISTS (
                        SELECT 1 FROM subscriptions s
                        WHERE s.tenant_id = tenants.id AND s.status = 'expired'
                    )
                    AND NOT EXISTS (
                        SELECT 1 FROM subscriptions s2
                        WHERE s2.tenant_id = tenants.id
                          AND s2.status = 'active'
                          AND (s2.end_date IS NULL OR s2.end_date >= CURRENT_DATE)
                    )
                )
                """,
                autocommit=False,
            )

            # 2. Auto-cancel unpaid pending bookings past payment_timeout_hours (default 2 jam)
            result["cancelled_bookings"] = execute(
                """
                UPDATE bookings
                SET status = 'cancelled',
                    cancelled_at = CURRENT_TIMESTAMP,
                    cancel_reason = 'Otomatis dibatalkan: batas waktu pembayaran habis',
                    updated_at = CURRENT_TIMESTAMP
                WHERE status = 'pending'
                  AND NOT EXISTS (
                      SELECT 1 FROM payments py
                      WHERE py.booking_id = bookings.id
                        AND py.status IN ('pending', 'verified')
                  )
                  AND created_at < CURRENT_TIMESTAMP - make_interval(
                      hours => GREATEST(1, COALESCE(
                          NULLIF(
                              REGEXP_REPLACE(
                                  COALESCE((SELECT s.value FROM settings s WHERE s.tenant_id = bookings.tenant_id AND s.key = 'payment_timeout_hours' LIMIT 1), '2'),
                                  '[^0-9]', '', 'g'
                              ),
                              ''
                          )::INT,
                          2
                      ))
                  )
                """,
                autocommit=False,
            )

        if result["expired_tenants"] > 0:
            invalidate_tenant_cache()
    except Exception:
        # Jangan gagalkan request pengguna jika sweep sementara terkendala
        pass
    finally:
        _sweep_lock.release()

    return result
