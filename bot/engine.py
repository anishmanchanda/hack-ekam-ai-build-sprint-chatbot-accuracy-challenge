"""One message in, one checked reply out."""
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from . import db, planner_llm, profile, reply
from .compile import CannotCompile, Compiler
from .plan import Filter, Link, Plan
from .planner_rules import Reader, elliptical, guard, merge

log = logging.getLogger("bot")
HANDOFF = "I'm connecting you to a teammate who can help."


@dataclass
class Answer:
    kind: str  # answer, none, handoff, clarify, smalltalk
    text: str
    parts: list = field(default_factory=list)
    plan: Plan | None = None
    sql: str = ""
    params: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    ms: int = 0

    @property
    def handoff(self):
        return self.kind == "handoff"

    @property
    def facts(self):
        return [p["cell"] for p in self.parts if "cell" in p]


class Memory:
    """Last plan per conversation, kept in this process only. The key includes the database, so chats never mix."""

    def __init__(self, size=5000):
        self.d, self.size, self.lock = OrderedDict(), size, threading.Lock()

    def get(self, k):
        with self.lock:
            return self.d.get(k)

    def put(self, k, v):
        with self.lock:
            self.d[k] = v
            self.d.move_to_end(k)
            while len(self.d) > self.size:
                self.d.popitem(last=False)


memory = Memory()


def answer(dsn: str, message: str, conversation: str | None = None, ai: bool = True) -> Answer:
    t0 = time.perf_counter()
    key = (db.key(dsn), conversation)
    try:
        out = _answer(dsn, message[:1000], key if conversation else None, ai)
    except db.DatabaseUnavailable as e:
        log.warning("database: %s", e)
        out = Answer("handoff", f"I can't reach our records right now. {HANDOFF}")
    except Exception as e:  # never guess: any fault becomes a hand-off
        log.error("fault: %s", type(e).__name__)
        out = Answer("handoff", f"I can't answer that reliably. {HANDOFF}")
    out.ms = round((time.perf_counter() - t0) * 1000)
    return out


def _answer(dsn, message, key, ai=True) -> Answer:
    schema = profile.get(dsn)
    prev, item, waiting = (memory.get(key) if key else None) or (None, None, None)
    reader = Reader(schema, message)
    alone = plan = reader.read()
    linked = bool(prev) and elliptical(schema, prev, alone, message, reader.hint)
    if linked:
        plan = merge(schema, prev, Reader(schema, message, prev).read(), message, item)
        if plan.missing and not alone.missing and alone.op != "clarify":
            plan, linked = alone, False  # it makes sense on its own and not as a follow-up
    elif waiting and not alone.missing and not alone.asks and alone.filters and all(schema.col(f.column).is_id for f in alone.filters):
        plan.asks, plan.op = waiting, "lookup"  # the order number we asked for
    if ai and planner_llm.enabled() and (plan.missing or plan.op == "clarify") and not plan.unsupported:
        better = planner_llm.plan(schema, message, prev if linked else None)
        if better:
            plan = better
    asked = list(plan.asks)
    result = execute(dsn, schema, plan, message)
    if key and result.kind != "smalltalk":
        if result.kind in ("answer", "none") and plan.op != "text":
            memory.put(key, (plan, single_item(schema, result), None))
        else:  # nothing was answered: 'it' may still mean the last item, but its conditions must not leak into the next question
            own_subject = plan.op != "text" and any(k.role in ("table", "condition") and k.said != "(earlier message)" for k in alone.links)
            keep = item if item and not own_subject else None
            memory.put(key, (Plan(op="details", entity=keep.column.rpartition(".")[0], filters=[keep]) if keep else None, keep,
                             asked if result.kind == "clarify" and plan.reason else None))
    return result


