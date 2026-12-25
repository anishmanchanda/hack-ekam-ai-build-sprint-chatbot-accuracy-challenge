"""Turns a message into a typed plan without a model.

Every word must end up tied to an operation, a table, a column or a stored value, or be marked as small talk.
A word that fits nowhere goes to `missing`, and the engine then hands off instead of answering an easier question.
"""
import datetime as dt
import re
from dataclasses import dataclass
from itertools import combinations, product

from rapidfuzz.distance import DamerauLevenshtein

from .lexicon import (ACTION, COLORS, CONCEPTS, FILLER, GT, LT, MEANINGFUL, NOUN_GROUPS, NUM, PERMISSION, PERSON, SHORT, SMALLTALK, SUPERLATIVE, SYN,
                      UNIT_AFTER, VALUE_SYN, WORD_CONCEPTS, repair, stem, words)
from .plan import Filter, Link, Plan
from .profile import ATTRIBUTES, STAFF, Column, Schema

NOUNS = {}
for _g in NOUN_GROUPS:
    for _w in _g:
        NOUNS.setdefault(stem(_w), set()).update(stem(x) for x in _g)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
TRANSACTION = {"order", "booking", "appointment", "invoice", "payment", "sale", "transaction", "visit", "reservation", "purchase", "ticket", "rental", "shipment", "return", "loan"}
UNIT_WORDS = {"minute": "minutes", "min": "minutes", "hour": "hours", "day": "days", "week": "weeks", "month": "months", "year": "years", "percent": "%", "kg": "kg", "km": "km", "cm": "cm"}
STOCK_WORDS = {"stock", "left", "remaining", "bacha", "bache", "bachi", "available", "inventory", "availability", "vacant", "vacancy"}
PRONOUN = re.compile(r"\b(it|its|this|that|that one|this one|these|those|them|they|iska|iski|iske|uska|uski|uske|usme|isme|wahi|same)\b")
STARTER = re.compile(r"^(and|aur|or|also|then|ok and|what about|how about|what if|only)\b")
YESNO = re.compile(r"\b(do you|do u|have you|is there|are there|is it|got any|any|milega|milegi|milenge|available|hai kya|hai na|hai|stock)\b")
WHO = {"who", "kaun", "kisne"}
SOFT_TEXT = {"time", "timing", "long", "fee", "charge", "cost", "price", "policy", "rule", "term", "day", "allow", "allowed", "free", "option", "facility", "possible"}
TIMEY = {"opening", "closing", "start", "end", "time"}


@dataclass
class Tok:
    text: str
    stem: str
    link: Link | None = None


class Index:
    """Word -> stored values, built once per schema."""

    def __init__(self, s: Schema):
        self.word: dict[str, dict[str, set[int]]] = {}
        self.exact: dict[tuple, list[tuple[str, set[int]]]] = {}
        self.vocab: set[str] = set()
        for t in s.tables.values():
            self.vocab |= set(t.tokens)
            for c in t.columns.values():
                self.vocab |= set(c.tokens)
                if t.text_pair:
                    self.vocab |= {stem(w) for v in c.values for w in words(v)}
                if c.kind != "text" or c.long_text or t.person or c.private or t.text_pair:
                    continue
                exact = {}
                for i, v in enumerate(c.values):
                    parts = [v] + ([p for p in re.split(r"[,;/|]", v)] if re.search(r"[,;|]", v) else [])
                    for p in parts:
                        k = tuple(stem(w) for w in words(p) if w not in ("dr", "mr", "mrs", "ms"))
                        if k:
                            exact.setdefault(k, set()).add(i)
                    for w in words(v):
                        self.word.setdefault(stem(w), {}).setdefault(c.key, set()).add(i)
                        self.vocab.add(stem(w))
                for k, ids in exact.items():
                    self.exact.setdefault(k, []).append((c.key, ids))

    def lookup(self, w):
        """Columns whose values hold this word or an everyday synonym of it."""
        out = {}
        for x in {w} | VALUE_SYN.get(w, set()):
            for k, ids in self.word.get(x, {}).items():
                out.setdefault(k, set()).update(ids)
        return out


def index(s: Schema) -> Index:
    if not hasattr(s, "_index"):
        s._index = Index(s)
        s._transaction = set()
        for name, t in s.tables.items():
            if set(t.tokens) & TRANSACTION or any(s.tables[p].person for p, _, up in s.near[name] if up):
                s._transaction.add(name)
        grew = True
        while grew:
            more = {n for n in s.tables if n not in s._transaction and any(up and p in s._transaction for p, _, up in s.near[n])}
            s._transaction |= more
            grew = bool(more)
    return s._index


def close(a, b):
    """Same word in another form: charged / charge, membership / member."""
    return a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b[:-1]) or b.startswith(a[:-1]))) or a in VALUE_SYN.get(b, ())


