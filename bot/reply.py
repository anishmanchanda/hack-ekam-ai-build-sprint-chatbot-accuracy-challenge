"""Builds the reply from returned cells. A reply is a list of parts: fixed wording, or a cell with its source."""
import re

from .compile import Out, Query
from .db import show
from .plan import Plan
from .profile import Schema


class Unsafe(Exception):
    pass


def say(text):
    return {"text": text}


def cell(value, out: Out):
    c = out.column
    text = show(value)
    if c is not None and value is not None and c.kind == "number":
        if "year" in c.tokens and 1000 <= value <= 2999 or c.contact:
            text = str(value)
        elif c.unit in ("₹", "$"):
            text = c.unit + text
        elif c.unit == "%":
            text += "%"
        elif c.unit and out.role != "count":
            text += f" {c.unit[:-1] if value == 1 and c.unit.endswith('s') else c.unit}"
    where = c.key if c is not None else "rows"
    if c is not None and c.scale and value is not None:
        where += " ÷ 100" if c.scale == "0.01" else f" × {int(c.scale):,}"
    if out.role == "times":
        where = f"{out.title} x {where}"
    if out.role in ("total", "sum", "avg", "count", "difference", "rows"):
        where = {"total": "sum", "sum": "sum", "avg": "average", "count": "count", "difference": "difference", "rows": "count"}[out.role] + f" of {where}"
    return {"text": text, "cell": show(value), "source": where}


def join(parts, sep=", "):
    out = []
    for i, x in enumerate(parts):
        out += ([say(sep)] if i else []) + (x if isinstance(x, list) else [x])
    return out


def plural(n, noun):
    noun = noun.lower()
    if n == 1:
        return noun
    return noun[:-1] + "ies" if noun.endswith("y") and noun[-2:-1] not in "aeiou" else noun + ("es" if noun.endswith(("s", "x", "ch", "sh")) else "s")


DEFAULT = "(still offered)"  # added by the engine, not said by the customer


def conditions(schema, plan: Plan):
    """Repeat the conditions that were applied, so the customer sees what was understood."""
    bits = []
    for f in plan.filters:
        c = schema.col(f.column)
        if f.said == DEFAULT:
            continue
        if f.said in ("in stock", "out of stock"):
            bits.append(f.said)
        elif c.kind == "time":
            bits.append(f.said)
        elif f.op == "is":
            bits.append(f"{c.title}: {'yes' if f.values[0] else 'no'}")
        elif f.op in ("in", "not_in"):
            exact = len(f.values) == 1 or "+" in f.said
            val = " and ".join(map(str, f.values[:3])) if exact and len(f.values) <= 3 else f"\"{f.said}\""
            bits.append(("not " if f.op == "not_in" else "") + val)
        else:
            sign = {"eq": "", "lt": "below ", "lte": "up to ", "gt": "above ", "gte": "from ", "between": "between "}[f.op]
            bits.append(f"{c.title} {sign}" + " and ".join(dress(v, c) for v in f.values))
    return ", ".join(bits)


def dress(v, c):
    if c.kind == "date":
        import datetime as dt
        return show(dt.date.fromisoformat(str(v)))
    if c.is_id:
        return str(v)
    return (c.unit if c.unit in ("₹", "$") else "") + show(v) + (f" {c.unit}" if c.unit not in ("", "₹", "$") else "")


def row_parts(row, outs, with_titles=True):
    labels = [cell(v, o) for v, o in zip(row, outs) if o.role == "label" and v is not None]
    details = [cell(v, o) for v, o in zip(row, outs) if o.role == "detail" and v is not None]
    asks = [(o, cell(v, o)) for v, o in zip(row, outs) if o.role == "ask" and v is not None]
    for x, o in zip(labels, [o for v, o in zip(row, outs) if o.role == "label" and v is not None]):
        if o.column.is_id:
            x["text"] = x["text"].replace(",", "")
    out = join(labels, " / ")
    if details:
        out += [say(" (")] + join(details) + [say(")")]
    if asks:
        out += [say(": ")] + join([[say(f"{o.column.title} "), x] if with_titles else [x] for o, x in asks])
    for v, o in zip(row, outs):
        if o.role == "times" and v is not None:
            out += [say(f", so {o.title} cost "), cell(v, o)]
    return out