def execute(dsn, schema, plan: Plan, message) -> Answer:
    if plan.op not in ("smalltalk", "handoff", "text"):
        guard(schema, plan)
    if plan.op == "smalltalk":
        return Answer("smalltalk", "Hello! Ask me about anything in our records and I'll look it up.", plan=plan)
    if plan.op == "handoff":
        return Answer("handoff", f"I can't do that myself: {plan.reason}. {HANDOFF}", plan=plan)
    if plan.missing:
        return Answer("handoff", f"I don't have that in our records. Missing: {'; '.join(dict.fromkeys(plan.missing))}. {HANDOFF}", plan=plan)
    if plan.op == "clarify":
        return Answer("clarify", f"Please share your {plan.reason} number so I can look it up." if plan.reason else "Could you tell me which item or place you mean?", plan=plan)
    asked = plan
    plan = still_offered(schema, plan)
    try:
        query = Compiler(schema, plan).compile()
    except CannotCompile as e:
        plan.missing.append(str(e))
        return Answer("handoff", f"I can't give you that from our records: {e}. {HANDOFF}", plan=plan)
    names, rows = db.run(dsn, query.sql, query.params)
    kind, parts = reply.build(schema, plan, query, rows)
    if plan.op != "count" and len(plan.filters) > len(asked.filters) and (kind == reply.NONE or not rows):  # it exists, but the business has withdrawn it
        names = [f for f in asked.filters if f.op == "in" and schema.tables[f.column.rpartition(".")[0]].label == f.column.rpartition(".")[2]]
        if asked.op == "sum" and len(names) == 1:
            asked = Plan(op="list", entity=names[0].column.rpartition(".")[0], filters=names, links=asked.links)
        q2 = Compiler(schema, asked).compile()
        _, rows2 = db.run(dsn, q2.sql, q2.params)
        kind2, parts2 = reply.build(schema, asked, q2, rows2)
        if kind2 == "answer":
            query, rows, kind, parts, plan = q2, rows2, kind2, parts2, asked
            if plan.op in ("lookup", "details"):
                parts = [reply.say("Our records mark this as closed or no longer offered. Its details on record: ")] + parts
            else:
                kind = reply.NONE
                parts = [reply.say("No, not at the moment. Our records mark it as no longer offered: ")] + [p for p in parts if p.get("text") != "Yes. "]
    if kind == reply.NONE or (kind == "handoff" and not rows):
        fact = instead(schema, plan)
        if fact:
            q2 = Compiler(schema, fact).compile()
            _, rows2 = db.run(dsn, q2.sql, q2.params)
            if rows2:
                query, rows, plan = q2, rows2, fact
                kind, parts = reply.build(schema, fact, q2, rows2)
                parts = [reply.say("Not according to our records. On record: ")] + parts
    text = reply.verify(parts, rows, plan, message)
    if kind == "handoff":
        text += " " + HANDOFF
    return Answer(kind, text, parts, plan, query.sql, query.params, [o.column.key if o.column else o.role for o in query.outs], [[db.show(v) for v in r] for r in rows[:50]])


def still_offered(schema, plan: Plan) -> Plan:
    """Leave out rows that an 'active' or 'discontinued' column marks as withdrawn, unless the customer asked about that column."""
    if plan.op in ("text", "difference") or plan.entity in schema._transaction:
        return plan
    keys = plan.asks + [f.column for f in plan.filters] + [plan.order_by or ""]
    near = [plan.entity] + [k.rpartition(".")[0] for k in keys]
    if any(t in schema._transaction for t in near):
        return plan
    out = plan.model_copy(deep=True)
    for t in dict.fromkeys(x for n in near if n in schema.tables for x in [n] + schema.parents(n)):
        for live in filter(None, [schema.tables[t].live] + schema.tables[t].also):
            if f"{t}.{live[0]}" in keys:
                continue
            flag = isinstance(live[1], bool)
            out.filters.append(Filter(column=f"{t}.{live[0]}", op="is" if flag else "in", values=[live[1]] if flag else list(live[1]), said=reply.DEFAULT))
            out.links.append(Link(said=reply.DEFAULT, role="condition", to=f"{t}.{live[0]} = {db.show(live[1]) if flag else ', '.join(live[1])}"))
    return out


def instead(schema, plan: Plan) -> Plan | None:
    """'Is the Beagle a large dog?' finds no row. Say what the record holds for that item rather than a bare no."""
    label = [f for f in plan.filters if f.op == "in" and len(f.values) == 1 and schema.tables[f.column.rpartition(".")[0]].label == f.column.rpartition(".")[2]]
    numbered = [f for f in plan.filters if f.op in ("in", "eq") and len(f.values) == 1 and schema.col(f.column).is_id]
    label = numbered or label
    said = [f for f in plan.filters if f.said != reply.DEFAULT]
    rest = [f for f in said if f.op in ("in", "is") and f not in label]
    if len(label) != 1 or not rest or len(label) + len(rest) != len(said) or plan.op not in ("list", "lookup", "sum"):
        return None
    home = label[0].column.rpartition(".")[0]
    if not numbered and any(f.column.rpartition(".")[0] in schema._transaction for f in rest):
        return None  # other people's orders are not an answer
    near = [f.column for f in rest if f.column.rpartition(".")[0] == home or home in schema.parents(f.column.rpartition(".")[0]) or f.column.rpartition(".")[0] in schema.parents(home)]
    tables = {k.rpartition(".")[0] for k in near}
    if len(near) != len(rest) or len(tables - {home}) > 1:
        return None
    return Plan(op="lookup", entity=home, asks=near, filters=label, links=plan.links, note=plan.note)


def single_item(schema, result: Answer) -> Filter | None:
    """If the reply was about exactly one named thing, 'it' in the next message means that thing."""
    names = {}
    for p in result.parts:
        t, _, c = p.get("source", "").rpartition(".")
        if t in schema.tables and schema.tables[t].label == c:
            names.setdefault(p["source"], set()).add(p["cell"])
    if names and all(len(v) == 1 for v in names.values()):
        k = next(iter(names))
        return Filter(column=k, op="in", values=list(names[k]), said=next(iter(names[k])))
    return None