class Reader:
    def __init__(self, schema: Schema, message: str, prev: Plan | None = None, today: dt.date | None = None):
        self.s, self.ix, self.prev = schema, index(schema), prev
        self.today = today or dt.date.today()
        self.dates = []
        raw = re.sub(r"(?i)₹|\brs\.?(?=\s*\d)", " rs ", message).replace("%", " percent ").lower()
        raw = re.sub(r"(\d+)\s*\+", r"at least \1 ", raw)
        raw = self._dates(raw)
        self.toks = []
        for w in words(raw):
            after_number = self.toks and self.toks[-1].text[:1].isdigit()
            if w in SHORT and stem(w) not in self.ix.vocab and not after_number:
                w = SHORT[w]
            fixed = repair(w, self.ix.vocab)
            self.toks.append(Tok(fixed or w, stem(fixed or w)))
        self.text = " ".join(t.text for t in self.toks)
        self.plan = Plan()
        self.hint: str | None = None  # table named by the customer
        self.other_table = self.stock_col = None
        self.asks_when = bool(re.search(r"\b(when|kab)\b", self.text))
        self.pending: list[tuple] = []  # comparisons waiting for a column

    # ---- small helpers
    def _dates(self, raw):
        def sub(m, make):
            try:
                self.dates.append(make(m))
                return f" dateq{'abcdef'[len(self.dates) - 1]} "  # one word that stands for a full date
            except (ValueError, IndexError):
                return m[0]
        year = lambda mo, d: self.today.year + (1 if (mo, d) < (self.today.month, self.today.day) and (self.today.month - mo) > 6 else 0)
        raw = re.sub(r"\b(\d{4})-(\d\d?)-(\d\d?)\b", lambda m: sub(m, lambda m: dt.date(int(m[1]), int(m[2]), int(m[3]))), raw)
        raw = re.sub(r"\b(\d\d?)[/-](\d\d?)[/-](\d{4})\b", lambda m: sub(m, lambda m: dt.date(int(m[3]), int(m[2]), int(m[1]))), raw)
        mon = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
        raw = re.sub(rf"\b(\d\d?)(?:st|nd|rd|th)?\s+(?:of\s+)?{mon}(?:\s+(\d{{4}}))?\b", lambda m: sub(m, lambda m: dt.date(int(m[3] or year(MONTHS.index(m[2]) + 1, int(m[1]))), MONTHS.index(m[2]) + 1, int(m[1]))), raw)
        raw = re.sub(rf"\b{mon}\s+(\d\d?)(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", lambda m: sub(m, lambda m: dt.date(int(m[3] or year(MONTHS.index(m[1]) + 1, int(m[2]))), MONTHS.index(m[1]) + 1, int(m[2]))), raw)
        return raw

    def free(self, i):
        return 0 <= i < len(self.toks) and self.toks[i].link is None

    def after(self, i):
        return self.toks[i + 1].text if i + 1 < len(self.toks) else ""

    def take(self, i, j, role, to=""):
        link = Link(said=" ".join(t.text for t in self.toks[i:j]), role=role, to=to)
        for t in self.toks[i:j]:
            t.link = link
        return link

    def find(self, pattern):
        """Regex over the still-unclaimed words. Yields (token start, token end, match)."""
        for m in re.finditer(rf"\b(?:{pattern})\b", self.text):
            i = self.text[:m.start() + len(m[0]) - len(m[0].lstrip())].count(" ")
            j = i + m[0].strip().count(" ") + 1
            if all(self.free(k) for k in range(i, j)):
                yield i, j, m

    def number(self, digits, mult):
        n = float(digits.replace(",", ""))
        n *= {"k": 1e3, "t": 1e3, "h": 1e3, "l": 1e5}.get((mult or " ")[0], 1)
        return int(n) if n == int(n) else n

    def tables_in_play(self):
        out = [self.hint] if self.hint else []
        out += [f.column.rpartition(".")[0] for f in self.plan.filters]
        if not out and self.prev and self.prev.entity:
            out.append(self.prev.entity)
            out += [f.column.rpartition(".")[0] for f in self.prev.filters]
        return out

    # ---- main
    def read(self) -> Plan:
        p = self.plan
        if not self.toks:
            p.op = "clarify"
            return p
        if SMALLTALK.match(self.text):
            p.op = "smalltalk"
            self.take(0, len(self.toks), "small talk")
            return self.done()
        if PERSON.search(self.text):
            return self.refuse("you asked for a person", "a person")
        if ACTION.search(self.text) and not PERMISSION.search(self.text):
            return self.refuse("this needs a person to do it", "an action on your behalf")
        counting = re.search(r"\b(?:how many|kitne|kitni|number of) (\w+)", self.text)
        state = any(self.s.col(c).table in self.s._transaction for t in self.toks for c, _ in self.ix.exact.get((t.stem,), []))
        mine = state and re.search(r"\b(?:my|mera|meri|mere) (?:\w+ )?(?:order|booking|appointment|reservation|visit|parcel)", self.text)  # 'is my order delivered'
        quoted = None if mine or counting and self.table_for(stem(counting[1])) else self.policy(strict=True)
        if quoted:
            return quoted
        self.nouns()
        self.operations()
        self.yes_no_columns()
        self.values()
        self.comparisons()
        self.columns()
        self.assemble()
        self.leftovers()
        self.scope()
        if p.missing:
            rescued = self.policy(strict=False) or self.description()
            if rescued:
                return rescued
        return self.done()

    def refuse(self, reason, what):
        self.plan.op, self.plan.reason = "handoff", reason
        self.take(0, len(self.toks), "operation", what)
        return self.done()

    def done(self):
        seen = []
        for t in self.toks:
            if t.link and not any(t.link is x for x in seen):
                seen.append(t.link)
        self.plan.links = seen
        return self.plan

    # ---- policies and FAQ rows
    def policy(self, strict):
        content = [t for i, t in enumerate(self.toks) if (t.text not in FILLER and t.stem not in FILLER) or t.text == "not" or (t.text == "check" and self.after(i) in ("in", "out"))]
        if not content:
            return None
        best = None
        for t in self.s.tables.values():
            if not t.text_pair:
                continue
            for topic, body in t.pairs:
                tw, bw = {stem(w) for w in words(topic)} - (FILLER - {"check"}), {stem(w) for w in words(body)}
                top = body_hits = 0
                extra = []
                for tok in content:
                    if any(close(tok.stem, w) for w in tw):
                        top += tok.stem not in ("policy", "rule", "term", "info")
                    elif any(close(tok.stem, w) for w in bw):
                        body_hits += 1
                    elif tok.stem in SOFT_TEXT and (re.search(r"\d|free|not|no ", body, re.I)):
                        pass
                    elif tok.stem in set(t.tokens) | {"policy", "rule", "term"}:
                        pass
                    else:
                        extra.append(tok)
                if not top and body_hits < 2:
                    continue
                whole = len(tw) >= 2 and all(any(close(x.stem, w) for x in content) for w in tw)
                if whole and len(extra) == 1 and not extra[0].text.isdigit() and not self.table_for(extra[0].stem):
                    pass  # the whole topic was named; the odd word is mentioned in the reply
                elif extra and (strict or not all(self.ix.lookup(x.stem) for x in extra)):
                    continue
                score = top * 2 + body_hits - 1.5 * len(extra) + top / (1 + len(tw))
                if best is None or score > best[0]:
                    best = (score, t, topic, extra)
        if not best or best[0] <= 0:
            return None
        _, t, topic, extra = best
        for x in self.toks:
            x.link = None
        for i, x in enumerate(self.toks):
            self.take(i, i + 1, "small talk" if x.text in FILLER else "text", "" if x.text in FILLER else f"{t.name}: {topic}")
        self.plan = Plan(op="text", entity=t.name, text_row=[t.name, topic], note=", ".join(x.text for x in extra))
        return self.done()

    def description(self):
        """'Is the Oslo sofa washable?' may be answered by that item's own long description."""
        labels = [f for f in self.plan.filters if f.op == "in" and self.is_label(f.column)]
        if len(labels) != 1 or len(labels[0].values) != 1 or not self.plan.missing:
            return None
        t = self.s.tables[labels[0].column.rpartition(".")[0]]
        for c in t.columns.values():
            if c.long_text and not c.private:
                want = [stem(w) for m in self.plan.missing for w in words(m)]
                have = c.by_label.get(labels[0].values[0], "")
                if have and all(any(close(w, stem(x)) for x in words(have)) for w in want):
                    self.plan.missing, self.plan.op, self.plan.asks, self.plan.entity = [], "lookup", [c.key], t.name
                    self.plan.order_by = None
                    for i, x in enumerate(self.toks):
                        if x.link and x.link.role == "missing":
                            x.link = Link(said=x.text, role="asked", to=c.key)
                    return self.done()
        return None

    def is_label(self, key):
        t, _, c = key.rpartition(".")
        return self.s.tables[t].label == c

    # ---- tables
    def catalog(self):
        """The table of things for sale: labelled, priced (itself or through a child table), not a record of past sales."""
        s, found = self.s, []
        for t in s.tables.values():
            if t.label and not t.text_pair and not t.person and t.name not in s._transaction:
                near = [t.name] + [n for n, _, up in s.near[t.name] if not up and n not in s._transaction]
                if any("price" in c.concepts and c.kind == "number" for n in near for c in s.tables[n].columns.values()):
                    found.append((len(s.near[t.name]), t.rows, t.name))
        return max(found)[2] if found else None

    def spelled_out(self, c):
        """A yes/no column such as home_service is only meant when all of its words are used, not just 'service'."""
        core = [x for x in c.tokens if x not in ("is", "has", "include", "included", "allowed", "available", "required", "require", "in", "flag", "ha")]
        return bool(core) and all(any(close(y.stem, stem(x)) for y in self.toks) for x in core)

    def table_for(self, w):
        best = None
        if w in ATTRIBUTES:
            return None
        for t in self.s.tables.values():
            if t.text_pair:
                continue
            sc = 3.2 if w == t.noun else (2.9 if t.name not in self.s._transaction else 2.0) if w in t.tokens else 2.6 if NOUNS.get(w, set()) & {t.noun} else 2.3 if NOUNS.get(w, set()) & set(t.tokens) else 0
            if sc:
                sc -= 0.05 * len(t.tokens) + 0.3 * (t.name in self.s._transaction and w not in t.tokens) + 0.2 * (t.label is None)
                if best is None or sc > best[0]:
                    best = (sc, t.name)
        if not best and w in ("product", "item", "article", "option", "thing", "model") and self.catalog():
            best = (2.6, self.catalog())
        return best

    def nouns(self):
        self.noun_at = {i: self.table_for(t.stem) for i, t in enumerate(self.toks)}
        hits = [(h[0], -i, h[1]) for i, h in self.noun_at.items() if h and not self.exact_value(i)
                and not (i and self.toks[i - 1].text.isdigit() and "capacity" in WORD_CONCEPTS.get(self.toks[i].stem, []))]  # 'for 4 guests' is a size
        if hits:
            self.hint = max(hits)[2]
        for i, t in enumerate(self.toks[:-1]):  # 'which cars do you have parts for' asks for cars
            if t.text in ("which", "what", "kaunsa", "kaunsi", "kaunse", "konsa", "konsi") and self.noun_at.get(i + 1) and not self.exact_value(i + 1):
                self.hint = self.noun_at[i + 1][1]
                break

    def exact_value(self, i):
        w = self.toks[i].stem
        return any((x,) in self.ix.exact for x in {w} | VALUE_SYN.get(w, set()))

    # ---- operations
    def operations(self):
        p = self.plan
        self.count = self.how_much = self.total = self.average = self.diff = self.per = self.details = False
        self.out_of_stock, self.sup = False, None
        for i, j, _ in self.find(r"difference(?: between)?|differ|farak|fark|how much (?:more|less|cheaper|costlier)(?: expensive)?(?: is)?|kitna (?:mehnga|sasta)"):
            self.diff = True
            self.take(i, j, "operation", "difference")
        for i, j, m in self.find(r"kitne (?:ka|ki|ke|me|mein|rupaye|paise)|kitna (?:ka|padega|lagega|hai|cost)|kitni (?:ki)|kya (?:rate|price|bhav)|how much(?: is| are| does| do| for| will| would)*"):
            self.how_much = True
            self.take(i, j, "operation", "how much")
        for i, j, _ in self.find(r"how many|kitne|kitni|kitna|(?<!phone )(?<!mobile )(?<!contact )(?<!order )number of|no of|count of|count"):
            self.count = True
            self.take(i, j, "operation", "count")
        for i, j, _ in self.find(r"(?:in |for )?(?:each|every|per|har)(?= \w)"):
            self.per = True
            self.take(i, j, "operation", "group")
            self.per_at = j
        for i, j, _ in self.find(r"out of stock|sold out|not in stock|not available|unavailable|khatam"):
            self.out_of_stock = True
            self.take(i, j, "condition", "stock = 0")
        for i, j, _ in self.find(r"what is included(?: in| with)?|what is in|whats in|what does|what included(?: in| with)?|whats included(?: in| with)?|kya kya (?:hai|milta hai|milega)"):
            self.details = True
            self.take(i, j, "operation", "details")
        for i, j, _ in self.find(r"tell me about|about|details?(?: of| about)?|ke baare(?: me| mein)?|more info(?:rmation)?|describe|features?"):
            self.details = True
            self.take(i, j, "operation", "details")
        # comparisons first, so that 'maximum 5000' is not read as 'the highest'
        for pat, op in ((rf"between {NUM}{UNIT_AFTER} (?:and|to|aur|se) {NUM}{UNIT_AFTER}", "between"), (rf"{NUM} (?:se|to) {NUM} (?:tak|ke beech|ke bich)", "between"),
                        (rf"{LT} {NUM}{UNIT_AFTER}", "lt"), (rf"{NUM}{UNIT_AFTER} (?:se kam|se niche|se sasta|ke andar|ke niche|ke neeche|tak|or less|or below|and below|max)", "lt"),
                        (rf"{GT} {NUM}{UNIT_AFTER}", "gt"), (rf"{NUM}{UNIT_AFTER} (?:se zyada|se jyada|se upar|ke upar|or more|or above|and above|and up|plus)", "gt")):
            for i, j, m in list(self.find(pat)):
                g = [x for x in m.groups()]
                after = self.toks[j].stem if self.free(j) else ""
                if after and not any((after,) == k for k in self.ix.exact) and any(
                        c.kind == "text" and re.search(rf"\d\s*{re.escape(after)}\b", v, re.I) for c in self.s.columns() for v in c.values[:200]):
                    link = self.take(i, j + 1, "missing", "a size kept as text cannot be compared")  # 'more than 128 gb' is not a price
                    p.missing.append(f'"{link.said}"')
                    continue
                strict = not re.search(r"at least|at most|up ?to|\bmax\b|maximum|\bmin\b|minimum|not more|no more|within|budget|tak|andar|or |and (?:above|below|up)|starting|from|plus", m[0])
                if op == "between":
                    nums = [self.number(g[0], g[1]), self.number(g[3] if len(g) > 4 else g[2], g[4] if len(g) > 4 else g[3])]
                    unit = g[2] if len(g) > 4 else None
                    self.pending.append((i, j, "between", sorted(nums), unit))
                else:
                    self.pending.append((i, j, op if strict else op + "e", [self.number(g[0], g[1])], g[2]))
                self.take(i, j, "condition", "")
        for i, j, m in self.find(r"(top|first) (\d+)"):
            p.limit = int(m[2])
            self.take(i, j, "operation", f"first {m[2]}")
            if m[1] == "top":
                self.sup = (i, j, "max", None)
        for pat, way, concept in SUPERLATIVE:
            for i, j, m in self.find(pat):
                if self.sup and self.sup[3] is None and concept:
                    self.sup = None
                if self.sup or (m[0] in ("next", "recent", "lamba") and concept is None):
                    continue
                self.sup = (i, j, way, concept)
                if i and self.toks[i - 1].text.isdigit() and self.free(i - 1):
                    p.limit = int(self.toks[i - 1].text)
                    i -= 1
                self.take(i, j, "operation", {"min": "lowest", "max": "highest", "next": "next upcoming"}[way])
        for i, j, _ in self.find(r"average|avg|mean|ausat"):
            self.average = True
            self.take(i, j, "operation", "average")
        for i, j, _ in self.find(r"total|sum|altogether|kul"):
            self.total = True
            self.take(i, j, "operation", "total")

    # ---- stored values
    def values(self):
        n, cands = len(self.toks), []
        skip = lambda t: t.text in FILLER or t.stem in FILLER
        dayparts = {"morning", "evening", "afternoon", "subah", "shaam"}
        for i in range(n):
            if not self.free(i):
                continue
            t = self.toks[i]
            for j in range(min(n, i + 7), i, -1):  # whole stored values
                if not all(self.free(k) for k in range(i, j)):
                    continue
                key = tuple(x.stem for x in self.toks[i:j])
                if j - i == 1 and skip(t) and t.text != "available" and not (key in self.ix.exact and not t.text in FILLER):
                    continue
                keys = {key} | ({(x,) for x in VALUE_SYN.get(t.stem, ())} if j - i == 1 else set())
                if t.stem in ("dr", "doctor") and j - i > 1:
                    keys.add(key[1:])
                for k in keys:
                    for col, ids in self.ix.exact.get(k, []):
                        if k[0].isdigit() and len(k) == 1 and len(k[0]) < 5 and not self.s.col(col).is_id:
                            continue
                        c = self.s.col(col)
                        if "status" in c.concepts and self.asks_when:
                            continue  # 'when will it be delivered' is about a date, not the status 'Delivered'
                        partly = not any(len(words(c.values[v])) <= len(k) + 1 for v in ids)  # one entry of a longer list
                        cands.append((i, j, 3 * (j - i) + (3 if j - i > 1 else 1) - 0.2 * (k != key) - 1.2 * partly + 0.2 * self.is_label(col), col, ids))
            if t.text in dayparts and any(c.kind == "time" for c in self.time_columns("start")) and not (i + 1 < n and self.ix.lookup(self.toks[i + 1].stem) and not self.noun_at.get(i + 1)):
                continue
            if skip(t) or t.text.isdigit() and not (i + 1 < n and self.free(i + 1)):
                continue
            for col, ids in self.ix.lookup(t.stem).items():  # part of a stored value
                c, j, cur = self.s.col(col), i + 1, set(ids)
                got = 1
                while j < n and self.free(j):
                    more = self.ix.lookup(self.toks[j].stem).get(col, set()) & cur
                    if not more:
                        break
                    cur, j, got = more, j + 1, got + (not skip(self.toks[j - 1]))
                    if j < n + 1:
                        ln = j - i
                        phrase = " ".join(x.stem for x in self.toks[i:j])  # 'bird cage' inside 'Bird Cage Deluxe'
                        run = got > 1 and self.is_label(col) and any(f" {phrase} " in f" {' '.join(stem(w) for w in words(c.values[v]))} " for v in cur)
                        cands.append((i, j, (2 if self.is_label(col) else 1.2) * got + (3 if run else 0), col, set(cur)))
                if t.text.isdigit() or c.is_id:
                    continue
                if self.noun_at.get(i) and self.noun_at[i][0] > 2.4 or (WORD_CONCEPTS.get(t.stem) and not self.is_label(col)):
                    continue
                cands.append((i, i + 1, 2 if self.is_label(col) else 1.2, col, set(ids)))
        play, goods = self.tables_in_play(), self.catalog()
        scored, whole = [], [(i, j, sc, col) for i, j, sc, col, _ in cands]
        for i, j, sc, col, ids in cands:
            tab = col.rpartition(".")[0]
            d = min((self.s.distance(p, tab) for p in play), default=0)
            if d >= 99:
                d = 6
            raw_sc = sc
            sc -= 0.45 * d + (0.8 if tab in self.s._transaction and tab not in play else 0) + 0.05 * (tab not in play) - 0.3 * (tab == goods and not self.hint)
            if tab == self.hint and self.is_label(col) and not any(x[0] == i and x[1] == j and x[3].startswith(tab + ".") and x[2] > raw_sc + 0.5 for x in whole):
                sc += 2.5  # 'yoga classes' means classes called yoga before anything else called yoga
            if any(set(self.toks[k].text for k in range(i, j)) & {"available"} for _ in (0,)) and j - i == 1 and tab not in play:
                continue
            scored.append((sc, j - i, i, j, col, ids))
        # Best set of non-overlapping links, by dynamic programming over positions.
        best = [(0.0, [])] * (n + 1)
        for e in range(1, n + 1):
            best[e] = best[e - 1]
            for c in scored:
                if c[3] == e and c[0] > 0 and best[c[2]][0] + c[0] > best[e][0] + 1e-9:
                    best[e] = (best[c[2]][0] + c[0], best[c[2]][1] + [c])
        for sc, _, i, j, col, ids in self.connected(best[n][1], scored):
            c = self.s.col(col)
            negated = i > 0 and self.toks[i - 1].text in ("not", "except", "without", "excluding") or i > 1 and self.toks[i - 2].text in ("other", "except", "not") and self.toks[i - 1].text in ("than", "in", "for", "the")
            vals = [c.values[k] for k in sorted(ids)]
            said = " ".join(t.text for t in self.toks[i:j])
            if negated:
                k = i - 1 if self.toks[i - 1].text in ("not", "except", "without", "excluding") else i - 2
                self.take(k, i, "condition", "not")
            self.add_filter(Filter(column=col, op="not_in" if negated else "in", values=vals, said=said))
            self.take(i, j, "condition", f"{col} = {', '.join(vals[:3])}{' ...' if len(vals) > 3 else ''}")
        for i, t in enumerate(self.toks):  # a colour the business does not stock is still a real condition
            if self.free(i) and (t.stem in COLORS or VALUE_SYN.get(t.stem, set()) & COLORS):
                cols = [c for c in self.s.columns() if "color" in c.concepts and c.kind == "text"]
                if cols:
                    name = t.stem if t.stem in COLORS else min(VALUE_SYN[t.stem] & COLORS)
                    self.add_filter(Filter(column=cols[0].key, op="in", values=[name.title()], said=t.text))
                    self.take(i, i + 1, "condition", f"{cols[0].key} = {name.title()} (not stored)")

    def connected(self, chosen, scored):
        """The same word can live in several tables. Prefer the reading whose tables can be joined to each other."""
        options = [sorted((c for c in scored if c[2:4] == x[2:4] and c[0] > -1), key=lambda c: -c[0])[:4] or [x] for x in chosen]
        if len(options) < 2 or len(options) > 5 or all(len(o) == 1 for o in options):
            return chosen
        def total(pick):
            tabs = [c[4].rpartition(".")[0] for c in pick]
            return sum(c[0] for c in pick) - sum(6 if (d := self.s.distance(a, b)) >= 99 else 0.45 * d for a, b in combinations(tabs, 2))
        best = max(product(*options), key=total)
        return best if total(best) > total(chosen) + 1e-9 else chosen

    def add_filter(self, f):
        for g in self.plan.filters:
            if g.column == f.column and g.op == f.op == "in":
                both = [v for v in g.values if v in f.values]
                self.groups = getattr(self, "groups", None) or [list(g.values)]
                self.groups.append(list(f.values))
                g.values = both or g.values + f.values
                g.said += " + " + f.said
                return
        self.plan.filters.append(f)

    # ---- numbers and dates
    def comparisons(self):
        p, n = self.plan, len(self.toks)
        for i, t in enumerate(self.toks):  # 'evening classes' is a time of day, unless the database stores the word itself
            part = {"morning": ("lt", ["12:00"]), "subah": ("lt", ["12:00"]), "afternoon": ("between", ["12:00", "16:59"]), "evening": ("gte", ["17:00"]), "shaam": ("gte", ["17:00"])}.get(t.text)
            if part and self.free(i):
                cols = [c for c in self.time_columns("start") if c.kind == "time"]
                if cols:
                    p.filters.append(Filter(column=cols[0].key, op=part[0], values=part[1], said=t.text))
                    self.take(i, i + 1, "condition", f"{cols[0].key} {part[0]} {' and '.join(part[1])}")
        for i, j, op, nums, unit in self.pending:
            col = None
            unit = stem(unit) if unit else None
            near = [k for k in (i - 1, i - 2, i - 3, j, j + 1) if self.free(k)]
            money = unit in ("rs", "rupee", "rupaye", "inr", "dollar", "usd")
            if unit in ("star",):
                col = self.pick("rating", number=True)
            elif unit and not money:
                col = self.pick(None, unit=UNIT_WORDS.get(unit, unit), number=True)
            if not col and not unit:
                for k in near:
                    concepts = [c for c in WORD_CONCEPTS.get(self.toks[k].stem, []) if c not in ("id", "stock", "date", "delivery")]
                    for con in concepts:
                        col = col or self.pick(con, number=True, word=self.toks[k].stem)
                    if col:
                        self.take(k, k + 1, "asked", col.key)
                        break
            if not col and (money or not unit):
                col = self.pick("price", number=True) or (self.pick("amount", number=True) if self.hint in self.s._transaction else None)
            said = " ".join(t.text for t in self.toks[i:j])
            if not col:
                self.take(i, j, "missing", said)
                p.missing.append(f"a value to compare with \"{said}\"")
                continue
            p.filters.append(Filter(column=col.key, op=op, values=nums, said=said))
            self.take(i, j, "condition", f"{col.key} {op} {' and '.join(map(str, nums))}")
        for i, t in enumerate(self.toks):
            if not self.free(i):
                continue
            if t.text in ("today", "tomorrow", "aaj", "kal") or t.text.startswith("dateq"):
                day = self.dates["abcdef".index(t.text[-1])] if t.text.startswith("dateq") else self.today + dt.timedelta(days=t.text in ("tomorrow", "kal"))
                before = self.toks[i - 1].text if i else ""
                op = "gt" if before in ("after", "since") else "lt" if before in ("before", "till", "until") else "eq"
                col = self.pick("date", dates=True)
                weekday = next((c for c in self.s.columns() if c.kind == "text" and c.values and all(re.match(r"(?i)(mon|tue|wed|thu|fri|sat|sun)", v) for v in c.values)
                                and (not self.hint or self.s.distance(self.hint, c.table) < 3)), None)
                if weekday and op == "eq" and (not col or col.table in self.s._transaction):
                    vals = [v for v in weekday.values if v.lower().startswith(f"{day:%a}".lower())]
                    p.filters.append(Filter(column=weekday.key, op="in", values=vals or [f"{day:%A}"], said=t.text))
                    self.take(i, i + 1, "condition", f"{weekday.key} = {day:%A}")
                elif col:
                    p.filters.append(Filter(column=col.key, op=op, values=[day.isoformat()], said=f"{day}"))
                    self.take(i - 1 if op != "eq" else i, i + 1, "condition", f"{col.key} {op} {day}")
                continue
            if not re.match(r"\d", t.text):
                continue
            num = self.number(t.text, None)
            nxt = self.toks[i + 1].stem if i + 1 < n else ""
            prevs = [self.toks[k] for k in range(max(0, i - 3), i)]
            if nxt in UNIT_WORDS and self.free(i + 1):
                col = self.pick(None, unit=UNIT_WORDS[nxt], number=True)
                if col:
                    p.filters.append(Filter(column=col.key, op="eq", values=[num], said=f"{t.text} {nxt}"))
                    self.take(i, i + 2, "condition", f"{col.key} = {num}")
                    continue
            if "capacity" in WORD_CONCEPTS.get(nxt, []) and self.free(i + 1):
                col = self.pick("capacity", number=True)
                if col:
                    p.filters.append(Filter(column=col.key, op="gte", values=[num], said=f"{t.text} {nxt}"))
                    self.take(i, i + 2, "condition", f"{col.key} >= {num}")
                    continue
            before = self.toks[i - 1] if i else None  # 'floor 2'
            if before and before.link is None and before.text not in FILLER and not (self.noun_at.get(i - 1) and self.noun_at[i - 1][0] > 3):
                col = self.pick(None, word=before.stem, number=True)
                if col and not col.is_id:
                    p.filters.append(Filter(column=col.key, op="eq", values=[num], said=f"{before.text} {t.text}"))
                    self.take(i - 1, i + 1, "condition", f"{col.key} = {num}")
                    continue
            tab = next((self.table_for(x.stem) for x in reversed(prevs) if self.table_for(x.stem)), None) or (self.table_for(nxt) if nxt else None)
            col = None
            if tab:
                col = next((c for c in self.s.tables[tab[1]].columns.values() if c.pk and c.kind == "number"), None)
            if not col and len(t.text) >= 3:
                ids = [c for c in self.s.columns() if c.pk and c.kind == "number" and c.low is not None and c.low <= num <= c.high and not self.s.tables[c.table].person]
                ids.sort(key=lambda c: c.table not in self.s._transaction)
                col = ids[0] if ids else None
            if col:
                p.filters.append(Filter(column=col.key, op="eq", values=[num], said=t.text))
                self.hint = self.hint or col.table
                self.take(i, i + 1, "condition", f"{col.key} = {num}")

    # ---- columns
    def pick(self, concept, *, word=None, number=False, dates=False, unit=None, after=None, text=False) -> Column | None:
        """The best column for an idea, close to the tables already in play."""
        play, best = self.tables_in_play(), None
        business = [t for t in play if t in self.s._transaction]
        for c in self.s.columns():
            t = self.s.tables[c.table]
            if t.text_pair or (number and c.kind != "number") or (dates and c.kind != "date"):
                continue
            if c.table in self.s._transaction and c.table not in play and not business:
                continue  # an old order line is not today's price
            if c.is_id and (number or concept not in ("id", "sku")) and word not in ("id", "code", "number", "sku", "ref", "reference"):
                continue
            if t.person and c.table not in play and not business:
                continue
            if unit:
                if c.unit != unit:
                    continue
                sc = 2.0
            elif word and word in c.tokens and (c.kind != "bool" or self.spelled_out(c)):
                sc = 3.0 + 0.8 * (after in c.tokens if after else 0) - 0.15 * len([x for x in c.tokens if x != word and x not in t.tokens])
                if concept == "price" and c.kind not in ("number",):
                    continue
            elif concept and (concept in c.concepts or (concept == "price" and business and "amount" in c.concepts)):
                own = {stem(w) for w in CONCEPTS[concept].split()}
                sc = 2.0 + 0.8 * (after in c.tokens if after else 0) + 0.3 * (c.tokens[-1] in own or c.tokens[0] in own) - 0.1 * len(c.tokens)
                if concept in ("price", "amount", "stock", "rating", "discount", "warranty", "duration", "capacity", "weight", "experience") and c.kind not in ("number",):
                    if concept not in ("warranty", "duration", "discount"):
                        continue
                    sc -= 0.4
                if concept in ("date",) and c.kind != "date" and not (c.kind == "text" and set(c.tokens) & {"day", "weekday"}):
                    continue
                if concept in TIMEY and c.kind not in ("time", "date", "text"):
                    continue
                if concept == "duration" and c.kind == "number" and not c.unit and not set(c.tokens) & {"duration", "length"}:
                    continue
                if concept == "price" and set(c.tokens) & {"discount", "tax"}:
                    continue
                if concept == "price" and "delivery" in c.tokens and "delivery" not in [x.stem for x in self.toks]:
                    sc -= 0.6
            else:
                continue
            d = min((self.s.distance(x, c.table) for x in play), default=0)
            if d >= 99:
                continue
            sc -= 0.5 * d
            if best is None or sc > best[0] + 1e-9:
                best = (sc, c)
        return best[1] if best else None

    def yes_no_columns(self):
        """'fasting required' names a yes/no column in full, so it is not the test called 'Fasting Blood Sugar'."""
        self.flags = []
        for i in range(len(self.toks) - 1):
            for c in self.s.columns():
                if c.kind == "bool" and self.free(i) and self.free(i + 1) and self.toks[i].text not in FILLER and {self.toks[i].stem, self.toks[i + 1].stem} <= set(c.tokens):
                    self.plan.filters.append(Filter(column=c.key, op="is", values=[True], said=f"{self.toks[i].text} {self.toks[i + 1].text}"))
                    self.flags.append(c)
                    self.take(i, i + 2, "condition", f"{c.key} = yes")

    def columns(self):
        self.asked: list[Column] = []
        self.soft_stock = False
        for i, t in enumerate(self.toks):
            if not self.free(i):
                continue
            nxt = self.toks[i + 1].stem if self.free(i + 1) else None
            boolean = self.boolean(i)
            if boolean:
                c, j = boolean
                neg = i > 0 and self.toks[i - 1].text in ("not", "without", "no", "non") and self.free(i - 1)
                self.plan.filters.append(Filter(column=c.key, op="is", values=[not neg], said=" ".join(x.text for x in self.toks[i:j])))
                self.flags.append(c)
                self.take(i - neg, j, "condition", f"{c.key} = {'no' if neg else 'yes'}")
                continue
            if self.count and i and self.toks[i - 1].link and self.toks[i - 1].link.to == "count" and (t.stem in UNIT_WORDS or t.text in ("din", "mahine", "ghante", "hafte", "saal")):
                unit = UNIT_WORDS.get(t.stem) or {"din": "days", "mahine": "months", "ghante": "hours", "hafte": "weeks", "saal": "years"}[t.text]
                col = self.pick(None, unit=unit, number=True)  # 'how many days' asks for a length of time, not a row count
                if col:
                    self.count = False
                    self.asked.append(col)
                    self.take(i, i + 1, "asked", col.key)
                    continue
            if t.stem == "offer" and i and self.toks[i - 1].text in ("you", "u", "they", "we") and self.after(i) not in ("", "on", "for", "in"):
                self.take(i, i + 1, "small talk")  # 'do you offer ...' is a verb; 'any offers on ...' asks for a discount
                continue
            if t.stem in STOCK_WORDS:
                col = self.pick("stock", number=True)
                if col or t.text != "available":
                    self.soft_stock = True
                    if col:
                        self.stock_col = col
                        self.take(i, i + 1, "asked", col.key)
                    else:
                        self.lack(i, "stock levels")
                continue
            table = self.noun_at.get(i)
            direct = [c for c in self.s.columns() if t.stem in c.tokens and (c.kind != "bool" or self.spelled_out(c)) and not (table and table[0] > 2.5 and c.table == table[1] and c.tokens != [t.stem])]
            if table and (table[0] > 2.5 or not WORD_CONCEPTS.get(t.stem)) and not (direct and nxt and any(nxt in c.tokens for c in direct)):
                if not (table[0] < 3.1 and direct and self.pick(None, word=t.stem)):
                    self.take(i, i + 1, "table", table[1])
                    if table[1] != self.hint and self.s.tables[table[1]].label:
                        self.other_table = table[1]
                    continue
            if t.text in FILLER and t.text not in ("offer", "offers", "name", "number", "open", "company") or t.text in ("on", "where", "when", "kab", "kahan", "kaha"):
                continue
            col = None
            if t.stem in ("time", "timing", "hour", "open", "opening", "close", "closing", "samay", "schedule", "khulta", "khula", "opens", "closes", "khulega", "khulti", "shuru", "start"):
                got = self.time_columns(t.stem)
                if got:
                    self.asked += [c for c in got if c not in self.asked]
                    self.take(i, i + 1, "asked", ", ".join(c.key for c in got))
                    continue
            if t.stem == "number" and not self.count:  # a shop's number is its phone number
                phone = self.pick("phone")
                if phone and not phone.private and (not self.hint or self.s.distance(self.hint, phone.table) < 2):
                    self.asked.append(phone)
                    self.take(i, i + 1, "asked", phone.key)
                    continue
            if t.stem in ("size", "value", "period", "level", "range") and self.asked and i and self.toks[i - 1].link and self.toks[i - 1].link.role == "asked":
                self.take(i, i + 1, "asked", self.asked[-1].key)  # 'screen size' and a column called screen_inches
                continue
            if direct:
                col = self.pick(None, word=t.stem, after=nxt)
            for con in WORD_CONCEPTS.get(t.stem, []) if not col else []:
                col = col or self.pick(con, after=nxt)
            if col:
                j = i + 2 if nxt and nxt in col.tokens and nxt != t.stem else i + 1
                self.take(i, j, "asked", col.key)
                if col not in self.asked:
                    self.asked.append(col)

    def lack(self, i, name):
        self.take(i, i + 1, "missing", name)
        self.plan.missing.append(name)

    def boolean(self, i):
        t = self.toks[i]
        if t.text in FILLER or len(t.text) < 3:
            return None
        play = self.tables_in_play()
        for c in self.s.columns():
            yes_no = c.kind == "bool" or (c.kind == "text" and c.values and {v.lower() for v in c.values} <= {"yes", "no", "y", "n", "true", "false"})
            core = [x for x in c.tokens if x not in ("is", "has", "include", "included", "allowed", "available", "required", "require", "in", "flag", "ha")]
            if not yes_no or not core or not any(close(t.stem, stem(x)) for x in core):
                continue
            if not self.spelled_out(c):
                continue
            if play and min(self.s.distance(p, c.table) for p in play) > 3:
                continue
            j = i + 1
            while self.free(j) and any(close(self.toks[j].stem, stem(x)) for x in c.tokens):
                j += 1
            return c, j
        return None

    def time_columns(self, w):
        play = self.tables_in_play()
        want = {"open": {"opening"}, "opening": {"opening"}, "close": {"closing"}, "closing": {"closing"}, "start": {"start"}, "shuru": {"start"},
                "opens": {"opening"}, "khulta": {"opening"}, "khulega": {"opening"}, "khula": {"opening"}, "khulti": {"opening"}, "closes": {"closing"}}.get(w, {"opening", "closing", "start", "end"})
        best = {}
        for c in self.s.columns():
            if (c.kind in ("time", "date") or (c.kind == "text" and c.values and all(re.match(r"(?i)\d\d?:\d\d|closed", v) for v in c.values))) and c.concepts & want:
                if self.s.tables[c.table].text_pair or (c.table in self.s._transaction and c.table not in play):
                    continue
                d = min((self.s.distance(p, c.table) for p in play), default=0)
                if d < 4:
                    best.setdefault((d, c.table), []).append(c)
        return best[min(best)] if best else []

    # ---- put it together
    def assemble(self):
        p, s = self.plan, self.s
        texts = {t.text for t in self.toks}
        stock = self.stock_col
        value_tables = [f.column.rpartition(".")[0] for f in p.filters if f.op in ("in", "not_in")]
        if texts & WHO and not self.hint and not self.asked:
            near = sorted((s.distance(v, t.name), t.name) for t in s.tables.values() if set(t.tokens) & STAFF for v in value_tables[:1])
            if near and near[0][0] < 99:
                self.hint = near[0][1]
            else:
                self.need(WHO, "who does that")
        # question words that ask for a kind of fact
        if not self.asked:
            state = next((c for c in s.tables[self.hint].columns.values() if "status" in c.concepts), None) if self.hint in s._transaction else None
            if texts & {"where", "kahan", "kaha"} and state:  # 'where is my order' asks how far it has got
                self.asked.append(state)
                self.mark(("where", "kahan", "kaha"), "asked", state.key)
            elif texts & {"where", "kahan", "kaha"}:
                col = [c for c in (self.pick("address"), self.pick("city")) if c and c.table not in s._transaction]
                col = [c for c in dict.fromkeys(c.key for c in col)]
                if col:
                    self.asked += [s.col(k) for k in col]
                    self.mark(("where", "kahan", "kaha"), "asked", ", ".join(col))
                else:
                    self.need(("where", "kahan", "kaha"), "a location")
            elif texts & {"when", "kab"} and not (self.sup and self.sup[3] == "date"):
                got = [c for c in [self.pick("date", dates=True)] if c] or self.time_columns("time")
                got = got or [c for c in [self.pick("date")] if c]
                if got:
                    self.asked += got
                    self.mark(("when", "kab"), "asked", ", ".join(c.key for c in got))
                else:
                    self.need(("when", "kab"), "a date or time")
            elif re.search(r"\bhow long\b|kitna time|kitne din|\bhow (many|much) time\b", self.text) or (self.count and texts & {"din", "days"}):
                col = self.pick("duration", number=True)
                if col:
                    self.asked.append(col)
                    self.mark(("how", "long", "time", "din", "days", "count"), "asked", col.key)
                    self.count = False
                else:
                    self.need(("long", "time", "din", "days"), "how long it takes")
        numeric = [c for c in self.asked if c.kind == "number"]
        if self.how_much and not numeric and not stock and not self.diff:
            col = self.pick("price", number=True)
            if col:
                self.asked.insert(0, col)
            else:
                p.missing.append("a price")
                self.relabel("how much", "missing", "a price")
        if self.how_much and stock and not self.asked:
            self.count = True
        # superlatives
        order = None
        if self.sup and not self.diff:
            i, j, way, concept = self.sup
            other = self.other_table
            if concept:
                if concept == "date":
                    order = self.pick("date", dates=True)
                    if self.hint and (not order or order.table != self.hint) and way != "next":  # 'newest book' may only have a year
                        order = next((c for c in s.tables[self.hint].columns.values() if c.kind == "number" and "year" in c.tokens and "experience" not in c.tokens), order)
                    if not order and self.asked:
                        order = next((c for c in self.asked if c.kind == "date"), None)
                else:
                    order = self.pick(concept, number=True)
                if concept == "price" and not order and self.hint in s._transaction:
                    order = self.pick("amount", number=True)
                if not order:
                    p.missing.append({"price": "a price"}.get(concept, f"a {concept}"))
                    self.relabel_at(i, "missing", concept)
            elif numeric:
                order = numeric[0]
            elif stock:
                named = next((c for c in self.asked if c.kind == "text" and c is not stock), None)
                order = None if named or (self.hint and self.hint != stock.table) else stock
                if not order:
                    p.op, p.group_by, p.asks, p.entity = "sum", named.key if named else self.hint, [stock.key], stock.table
                    p.order_by, p.descending = stock.key, way == "max"
                    return
            elif self.hint and any(c.kind == "text" for c in self.asked):  # 'which brand has the most products'
                p.op, p.group_by, p.entity = "count", next(c.key for c in self.asked if c.kind == "text"), self.hint
                p.descending, p.order_by = way == "max", "count"
                return
            elif other and self.hint and other != self.hint:
                hint, child = self.hint, other
                if (len(s.tables[hint].columns) and hint in s.parents(child)) or child in s.parents(hint):
                    if hint not in s.parents(child):
                        hint, child = child, hint
                    p.op, p.group_by, p.entity, p.descending, p.order_by = "count", hint, child, way == "max", "count"
                    return
            else:
                col = self.pick("price", number=True) if texts & {"price", "cost"} else None
                if not col and any(t.stem in ("biggest", "largest", "smallest") for t in self.toks[i:j]):
                    col = self.pick("size", number=True) or self.pick("capacity", number=True)
                order = col
                if not order:
                    p.missing.append(f"what \"{' '.join(t.text for t in self.toks[i:j])}\" refers to")
                    self.relabel_at(i, "missing", "unclear")
            if order:
                p.order_by, p.descending = order.key, way == "max"
                if way == "next":
                    p.filters.append(Filter(column=order.key, op="gte", values=[self.today.isoformat()], said="upcoming"))
                if order not in self.asked:
                    self.asked.append(order)
        # which table are we talking about
        asked_tables = [c.table for c in self.asked]
        entity = self.hint or (asked_tables[0] if asked_tables else None)
        if not entity and value_tables:
            labelled = [t for t in value_tables if s.tables[t].label and t not in s._transaction]
            entity = labelled[0] if labelled else value_tables[0]
        if entity and value_tables and not self.hint and not asked_tables:
            entity = self.items_table(entity)
        if not entity and stock:
            entity = stock.table
        p.entity = entity
        p.asks = [c.key for c in self.asked]
        if self.diff:
            p.op = "difference"
            if not numeric:
                col = self.pick("price", number=True)
                p.asks = [col.key] if col else []
                if not col:
                    p.missing.append("a price")
            labels = [f for f in p.filters if self.is_label(f.column) or len(f.values) > 1]
            if not labels:
                p.missing.append("which two items to compare")
            return
        if self.average and (numeric or self.pick("price", number=True)):
            p.op, p.asks = "avg", [(numeric or [self.pick("price", number=True)])[0].key]
            return
        if self.per and (self.hint or entity) and (self.count or stock or not numeric) and any(c.kind == "text" for c in self.asked):
            p.op, p.group_by, p.asks, p.entity, p.limit = "count", next(c.key for c in self.asked if c.kind == "text"), [], self.hint or entity, 20
            if stock:
                p.op, p.asks, p.entity = "sum", [stock.key], stock.table
            return
        if self.per and self.hint:
            grp = self.noun_at.get(getattr(self, "per_at", -1))
            grp_table = grp[1] if grp else None
            if grp_table and self.total and numeric and not stock and grp_table in s.parents(numeric[0].table):
                p.op, p.group_by, p.asks, p.entity, p.limit = "sum", grp_table, [numeric[0].key], numeric[0].table, 20
                return
            if grp_table and (self.count or stock):
                child = self.other_table if self.hint == grp_table else self.hint
                child = child or self.hint
                if stock and grp_table in s.parents(stock.table):
                    p.op, p.group_by, p.asks, p.entity, p.limit = "sum", grp_table, [stock.key], stock.table, 20
                elif grp_table in s.parents(child):
                    p.op, p.group_by, p.entity, p.limit = "count", grp_table, child, 20
                else:
                    p.missing.append("a way to group that")
                return
        if self.out_of_stock:
            col = stock or self.pick("stock", number=True)
            near = [t for t in value_tables if col and t != entity and t in s.parents(col.table)] or any(col and t == col.table for t in value_tables)
            if not col or not entity or (col.table != entity and not near):
                p.missing.append("stock levels for that")
            else:
                p.filters.append(Filter(column=col.key, op="eq", values=[0], said="out of stock"))
                p.op = "list"
            return
        if p.order_by:
            p.op = "rank"
            if stock:
                p.filters.append(Filter(column=stock.key, op="gt", values=[0], said="in stock"))
            return
        if (self.count or self.total) and stock:
            p.op, p.asks, p.entity = "sum", [stock.key], stock.table
            return
        if self.total and numeric:
            exact = [c for c in numeric if "total" in c.tokens] or numeric
            p.op, p.asks = ("lookup" if any(f.op == "eq" and s.col(f.column).is_id for f in p.filters) else "sum"), [exact[0].key]
            return
        if self.count or self.total:
            if numeric and not (self.noun_before_value()):
                p.op = "lookup"
                return
            if entity:
                p.op, p.asks = "count", []
                return
            p.missing.append("what to count")
            return
        if stock:
            showing = self.asked or texts & {"which", "show", "list", "kaunsa", "kaunse", "kon", "konsa", "where", "kahan"}
            if showing and (self.asked or self.hint):
                p.filters.append(Filter(column=stock.key, op="gt", values=[0], said="in stock"))
            else:
                p.op, p.asks, p.entity = "sum", [stock.key], stock.table
                return
        if self.asked:
            p.op = "lookup"
        elif self.details and any(self.is_label(f.column) for f in p.filters):
            p.op = "details"
        elif p.filters or self.hint:
            p.op = "list"
            self.flag_question()
            col = next((c for c in s.columns() if entity and c.kind == "number" and "stock" in c.concepts and c.table not in s._transaction and not c.is_id
                        and (c.table == entity or entity in s.parents(c.table))), None)
            if col and value_tables and YESNO.search(self.text) and not self.flags:
                p.op, p.asks, p.entity, p.group_by = "sum", [col.key], col.table, entity
                p.limit, p.note = 8, "availability"
        else:
            p.op = "clarify"

    def scope(self):
        """Ask back when nothing was named, and never list other people's orders to someone who gave no number."""
        p, s = self.plan, self.s
        by_id = any(s.col(f.column).is_id for f in p.filters)
        touched = [p.entity] + [k.rpartition(".")[0] for k in p.asks + ([p.order_by] if p.order_by and "." in p.order_by else [])]
        touched += [f.column.rpartition(".")[0] for f in p.filters]
        private = next((t for t in touched if t in s._transaction), None)
        if private and p.op in ("list", "lookup", "rank", "details", "difference") and not by_id:
            p.op, p.reason = "clarify", s.tables[private].noun
        elif p.op == "lookup" and not p.filters and not self.hint:
            p.op = "clarify"

    def flag_question(self):
        """'Is the Lake View Suite with a balcony?' - report the yes/no cell for one named item instead of filtering by it."""
        named = [f for f in self.plan.filters if f.op == "in" and self.is_label(f.column)]
        if named and self.flags and self.flags[0].table == named[0].column.rpartition(".")[0]:
            keys = {c.key for c in self.flags}
            self.plan.filters = [f for f in self.plan.filters if f.column not in keys]
            self.plan.asks, self.plan.op = sorted(keys), "lookup"

    def items_table(self, t):
        """'Do you have sofas?' names a category, but the customer means the products inside it."""
        s = self.s
        kids = [n for n, _, up in s.near[t] if not up and s.tables[n].label and n not in s._transaction and not s.tables[n].person]
        priced = [k for k in kids if any("price" in c.concepts for c in s.tables[k].columns.values())]
        own = any("price" in c.concepts for c in s.tables[t].columns.values())
        return t if own else (priced or [t])[0]

    def noun_before_value(self):
        return any(t.link and t.link.role == "table" and i and self.toks[i - 1].link and self.toks[i - 1].link.to == "count" for i, t in enumerate(self.toks))

    def mark(self, texts, role, to):
        for i, t in enumerate(self.toks):
            if t.text in texts and self.free(i):
                self.take(i, i + 1, role, to)

    def need(self, texts, what):
        self.mark(texts, "missing", what)
        self.plan.missing.append(what)

    def relabel(self, to, role, new):
        for t in self.toks:
            if t.link and t.link.to == to:
                t.link.role, t.link.to = role, new

    def relabel_at(self, i, role, to):
        self.toks[i].link.role, self.toks[i].link.to = role, to

    def leftovers(self):
        spans = {f.column.rpartition(".")[0] for f in self.plan.filters} | {self.plan.entity}
        priced = {w for k in self.plan.asks if self.s.col(k) for w in self.s.col(k).tokens}
        for i, t in enumerate(self.toks):  # 'rent per day' restates a column called daily_rate
            if self.free(i) and i and self.toks[i - 1].text == "per" and {t.stem, {"day": "daily", "month": "monthly", "week": "weekly", "night": "nightly", "year": "annual"}.get(t.stem)} & priced:
                self.take(i, i + 1, "asked", "the price is " + t.text)
        for i, t in enumerate(self.toks):  # 'fits' only says that two tables are linked, which the join already expresses
            if self.free(i) and t.stem in ("fit", "compatible", "suitable") and len(spans) > 1:
                self.take(i, i + 1, "operation", "linked records")
        for i, t in enumerate(self.toks):
            if not self.free(i):
                continue
            if t.text in FILLER and not (t.text in MEANINGFUL and t.text in ("not", "without", "except", "other", "over", "under", "cheaper") and not self.harmless(i)):
                self.take(i, i + 1, "small talk")
            elif self.completes(t):
                self.take(i, i + 1, "condition", "typo in a stored name")
            else:
                j = i + 1
                while self.free(j) and self.toks[j].text not in FILLER:
                    j += 1
                said = " ".join(str(self.dates["abcdef".index(x.text[-1])]) if x.text.startswith("dateq") else x.text for x in self.toks[i:j])
                self.take(i, j, "missing", "nothing in the data matches this")
                self.plan.missing.append(f'"{said}"')

    def completes(self, t):
        """'havelock scuba weak': a real word, but one letter away from the only missing word of a stored name."""
        said = {x.stem for x in self.toks}
        for f in self.plan.filters:
            for v in f.values if f.op == "in" and self.is_label(f.column) else []:
                left = [w for w in words(v) if stem(w) not in said and w not in FILLER]
                if len(left) == 1 and len(words(v)) >= 3 and len(left[0]) >= 4 and DamerauLevenshtein.distance(left[0], t.text) == 1:
                    f.values, f.said = [v], f"{f.said} {t.text}"
                    return True
        return False

    def harmless(self, i):
        return self.toks[i].text == "not" and i > 0 and self.toks[i - 1].text == "or"


