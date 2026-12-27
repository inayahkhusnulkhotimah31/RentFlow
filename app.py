"""Entry point aplikasi RentFlow SaaS (Python / Flask + Supabase-ready)."""

from flask import Flask, request

from config import Config
from db import IS_POSTGRES, close_conn, init_db_schema
from helpers import (
    CATEGORY_ICON_MAP,
    CONDITION_LABELS,
    BUSINESS_TYPE_LABELS,
    DURATION_LABELS,
    csrf_token,
    current_tenant_id,
    format_date_id,
    format_datetime_id,
    format_rp,
    get_platform_setting,
    get_tenant,
    is_admin,
    is_customer,
    is_logged_in,
    is_super_admin,
    is_tenant_owner,
    pending_counts_for_nav,
    product_image_url,
    run_maintenance_sweeps,
)
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.customer import customer_bp
from routes.public import public_bp
from routes.superadmin import superadmin_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    app.teardown_appcontext(close_conn)

    @app.before_request
    def _auto_safeguards():
        if IS_POSTGRES and request.endpoint and request.endpoint != "static":
            run_maintenance_sweeps()

    # Register blueprints
    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(superadmin_bp)

    # Jinja template filters
    app.jinja_env.filters["rp"] = format_rp
    app.jinja_env.filters["date_id"] = format_date_id
    app.jinja_env.filters["datetime_id"] = format_datetime_id

    # Jinja template globals
    @app.context_processor
    def inject_globals():
        tid = current_tenant_id()
        return {
            "csrf_token": csrf_token,
            "is_logged_in": is_logged_in(),
            "is_super_admin": is_super_admin(),
            "is_admin": is_admin(),
            "is_tenant_owner": is_tenant_owner(),
            "is_customer": is_customer(),
            "current_tenant": get_tenant(tid) if tid else None,
            "platform_setting": get_platform_setting,
            "product_img": product_image_url,
            "condition_labels": CONDITION_LABELS,
            "business_type_labels": BUSINESS_TYPE_LABELS,
            "duration_labels": DURATION_LABELS,
            "category_icons": CATEGORY_ICON_MAP,
            "nav_counts": pending_counts_for_nav(),
            "db_mode": "Supabase / PostgreSQL" if IS_POSTGRES else "Belum terhubung (.env)",
        }

    # Initialize Supabase schema only when DATABASE_URL is configured
    if IS_POSTGRES:
        init_db_schema()

    return app


app = create_app()

if __name__ == "__main__":
    cfg = Config()
    print("=" * 60)
    print("  RentFlow SaaS (Python / Flask)")
    print(f"  Database : {'Supabase / PostgreSQL' if cfg.is_postgres else 'BELUM TERHUBUNG (isi DATABASE_URL di .env)'}")
    print(f"  URL      : http://localhost:{cfg.PORT}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=cfg.PORT, debug=cfg.DEBUG)
