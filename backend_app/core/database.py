from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from core.config import get_settings

try:
    import pymysql
    from pymysql.cursors import DictCursor
except ImportError:  # pragma: no cover
    pymysql = None
    DictCursor = None


@dataclass(frozen=True)
class MySQLConfig:
    host: str
    port: int
    user: str
    password: str
    database: str
    charset: str = "utf8mb4"


def get_mysql_config(database_url: Optional[str] = None) -> MySQLConfig:
    url = database_url or get_settings().database_url
    parsed = urlparse(url)
    if not parsed.scheme.startswith("mysql"):
        raise ValueError("DATABASE_URL must be a MySQL URL.")

    query = parse_qs(parsed.query)
    database = parsed.path.lstrip("/")
    if not database:
        raise ValueError("MySQL DATABASE_URL must include a database name.")

    return MySQLConfig(
        host=parsed.hostname or "localhost",
        port=parsed.port or 3306,
        user=unquote(parsed.username or "root"),
        password=unquote(parsed.password or ""),
        database=database,
        charset=query.get("charset", ["utf8mb4"])[0],
    )


def get_mysql_connection():
    if pymysql is None:
        raise RuntimeError("PyMySQL is not installed. Run: python -m pip install -r requirements.txt")

    config = get_mysql_config()
    return pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        database=config.database,
        charset=config.charset,
        cursorclass=DictCursor,
        autocommit=False,
    )


def database_health_check() -> Dict[str, Any]:
    try:
        with get_mysql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 AS ok")
                row = cursor.fetchone()
        return {"status": "ok", "result": row}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
