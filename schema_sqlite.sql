-- ============================================================
-- RentFlow SaaS - Local SQLite Schema (Camera & Sound System)
-- Sesuai hasil analisis wawancara Mahasewakamera Makassar (Kel. 4)
-- ============================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS platform_settings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key        TEXT NOT NULL UNIQUE,
    value      TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS plans (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    code                   TEXT NOT NULL UNIQUE,
    name                   TEXT NOT NULL,
    description            TEXT DEFAULT '',
    price_monthly          REAL NOT NULL DEFAULT 0,
    price_yearly           REAL NOT NULL DEFAULT 0,
    max_products           INTEGER NOT NULL DEFAULT 10,
    max_bookings_per_month INTEGER NOT NULL DEFAULT 30,
    max_staff              INTEGER NOT NULL DEFAULT 2,
    features_json          TEXT DEFAULT '[]',
    is_featured            INTEGER NOT NULL DEFAULT 0,
    is_active              INTEGER NOT NULL DEFAULT 1,
    sort_order             INTEGER NOT NULL DEFAULT 0,
    created_at             TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tenants (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id       INTEGER NOT NULL REFERENCES plans(id),
    name          TEXT NOT NULL,
    slug          TEXT NOT NULL UNIQUE,
    business_type TEXT NOT NULL DEFAULT 'camera' CHECK (business_type IN ('camera','sound_system','both')),
    tagline       TEXT DEFAULT '',
    email         TEXT NOT NULL,
    phone         TEXT DEFAULT '',
    address       TEXT DEFAULT '',
    city          TEXT DEFAULT '',
    logo          TEXT,
    status        TEXT NOT NULL DEFAULT 'trial' CHECK (status IN ('trial','active','suspended','expired')),
    trial_ends_at TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  INTEGER REFERENCES tenants(id) ON DELETE SET NULL,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    phone      TEXT DEFAULT '',
    password   TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('super_admin','admin','staff','customer')),
    address    TEXT DEFAULT '',
    id_card    TEXT DEFAULT '',
    avatar     TEXT,
    is_active  INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id     INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    plan_id       INTEGER NOT NULL REFERENCES plans(id),
    invoice_code  TEXT NOT NULL UNIQUE,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly' CHECK (billing_cycle IN ('monthly','yearly')),
    amount        REAL NOT NULL DEFAULT 0,
    method        TEXT DEFAULT '',
    proof_image   TEXT,
    status        TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','expired','rejected')),
    start_date    TEXT,
    end_date      TEXT,
    verified_by   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    verified_at   TEXT,
    notes         TEXT DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    slug        TEXT NOT NULL,
    icon        TEXT DEFAULT 'box',
    description TEXT DEFAULT '',
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, name),
    UNIQUE (tenant_id, slug)
);

CREATE TABLE IF NOT EXISTS products (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id          INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    category_id        INTEGER NOT NULL REFERENCES categories(id),
    code               TEXT NOT NULL,
    name               TEXT NOT NULL,
    slug               TEXT NOT NULL,
    description        TEXT DEFAULT '',
    specifications     TEXT DEFAULT '',
    price_6h           REAL NOT NULL DEFAULT 0,
    price_12h          REAL NOT NULL DEFAULT 0,
    price_per_day      REAL NOT NULL CHECK (price_per_day > 0),
    stock              INTEGER NOT NULL DEFAULT 1 CHECK (stock >= 0),
    maintenance_stock  INTEGER NOT NULL DEFAULT 0 CHECK (maintenance_stock >= 0),
    checklist_template TEXT DEFAULT '',
    condition          TEXT NOT NULL DEFAULT 'good' CHECK (condition IN ('excellent','good','fair','poor')),
    is_active          INTEGER NOT NULL DEFAULT 1,
    featured           INTEGER NOT NULL DEFAULT 0,
    thumbnail          TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at         TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, code),
    UNIQUE (tenant_id, slug)
);

CREATE TABLE IF NOT EXISTS product_images (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    image_path TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS bookings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id        INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id          INTEGER NOT NULL REFERENCES users(id),
    booking_code     TEXT NOT NULL UNIQUE,
    duration_type    TEXT NOT NULL DEFAULT 'daily' CHECK (duration_type IN ('6h','12h','24h','daily')),
    start_date       TEXT NOT NULL,
    start_time       TEXT NOT NULL DEFAULT '09:00',
    end_date         TEXT NOT NULL,
    end_time         TEXT NOT NULL DEFAULT '09:00',
    duration_days    INTEGER NOT NULL DEFAULT 1,
    subtotal         REAL NOT NULL DEFAULT 0,
    delivery_fee     REAL NOT NULL DEFAULT 0,
    delivery_address TEXT DEFAULT '',
    deposit          REAL NOT NULL DEFAULT 0,
    total_amount     REAL NOT NULL DEFAULT 0,
    source           TEXT NOT NULL DEFAULT 'online' CHECK (source IN ('online','walkin')),
    status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','active','completed','cancelled','rejected')),
    notes            TEXT DEFAULT '',
    admin_notes      TEXT DEFAULT '',
    cancelled_at     TEXT,
    cancel_reason    TEXT DEFAULT '',
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS booking_details (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id    INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    product_id    INTEGER NOT NULL REFERENCES products(id),
    quantity      INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    price_per_day REAL NOT NULL,
    subtotal      REAL NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    booking_id   INTEGER NOT NULL REFERENCES bookings(id),
    payment_code TEXT NOT NULL UNIQUE,
    amount       REAL NOT NULL CHECK (amount > 0),
    method       TEXT DEFAULT '',
    proof_image  TEXT,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified','rejected','refunded')),
    paid_at      TEXT,
    verified_at  TEXT,
    verified_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    notes        TEXT DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rentals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    booking_id   INTEGER NOT NULL REFERENCES bookings(id),
    pickup_date  TEXT,
    pickup_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    return_date  TEXT,
    due_date     TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','returned','overdue')),
    pickup_notes TEXT DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS returns (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id            INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    rental_id            INTEGER NOT NULL REFERENCES rentals(id),
    booking_id           INTEGER NOT NULL REFERENCES bookings(id),
    return_date          TEXT NOT NULL DEFAULT (datetime('now')),
    processed_by         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_late              INTEGER NOT NULL DEFAULT 0,
    late_days            INTEGER NOT NULL DEFAULT 0,
    late_fee             REAL NOT NULL DEFAULT 0,
    damage_notes         TEXT DEFAULT '',
    damage_fee           REAL NOT NULL DEFAULT 0,
    total_extra_fee      REAL NOT NULL DEFAULT 0,
    condition_after      TEXT CHECK (condition_after IN ('excellent','good','fair','poor')),
    accessories_complete INTEGER NOT NULL DEFAULT 1,
    accessories_notes    TEXT DEFAULT '',
    status               TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed','disputed')),
    created_at           TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS maintenance_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id   INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    unit_qty     INTEGER NOT NULL DEFAULT 1 CHECK (unit_qty > 0),
    issue        TEXT NOT NULL,
    vendor       TEXT DEFAULT '',
    cost         REAL NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','completed')),
    recorded_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    started_at   TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS product_conditions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    recorded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    condition   TEXT NOT NULL CHECK (condition IN ('excellent','good','fair','poor')),
    notes       TEXT DEFAULT '',
    recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    key        TEXT NOT NULL,
    value      TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, key)
);
