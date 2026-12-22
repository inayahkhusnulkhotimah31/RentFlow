# RentFlow SaaS – Versi Python (Flask + Supabase-Ready)

Versi Python lengkap dari platform **RentFlow SaaS Multi-Tenant** dengan logika dan tampilan Bootstrap 5 yang sama persis dengan versi PHP.

- **Tanpa setup database dulu:** otomatis berjalan menggunakan **SQLite lokal** (`rentflow_local.db`) dan langsung mengisi data demo.
- **Siap pindah ke Supabase kapan saja:** cukup isi `DATABASE_URL` di file `.env` dan jalankan `database_supabase.sql` di Supabase SQL Editor.

---

## Cara Menjalankan di Lokal

```powershell
cd rentflow_python
pip install -r requirements.txt
python app.py
```

Buka browser: **http://localhost:5001**

---

## Akun Demo (Otomatis Dibuat)

| Role | Email | Password | Dashboard |
|------|-------|----------|-----------|
| Super Admin | `superadmin@rentflow.id` | `admin123` | `/superadmin/dashboard` |
| Tenant Admin (Jakarta, Pro) | `admin@rentflow.id` | `admin123` | `/admin/dashboard` |
| Tenant Admin (Jogja, Trial) | `owner@lensanusantara.id` | `admin123` | `/admin/dashboard` |
| Customer | `budi@email.com` | `customer123` | `/customer/dashboard` |
| Customer | `sari@email.com` | `customer123` | `/customer/dashboard` |

---

## Cara Menghubungkan ke Supabase Nanti

1. Buat project baru di https://supabase.com
2. Buka **SQL Editor** → paste isi file `database_supabase.sql` → klik **Run**.
3. Di menu **Connect**, salin connection string PostgreSQL (Session/Transaction Pooler).
4. Salin `.env.example` menjadi `.env`, lalu isi:
   ```env
   SECRET_KEY=isi-random-string-panjang-anda
   DATABASE_URL=postgresql://postgres.PROJECTREF:PASSWORD@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres
   ```
5. Jalankan ulang `python app.py`. Aplikasi otomatis terhubung ke Supabase dan mengisi data awal (*seed*) jika tabel `plans` masih kosong.

---

## Struktur Folder

```
rentflow_python/
├── app.py                  # Entry point Flask
├── config.py               # Konfigurasi (.env)
├── db.py                   # Dual database layer (SQLite lokal / Supabase PostgreSQL)
├── helpers.py              # Auth, CSRF, kuota SaaS, upload aman, format Rp
├── seed.py                 # Data demo awal
├── database_supabase.sql   # Skema PostgreSQL khusus Supabase (RLS enabled)
├── schema_sqlite.sql       # Skema SQLite lokal
├── routes/
│   ├── public.py           # /, /stores, /catalog, /pricing, /about
│   ├── auth.py             # /login, /logout, /register, /register-tenant
│   ├── customer.py         # /customer/*
│   ├── admin.py            # /admin/* (isolasi tenant_id)
│   └── superadmin.py       # /superadmin/*
├── static/                 # CSS, JS, dan uploads/
└── templates/              # Jinja2 HTML templates
```