def merge(schema: Schema, prev: Plan, new: Plan, message: str, last_item: Filter | None) -> Plan | None:
    """Apply a follow-up to the previous plan: changed conditions replace old ones on the same column, the rest is kept."""
    text = " ".join(words(message))
    pronoun = PRONOUN.search(text)
    label = lambda k: schema.tables[k.rpartition(".")[0]].label == k.rpartition(".")[2]
    named = any(f.op == "in" and label(f.column) and f.column.rpartition(".")[0] == prev.entity for f in new.filters)
    real_op = new.op in ("rank", "count", "avg", "difference", "text") or (new.op == "sum" and new.note != "availability") or bool(new.asks and new.note != "availability")
    short = len([w for w in text.split() if w not in FILLER]) <= 3
    table_named = any(k.role == "table" for k in new.links)
    if new.op in ("smalltalk", "handoff", "text"):
        return None
    if not (STARTER.match(text) or (pronoun and not named) or (short and not table_named and (not new.filters or not real_op) and (new.filters or new.asks))):
        return None
    if real_op and named and not STARTER.match(text):
        return None
    out = new.model_copy(deep=True)
    if out.op == "clarify" and out.asks:
        out.op = "lookup"
    old = [f.model_copy(deep=True) for f in prev.filters]
    use_item = last_item and (pronoun or (real_op and prev.op == "rank" and new.op in ("lookup", "sum"))) and not named
    if use_item:
        old = [f for f in old if f.column != last_item.column and f.op in ("in", "is") and f.said != "in stock"] + [last_item]
    for f in new.filters:
        t = f.column.rpartition(".")[0]
        old = [o for o in old if o.column != f.column and not (label(f.column) and o.op == "in" and (label(o.column) and schema.path(t, o.column.rpartition(".")[0]) and
               o.column.rpartition(".")[0] in schema.parents(t) + [t] and not _place(schema, o.column))) and not (label(o.column) and o.op == "in" and o.column.rpartition(".")[0] != t
               and t in schema.parents(o.column.rpartition(".")[0]) and not _place(schema, f.column) and not use_item)]
    out.filters = old + new.filters
    if not real_op and not (use_item and new.op == "sum"):
        out.op, out.asks, out.order_by, out.descending, out.limit = prev.op, prev.asks, prev.order_by, prev.descending, prev.limit
        out.group_by, out.entity, out.note = prev.group_by, prev.entity, prev.note
        if new.op == "sum" and prev.op in ("list", "details"):
            out.op, out.asks, out.entity, out.group_by, out.note, out.limit = new.op, new.asks, new.entity, new.group_by, new.note, new.limit
    elif out.op == "lookup" and not out.asks:
        out.asks = prev.asks
    if out.entity is None or out.op == "count" and new.op != "count":
        out.entity = prev.entity
    out.links = new.links + [Link(said="(earlier message)", role="condition", to=f"{f.column} = {', '.join(map(str, f.values[:3]))}") for f in old]
    out.missing = [m for m in new.missing if m != "what to count"]
    return out


def _place(schema, key):
    c = schema.col(key)
    return bool({"store", "branch", "city", "area", "warehouse", "location"} & (set(c.tokens) | set(schema.tables[c.table].tokens)))
