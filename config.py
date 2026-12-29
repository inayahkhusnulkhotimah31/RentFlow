"""Konfigurasi aplikasi RentFlow SaaS (Python / Flask + Supabase PostgreSQL)."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    IS_VERCEL = os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-rentflow-secret-change-in-production")
    DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

    # Supabase Storage (wajib di Vercel karena filesystem serverless read-only)
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "rentflow-uploads").strip()

    UPLOAD_FOLDER = str(BASE_DIR / "static" / "uploads")
    # 4 MB agar aman di bawah batas request body Vercel Functions (4.5 MB)
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "1" if IS_VERCEL else "0") == "1"

    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    PORT = int(os.getenv("PORT", "5001"))

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith(("postgres://", "postgresql://"))

    @property
    def has_supabase_storage(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY and self.SUPABASE_STORAGE_BUCKET)
