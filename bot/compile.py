"""Typed plan -> one read-only SELECT. All values are bound parameters; all names come from the learned schema."""
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from .plan import Filter, Plan
from .profile import Column, Schema, q


class CannotCompile(Exception):
    """The plan asks for something the database's joins cannot express. The message is shown to the customer."""


@dataclass
class Out:
    role: str  # label, detail, ask, total, count, difference
    column: Column | None
    title: str = ""


@dataclass
class Query:
    sql: str
    params: list
    outs: list


OPS = {"eq": "=", "lt": "<", "lte": "<=", "gt": ">", "gte": ">="}


class Compiler:
    def __init__(self, schema: Schema, plan: Plan):
        self.s, self.p = schema, plan
        self.params: list = []

    def expr(self, c: Column, alias: str) -> str:
        e = f"{alias}.{q(c.name)}"
        if c.storage == "text_number":
            e = f"replace(substring({e}, '-?[0-9][0-9,]*(?:[.][0-9]+)?'), ',', '')::numeric"  # 'Rs. 1,250' is 1250, not .1250
        if c.scale:
            return f"round(({e})::numeric * {c.scale}, 2)"
        if c.storage == "text_time":
            return f"nullif(trim({e}), '')::time"
        if c.storage == "int_bool":
            return f"({e} = 1)"
        if c.storage == "bit_bool":
            return f"({e} = B'1')"
        if c.storage == "text_bool":
            return f"(lower(trim({e})) = ANY(ARRAY['yes','y','true','t']))"
        if c.kind == "date" and c.storage != "native":
            return f"to_date({e}, '{c.storage}')"
        return e

    def source(self, table, alias):
        t = self.s.tables[table]
        return f"{q(t.schema)}.{q(t.name)} AS {alias}"

    def on(self, edge, ca, pa):
        cast = "::text" if edge.cast else ""
        return " AND ".join(f"{ca}.{q(a)}{cast} = {pa}.{q(b)}{cast}" for a, b in zip(edge.child_cols, edge.parent_cols))

    def condition(self, f: Filter, alias: str) -> str:
        c = self.s.col(f.column)
        e = self.expr(c, alias)
        if f.op == "is" and c.kind == "date":  # deleted_at
            return f"{alias}.{q(c.name)} IS {'NOT ' if f.values[0] else ''}NULL"
        if f.op == "is":
            return f"{e} IS {'TRUE' if f.values[0] else 'FALSE'}"
        if c.kind == "date" and c.storage == "native" and "timestamp" in c.pgtype:
            e = f"{e}::date"
        if f.op in ("in", "not_in"):
            self.params.append([str(v) for v in f.values])
            return f"({e}::text = ANY(%s))" if f.op == "in" else f"({e} IS NULL OR NOT ({e}::text = ANY(%s)))"
        cast = {"date": "::date", "number": "::numeric", "time": "::time"}.get(c.kind, "")
        vals = [str(v) for v in f.values]
        self.params += vals
        return f"{e} BETWEEN %s{cast} AND %s{cast}" if f.op == "between" else f"{e} {OPS[f.op]} %s{cast}"

    def body(self, anchor: str, need: list[str], filters: list[Filter]) -> tuple[dict, str]:
        """FROM and WHERE for one anchor table. Parents are joined; anything that could repeat an anchor row
        goes into EXISTS, so a count or total can never be inflated by a join."""
        alias, joins, where = {anchor: "t0"}, [], []
        up = set(self.s.parents(anchor)) | {anchor}

        def join_to(table):
            step = self.s.path(anchor, table)
            if step is None or not all(u for *_, u in step[1]):
                return False
            for a, b, e, _ in step[1]:
                if b not in alias:
                    alias[b] = f"t{len(alias)}"
                    joins.append(f"LEFT JOIN {self.source(b, alias[b])} ON {self.on(e, alias[a], alias[b])}")
            return True

        for t in need:
            if t not in alias and not (t in up and join_to(t)):
                raise CannotCompile("how those two things are connected")
        outside: dict[str, list] = {}
        for f in filters:
            t = f.column.rpartition(".")[0]
            if t in alias or (t in up and join_to(t)):
                where.append(self.condition(f, alias[t]))
                continue
            step = self.s.path(anchor, t)
            if step is None:
                raise CannotCompile(f'how "{f.said}" is connected to the rest of the question')
            k = next(i for i, (*_, u) in enumerate(step[1]) if not u)
            outside.setdefault((step[1][k][0], step[1][k][1]), []).append((f, step[1], k))
        for (base, first), group in outside.items():
            if base not in alias:
                join_to(base)
            inner, sub_joins, conds, link = {first: f"s{len(where)}_0"}, [], [], None
            for f, path, k in group:
                link = self.on(path[k][2], inner[first], alias[base])
                for a, b, e, u in path[k + 1:]:
                    if b not in inner:
                        inner[b] = f"s{len(where)}_{len(inner)}"
                        sub_joins.append(f"JOIN {self.source(b, inner[b])} ON " + (self.on(e, inner[a], inner[b]) if u else self.on(e, inner[b], inner[a])))
                conds.append(self.condition(f, inner[f.column.rpartition(".")[0]]))
            # Passing through a stock table means "sold there", so only count rows that have stock.
            for t, al in inner.items():
                col = next((c for c in self.s.tables[t].columns.values() if c.kind == "number" and "stock" in c.concepts and not c.is_id), None)
                if col and t != self.p.entity and len(inner) > 1 and not any(f.column == col.key for f, *_ in group) and self.p.op in ("list", "lookup", "rank") and t not in getattr(self.s, "_transaction", ()):
                    conds.append(f"{self.expr(col, al)} > 0")
                    self.p.note = "in stock"
            neg = ""
            where.append(f"{neg}EXISTS (SELECT 1 FROM {self.source(first, inner[first])} {' '.join(sub_joins)} WHERE {link} AND {' AND '.join(conds)})")
        sql = f"FROM {self.source(anchor, 't0')} {' '.join(joins)}" + (f" WHERE {' AND '.join(where)}" if where else "")
        return alias, sql

    def group(self) -> Column:
        """A group is a table ('each branch') or a text column ('each brand')."""
        g = self.p.group_by
        return self.labels(g)[0].column if g in self.s.tables else self.s.col(g)

    def labels(self, anchor: str) -> list[Out]:
        """How to name a row: its own label, or the labels of its parents plus its own short text columns."""
        t = self.s.tables[anchor]
        ids = [c for c in t.columns.values() if c.pk]
        if t.label and anchor not in getattr(self.s, "_transaction", ()):
            return [Out("label", t.columns[t.label])]
        if anchor in getattr(self.s, "_transaction", ()):
            return [Out("label", c) for c in ids[:1]]
        out = []
        for p in self.s.parents(anchor):
            pt = self.s.tables[p]
            direct = any(n == p and up for n, _, up in self.s.near[anchor])
            if pt.label and not pt.person and (direct or not out):
                out.append(Out("label", pt.columns[pt.label]))
        out += [Out("detail" if out else "label", c) for c in t.columns.values() if c.kind == "text" and not c.long_text and not c.is_id and not c.private and c.values
                and not all(v[:1].isdigit() for v in c.values)][:3]
        return out[:4] or [Out("label", c) for c in ids[:1]]

    def compile(self) -> Query:
        p, s = self.p, self.s
        asks = [s.col(a) for a in p.asks]
        if any(a is None or a.private for a in asks):
            raise CannotCompile("private contact details")
        if p.op == "text":
            t = s.tables[p.text_row[0]]
            topic, text = (t.columns[x] for x in t.text_pair)
            return self.finish(f"SELECT t0.{q(topic.name)}, t0.{q(text.name)} FROM {self.source(t.name if t.name in s.tables else p.text_row[0], 't0')} WHERE t0.{q(topic.name)}::text = %s",
                               [p.text_row[1]], [Out("label", topic), Out("ask", text)])
        if p.op == "count":
            g = self.group() if p.group_by else None
            alias, body = self.body(p.entity, [g.table] if g else [], p.filters)
            if g:
                need = f"{alias[g.table]}.{q(g.name)}"
                way = "DESC" if p.descending or not p.order_by else "ASC"
                inner = f"SELECT {need} AS g, count(*) AS n, rank() OVER (ORDER BY count(*) {way}) AS r {body} GROUP BY 1"
                return self.finish(f"SELECT g, n FROM ({inner}) x WHERE r <= %s AND g IS NOT NULL ORDER BY n {way}, g LIMIT 50", self.params + [p.limit], [Out("label", g), Out("count", None)])
            return self.finish(f"SELECT count(*) {body}", self.params, [Out("count", None)])
        if p.op in ("sum", "avg"):
            col, anchor = asks[0], asks[0].table
            g = self.group() if p.group_by else None
            group = g.table if g else None
            if not group and p.op == "sum":  # break a total down by named item when there are only a few
                group = next((t for t in [anchor] + s.parents(anchor) if s.tables[t].label and not s.tables[t].person and any(f.column.rpartition(".")[0] == t for f in p.filters)
                              and s.col(f"{t}.{s.tables[t].label}").key in [f.column for f in p.filters]), None)
            alias, body = self.body(anchor, [group] if group and group != anchor else [], p.filters)
            e = self.expr(col, "t0")
            if p.op == "avg":
                return self.finish(f"SELECT round(avg({e})::numeric, 2), count({e}) {body}", self.params, [Out("avg", col), Out("rows", None)])
            if group:
                g = g or self.labels(group)[0].column
                gx = f"{alias[group]}.{q(g.name)}"
                way = "ASC" if p.order_by and not p.descending else "DESC"
                top = f"WHERE r <= {int(p.limit)}" if p.order_by else ""
                inner = f"SELECT {gx} AS g, sum({e}) AS n, sum(sum({e})) OVER () AS total, rank() OVER (ORDER BY sum({e}) {way}) AS r {body} GROUP BY 1"
                return self.finish(f"SELECT g, n, total FROM ({inner}) x {top} ORDER BY n {way}, g LIMIT 50", self.params, [Out("label", g), Out("sum", col), Out("total", col)])
            return self.finish(f"SELECT sum({e}), count({e}) {body}", self.params, [Out("total", col), Out("rows", None)])
        # rows: lookup, list, rank, details, difference
        anchor = p.entity
        if asks:
            anchor = next((a.table for a in asks if all(b.table == a.table or b.table in s.parents(a.table) for b in asks)), None)
            if anchor is None:
                raise CannotCompile("how those two facts are connected")
            if p.entity and p.entity != anchor and anchor in s.parents(p.entity) and p.op in ("lookup", "rank") and any(f.column.rpartition(".")[0] == p.entity and s.col(f.column).is_id for f in p.filters):
                anchor = p.entity
        elif anchor is None:
            raise CannotCompile("what you are asking about")
        t = s.tables[anchor]
        if t.person and p.op != "count":
            raise CannotCompile("personal details of other customers")
        outs = self.labels(anchor)
        if p.op == "difference":  # show what is being compared, and nothing that splits it further
            varied = [f.column for f in p.filters if f.op == "in" and len(f.values) > 1]
            outs = [o for o in outs if o.role == "label"]
            outs += [Out("detail", s.col(k)) for k in varied if k not in {o.column.key for o in outs} and (k.rpartition(".")[0] == anchor or k.rpartition(".")[0] in s.parents(anchor))]
        shown = {o.column.key for o in outs}
        extra = asks
        if p.op == "details":
            extra = [c for c in t.columns.values() if not c.is_id and not c.private and c.key not in shown]
        if p.op == "list" and not asks:
            pick = [c for c in t.columns.values() if c.kind == "number" and "price" in c.concepts and not c.is_id and not c.private][:1]
            if anchor in getattr(s, "_transaction", ()):
                pick = [c for c in t.columns.values() if not c.is_id and not c.private and c.kind != "bool"][:4]
            elif not pick and not t.label:
                pick = [c for c in t.columns.values() if c.kind in ("time", "date")][:2]
            extra = pick
        if p.op in ("list", "rank") and t.on_sale and anchor not in getattr(s, "_transaction", ()) and t.on_sale[0] not in [c.name for c in extra] and not any(f.column == f"{anchor}.{t.on_sale[0]}" for f in p.filters):
            extra = extra + [t.columns[t.on_sale[0]]]  # say so when an item that fits cannot be had now
        outs = [o for o in outs if o.role == "label" or o.column.key not in {c.key for c in extra}] + [Out("ask", c) for c in extra if c.key not in {o.column.key for o in outs if o.role == "label"}]
        if p.times > 1 and p.op == "lookup":  # three of them cost three times the stored price
            outs += [Out("times", o.column, str(p.times)) for o in outs if o.role == "ask" and o.column.kind == "number" and "price" in o.column.concepts]
        alias, body = self.body(anchor, [o.column.table for o in outs], p.filters)
        cols = [f"{self.expr(o.column, alias[o.column.table])}{f' * {int(p.times)}' if o.role == 'times' else ''} AS c{i}" for i, o in enumerate(outs)]
        names = ", ".join(f"c{i}" for i in range(len(outs)))
        if p.op == "rank":
            oc = s.col(p.order_by)
            oa = alias.get(oc.table)
            if oa is None:
                raise CannotCompile("how to order that")
            e, way = self.expr(oc, oa), "DESC" if p.descending else "ASC"
            body += (" AND " if " WHERE " in body else " WHERE ") + f"{e} IS NOT NULL"
            inner = f"SELECT {', '.join(cols)}, {'dense_rank' if p.position > 1 else 'rank'}() OVER (ORDER BY {e} {way}) AS r {body}"
            if p.position > 1:  # 'second cheapest'
                return self.finish(f"SELECT DISTINCT {names}, r FROM ({inner}) x WHERE r = %s ORDER BY r, {names} LIMIT 50", self.params + [p.position], outs)
            return self.finish(f"SELECT DISTINCT {names}, r FROM ({inner}) x WHERE r <= %s ORDER BY r, {names} LIMIT 50", self.params + [p.limit], outs)
        if p.op == "difference":
            i = next(k for k, o in enumerate(outs) if o.role == "ask")
            return self.finish(f"SELECT {names}, max(c{i}) OVER () - min(c{i}) OVER () AS diff FROM (SELECT DISTINCT {', '.join(cols)} {body}) x ORDER BY c{i} DESC LIMIT 50", self.params, outs + [Out("difference", asks[0])])
        return self.finish(f"SELECT {names}, count(*) OVER () AS n FROM (SELECT DISTINCT {', '.join(cols)} {body}) x ORDER BY {names} LIMIT 200", self.params, outs + [Out("rows", None)])

    def finish(self, sql, params, outs):
        check(sql, self.s)
        return Query(sql, params, outs)


def check(sql: str, schema: Schema):
    """A second pair of eyes on our own compiler: one SELECT, known tables, no data-changing nodes."""
    trees = sqlglot.parse(sql.replace("%s", "NULL"), read="postgres")
    if len(trees) != 1 or not isinstance(trees[0], exp.Select):
        raise CannotCompile("that question")
    if any(trees[0].find(x) for x in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Command)):
        raise CannotCompile("that question")
    known = {(t.schema, t.name) for t in schema.tables.values()}
    for t in trees[0].find_all(exp.Table):
        if (t.db, t.name) not in known:
            raise CannotCompile("that question")
