-- ============================================================
-- RentFlow SaaS - Supabase (PostgreSQL) Schema
-- Fokus Bisnis: Rental Kamera & Sound System (Multi-Tenant)
-- Sesuai hasil analisis wawancara Mahasewakamera Makassar (Kel. 4)
-- Jalankan file ini di Supabase Dashboard -> SQL Editor
-- ============================================================

CREATE TABLE IF NOT EXISTS platform_settings (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,
    value      TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS plans (
    id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code                   TEXT NOT NULL UNIQUE,
    name                   TEXT NOT NULL,
    description            TEXT DEFAULT '',
    price_monthly          NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (price_monthly >= 0),
    price_yearly           NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (price_yearly >= 0),
    max_products           INTEGER NOT NULL DEFAULT 10,
    max_bookings_per_month INTEGER NOT NULL DEFAULT 30,
    max_staff              INTEGER NOT NULL DEFAULT 2,
    features_json          TEXT DEFAULT '[]',
    is_featured            BOOLEAN NOT NULL DEFAULT FALSE,
    is_active              BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order             INTEGER NOT NULL DEFAULT 0,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tenants (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id       BIGINT NOT NULL REFERENCES plans(id) ON DELETE RESTRICT,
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
    trial_ends_at TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tenants_plan   ON tenants(plan_id);
CREATE INDEX IF NOT EXISTS idx_tenants_status ON tenants(status);

CREATE TABLE IF NOT EXISTS users (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id  BIGINT REFERENCES tenants(id) ON DELETE SET NULL,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    phone      TEXT DEFAULT '',
    password   TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('super_admin','admin','staff','customer')),
    address    TEXT DEFAULT '',
    id_card    TEXT DEFAULT '',
    avatar     TEXT,
    is_active  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_users_tenant ON users(tenant_id);
CREATE INDEX IF NOT EXISTS idx_users_role   ON users(role);

CREATE TABLE IF NOT EXISTS subscriptions (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id     BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    plan_id       BIGINT NOT NULL REFERENCES plans(id) ON DELETE RESTRICT,
    invoice_code  TEXT NOT NULL UNIQUE,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly' CHECK (billing_cycle IN ('monthly','yearly')),
    amount        NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
    method        TEXT DEFAULT '',
    proof_image   TEXT,
    status        TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','expired','rejected')),
    start_date    DATE,
    end_date      DATE,
    verified_by   BIGINT REFERENCES users(id) ON DELETE SET NULL,
    verified_at   TIMESTAMPTZ,
    notes         TEXT DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_subscriptions_tenant   ON subscriptions(tenant_id);
CREATE INDEX IF NOT EXISTS idx_subscriptions_plan     ON subscriptions(plan_id);
CREATE INDEX IF NOT EXISTS idx_subscriptions_verifier ON subscriptions(verified_by);
CREATE INDEX IF NOT EXISTS idx_subscriptions_status   ON subscriptions(status);

CREATE TABLE IF NOT EXISTS categories (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id   BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    slug        TEXT NOT NULL,
    icon        TEXT DEFAULT 'box',
    description TEXT DEFAULT '',
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, name),
    UNIQUE (tenant_id, slug)
);
CREATE INDEX IF NOT EXISTS idx_categories_tenant ON categories(tenant_id);

CREATE TABLE IF NOT EXISTS products (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id          BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    category_id        BIGINT NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    code               TEXT NOT NULL,
    name               TEXT NOT NULL,
    slug               TEXT NOT NULL,
    description        TEXT DEFAULT '',
    specifications     TEXT DEFAULT '',
    price_6h           NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (price_6h >= 0),
    price_12h          NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (price_12h >= 0),
    price_per_day      NUMERIC(12,2) NOT NULL CHECK (price_per_day > 0),
    stock              INTEGER NOT NULL DEFAULT 1 CHECK (stock >= 0),
    maintenance_stock  INTEGER NOT NULL DEFAULT 0 CHECK (maintenance_stock >= 0),
    checklist_template TEXT DEFAULT '',
    condition          TEXT NOT NULL DEFAULT 'good' CHECK (condition IN ('excellent','good','fair','poor')),
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    featured           BOOLEAN NOT NULL DEFAULT FALSE,
    thumbnail          TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, code),
    UNIQUE (tenant_id, slug)
);
CREATE INDEX IF NOT EXISTS idx_products_tenant   ON products(tenant_id);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);

CREATE TABLE IF NOT EXISTS product_images (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    image_path TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_product_images_product ON product_images(product_id);

CREATE TABLE IF NOT EXISTS bookings (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id        BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    booking_code     TEXT NOT NULL UNIQUE,
    duration_type    TEXT NOT NULL DEFAULT 'daily' CHECK (duration_type IN ('6h','12h','24h','daily')),
    start_date       DATE NOT NULL,
    start_time       TEXT NOT NULL DEFAULT '09:00',
    end_date         DATE NOT NULL,
    end_time         TEXT NOT NULL DEFAULT '09:00',
    duration_days    INTEGER NOT NULL DEFAULT 1,
    subtotal         NUMERIC(14,2) NOT NULL DEFAULT 0,
    delivery_fee     NUMERIC(14,2) NOT NULL DEFAULT 0,
    delivery_address TEXT DEFAULT '',
    deposit          NUMERIC(14,2) NOT NULL DEFAULT 0,
    total_amount     NUMERIC(14,2) NOT NULL DEFAULT 0,
    source           TEXT NOT NULL DEFAULT 'online' CHECK (source IN ('online','walkin')),
    status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','active','completed','cancelled','rejected')),
    notes            TEXT DEFAULT '',
    admin_notes      TEXT DEFAULT '',
    cancelled_at     TIMESTAMPTZ,
    cancel_reason    TEXT DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS idx_bookings_tenant ON bookings(tenant_id);
CREATE INDEX IF NOT EXISTS idx_bookings_user   ON bookings(user_id);
CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status);
CREATE INDEX IF NOT EXISTS idx_bookings_dates  ON bookings(start_date, end_date);

CREATE TABLE IF NOT EXISTS booking_details (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id    BIGINT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    product_id    BIGINT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    quantity      INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    price_per_day NUMERIC(12,2) NOT NULL,
    subtotal      NUMERIC(14,2) NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_booking_details_booking ON booking_details(booking_id);
CREATE INDEX IF NOT EXISTS idx_booking_details_product ON booking_details(product_id);

CREATE TABLE IF NOT EXISTS payments (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    booking_id   BIGINT NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
    payment_code TEXT NOT NULL UNIQUE,
    amount       NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    method       TEXT DEFAULT '',
    proof_image  TEXT,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified','rejected','refunded')),
    paid_at      TIMESTAMPTZ,
    verified_at  TIMESTAMPTZ,
    verified_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    notes        TEXT DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_payments_tenant   ON payments(tenant_id);
CREATE INDEX IF NOT EXISTS idx_payments_booking  ON payments(booking_id);
CREATE INDEX IF NOT EXISTS idx_payments_verifier ON payments(verified_by);

CREATE TABLE IF NOT EXISTS rentals (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    booking_id   BIGINT NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
    pickup_date  TIMESTAMPTZ,
    pickup_by    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    return_date  TIMESTAMPTZ,
    due_date     DATE NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','returned','overdue')),
    pickup_notes TEXT DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rentals_tenant    ON rentals(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rentals_booking   ON rentals(booking_id);
CREATE INDEX IF NOT EXISTS idx_rentals_pickup_by ON rentals(pickup_by);

CREATE TABLE IF NOT EXISTS returns (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id            BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    rental_id            BIGINT NOT NULL REFERENCES rentals(id) ON DELETE RESTRICT,
    booking_id           BIGINT NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
    return_date          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_by         BIGINT REFERENCES users(id) ON DELETE SET NULL,
    is_late              BOOLEAN NOT NULL DEFAULT FALSE,
    late_days            INTEGER NOT NULL DEFAULT 0,
    late_fee             NUMERIC(14,2) NOT NULL DEFAULT 0,
    damage_notes         TEXT DEFAULT '',
    damage_fee           NUMERIC(14,2) NOT NULL DEFAULT 0,
    total_extra_fee      NUMERIC(14,2) NOT NULL DEFAULT 0,
    condition_after      TEXT CHECK (condition_after IN ('excellent','good','fair','poor')),
    accessories_complete BOOLEAN NOT NULL DEFAULT TRUE,
    accessories_notes    TEXT DEFAULT '',
    status               TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed','disputed')),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_returns_tenant    ON returns(tenant_id);
CREATE INDEX IF NOT EXISTS idx_returns_rental    ON returns(rental_id);
CREATE INDEX IF NOT EXISTS idx_returns_booking   ON returns(booking_id);
CREATE INDEX IF NOT EXISTS idx_returns_processor ON returns(processed_by);

CREATE TABLE IF NOT EXISTS maintenance_logs (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id   BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    unit_qty     INTEGER NOT NULL DEFAULT 1 CHECK (unit_qty > 0),
    issue        TEXT NOT NULL,
    vendor       TEXT DEFAULT '',
    cost         NUMERIC(14,2) NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','completed')),
    recorded_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_maintenance_tenant  ON maintenance_logs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_maintenance_product ON maintenance_logs(product_id);
CREATE INDEX IF NOT EXISTS idx_maintenance_status  ON maintenance_logs(status);

CREATE TABLE IF NOT EXISTS product_conditions (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id   BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id  BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    recorded_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    condition   TEXT NOT NULL CHECK (condition IN ('excellent','good','fair','poor')),
    notes       TEXT DEFAULT '',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_product_conditions_tenant   ON product_conditions(tenant_id);
CREATE INDEX IF NOT EXISTS idx_product_conditions_product  ON product_conditions(product_id);
CREATE INDEX IF NOT EXISTS idx_product_conditions_recorder ON product_conditions(recorded_by);

CREATE TABLE IF NOT EXISTS settings (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id  BIGINT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    key        TEXT NOT NULL,
    value      TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, key)
);
CREATE INDEX IF NOT EXISTS idx_settings_tenant ON settings(tenant_id);

ALTER TABLE platform_settings  ENABLE ROW LEVEL SECURITY;
ALTER TABLE plans              ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants            ENABLE ROW LEVEL SECURITY;
ALTER TABLE users              ENABLE ROW LEVEL SECURITY;
ALTER TABLE subscriptions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE categories         ENABLE ROW LEVEL SECURITY;
ALTER TABLE products           ENABLE ROW LEVEL SECURITY;
ALTER TABLE product_images     ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings           ENABLE ROW LEVEL SECURITY;
ALTER TABLE booking_details    ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments           ENABLE ROW LEVEL SECURITY;
ALTER TABLE rentals            ENABLE ROW LEVEL SECURITY;
ALTER TABLE returns            ENABLE ROW LEVEL SECURITY;
ALTER TABLE maintenance_logs   ENABLE ROW LEVEL SECURITY;
ALTER TABLE product_conditions ENABLE ROW LEVEL SECURITY;
ALTER TABLE settings           ENABLE ROW LEVEL SECURITY;
