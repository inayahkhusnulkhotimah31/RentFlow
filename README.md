# RentFlow SaaS – Python (Flask + Supabase PostgreSQL)

Platform **RentFlow SaaS Multi-Tenant** untuk bisnis **Rental Kamera** & **Rental Sound System**, berbasis **Python (Flask + Jinja2)** dan **Supabase (PostgreSQL)**.

> **Catatan:** Database lokal SQLite (`rentflow_local.db`), skema SQLite, dan seluruh data demo telah dihapus. Aplikasi sekarang bersih dan siap dihubungkan langsung ke **Supabase**.

---

## Cara Menghubungkan ke Supabase

1. Buat project baru di https://supabase.com
2. Buka **SQL Editor** → paste isi file `database_supabase.sql` → klik **Run**.
3. Di menu **Connect**, salin connection string PostgreSQL (Session/Transaction Pooler).
4. Salin `.env.example` menjadi `.env`, lalu isi:
   ```env
   SECRET_KEY=isi-random-string-panjang-anda
   DATABASE_URL=postgresql://postgres.PROJECTREF:PASSWORD@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres
   ```
5. Jalankan aplikasi:
   ```powershell
   pip install -r requirements.txt
   python app.py
   ```
6. Buka browser: **http://localhost:5001**

> Sebelum dipakai untuk pendaftaran toko (`/register-tenant`), pastikan tabel `plans` (dan akun `super_admin` pertama di tabel `users`) sudah diisi di database Supabase Anda.

---

## Struktur Folder

```
rentflow/
├── app.py                  # Entry point Flask
├── config.py               # Konfigurasi (.env)
├── db.py                   # Layer database Supabase / PostgreSQL (pg8000)
├── helpers.py              # Auth, CSRF, durasi fleksibel, cek bentrok, kuota SaaS
├── seed.py                 # Kosong (seluruh data demo telah dihapus)
├── database_supabase.sql   # Skema PostgreSQL khusus Supabase (RLS enabled)
├── routes/
│   ├── public.py           # /, /stores, /catalog, /pricing, /about
│   ├── auth.py             # /login, /logout, /register, /register-tenant
│   ├── customer.py         # /customer/*
│   ├── admin.py            # /admin/* (9 modul operasional, isolasi tenant_id)
│   └── superadmin.py       # /superadmin/*
├── static/                 # CSS, JS, dan uploads/
└── templates/              # Jinja2 HTML templates
```
