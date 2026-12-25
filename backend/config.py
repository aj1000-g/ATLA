"""
ALTA Backend - Configuration Module
Loads settings from the root ALTA/.env file without ever printing secrets.
"""

from pathlib import Path
import os
import secrets
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
ENV_PATH = PROJECT_ROOT / ".env"

# Load root .env so credentials stay in one place
load_dotenv(dotenv_path=ENV_PATH)


def _is_placeholder(value: str) -> bool:
    """Returns True if an env value is empty or still a template placeholder."""
    if not value:
        return True
    lower = value.strip().lower()
    return (
        lower.endswith("...")
        or "your-" in lower
        or "your_" in lower
        or "placeholder" in lower
        or "example" in lower
        or lower in {"changeme", "todo", "none"}
    )


class Settings:
    """Centralized runtime settings for the ALTA API server."""

    APP_NAME: str = "ALTA Backend API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = os.getenv("ALTA_ENVIRONMENT", "development")

    # Local SQLite database file (ignored by git)
    DB_PATH: Path = BASE_DIR / "alta.db"

    # Gemini AI (server-side only)
    _raw_gemini_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_API_KEY: str = "" if _is_placeholder(_raw_gemini_key) else _raw_gemini_key
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest").strip()

    # Judge0 CE isolated sandbox (server-side only)
    JUDGE0_API_HOST: str = os.getenv(
        "JUDGE0_API_HOST", "https://judge0-ce.p.rapidapi.com"
    ).strip().rstrip("/")
    _raw_judge0_key: str = os.getenv("JUDGE0_API_KEY", "").strip()
    JUDGE0_API_KEY: str = "" if _is_placeholder(_raw_judge0_key) else _raw_judge0_key
    JUDGE0_CPU_TIME_LIMIT: float = float(os.getenv("JUDGE0_CPU_TIME_LIMIT", "2.0"))
    JUDGE0_MEMORY_LIMIT: int = int(os.getenv("JUDGE0_MEMORY_LIMIT", "128000"))

    # Optional Supabase config (for future cloud migration)
    _raw_supabase_url: str = os.getenv("VITE_SUPABASE_URL", "").strip()
    _raw_supabase_anon: str = os.getenv("VITE_SUPABASE_ANON_KEY", "").strip()
    SUPABASE_URL: str = "" if _is_placeholder(_raw_supabase_url) else _raw_supabase_url
    SUPABASE_ANON_KEY: str = "" if _is_placeholder(_raw_supabase_anon) else _raw_supabase_anon

    # Signing secret for auth tokens & SHA-256 certificates
    _raw_cert_secret: str = os.getenv("CERTIFICATE_SIGNING_SECRET", "").strip()
    CERT_SECRET_IS_EPHEMERAL: bool = _is_placeholder(_raw_cert_secret)
    CERTIFICATE_SIGNING_SECRET: str = (
        secrets.token_hex(32) if _is_placeholder(_raw_cert_secret) else _raw_cert_secret
    )

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.GEMINI_API_KEY)

    @property
    def judge0_enabled(self) -> bool:
        return bool(self.JUDGE0_API_KEY)

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_ANON_KEY)

    def service_status(self) -> dict:
        """Safe status summary (no secrets ever returned)."""
        return {
            "database": "sqlite (local)",
            "supabase_cloud": "configured" if self.supabase_enabled else "not_configured",
            "gemini_ai": "live" if self.gemini_enabled else "fallback_mock",
            "gemini_model": self.GEMINI_MODEL if self.gemini_enabled else None,
            "judge0_runner": "live" if self.judge0_enabled else "simulated_fallback",
            "certificate_signing": (
                "ephemeral_dev_secret"
                if self.CERT_SECRET_IS_EPHEMERAL
                else "configured"
            ),
        }


settings = Settings()