NONE = "none"
BARRED = {"prohibited", "banned", "restricted", "excluded", "exclusion", "disallowed", "forbidden", "blacklist", "blacklisted"}  # a row here means no


def build(schema: Schema, plan: Plan, query: Query, rows: list, today=None) -> tuple[str, list]:
    """Returns (kind, parts). Kind is answer, none or handoff."""
    outs = query.outs
    cond = conditions(schema, plan)
    by_id = [f for f in plan.filters if schema.col(f.column).is_id]
    tail = f" ({cond})" if cond else ""

    barred = plan.entity in schema.tables and set(schema.tables[plan.entity].tokens) & BARRED

    def nothing():
        # 'deliver' is a small part of 'Out for delivery': finding no such row proves nothing
        slight = any(f.op == "in" and f.said not in (DEFAULT, "in stock", "out of stock") and f.values and all(len(str(v).split()) >= 3 and 2 * len(f.said.split()) < len(str(v).split()) for v in f.values) for f in plan.filters)
        if barred or slight:
            return "handoff", [say("I can't confirm that from our records.")]
        if by_id:
            return "handoff", [say(f"I can't find {cond} in our records.")]
        return NONE, [say(f"No, nothing in our records matches {cond}." if cond else "There are no records of that.")]

    if plan.op == "text":
        if not rows:
            return "handoff", [say("That policy is no longer on record.")]
        note = [say(f" (This is the general rule. It does not mention {plan.note} separately.)")] if plan.note else []
        return "answer", [cell(rows[0][1], outs[1])] + note
    noun = schema.tables[plan.entity].noun if plan.entity else "record"
    if plan.op == "count":
        if plan.group_by:
            if not rows:
                return nothing()
            return "answer", join([[cell(g, outs[0]), say(": "), cell(n, outs[1]), say(f" {plural(n, noun)}")] for g, n in rows]) + [say(".")]
        n = rows[0][0]
        if n == 0:
            return nothing()
        return "answer", [say("There is " if n == 1 else "There are "), cell(n, outs[0]), say(f" {plural(n, noun)}{tail}.")]
    if plan.op == "avg":
        if not rows[0][1]:
            return nothing()
        return "answer", [say(f"The average {outs[0].column.title}{tail} is "), cell(rows[0][0], outs[0]), say(", across "), cell(rows[0][1], outs[1]), say(" records.")]
    if plan.op == "sum":
        c = next(o.column for o in outs if o.column is not None and o.role in ("sum", "total"))
        stock = "stock" in c.concepts
        what = "in stock" if stock and set(c.tokens) & {"stock", "quantity", "unit", "inventory", "hand"} else ""
        if outs[0].role == "label":
            rows = [r for r in rows if r[0] is not None]
            if not rows:
                return nothing()
            total = rows[0][2]
            if plan.order_by:
                return "answer", join([[cell(g, outs[0]), say(": "), cell(n, outs[1])] for g, n, _ in rows]) + [say(f" {what}{tail}." if what else f" ({c.title}){tail}.")]
            if total is None:
                return "handoff", [say(f"The {c.title}{tail} is not recorded.")]
            if stock and total == 0:
                return "answer", [say("Sorry, that is listed but out of stock right now: "), *join([[cell(g, outs[0]), say(" "), cell(n, outs[1])] for g, n, _ in rows[:8]]), say(f"{tail}.")]
            lead = "Yes. " if plan.note == "availability" else ""
            if len(rows) == 1:
                verb = "There is " if total == 1 else "There are "
                return "answer", [say(lead), say(f"{verb if stock else 'The total is '}"), cell(rows[0][1], outs[1]), say(f" {what or c.title} for "), cell(rows[0][0], outs[0]), say(extra_conditions(schema, plan, outs[0].column.key))]
            parts = [say(f"{lead}In total "), cell(total, outs[2]), say(f" {what or c.title}{tail}: ")] if stock else [say(f"The total {c.title}{tail} is "), cell(total, outs[2]), say(": ")]
            parts += join([[cell(g, outs[0]), say(" "), cell(n, outs[1])] for g, n, _ in rows[:8]])
            return "answer", parts + [say(", and more." if len(rows) > 8 else ".")]
        total, n = rows[0]
        if not n:
            return nothing()
        if stock:
            return "answer", [say("There is " if total == 1 else "There are "), cell(total, outs[0]), say(f" {what or c.title}{tail}.")]
        return "answer", [say(f"The total {c.title.replace('total ', '')}{tail} is "), cell(total, outs[0]), say(".")]
    if not rows:
        return nothing()
    if plan.op == "difference":
        if len(rows) != 2:
            return "clarify", [say("Please name exactly two items to compare. I found: ")] + join([row_parts(r, outs) for r in rows[:6]], "; ") + [say(".")]
        a = next(i for i, o in enumerate(outs) if o.role == "ask")
        return "answer", [say("The difference is "), cell(rows[0][-1], outs[-1]), say(". ")] + join([row_parts(r, outs) for r in rows], "; ") + [say(f". {'They are equal.' if rows[0][a] == rows[1][a] else ''}".rstrip())]
    asks = [i for i, o in enumerate(outs) if o.role == "ask"]
    if plan.asks and all(r[i] is None for r in rows for i in asks) and asks:
        return "handoff", [say(f"The {' and '.join(outs[i].column.title for i in asks)}{tail} is not recorded.")]
    n = rows[0][-1] if plan.op != "rank" else len(rows)
    if plan.op == "rank":
        o = schema.col(plan.order_by)
        first = "Highest" if plan.descending else "Lowest"
        first = {2: "Second ", 3: "Third "}[plan.position] + first.lower() if plan.position > 1 else first
        lead = [say(f"{first} {o.title}{tail}: ")] if o.kind == "number" else [say(f"{'Latest' if plan.descending else 'Earliest'}{tail}: ")]
        return "answer", lead + join([row_parts(r, outs) for r in rows[:12]], "; ") + [say(".")]
    if len(rows) == 1:
        sale = schema.tables[plan.entity].on_sale if plan.entity in schema.tables else None
        gone = sale and any(o.column is not None and o.column.key == f"{plan.entity}.{sale[0]}" and v is (not sale[1]) for v, o in zip(rows[0], outs))
        lead = [say(f"On our list of {' '.join(schema.tables[plan.entity].tokens)}s: ")] if barred else [say("Not right now. " if gone else "Yes. ")] if plan.op == "list" and any(f.said != DEFAULT for f in plan.filters) else []
        return "answer", lead + row_parts(rows[0], outs) + [say(f"{extra_conditions(schema, plan, outs[0].column.key)}" if plan.op != "details" else ".")]
    limit = 12
    if not plan.asks and plan.op == "list" and not any(o.role == "ask" for o in outs):
        limit = 25
    # two branches of one name are one line here, so 30 names is not 30 hospitals
    names = [o.role for o in outs if o.role != "rows"] == ["label"] and not outs[0].column.unique
    lead = [say("I found "), cell(n, Out("count", None)), say(f"{' different names' if names else ''}{tail}: ")]
    return "answer", lead + join([row_parts(r, outs, with_titles=True) for r in rows[:limit]], "; ") + [say("; and more." if n > limit else ".")]


