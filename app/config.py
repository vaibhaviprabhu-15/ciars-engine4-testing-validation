import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

REQUIRED_ENV_VARS = (
    "SECRET_KEY",
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not str(value).strip():
        raise RuntimeError(
            f"Missing required environment variable: {name}. "
            "Check your .env file (see .env.example)."
        )
    return value.strip()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def build_database_uri() -> tuple[str, dict]:
    secret_key = _require_env("SECRET_KEY")
    _ = secret_key
    db_host = _require_env("DB_HOST")
    db_port = _require_env("DB_PORT")
    db_name = _require_env("DB_NAME")
    db_user = _require_env("DB_USER")
    db_password = _require_env("DB_PASSWORD")

    backend = os.environ.get("DB_BACKEND", "mysql").strip().lower()
    if backend == "sqlite":
        sqlite_path = os.environ.get("SQLITE_DB_PATH") or str(BASE_DIR / "ciars_local.db")
        return f"sqlite:///{sqlite_path}", {"check_same_thread": False}

    user_enc = quote_plus(db_user)
    pass_enc = quote_plus(db_password)
    uri = f"mysql+pymysql://{user_enc}:{pass_enc}@{db_host}:{db_port}/{db_name}?charset=utf8mb4"
    engine_options = {
        "pool_pre_ping": True,
        "isolation_level": "READ COMMITTED",
    }
    return uri, engine_options


class Config:
    SECRET_KEY = _require_env("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI, _engine_opts = build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": _engine_opts}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else _engine_opts
    )

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    WTF_CSRF_TIME_LIMIT = 3600
