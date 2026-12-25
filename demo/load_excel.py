"""Loads a workbook (one sheet per table, first row = column names) into your own PostgreSQL database for practice.

    .venv/bin/python -m demo.load_excel practice.xlsx postgresql://user:pass@localhost/practice

Existing tables with the same names are left alone unless you pass --replace.
"""
import argparse
import datetime as dt
import re

import openpyxl
import psycopg
from psycopg import sql


def kind(values):
    seen = [v for v in values if v is not None]
    if seen and all(isinstance(v, bool) for v in seen):
        return "boolean"
    if seen and all(isinstance(v, int) and not isinstance(v, bool) for v in seen):
        return "bigint"
    if seen and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in seen):
        return "numeric"
    if seen and all(isinstance(v, dt.datetime) for v in seen):
        return "date" if all(v.time() == dt.time() for v in seen) else "timestamp"
    if seen and all(isinstance(v, dt.time) for v in seen):
        return "time"
    return "text"


def load(path, dsn, replace=False):
    book, done = openpyxl.load_workbook(path, read_only=True, data_only=True), []
    with psycopg.connect(dsn, prepare_threshold=None) as conn:
        for sheet in book.worksheets:
            rows = [r for r in sheet.iter_rows(values_only=True) if any(v is not None for v in r)]
            if not rows:
                continue
            keep = [i for i, h in enumerate(rows[0]) if h is not None and str(h).strip()]
            heads = [str(rows[0][i]).strip() for i in keep]
            body = [[r[i] if i < len(r) else None for i in keep] for r in rows[1:]]
            name = re.sub(r"\W+", "_", sheet.title.strip())
            types = [kind([r[i] for r in body]) for i in range(len(heads))]
            table = sql.Identifier(name)
            if replace:
                conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table))
            conn.execute(sql.SQL("CREATE TABLE {} ({})").format(table, sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(h), sql.SQL(t)) for h, t in zip(heads, types))))
            insert = sql.SQL("INSERT INTO {} VALUES ({})").format(table, sql.SQL(", ").join([sql.Placeholder()] * len(heads)))
            for r in body:
                conn.execute(insert, [str(v) if t == "text" and v is not None else v for v, t in zip(r, types)])
            done.append((name, len(body)))
    return done


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("workbook")
    ap.add_argument("connection_string")
    ap.add_argument("--replace", action="store_true")
    o = ap.parse_args()
    for table, n in load(o.workbook, o.connection_string, o.replace):
        print(f"{table}: {n} rows")
