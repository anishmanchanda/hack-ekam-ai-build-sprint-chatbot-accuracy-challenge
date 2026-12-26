"""Database access: read-only, time limited, row limited. Connection strings never reach logs or replies."""
import datetime as dt
import hashlib
import json
import os
import re
from decimal import Decimal

import psycopg
import psycopg.types.datetime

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


def tolerant(loader):
    """24:00 or 'infinity' in one row must not cost the whole table, so a date Python can't hold is kept as text."""
    class Loader(loader):
        def load(self, data):
            try:
                return super().load(data)
            except psycopg.DataError:
                return bytes(data).decode()
    return Loader


LOADERS = {n.lower(): tolerant(getattr(psycopg.types.datetime, n + "Loader")) for n in ("Date", "Time", "Timetz", "Timestamp", "Timestamptz")}


def clean(dsn: str) -> str:
    """Drops what only other clients understand, such as ?pgbouncer=true or a +psycopg2 driver name."""
    base, _, tail = re.sub(r"^postgres(ql)?(\+\w+)?://", "postgresql://", dsn.strip()).partition("?")
    known = {o.keyword.decode() for o in psycopg.pq.Conninfo.get_defaults()} - {"hostaddr"}  # hostaddr would go round the public-address check
    tail = "&".join(p for p in tail.split("&") if p.partition("=")[0] in known)
    return base + ("?" + tail if tail else "")


def connect(dsn: str):
    dsn = clean(dsn)
    try:
        conn = psycopg.connect(dsn, connect_timeout=10, autocommit=False, application_name="no-cell-no-claim", prepare_threshold=None)
        conn.read_only = True
        for name, loader in LOADERS.items():
            conn.adapters.register_loader(name, loader)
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
