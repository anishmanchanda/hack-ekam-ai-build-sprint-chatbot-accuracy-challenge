"""Learns an unknown database: tables, column meaning, stored values and how tables join."""
import datetime as dt
import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field

from wordfreq import zipf_frequency

from . import db
from .lexicon import CONCEPTS, SYN, WORD_CONCEPTS, stem, stems

ABBREV = {"qty": "quantity", "dept": "department", "doc": "doctor", "appt": "appointment", "amt": "amount", "desc": "description", "addr": "address",
          "cust": "customer", "prod": "product", "num": "number", "no": "number", "pkg": "package", "cat": "category", "colour": "color", "dob": "birth",
          "mins": "minute", "hrs": "hour", "hr": "hour", "gm": "gram", "gms": "gram", "grm": "gram", "kgs": "kg", "ltr": "litre", "ltrs": "litre", "liter": "litre", "yrs": "year", "exp": "experience", "wt": "weight", "disc": "discount", "emp": "employee", "ord": "order",
          "inv": "inventory", "loc": "location", "pt": "patient", "rx": "prescription", "mob": "mobile", "tel": "phone", "ph": "phone", "avail": "available", "dep": "departure", "arr": "arrival"}
UNITS = {"inr": "₹", "rs": "₹", "usd": "$", "rupee": "₹", "minute": "minutes", "min": "minutes", "hour": "hours", "day": "days", "week": "weeks",
         "month": "months", "year": "years", "kg": "kg", "cm": "cm", "km": "km", "percent": "%", "pct": "%", "gram": "g", "inch": "inches", "litre": "litres", "g": "g", "ml": "ml", "mm": "mm", "ft": "ft", "sqft": "sq ft", "sqm": "sq m"}
# Money kept in another size: the column is multiplied by this before anything is compared or shown.
SCALES = {"paise": ("₹", "0.01"), "paisa": ("₹", "0.01"), "cent": ("$", "0.01"), "lakh": ("₹", "100000"), "lac": ("₹", "100000"), "crore": ("₹", "10000000")}
YES, NO = {"yes", "y", "true", "t"}, {"no", "n", "false", "f"}
FLAG_NAME = re.compile(r"^(is|has|can|allows?|accepts?|includes?)[_A-Z]|_(flag|yn|allowed|available|included|friendly|required|enabled)$|^(active|enabled|available|veg|discontinued|deleted)$", re.I)
AUX = {"is", "has", "include", "included", "allowed", "available", "required", "require", "needed", "need", "mandatory", "compulsory", "in", "flag", "yn", "ha", "can", "contain", "contains", "friendly", "allow", "accept", "point", "facility"}
# A yes/no or status column that says whether the business still offers the row at all.
NOTICES = {stem(w) for w in "policy faq rule term info information help note notice guideline condition question announcement offer promotion warranty shipping return".split()}
LIVE = {"active", "enabled", "live", "listed", "published", "visible", "current", "operational"}
DEAD = {"inactive", "discontinued", "deleted", "archived", "hidden", "disabled", "retired", "withdrawn", "unlisted", "unpublished"}
AVAILABLE, SOLD_OUT = {"available", "availability", "stock", "instock", "sellable", "orderable"}, {"unavailable", "soldout"}
PEOPLE = {"customer", "client", "guest", "patient", "member", "student", "user", "subscriber", "buyer", "passenger", "tenant", "owner", "holder", "policyholder", "resident", "borrower",
          "applicant", "parent", "shopper", "traveller", "traveler", "participant", "attendee", "donor", "pupil", "learner", "renter", "person", "lead", "beneficiary", "householder", "homeowner", "visitor", "requester", "caller", "attendant"}
PLACES = {"department", "store", "branch", "outlet", "shop", "showroom", "location", "centre", "center", "warehouse", "clinic", "hospital", "restaurant", "salon", "gym", "library", "office", "hotel", "academy",
          "institute", "company", "business", "helpline", "support", "depot", "garage", "cafe", "studio", "campus", "point", "property", "site", "facility", "venue", "counter", "desk", "lab", "pharmacy"}