def extra_conditions(schema, plan, label_key):
    rest = Plan(filters=[f for f in plan.filters if f.column != label_key])
    cond = conditions(schema, rest)
    return f" ({cond})." if cond else "."


DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?")


def canon(x):
    x = x.replace(",", "")
    return x.rstrip("0").rstrip(".") if "." in x else x.lstrip("0") or "0"


def verify(parts: list, rows: list, plan: Plan, message: str) -> str:
    """Last gate. Every cell part must be a returned cell, and every number in the wording must be the customer's own."""
    returned = {show(v) for r in rows for v in r} | {show(len(rows))}
    allowed = {canon(x) for x in DIGITS.findall(message)}
    allowed |= {canon(x) for f in plan.filters for v in f.values for x in DIGITS.findall(show(v) if not isinstance(v, str) else v)}
    for f in plan.filters:
        for v in f.values:
            if re.fullmatch(r"\d{4}-\d\d-\d\d", str(v)):
                allowed |= {canon(x) for x in str(v).split("-")}
    for p in parts:
        if "cell" in p:
            if p["cell"] not in returned:
                raise Unsafe(f"value not in the result: {p['source']}")
        else:
            for x in DIGITS.findall(p["text"]):
                if canon(x) not in allowed:
                    raise Unsafe("number in the wording that is not in the result")
    return "".join(p["text"] for p in parts)
