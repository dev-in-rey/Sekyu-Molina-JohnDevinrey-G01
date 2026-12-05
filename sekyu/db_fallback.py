import logging
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def parse_database_url(database_url, sslmode_override=""):
    """
    Parse a PostgreSQL connection URI (e.g., Supabase Session Pooler DATABASE_URL)
    into a Django DATABASES config dictionary with SSL support.
    """
    parsed = urlparse(database_url.strip())
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ImproperlyConfigured(
            "DATABASE_URL must use a postgresql:// or postgres:// scheme."
        )

    db_name = parsed.path.lstrip("/")
    if not db_name:
        raise ImproperlyConfigured(
            "DATABASE_URL must include a database name in the path."
        )

    host = parsed.hostname or "localhost"
    query_params = parse_qs(parsed.query)
    query_sslmode = (query_params.get("sslmode") or [""])[0].strip()
    sslmode = sslmode_override.strip() or query_sslmode
    if not sslmode and host not in _LOCAL_HOSTS:
        sslmode = "require"

    pg_config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": db_name,
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": host,
        "PORT": str(parsed.port or 5432),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
    if sslmode:
        pg_config["OPTIONS"] = {"sslmode": sslmode}
    return pg_config


def is_postgresql_available(pg_config, timeout=2):
    """
    Fast connectivity probe to determine if the primary PostgreSQL server is reachable.
    """
    try:
        import psycopg

        connect_kwargs = {
            "dbname": pg_config["NAME"],
            "user": pg_config["USER"],
            "password": pg_config["PASSWORD"],
            "host": pg_config["HOST"],
            "port": pg_config["PORT"],
            "connect_timeout": timeout,
        }
        sslmode = pg_config.get("OPTIONS", {}).get("sslmode")
        if sslmode:
            connect_kwargs["sslmode"] = sslmode

        conn = psycopg.connect(**connect_kwargs)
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
    Configure PostgreSQL as the primary database (via DATABASE_URL or DB_* vars)
    and optionally fall back to a local SQLite cache when ENABLE_SQLITE_FALLBACK=True.

    In hosted production (e.g., Render + Supabase), set ENABLE_SQLITE_FALLBACK=False
    so PostgreSQL is strictly enforced with zero SQLite fallback.

    Returns (databases_dict, using_sqlite_fallback_bool).
    """
    database_url = env.get("DATABASE_URL", "").strip()
    db_engine = env.get("DB_ENGINE", "django.db.backends.postgresql").strip()
    sslmode = env.get("DB_SSLMODE", "").strip()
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

    if database_url:
        pg_config = parse_database_url(database_url, sslmode_override=sslmode)
    else:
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
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
        }
        if sslmode:
            pg_config["OPTIONS"] = {"sslmode": sslmode}

    if not fallback_enabled:
        return {"default": pg_config}, False

    if not is_postgresql_available(pg_config):
        logger.warning(
            "Switching Sekyu default database to local SQLite fallback at %s.",
            fallback_path,
        )
        return {"default": sqlite_config, "sqlite_fallback": sqlite_config}, True

    return {"default": pg_config, "sqlite_fallback": sqlite_config}, False