CONTACT = {"email", "mail", "phone", "mobile", "telephone", "whatsapp", "contact", "cell", "dob", "birth", "aadhaar", "aadhar", "pan", "passport", "ssn"}
SECRET = {"password", "secret", "token", "hash", "otp", "pin_hash"}
STAFF = {"doctor", "trainer", "coach", "instructor", "teacher", "guide", "staff", "employee", "tutor", "groomer", "physician", "stylist", "barber", "therapist", "driver", "agent", "chef", "mechanic", "photographer", "vet", "technician",
         "consultant", "advisor", "designer", "nurse", "artist", "expert", "specialist", "counsellor", "faculty", "author"}
ATTRIBUTES = {"availability", "warranty", "guarantee", "price", "rate", "tariff", "fee", "stock", "inventory", "discount", "rating"}
RECORDS = {"order", "booking", "appointment", "invoice", "payment", "sale", "transaction", "visit", "reservation", "purchase", "ticket", "rental", "shipment", "return", "loan", "stay", "admission", "enrollment", "enrolment", "registration", "claim"}
LABELS = ["name", "title", "label", "heading", "topic", "question", "clause", "subject"]
SAMPLE = 20_000


def id_tokens(name: str) -> list[str]:
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
    out = []
    for p in parts:
        p = p.lower()
        if p in ABBREV:
            out.append(ABBREV[p])
            continue
        if len(p) > 6 and zipf_frequency(p, "en") < 2.5 and not p.endswith("less"):  # 'eggless' is one word  # 'productname' -> product, name
            cuts = [(min(zipf_frequency(p[:i], "en"), zipf_frequency(p[i:], "en")), i) for i in range(3, len(p) - 2)]
            score, i = max(cuts)
            if score > 3.8:
                out += [stem(p[:i]), stem(p[i:])]
                continue
        out.append(stem(p))
    return out


