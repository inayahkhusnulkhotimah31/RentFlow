"""Seed data RentFlow SaaS — Fokus 2 Bisnis: Rental Kamera & Rental Sound System.
Berdasarkan hasil wawancara awal Kelompok 4 (Mahasewakamera Makassar).
"""

import json
from datetime import datetime, timedelta, date
from werkzeug.security import generate_password_hash

from db import bool_val, execute, fetch_val, insert_returning_id, upsert_setting


def seed_if_empty():
    if (fetch_val("SELECT COUNT(*) FROM plans") or 0) > 0:
        return

    # 1. Platform settings
    for k, v in {
        "platform_name": "RentFlow",
        "platform_tagline": "Kelola Penyewaan Lebih Mudah, Teratur, dan Terkendali.",
        "contact_email": "hello@rentflow.id",
        "contact_phone": "0411-555123",
        "contact_whatsapp": "081234567890",
        "contact_address": "Samata, Gowa — UIN Alauddin Makassar",
        "bank_name": "Bank BCA",
        "bank_account": "8880123456",
        "bank_holder": "RentFlow SaaS Indonesia",
        "trial_days": "14",
    }.items():
        upsert_setting("platform_settings", k, v)

    # 2. Paket SaaS (sesuai slide 11: Basic, Professional, Business)
    basic_id = insert_returning_id(
        """
        INSERT INTO plans (code, name, description, price_monthly, price_yearly,
                           max_products, max_bookings_per_month, max_staff,
                           features_json, is_featured, is_active, sort_order)
        VALUES ('basic', 'Basic', 'Untuk usaha rental rintisan skala kecil.',
                0, 0, 15, 40, 2, :fj, :feat, :act, 1)
        """,
        {
            "fj": json.dumps([
                "Katalog unit siap sewa & maintenance",
                "Cek ketersediaan otomatis (anti double booking)",
                "Durasi fleksibel: 6 jam, 12 jam, 24 jam, harian",
                "Form transaksi kasir & ongkir",
                "Maksimal 15 jenis unit · 2 akun tim",
            ]),
            "feat": bool_val(False),
            "act": bool_val(True),
        },
    )
    pro_id = insert_returning_id(
        """
        INSERT INTO plans (code, name, description, price_monthly, price_yearly,
                           max_products, max_bookings_per_month, max_staff,
                           features_json, is_featured, is_active, sort_order)
        VALUES ('professional', 'Professional', 'Untuk usaha berkembang dengan banyak unit.',
                149000, 1490000, 100, -1, 10, :fj, :feat, :act, 2)
        """,
        {
            "fj": json.dumps([
                "Semua fitur Basic",
                "Maksimal 100 jenis unit & booking unlimited",
                "Manajemen maintenance & kunci unit rusak",
                "Inspeksi pengembalian & checklist kelengkapan",
                "Laporan omzet, ongkir, biaya servis & export CSV",
                "Hingga 10 akun admin/kasir",
            ]),
            "feat": bool_val(True),
            "act": bool_val(True),
        },
    )
    insert_returning_id(
        """
        INSERT INTO plans (code, name, description, price_monthly, price_yearly,
                           max_products, max_bookings_per_month, max_staff,
                           features_json, is_featured, is_active, sort_order)
        VALUES ('business', 'Business', 'Untuk operasional multi-admin dan analitik penuh.',
                349000, 3490000, -1, -1, -1, :fj, :feat, :act, 3)
        """,
        {
            "fj": json.dumps([
                "Semua fitur Professional",
                "Unit, booking & akun admin/kasir unlimited",
                "Cocok untuk gabungan rental Kamera & Sound System",
                "Branding toko & kebijakan durasi kustom",
                "Dukungan prioritas & onboarding tim",
            ]),
            "feat": bool_val(False),
            "act": bool_val(True),
        },
    )

    # 3. Dua Tenant Demo Sesuai Fokus Bisnis: Rental Kamera & Rental Sound System
    trial_end = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d %H:%M:%S")
    t1_id = insert_returning_id(
        """
        INSERT INTO tenants (plan_id, name, slug, business_type, tagline, email, phone, address, city, status, trial_ends_at)
        VALUES (:pid, 'Mahasewakamera Makassar', 'mahasewakamera', 'camera',
                'Sewa kamera, lensa & aksesoris produksi terpercaya di Makassar',
                'admin@rentflow.id', '081234567890', 'Jl. AP Pettarani, Makassar', 'Makassar', 'active', NULL)
        """,
        {"pid": pro_id},
    )
    t2_id = insert_returning_id(
        """
        INSERT INTO tenants (plan_id, name, slug, business_type, tagline, email, phone, address, city, status, trial_ends_at)
        VALUES (:pid, 'Gema Sound System Makassar', 'gema-sound', 'sound_system',
                'Rental speaker, mixer & mic wireless untuk event dan kampus',
                'owner@gemasound.id', '085612345678', 'Jl. Sultan Alauddin, Makassar', 'Makassar', 'trial', :te)
        """,
        {"pid": basic_id, "te": trial_end},
    )

    # 4. Users
    admin_hash = generate_password_hash("admin123")
    cust_hash = generate_password_hash("customer123")

    sa_id = insert_returning_id(
        "INSERT INTO users (tenant_id, name, email, phone, password, role, address) VALUES (NULL, 'Super Admin RentFlow', 'superadmin@rentflow.id', '081200000000', :pw, 'super_admin', 'RentFlow HQ, Makassar')",
        {"pw": admin_hash},
    )
    t1_admin = insert_returning_id(
        "INSERT INTO users (tenant_id, name, email, phone, password, role, address) VALUES (:tid, 'Andi Muh. Azham', 'admin@rentflow.id', '081234567890', :pw, 'admin', 'Jl. AP Pettarani, Makassar')",
        {"tid": t1_id, "pw": admin_hash},
    )
    insert_returning_id(
        "INSERT INTO users (tenant_id, name, email, phone, password, role, address) VALUES (:tid, 'Kasir Mahasewa', 'kasir@rentflow.id', '081211112222', :pw, 'staff', 'Makassar')",
        {"tid": t1_id, "pw": admin_hash},
    )
    t2_admin = insert_returning_id(
        "INSERT INTO users (tenant_id, name, email, phone, password, role, address) VALUES (:tid, 'Owner Gema Sound', 'owner@gemasound.id', '085612345678', :pw, 'admin', 'Jl. Sultan Alauddin, Makassar')",
        {"tid": t2_id, "pw": admin_hash},
    )
    cust_ids = []
    for name, email, phone, addr, ktp in [
        ("Budi Santoso", "budi@email.com", "082111222333", "Jl. Perintis Kemerdekaan, Makassar", "7371010101900001"),
        ("Sari Dewi", "sari@email.com", "083222333444", "Jl. Boulevard Panakkukang, Makassar", "7371025505950002"),
        ("Rizky Pratama", "rizky@email.com", "084333444555", "Jl. Sultan Alauddin, Gowa", "7306030303920003"),
    ]:
        cust_ids.append(
            insert_returning_id(
                "INSERT INTO users (tenant_id, name, email, phone, password, role, address, id_card) VALUES (NULL, :n, :e, :p, :pw, 'customer', :a, :ic)",
                {"n": name, "e": email, "p": phone, "pw": cust_hash, "a": addr, "ic": ktp},
            )
        )

    # 5. Subscriptions
    today = date.today()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    execute(
        "INSERT INTO subscriptions (tenant_id, plan_id, invoice_code, billing_cycle, amount, method, status, start_date, end_date, verified_by, verified_at, notes) VALUES (:tid, :pid, 'INV-SAAS-20260001', 'monthly', 149000, 'Transfer BCA', 'active', :sd, :ed, :vb, :va, 'Paket Professional aktif')",
        {"tid": t1_id, "pid": pro_id, "sd": (today - timedelta(days=5)).isoformat(), "ed": (today + timedelta(days=25)).isoformat(), "vb": sa_id, "va": now_str},
    )
    execute(
        "INSERT INTO subscriptions (tenant_id, plan_id, invoice_code, billing_cycle, amount, method, status, start_date, end_date, verified_by, verified_at, notes) VALUES (:tid, :pid, 'INV-SAAS-20260002', 'monthly', 0, 'Free Trial', 'active', :sd, :ed, :vb, :va, 'Trial 14 hari paket Basic')",
        {"tid": t2_id, "pid": basic_id, "sd": today.isoformat(), "ed": (today + timedelta(days=14)).isoformat(), "vb": sa_id, "va": now_str},
    )

    # 6. Tenant 1: Mahasewakamera Makassar (±21 unit: 18 siap sewa, 3 maintenance sesuai slide 1 & 4!)
    cam_cats = {}
    for name, slug, icon, desc in [
        ("Kamera", "kamera", "camera", "Body kamera mirrorless & DSLR siap produksi"),
        ("Lensa", "lensa", "aperture", "Lensa kit, prime, dan zoom"),
        ("Aksesori", "aksesori", "tool", "Tripod, gimbal, dan lighting"),
    ]:
        cam_cats[slug] = insert_returning_id(
            "INSERT INTO categories (tenant_id, name, slug, icon, description) VALUES (:tid, :n, :s, :i, :d)",
            {"tid": t1_id, "n": name, "s": slug, "i": icon, "d": desc},
        )

    cam_checklist = "Body Kamera, Lensa, Baterai, Charger, Memory Card, Tas"
    acc_checklist = "Unit Utama, Tas / Case, Kelengkapan Baut/Kabel"

    cam_items = [
        ("kamera", "CAM-M10", "Canon EOS M10", "canon-eos-m10",
         "Kamera mirrorless ringkas favorit mahasiswa & vlogger. Cocok untuk foto wisuda & konten harian.",
         '{"sensor":"18MP APS-C CMOS","video":"Full HD 1080p","screen":"LCD Flip 180°","mount":"Canon EF-M"}',
         60000, 90000, 130000, 6, 1, cam_checklist, "good", True),
        ("kamera", "CAM-A6K", "Sony A6000 Kit", "sony-a6000-kit",
         "Mirrorless cepat 11fps dengan autofocus akurat untuk dokumentasi acara & hunting foto.",
         '{"sensor":"24.3MP APS-C","fps":"11fps","mount":"Sony E-Mount","video":"1080p 60fps"}',
         75000, 110000, 150000, 5, 1, cam_checklist, "good", True),
        ("kamera", "CAM-A73", "Sony Alpha A7 III", "sony-alpha-a7-iii",
         "Full-frame profesional untuk wedding, komersial, dan video 4K.",
         '{"sensor":"24.2MP Full-Frame","video":"4K 30fps","mount":"Sony E-Mount"}',
         175000, 250000, 350000, 3, 0, cam_checklist, "excellent", True),
        ("lensa", "LNS-50", "Canon EF 50mm f/1.8 STM", "canon-ef-50mm-f18",
         "Lensa prime portrait dengan bokeh lembut untuk pemotretan outdoor & studio.",
         '{"focal_length":"50mm","aperture":"f/1.8","mount":"Canon EF"}',
         35000, 50000, 75000, 4, 1, "Unit Lensa, Cap Depan & Belakang, Pouch", "good", False),
        ("aksesori", "ACC-TRP", "Tripod Takara Spirit", "tripod-takara-spirit",
         "Tripod kokoh tinggi maksimal 165cm untuk foto & rekaman video stabil.",
         '{"max_height":"165cm","max_load":"4kg"}',
         20000, 30000, 45000, 3, 0, acc_checklist, "excellent", False),
    ]
    cam_prod_ids = {}
    for cslug, code, name, slug, desc, specs, p6, p12, p24, stk, mstk, chk, cond, feat in cam_items:
        cam_prod_ids[code] = insert_returning_id(
            """
            INSERT INTO products (tenant_id, category_id, code, name, slug, description, specifications,
                                  price_6h, price_12h, price_per_day, stock, maintenance_stock,
                                  checklist_template, condition, is_active, featured)
            VALUES (:tid, :cid, :code, :name, :slug, :desc, :specs, :p6, :p12, :p24, :stk, :mstk, :chk, :cond, :act, :feat)
            """,
            {
                "tid": t1_id, "cid": cam_cats[cslug], "code": code, "name": name, "slug": slug,
                "desc": desc, "specs": specs, "p6": p6, "p12": p12, "p24": p24,
                "stk": stk, "mstk": mstk, "chk": chk, "cond": cond, "act": bool_val(True), "feat": bool_val(feat),
            },
        )

    # Maintenance logs Tenant 1 (3 unit dalam perawatan)
    for code, qty, issue, vendor, cost in [
        ("CAM-M10", 1, "Pembersihan sensor & kalibrasi LCD flip", "Service Kamera Makassar", 150000),
        ("CAM-A6K", 1, "Tombol shutter agak keras, perlu penggantian karet", "Sony Service Partner", 250000),
        ("LNS-50", 1, "Jamur tipis pada elemen optik depan", "Optik Lab Makassar", 120000),
    ]:
        execute(
            """
            INSERT INTO maintenance_logs (tenant_id, product_id, unit_qty, issue, vendor, cost, status, recorded_by)
            VALUES (:tid, :pid, :qty, :issue, :vendor, :cost, 'in_progress', :rb)
            """,
            {"tid": t1_id, "pid": cam_prod_ids[code], "qty": qty, "issue": issue, "vendor": vendor, "cost": cost, "rb": t1_admin},
        )

    # 7. Tenant 2: Gema Sound System Makassar (fokus bisnis ke-2: Sound System)
    snd_cats = {}
    for name, slug, icon, desc in [
        ("Sound System", "sound-system", "speaker", "Speaker aktif & paket sound system event"),
        ("Audio & Mic", "audio", "mic", "Mikrofon wireless & mixer console"),
    ]:
        snd_cats[slug] = insert_returning_id(
            "INSERT INTO categories (tenant_id, name, slug, icon, description) VALUES (:tid, :n, :s, :i, :d)",
            {"tid": t2_id, "n": name, "s": slug, "i": icon, "d": desc},
        )

    snd_checklist = "Unit Speaker/Mixer, Kabel Power, Kabel XLR/Audio, Stand, Tas/Flightcase"
    snd_prod_ids = {}
    for cslug, code, name, slug, desc, specs, p6, p12, p24, stk, mstk, chk, cond, feat in [
        ("sound-system", "SND-QSC", "QSC K12.2 Active Speaker", "qsc-k12-2",
         "Speaker aktif 2000W jernih & bertenaga untuk seminar, wedding, dan konser kampus.",
         '{"power":"2000W Class D","woofer":"12 inch","weight":"16.6kg"}',
         200000, 275000, 350000, 4, 0, snd_checklist, "excellent", True),
        ("sound-system", "SND-JBL", "JBL EON610 Portable", "jbl-eon610",
         "Speaker portable praktis untuk rapat, akustik, dan acara indoor.",
         '{"power":"1000W peak","woofer":"10 inch","bluetooth":"Ya"}',
         120000, 160000, 200000, 6, 1, snd_checklist, "good", True),
        ("audio", "AUD-MIX", "Yamaha MG16XU Mixer", "yamaha-mg16xu",
         "Mixing console 16 channel lengkap dengan efek SPX bawaan.",
         '{"channels":"16","effects":"24-bit SPX","usb":"Ya"}',
         150000, 210000, 275000, 2, 0, "Unit Mixer, Adaptor Power, Kabel USB, Hardcase", "good", False),
        ("audio", "AUD-MIC", "Sennheiser Wireless Mic Set", "sennheiser-wireless-mic",
         "Sepasang mic wireless UHF jangkauan hingga 100 meter anti feedback.",
         '{"type":"UHF Wireless","range":"100m","isi":"2 Mic + Receiver"}',
         85000, 120000, 150000, 4, 0, "2x Mic Handheld, Receiver, Adaptor, 4x Baterai AA, Hardcase", "excellent", True),
    ]:
        snd_prod_ids[code] = insert_returning_id(
            """
            INSERT INTO products (tenant_id, category_id, code, name, slug, description, specifications,
                                  price_6h, price_12h, price_per_day, stock, maintenance_stock,
                                  checklist_template, condition, is_active, featured)
            VALUES (:tid, :cid, :code, :name, :slug, :desc, :specs, :p6, :p12, :p24, :stk, :mstk, :chk, :cond, :act, :feat)
            """,
            {
                "tid": t2_id, "cid": snd_cats[cslug], "code": code, "name": name, "slug": slug,
                "desc": desc, "specs": specs, "p6": p6, "p12": p12, "p24": p24,
                "stk": stk, "mstk": mstk, "chk": chk, "cond": cond, "act": bool_val(True), "feat": bool_val(feat),
            },
        )

    execute(
        """
        INSERT INTO maintenance_logs (tenant_id, product_id, unit_qty, issue, vendor, cost, status, recorded_by)
        VALUES (:tid, :pid, 1, 'Cek tweeter & penggantian jack XLR belakang', 'Audio Tek Makassar', 180000, 'in_progress', :rb)
        """,
        {"tid": t2_id, "pid": snd_prod_ids["SND-JBL"], "rb": t2_admin},
    )

    # 8. Contoh transaksi awal (menunjukkan durasi 24h + ongkir sesuai slide 9!)
    bk1 = insert_returning_id(
        """
        INSERT INTO bookings (tenant_id, user_id, booking_code, duration_type, start_date, start_time, end_date, end_time,
                              duration_days, subtotal, delivery_fee, delivery_address, deposit, total_amount, source, status, notes)
        VALUES (:tid, :uid, 'BK20261222CAM01', '24h', :sd, '09:00', :ed, '09:00',
                1, 130000, 20000, 'Kampus UIN Alauddin, Samata', 26000, 176000, 'walkin', 'active', 'Transaksi dari WhatsApp')
        """,
        {"tid": t1_id, "uid": cust_ids[0], "sd": today.isoformat(), "ed": (today + timedelta(days=1)).isoformat()},
    )
    execute(
        "INSERT INTO booking_details (booking_id, product_id, quantity, price_per_day, subtotal) VALUES (:bid, :pid, 1, 130000, 130000)",
        {"bid": bk1, "pid": cam_prod_ids["CAM-M10"]},
    )
    execute(
        "INSERT INTO rentals (tenant_id, booking_id, pickup_date, pickup_by, due_date, status) VALUES (:tid, :bid, CURRENT_TIMESTAMP, :pb, :due, 'active')",
        {"tid": t1_id, "bid": bk1, "pb": t1_admin, "due": (today + timedelta(days=1)).isoformat()},
    )
    execute(
        "INSERT INTO payments (tenant_id, booking_id, payment_code, amount, method, status, paid_at, verified_at, verified_by, notes) VALUES (:tid, :bid, 'PAY20261222CAM01', 176000, 'Transfer Bank BCA', 'verified', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, :vb, 'Lunas termasuk ongkir')",
        {"tid": t1_id, "bid": bk1, "vb": t1_admin},
    )

    bk2 = insert_returning_id(
        """
        INSERT INTO bookings (tenant_id, user_id, booking_code, duration_type, start_date, start_time, end_date, end_time,
                              duration_days, subtotal, delivery_fee, delivery_address, deposit, total_amount, source, status, notes)
        VALUES (:tid, :uid, 'BK20261222SND01', '12h', :sd, '08:00', :ed, '20:00',
                1, 275000, 50000, 'Gedung Auditorium Kampus', 55000, 380000, 'walkin', 'confirmed', 'Acara seminar pagi-sore')
        """,
        {"tid": t2_id, "uid": cust_ids[1], "sd": (today + timedelta(days=1)).isoformat(), "ed": (today + timedelta(days=1)).isoformat()},
    )
    execute(
        "INSERT INTO booking_details (booking_id, product_id, quantity, price_per_day, subtotal) VALUES (:bid, :pid, 1, 275000, 275000)",
        {"bid": bk2, "pid": snd_prod_ids["SND-QSC"]},
    )

    # 9. Tenant Settings
    for tid, data in [
        (t1_id, {
            "site_name": "Mahasewakamera Makassar",
            "site_tagline": "Rental kamera, lensa & aksesoris terpercaya",
            "contact_email": "admin@rentflow.id",
            "contact_phone": "081234567890",
            "contact_whatsapp": "081234567890",
            "contact_address": "Jl. AP Pettarani, Makassar",
            "deposit_percent": "20",
            "late_fee_per_day": "50000",
            "default_delivery_fee": "20000",
            "bank_name": "Bank BCA",
            "bank_account": "1234567890",
            "bank_holder": "Mahasewakamera Makassar",
            "currency_symbol": "Rp",
        }),
        (t2_id, {
            "site_name": "Gema Sound System Makassar",
            "site_tagline": "Rental speaker, mixer & mic wireless untuk event",
            "contact_email": "owner@gemasound.id",
            "contact_phone": "085612345678",
            "contact_whatsapp": "085612345678",
            "contact_address": "Jl. Sultan Alauddin, Makassar",
            "deposit_percent": "20",
            "late_fee_per_day": "75000",
            "default_delivery_fee": "50000",
            "bank_name": "Bank Mandiri",
            "bank_account": "1370009988776",
            "bank_holder": "Gema Sound System Makassar",
            "currency_symbol": "Rp",
        }),
    ]:
        for k, v in data.items():
            upsert_setting("settings", k, v, tenant_id=tid)
