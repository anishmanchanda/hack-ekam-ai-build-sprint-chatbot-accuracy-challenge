"""Database access: read-only, time limited, row limited. Connection strings never reach logs or replies."""
import datetime as dt
import hashlib
import json
import os
import re
from decimal import Decimal

import psycopg

TIMEOUT_MS = int(os.getenv("SQL_TIMEOUT_MS", "8000"))
MAX_ROWS = 200


class DatabaseUnavailable(Exception):
    """Raised with a safe message that holds no connection details."""


def flat(v):
    """Lists and JSON become text, so every cell can be counted, compared and shown."""
    if isinstance(v, (list, tuple)):
        return ", ".join(str(flat(x)) for x in v)
    return json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v


def key(dsn: str) -> str:
    return hashlib.sha256(dsn.encode()).hexdigest()


def connect(dsn: str):
    dsn = re.sub(r"^postgresql\+\w+://", "postgresql://", dsn.strip())
    try:
        conn = psycopg.connect(dsn, connect_timeout=10, autocommit=False, application_name="no-cell-no-claim", prepare_threshold=None)
        conn.read_only = True
        conn.execute(f"SET LOCAL statement_timeout = {TIMEOUT_MS}")
        return conn
    except Exception:
        raise DatabaseUnavailable("could not connect to the database") from None


def run(dsn: str, sql: str, params: list) -> tuple[list[str], list[tuple]]:
    conn = connect(dsn)
    try:
        cur = conn.execute(sql, params or None)
        return [d.name for d in cur.description], [tuple(map(flat, r)) for r in cur.fetchmany(MAX_ROWS)]
    except psycopg.Error as e:
        raise DatabaseUnavailable(f"query failed ({type(e).__name__})") from None
    finally:
        conn.close()


NUMBER = re.compile(r"^\s*(?:rs\.?|inr|₹|\$|€|£)?\s*(-?\d[\d,]*(?:\.\d+)?)\s*(?:/-|%|[a-z]{1,8})?\s*$", re.I)
DATE_FORMATS = [("%Y-%m-%d", "YYYY-MM-DD"), ("%d/%m/%Y", "DD/MM/YYYY"), ("%d-%m-%Y", "DD-MM-YYYY"), ("%m/%d/%Y", "MM/DD/YYYY"),
                ("%d %b %Y", "DD Mon YYYY"), ("%d-%b-%Y", "DD-Mon-YYYY"), ("%Y/%m/%d", "YYYY/MM/DD")]


def text_number(v: str):
    m = NUMBER.match(v)
    return Decimal(m[1].replace(",", "")) if m else None


def show(v) -> str:
    """The one place where a cell becomes text."""
    if v is None:
        return "not recorded"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float, Decimal)):
        d = Decimal(str(v))
        return f"{d:,.0f}" if d == d.to_integral() else f"{d:,.1f}" if d.as_tuple().exponent == -1 else f"{d:,.2f}"
    if isinstance(v, dt.datetime):
        return f"{v.day} {v:%b %Y}, {show(v.time())}"
    if isinstance(v, dt.date):
        return f"{v.day} {v:%b %Y}"
    if isinstance(v, dt.time):
        return f"{v.hour % 12 or 12}:{v.minute:02d} {'AM' if v.hour < 12 else 'PM'}"
    return str(v).strip()