@dataclass
class Column:
    table: str
    name: str
    pgtype: str
    kind: str  # number, text, date, time, bool, other
    storage: str = "native"  # native, text_number, text_bool, int_bool, or the to_date format of a text column
    tokens: list = field(default_factory=list)
    values: list = field(default_factory=list)  # distinct stored values, text columns only
    distinct: int = 0
    nulls: int = 0
    rows: int = 0
    low: object = None
    high: object = None
    unique: bool = False
    pk: bool = False
    assumed: bool = False  # treated as the key because it is unique, not because the database says so
    is_id: bool = False
    long_text: bool = False
    private: bool = False
    unit: str = ""
    scale: str = ""  # a price in paise is shown and compared in rupees
    contact: bool = False
    about: str = ""  # idea borrowed from the table name
    by_label: dict = field(default_factory=dict)  # long descriptions, by the item's name

    @property
    def key(self):
        return f"{self.table}.{self.name}"

    @property
    def concepts(self):
        return {c for t in self.tokens for c in WORD_CONCEPTS.get(t, [])}

    @property
    def title(self):
        parts = [ABBREV.get(p.lower(), p.lower()) for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", self.name)]
        has_unit = self.unit not in ("", "₹", "$") and len(parts) > 1
        if self.kind == "bool" and len(parts) > 1 and parts[0] in ("is", "has"):
            parts = parts[1:]
        kept = [p for p in parts if p not in ("inr", "rs", "usd") and not (self.scale and stem(p) in SCALES) and not (has_unit and stem(p) in UNITS)]
        if self.about and not kept or self.about and parts and stem(parts[0]) in UNITS:
            return self.about
        if len(kept) > 1 and kept[-1] == "in":
            kept = kept[:-1]  # price_in_paise
        return " ".join(kept or parts).replace("mrp", "MRP")


@dataclass
class Table:
    schema: str
    name: str
    tokens: list
    rows: int = 0
    columns: dict = field(default_factory=dict)
    label: str | None = None
    person: bool = False
    record: bool = False  # orders, bookings and the like: shown only to someone who has the number
    live: tuple | None = None  # (column, True/False or the live status values): rows that fail it are no longer offered
    notices: list | None = None  # rows of a policy-like table that is not a plain topic and text
    on_sale: tuple | None = None  # (yes/no column, value that means it can be had now)
    text_pair: tuple | None = None  # (topic column, body column) of a policy or FAQ table
    pairs: list = field(default_factory=list)

    @property
    def noun(self):
        return self.tokens[-1] if self.tokens else self.name


@dataclass
class Edge:
    child: str
    child_cols: list
    parent: str
    parent_cols: list
    declared: bool
    cast: bool = False


class Schema:
    def __init__(self, tables, edges):
        self.tables, self.edges = tables, edges
        self.near = {t: [] for t in tables}
        for e in edges:
            self.near[e.child].append((e.parent, e, True))  # True: each row has at most one match
            self.near[e.parent].append((e.child, e, False))
        self._paths = {}

    def col(self, key):
        t, _, c = key.rpartition(".")
        return self.tables[t].columns[c] if t in self.tables and c in self.tables[t].columns else None

    def columns(self):
        return [c for t in self.tables.values() for c in t.columns.values()]

    def path(self, a, b):
        """Cheapest join path. Steps towards a parent cost less, and passing through a table of people costs more."""
        if a not in self._paths:
            best = {a: (0, [])}
            todo = deque([a])
            while todo:
                t = todo.popleft()
                for n, e, up in self.near[t]:
                    cost = best[t][0] + (1 if up else 1.4) + (3 if self.tables[t].person and t != a else 0)
                    if n not in best or cost < best[n][0]:
                        best[n] = (cost, best[t][1] + [(t, n, e, up)])
                        todo.append(n)
            self._paths[a] = best
        return self._paths[a].get(b)

    def distance(self, a, b):
        p = self.path(a, b)
        return p[0] if p else 99

    def parents(self, t):
        """Tables reachable by many-to-one steps only: joining them never repeats a row of t."""
        out, todo = [], [t]
        while todo:
            for n, _, up in self.near[todo.pop(0)]:
                if up and n != t and n not in out:
                    out.append(n)
                    todo.append(n)
        return out

    def summary(self):
        return {"tables": [{"name": t.name, "rows": t.rows, "label": t.label, "policy_text": bool(t.text_pair), "columns": [
            {"name": c.name, "type": c.pgtype, "meaning": c.kind + (" stored as text" if c.storage != "native" else ""), "unit": c.unit,
             "private": c.private, "samples": [] if c.private or t.person else [str(v)[:40] for v in c.values[:4]]} for c in t.columns.values()]}
            for t in self.tables.values()],
            "joins": [{"from": f"{e.child}.{'+'.join(e.child_cols)}", "to": f"{e.parent}.{'+'.join(e.parent_cols)}",
                       "how": "declared key" if e.declared else "worked out from matching values"} for e in self.edges]}


CATALOG = """SELECT n.nspname, c.relname, a.attname, format_type(a.atttypid, a.atttypmod), c.relkind
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_attribute a ON a.attrelid = c.oid
WHERE c.relkind IN ('r','p','v','m','f') AND NOT c.relispartition AND a.attnum > 0 AND NOT a.attisdropped
AND n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg\\_%%'
AND n.nspname NOT IN ('auth','storage','realtime','_realtime','vault','extensions','graphql','graphql_public','pgsodium','pgbouncer','supabase_functions','supabase_migrations','neon_auth','cron','net')
AND has_schema_privilege(n.oid, 'USAGE') AND has_column_privilege(c.oid, a.attnum, 'SELECT') ORDER BY n.nspname, c.relname, a.attnum"""
KEYS = """SELECT con.contype, n.nspname, c.relname, (SELECT array_agg(a.attname::text ORDER BY k.i) FROM unnest(con.conkey) WITH ORDINALITY k(n, i)
  JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.n), fn.nspname, f.relname,
 (SELECT array_agg(a.attname::text ORDER BY k.i) FROM unnest(con.confkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a ON a.attrelid = con.confrelid AND a.attnum = k.n)
FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_class f ON f.oid = con.confrelid LEFT JOIN pg_namespace fn ON fn.oid = f.relnamespace
WHERE con.contype IN ('p','u','f') AND n.nspname NOT IN ('pg_catalog','information_schema')"""


def q(name):
    return '"' + name.replace('"', '""') + '"'


def skip(tables, name, e):
    logging.getLogger("bot").warning("skipped table %s: %s", name, type(e).__name__)
    del tables[name]


def read_table(conn, name, t, data, raw):
    place, order = f"{q(t.schema)}.{q(t.name)}", list(t.columns)
    rows = conn.execute(f"SELECT {', '.join(map(q, order))} FROM {place} LIMIT {SAMPLE}").fetchall()
    rows = [tuple(map(db.flat, r)) for r in rows]
    t.rows = len(rows) if len(rows) < SAMPLE else conn.execute(f"SELECT count(*) FROM {place}").fetchone()[0]
    raw[name] = (order, rows)
    for i, cname in enumerate(order):
        c, vals = t.columns[cname], [r[i] for r in rows]
        if t.rows > len(rows) and c.kind == "text":
            vals = [db.flat(r[0]) for r in conn.execute(f"SELECT DISTINCT {q(cname)} FROM {place} LIMIT 50000").fetchall()]
        study(c, vals, t.rows)
        data[c.key] = {str(v) for v in vals if v is not None}


def learn(dsn: str) -> Schema:
    conn = db.connect(dsn)
    try:
        cat, keys = conn.execute(CATALOG).fetchall(), conn.execute(KEYS).fetchall()
        names = {r[1] for r in cat}
        dup = {n for n in names if len({r[0] for r in cat if r[1] == n}) > 1}
        tid = lambda s, t: f"{s}.{t}" if t in dup else t
        tables, data, raw = {}, {}, {}
        for sch, tab, col, typ, _ in cat:
            t = tables.setdefault(tid(sch, tab), Table(sch, tab, id_tokens(tab)))
            base = typ.split("(")[0]
            kind = ("text" if typ.endswith("[]") or base == "money" else "number" if re.match(r"smallint|bigint|integer|numeric|real|double", base) else "bool" if base == "boolean" else
                    "date" if base.startswith(("date", "timestamp")) else "time" if base.startswith("time") else
                    "text" if base.startswith(("character", "text", "citext", "USER-DEFINED")) or base == "uuid" else "other")
            t.columns[col] = Column(tid(sch, tab), col, typ, kind, tokens=id_tokens(col))
        for name, t in list(tables.items()):
            try:
                with conn.transaction():        # a savepoint: a table that can't be read costs only itself
                    read_table(conn, name, t, data, raw)
            except db.psycopg.OperationalError as e:
                if conn.closed:
                    raise
                skip(tables, name, e)
            except Exception as e:             # an odd type or a broken view
                skip(tables, name, e)
        if cat and not tables:
            raise db.DatabaseUnavailable("no table could be read")
        edges = []
        for typ, s, tab, cols, fs, ftab, fcols in keys:
            if tid(s, tab) not in tables:
                continue
            t = tables[tid(s, tab)]
            if not cols or any(c not in t.columns for c in cols):
                continue        # a key over a column we may not read
            if typ in ("p", "u") and len(cols) == 1:
                t.columns[cols[0]].unique = True
                t.columns[cols[0]].pk |= typ == "p"
            if typ == "f" and tid(fs, ftab) in tables and all(c in tables[tid(fs, ftab)].columns for c in fcols):
                edges.append(Edge(tid(s, tab), cols, tid(fs, ftab), fcols, True))
    except db.psycopg.Error as e:
        raise db.DatabaseUnavailable(f"could not read the schema ({type(e).__name__})") from None
    finally:
        conn.close()
    for t in tables.values():
        describe(t)
        order, rows = raw[t.name if t.name in raw else f"{t.schema}.{t.name}"]
        if t.text_pair:
            a, b = (order.index(x) for x in t.text_pair)
            t.pairs = [(str(r[a]), str(r[b])) for r in rows if r[a] is not None and r[b] is not None]
        elif t.rows <= 80 and set(t.tokens) & NOTICES and any(c.kind == "text" for c in t.columns.values()):
            t.notices = [" | ".join(f"{n}: {db.show(v)}" for n, v in zip(order, r) if v is not None and not t.columns[n].pk) for r in rows]
        elif t.label:
            for c in t.columns.values():
                if c.long_text:
                    a, b = order.index(t.label), order.index(c.name)
                    c.by_label = {str(r[a]): str(r[b]) for r in rows if r[b] is not None}
    edges += infer_joins(tables, edges, data)
    return Schema(tables, edges)


def study(c: Column, vals: list, rows: int):
    seen = [v for v in vals if v is not None and str(v).strip() != ""]
    c.rows, c.nulls = rows, len(vals) - len(seen)
    uniq = dict.fromkeys(seen)
    c.distinct = len(uniq)
    c.unique = len(seen) == len(vals) and len(uniq) == len(vals) > 0
    if c.kind == "number" and uniq and set(uniq) <= {0, 1} and FLAG_NAME.search(c.name) or c.kind == "text" and uniq and {str(v).strip().lower() for v in uniq} <= YES | NO:
        c.storage = "int_bool" if c.kind == "number" else "text_bool"
        c.kind = "bool"
        return
    if c.kind == "other" and 0 < len(uniq) <= 60 and all(isinstance(v, str) for v in uniq) and not c.pgtype.startswith(("json", "interval")):
        c.values = list(uniq)  # an enum
    if c.kind == "text":
        texts = [str(v) for v in uniq]
        if texts:
            nums = [db.text_number(v) for v in texts]
            like_phones = sum(bool(re.fullmatch(r"\+?\d[\d -]{8,14}\d", v.strip())) and 10 <= len(re.sub(r"\D", "", v)) <= 13 for v in texts) >= 0.8 * len(texts)
            if all(n is not None for n in nums) and not like_phones and not re.search(r"phone|mobile|pin|zip|code|^no$", c.name, re.I) and not any(re.match(r"0\d", v.strip()) for v in texts):
                suffix = {re.sub(r"[^a-z]", "", re.sub(r"^(rs|inr)", "", v.lower())) for v in texts}
                if len(suffix) == 1:  # '5 kg' next to '200 g' is a pack size, not one number
                    c.kind, c.storage, c.low, c.high = "number", "text_number", min(nums), max(nums)
                    if any("₹" in v or v.lower().startswith("rs") for v in texts):
                        c.unit = "₹"
            for fmt, pg in db.DATE_FORMATS:
                try:
                    days = [dt.datetime.strptime(v.strip(), fmt).date() for v in texts]
                    c.kind, c.storage, c.low, c.high = "date", pg, min(days), max(days)
                    break
                except ValueError:
                    pass
        if c.kind == "text":
            c.values = texts
            c.long_text = bool(texts) and sum(map(len, texts)) / len(texts) > 45
    elif seen and c.kind in ("number", "date", "time"):
        try:
            c.low, c.high = min(uniq), max(uniq)
        except TypeError:
            pass


def holds_contacts(c: Column) -> bool:
    """A contact column, by its name or by what is stored in it."""
    if set(c.tokens) & CONTACT:
        return True
    if c.kind == "text" and c.values:
        look = c.values[:200]
        hit = sum(bool(re.fullmatch(r"\S+@\S+\.\w+", v.strip())) or (bool(re.fullmatch(r"\+?[\d ()-]{10,17}", v.strip())) and 10 <= len(re.sub(r"\D", "", v)) <= 13) for v in look)
        return hit >= 0.8 * len(look) and not set(c.tokens) & {"sku", "barcode", "ean", "isbn", "code", "id"}
    return c.kind == "number" and not c.pk and c.low is not None and c.low == int(c.low) and c.low >= 6_000_000_000 and c.high < 1_000_000_000_000 and not set(c.tokens) & {"id", "sku", "barcode", "ean", "isbn", "code"}


def looks_like_phones(c: Column) -> bool:
    if c.kind == "number":
        return True  # holds_contacts has already checked the range
    look = c.values[:200]
    return sum(8 <= len(re.sub(r"\D", "", v)) <= 13 for v in look) >= 0.8 * len(look)


def flags(t: Table):
    """Is there a column that says a row is withdrawn, or that it cannot be had right now?"""
    for c in t.columns.values():
        said = [x for x in c.tokens if x not in ("is", "flag", "yn", "for", "sale")]
        if c.kind == "bool" and said:
            if set(said) <= LIVE | {"status"} and set(said) & LIVE:
                t.live = t.live or (c.name, True)
            elif set(said) <= DEAD:
                t.live = t.live or (c.name, False)
            elif set(said) <= AVAILABLE | {"in"}:
                t.on_sale = (c.name, True)
            elif set(said) <= SOLD_OUT or said in (["sold", "out"], ["out", "of", "stock"]):
                t.on_sale = (c.name, False)
        elif c.kind == "text" and set(c.tokens) & {"status", "state"} and c.values:
            low = {v.strip().lower() for v in c.values}
            alive = LIVE | {"available", "in stock"}
            if low <= alive | DEAD and low & DEAD and low & alive:
                t.live = t.live or (c.name, [v for v in c.values if v.strip().lower() in alive])


def describe(t: Table):
    noun = set(t.tokens)
    cols = list(t.columns.values())
    # Contact details are public only for a place of business. Anything else that holds them is treated as people's data.
    # The last word says what a row is: 'site_visits' holds visits and 'store_managers' holds managers, not places.
    head = next((x for x in reversed(t.tokens) if x not in ("info", "information", "detail", "list", "master", "data", "table", "record")), "")
    named_place = head in PLACES or head in set().union(*(SYN.get(p, set()) for p in ("store", "branch")))
    place = not noun & RECORDS and not head in PEOPLE | STAFF | {"manager"} and (named_place or any(c.kind != "date" and c.concepts & {"opening", "closing"} for c in cols))
    contacts = {c.name for c in cols if holds_contacts(c)}
    t.record = bool(noun & RECORDS) or bool(contacts) and not noun & PEOPLE and any("status" in c.concepts for c in cols) and any(c.kind == "date" for c in cols)
    offered = noun & STAFF or any(c.kind == "number" and not c.is_id and c.name not in contacts and c.concepts & {"price", "rating", "experience", "stock"} for c in cols)
    t.person = bool(noun & PEOPLE) and not (noun & {"order", "booking", "review", "plan"})
    if contacts and not place and not offered and not t.record:
        t.person = True
    for c in cols:
        c.is_id = c.pk or bool(set(c.tokens) & {"id", "sku", "uuid", "code", "ref", "reference"}) or (c.tokens[-1:] == ["number"] and c.unique) or c.name.lower().endswith("_no")
        c.is_id = c.is_id and not set(c.tokens) & {"pin", "zip"} and c.name not in contacts  # contact_no is a phone number, not a record number
        c.contact = c.name in contacts
        if c.contact and c.kind in ("text", "number") and (c.values or c.kind == "number"):
            if not looks_like_phones(c):
                if not c.concepts & {"email"} and c.kind == "text" and "contact" in c.tokens:
                    c.tokens = ["person"]  # contact_person holds a name
                    c.private = True
            elif "phone" not in c.concepts:
                c.tokens.append("phone")
        c.private = c.private or c.name in contacts and (t.person or not place) or bool(set(c.tokens) & SECRET)
        if (t.person or t.record) and set(c.tokens) & {"address", "street"}:
            c.private = True
        if c.kind == "text" and set(c.tokens) & PEOPLE and set(c.tokens) <= PEOPLE | {"name", "full", "first", "last"}:
            c.private = True  # bookings.guest_name
        if t.record and c.kind == "text" and c.values and not c.is_id and not c.concepts and not any(x in SYN for x in c.tokens):
            # An unexplained column of personal-looking names in a table of records, such as raised_by: keep it private.
            c.private |= sum(bool(re.fullmatch(r"(?:[A-Z][a-z]+\.? ){1,2}[A-Z][a-z]+", v.strip())) for v in c.values[:200]) >= 0.8 * len(c.values[:200])
        for tok in c.tokens:
            if tok == "min" and (c.tokens[0] == "min" and len(c.tokens) > 1 or c.concepts & {"price", "capacity"}):
                continue  # MinPlates is a minimum, runtime_min is minutes
            if not c.unit and tok in UNITS and c.kind == "number":
                c.unit = "" if c.low is not None and tok == "year" and c.low > 1000 else UNITS[tok]
            if tok in SCALES and c.kind == "number" and not c.is_id:
                c.unit, c.scale = SCALES[tok]
    flags(t)
    # Without a declared key, the first unique id column is the table's own key.
    if not any(c.pk for c in cols):
        own = next((c for c in cols if c.is_id and c.unique), None)
        if own:
            own.pk = own.assumed = True
    texts = [c for c in cols if c.kind == "text" and not c.long_text and not c.is_id and not c.private]
    ranked = sorted(texts, key=lambda c: (-(4 * bool(set(c.tokens) & set(LABELS)) + 3 * bool(set(c.tokens) & (noun | set().union(*[SYN.get(n, set()) for n in noun])))
                                            + 2 * c.unique), cols.index(c)))
    if ranked and (ranked[0].unique or set(ranked[0].tokens) & set(LABELS) or set(ranked[0].tokens) <= noun):
        t.label = ranked[0].name
    # 'warranty_terms.months' is about warranty: a lone measure borrows the idea from its table's name.
    lone = [c for c in cols if c.kind in ("number", "date") and not c.is_id]
    if len(lone) == 1:
        idea = [x for x in t.tokens if x in ATTRIBUTES and x not in lone[0].tokens]
        lone[0].tokens += idea
        lone[0].about = idea[0] if idea else ""
    # A policy or FAQ table: short topic, longer body, and nothing to sell or measure.
    body = max((c for c in cols if c.kind == "text"), key=lambda c: sum(map(len, c.values)) / max(1, len(c.values)), default=None)
    said = next((c for c in cols if c.kind == "text" and set(c.tokens) & {"answer", "reply", "response"}), None)
    body = said or body  # a question can be longer than its answer
    # 'policy_key' holds words such as 'returns', so it is a topic and not a number to look up.
    worded = lambda c: not c.is_id or not any(ch.isdigit() for v in c.values for ch in v)
    topic = next((c for c in cols if c.kind == "text" and c is not body and c.unique and worded(c)), None)
    measures = [c for c in cols if c.kind in ("number", "date", "bool") and not c.is_id]
    asked = {x for c in cols for x in c.tokens}
    faq = noun & {"faq", "policy", "rule", "term", "question"} or asked & {"question", "answer"}  # short answers are still answers
    if topic and body and len(cols) <= 3 and set(topic.tokens) & {"topic", "clause", "subject", "heading", "title"} and sum(len(v.split()) for v in body.values) >= 5 * len(body.values):
        faq = True  # house_notes(topic, note): sentences filed under a heading
    if faq and topic and body is topic:
        body = None
    if body and topic and (body.long_text or faq and len(cols) <= 4) and not measures and not any(c.is_id and c.kind != "text" and not c.unique for c in cols):
        t.text_pair = (topic.name, body.name)


def related(tokens: list, table: Table) -> bool:
    """Does a column name such as 'cust_id' point at this table?"""
    core = [x for x in tokens if x not in ("id", "code", "number", "ref", "key", "sku", "name")]
    return any(x == n or n in SYN.get(x, ()) or (len(x) >= 3 and (n.startswith(x) or x.startswith(n))) for x in core for n in table.tokens)


def infer_joins(tables, declared, data):
    done = {(e.child, c) for e in declared for c in e.child_cols}
    out = []
    for c in (c for t in tables.values() for c in t.columns.values()):
        core = [x for x in c.tokens if x not in ("id", "code", "number", "ref", "key", "sku", "name")]
        if (c.table, c.name) in done or (c.pk and not c.assumed) or c.kind not in ("number", "text") or c.long_text or not data[c.key] or tables[c.table].text_pair:
            continue
        found = []
        for t in tables.values():
            if t.name == tables[c.table].name or t.text_pair:
                continue
            if c.pk and not (core and core == t.tokens and core != tables[c.table].tokens):
                continue  # CarLocation.CarCode is unique, but it still names a row of Cars
            for p in t.columns.values():
                if not p.unique or p.kind not in ("number", "text") or p.long_text or not data[p.key] or p.storage != c.storage:
                    continue
                overlap = len(data[c.key] & data[p.key]) / len(data[c.key])
                if overlap < 0.95:
                    continue
                same = c.name.lower() == p.name.lower() and c.name.lower() != "id"
                points = related(c.tokens, t) and (p.is_id or p.name == t.label or set(c.tokens) <= set(p.tokens) | set(t.tokens))
                key_like = c.is_id and p.is_id and c.kind == "text" and c.distinct >= 3
                if c.kind == "number" and not (p.is_id and (c.is_id or same)):
                    continue
                if not (same or points or key_like) or (same and c.unique and tables[c.table].rows > t.rows):
                    continue
                found.append((3 * same + 2 * points + 1.5 * (core == t.tokens) + p.pk + overlap + (1 if p.is_id else 0), t.name, p, bool(c.unique)))
        if found:
            found.sort(key=lambda x: -x[0])
            _, _, p, _ = found[0]
            if any(e.child == p.table and e.parent == c.table and e.child_cols == [p.name] for e in out):
                continue  # one-to-one pair already joined
            out.append(Edge(c.table, [c.name], p.table, [p.name], False, cast=(c.kind != p.kind or c.pgtype != p.pgtype)))
    return out


_cache: dict[str, tuple[float, Schema]] = {}
TTL = 600


OFFERS = {stem(w) for w in "method mode option policy type slot rule fee charge zone term faq".split()}
BY_STAFF = re.compile(r"(created|updated|modified|added|uploaded|published|approved|managed|edited)_?by|author", re.I)


def records(s: Schema) -> set:
    """Tables of customers' own dealings: they point at a table of customers, or are named as orders or bookings and keep a status or date.
    Their children (order lines) count too. A price list, a branch or a stock table is none of these."""
    people = {n for n, t in s.tables.items() if t.person and set(t.tokens) & PEOPLE and not t.text_pair}
    own = set()
    for n, t in s.tables.items():
        named = set() if t.tokens and t.tokens[-1] in OFFERS else set(t.tokens)  # payment_methods and appointment_slots belong to the business
        tied = any(p in people for p, e, up in s.near[n] if up and not any(BY_STAFF.match(c) for c in e.child_cols))
        timed = any(c.kind == "date" or "status" in c.tokens for c in t.columns.values())
        contacts = any(c.contact and c.private or (c.kind != "number" or c.is_id) and set(c.tokens) & (PEOPLE - {"parent", "lead", "person"}) for c in t.columns.values())
        offer = t.text_pair or t.label and t.columns[t.label].unique and not contacts and any("price" in c.concepts for c in t.columns.values())
        if n not in people and (tied or not offer and named & {"order", "booking", "reservation", "appointment", "invoice", "payment"} or timed and not offer and (named & (RECORDS - {"stay", "ticket"}) or contacts)):
            own.add(n)
    while more := {n for n in s.tables if n not in own | people and any(up and p in own for p, _, up in s.near[n])}:
        own |= more
    return own | people


def get(dsn: str, fresh=False) -> Schema:
    k = db.key(dsn)
    hit = _cache.get(k)
    if hit and not fresh and time.time() - hit[0] < TTL:
        return hit[1]
    s = learn(dsn)
    _cache[k] = (time.time(), s)
    return s


def forget(dsn: str):
    _cache.pop(db.key(dsn), None)
