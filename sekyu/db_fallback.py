import logging
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger(__name__)


def is_postgresql_available(pg_config, timeout=2):
    """
    Fast connectivity probe to determine if the primary PostgreSQL server is reachable.
    """
    try:
        import psycopg

        conn = psycopg.connect(
            dbname=pg_config["NAME"],
            user=pg_config["USER"],
            password=pg_config["PASSWORD"],
            host=pg_config["HOST"],
            port=pg_config["PORT"],
            connect_timeout=timeout,
        )
        conn.close()
        return True
    except Exception as exc:
        logger.warning(
            "PostgreSQL primary database unreachable (%s); checking SQLite fallback.",
            exc,
        )
        return False


def build_database_config(base_dir, env):
    """
    Configure PostgreSQL as the primary database and automatically fall back to a
    local SQLite database when PostgreSQL is unavailable and ENABLE_SQLITE_FALLBACK=True.

    Returns (databases_dict, using_sqlite_fallback_bool).
    """
    db_engine = env.get("DB_ENGINE", "django.db.backends.postgresql").strip()
    fallback_enabled = env.get("ENABLE_SQLITE_FALLBACK", "True").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    fallback_raw = env.get("SQLITE_FALLBACK_PATH", "sekyu_fallback.sqlite3").strip()
    fallback_path = Path(fallback_raw)
    if not fallback_path.is_absolute():
        fallback_path = Path(base_dir) / fallback_path

    sqlite_config = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(fallback_path),
        "OPTIONS": {"timeout": 20},
    }

    if "sqlite" in db_engine.lower():
        if not fallback_enabled:
            raise ImproperlyConfigured(
                "SQLite is disabled when ENABLE_SQLITE_FALLBACK is False. Configure PostgreSQL in .env."
            )
        return {"default": sqlite_config, "sqlite_fallback": sqlite_config}, True

    pg_config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env.get("DB_NAME", "sekyu_db"),
        "USER": env.get("DB_USER", "postgres"),
        "PASSWORD": env.get("DB_PASSWORD", ""),
        "HOST": env.get("DB_HOST", "localhost"),
        "PORT": env.get("DB_PORT", "5432"),
    }

    if fallback_enabled and not is_postgresql_available(pg_config):
        logger.warning(
            "Switching Sekyu default database to local SQLite fallback at %s.",
            fallback_path,
        )
        return {"default": sqlite_config, "sqlite_fallback": sqlite_config}, True

    return {"default": pg_config, "sqlite_fallback": sqlite_config}, False
