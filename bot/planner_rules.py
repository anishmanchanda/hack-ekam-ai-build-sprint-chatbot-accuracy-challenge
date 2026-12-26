"""Turns a message into a typed plan without a model.

Every word must end up tied to an operation, a table, a column or a stored value, or be marked as small talk.
A word that fits nowhere goes to `missing`, and the engine then hands off instead of answering an easier question.
"""
import datetime as dt
import re
from dataclasses import dataclass
from itertools import combinations, product

from rapidfuzz.distance import DamerauLevenshtein
from wordfreq import zipf_frequency

from .lexicon import (ACTION, COLORS, CONCEPTS, CONTEXT, FILLER, GT, LT, MEANINGFUL, NOUN_GROUPS, NUM, PERMISSION, PERSON, QUALIFIERS, SERVICE_OF, SHORT, SMALLTALK, SUPERLATIVE, SYN,
                      UNIT_AFTER, VALUE_SYN, WORD_CONCEPTS, numerals, repair, root, stem, words)
from .plan import Filter, Link, Plan
from .profile import ATTRIBUTES, AUX, PEOPLE, PLACES, RECORDS, STAFF, Column, Schema, records

NOUNS = {}
for _g in NOUN_GROUPS:
    for _w in _g:
        NOUNS.setdefault(stem(_w), set()).update(stem(x) for x in _g)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
TRANSACTION = RECORDS
UNIT_WORDS = {"minute": "minutes", "min": "minutes", "hour": "hours", "day": "days", "week": "weeks", "month": "months", "year": "years", "percent": "%", "kg": "kg", "km": "km", "cm": "cm", "hr": "hours", "ghante": "hours", "din": "days",
              "kilo": "kg", "kilogram": "kg", "g": "g", "gm": "g", "gram": "g", "ml": "ml", "litre": "litres", "liter": "litres", "ltr": "litres", "mm": "mm", "inch": "inches", "inche": "inches", "feet": "ft", "foot": "ft", "ft": "ft", "gb": "gb", "tb": "tb", "l": "litres"}
FAMILIES = [{"g": 1, "kg": 1000}, {"ml": 1, "litres": 1000}, {"months": 1, "years": 12}, {"gb": 1, "tb": 1024}, {"mm": 1, "cm": 10, "inches": 25.4, "ft": 304.8}, {"minutes": 1, "hours": 60, "days": 1440, "weeks": 10080}]
EXACT_FAMILIES = 4  # 'a 1 kg cake' is a 1000 g cake, but '1 day' is not a promise of exactly 24 hours
NEGATORS = {"not", "without", "no", "non", "bina"}
HOLDS = {"have", "has", "allow", "need", "include", "offer", "require", "provide", "accept"}
NEGATED_AFTER = {"nahi", "nahin", "nhi"}
STOCK_WORDS = {"stock", "left", "remaining", "bacha", "bache", "bachi", "available", "inventory", "availability", "vacant", "vacancy"}
PRONOUN = re.compile(r"\b(it|its|this|that|that one|this one|these|those|them|they|iska|iski|iske|uska|uski|uske|usme|isme|wahi|same)\b")
STARTER = re.compile(r"^(and|aur|or|also|then|ok and|what about|how about|what if|only)\b")
YESNO = re.compile(r"\b(do you|do u|have you|is there|are there|is it|got any|any|milega|milegi|milenge|available|hai kya|hai na|hai|stock)\b")
WHO = {"who", "kaun", "kisne"}
ORIGIN, TARGET = {"origin", "source", "from", "boarding"}, {"destination", "to", "drop", "target"}
KIND_OF = {"dog": "pet", "cat": "pet", "puppy": "pet", "kitten": "pet"}  # used for policies only
SOFT_TEXT = {"after", "before", "once", "later", "carry", "bring", "time", "timing", "long", "fee", "charge", "cost", "price", "policy", "rule", "term", "day", "allow", "allowed", "free", "option", "facility", "possible", "pay", "accept", "accepted"}
USE = set("borrow pick collect join attend eat drink stay visit learn study watch read ride drive enroll enrol avail reach choose spend expect".split())
ANYTHING = {"place", "product", "item", "article", "option", "thing", "model"}
PACKS = {"piece", "pc", "pcs", "bottle", "packet", "pack", "box", "unit", "nos", "plate", "copy", "ticket", "strip"}
PERIOD = {"day": "daily", "month": "monthly", "week": "weekly", "night": "nightly", "year": "annual", "hour": "hourly"}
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
                        ws = words(numerals(p.lower()))  # 'Two Year Course' is read as '2 year course', as the message is
                        k = tuple(stem(w) for n, w in enumerate(ws) if w not in ("dr", "mr", "mrs", "ms") or n + 1 < len(ws) and ws[n + 1].isdigit())  # keep the MR of MR-504
                        if k:
                            exact.setdefault(k, set()).add(i)
                    for w in words(numerals(v.lower())):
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
            # A priced list with unique names is what the business offers, even when each row points at a person such as a landlord.
            offer = t.label and t.columns[t.label].unique and any(c.kind == "number" and not c.is_id and "price" in c.concepts for c in t.columns.values())
            timed = any(c.kind == "date" or "status" in c.concepts for c in t.columns.values())
            named = (t.record or set(t.tokens) & TRANSACTION) and not (offer and not timed and not any(s.tables[p].person for p, _, up in s.near[name] if up))  # ticket_classes is a price list
            if named or not offer and any(s.tables[p].person for p, _, up in s.near[name] if up):
                s._transaction.add(name)
        grew = True
        while grew:
            more = {n for n in s.tables if n not in s._transaction and any(up and p in s._transaction for p, _, up in s.near[n])}
            s._transaction |= more
            grew = bool(more)
        s._transaction &= records(s)  # a shop or its stock is not private because it names a manager
    return s._index


def close(a, b):
    """Same word in another form: charged / charge, membership / member."""
    return a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b[:-1]) or b.startswith(a[:-1]) or root(a) == root(b))) or a in VALUE_SYN.get(b, ())


class Reader:
    def __init__(self, schema: Schema, message: str, prev: Plan | None = None, today: dt.date | None = None):
        self.s, self.ix, self.prev = schema, index(schema), prev
        self.today = today or dt.date.today()
        self.dates, self.context, self.ranges = [], [], []
        raw = re.sub(r"(?i)₹|\brs\.?(?=\s*\d)", " rs ", message).replace("%", " percent ").lower()
        raw = re.sub(r"\bkitne baje\b", "what time", raw)
        # Who it is for is not a condition on the data, unless the data speaks of it ('kids').
        raw = CONTEXT.sub(lambda m: m[0] if any(stem(w) in self.ix.vocab for w in words(m[0]) if w not in FILLER) else self.context.append(m[0].strip()) or " ", raw)
        if "seater" in self.ix.vocab:
            raw = re.sub(r"\bseats? (\d+)\b", r"\1 seater", raw)
        if re.search(r"\b(open|khula|khuli|khule|khulta|khulti)\b", raw) and any(c.concepts & {"closing"} for c in schema.columns()):
            raw = re.sub(r"\b(?:(?:till|until|upto|up to) (?:what time|when)|kab tak|(?:what time|kitne baje) tak)\b", "closing time", raw)
        if re.search(r"\d{3}", raw):
            raw = re.sub(r"\bwhere(?:'?s| is| has)? (?:my |the )?(parcel|package|packet|consignment|shipment|order|courier|delivery|refund|claim)\b", r"status of my \1", raw)
        if re.search(r"\d{3}", raw):  # 'my order 1005 hasn't arrived yet'
            raw = re.sub(r"\b(?:has ?n[o']?t|have ?n[o']?t|did ?n[o']?t|is not|not|abhi tak nahi|nahi) (?:been |yet )?(?:arrived?|reached|delivered|come|received?|aaya|aayi|mila|pahuncha)(?: yet| abhi tak)?(?: hai)?", " status ", raw)
        near = r"\b(?:around|approx(?:imately)?|about|roughly|close to|near|lagbhag|kareeb|karib) (?:rs\.? *|₹ *|inr )?(\d[\d,]*(?:\.\d+)?) *(k|lakh)?\b(?! *(?:min|hour|hr|day|week|month|year|km|kg|g))"
        raw = re.sub(near, lambda m: "between {} and {}".format(*(f"{round(self.number(m[1], m[2]) * x, 2):g}" if self.number(m[1], m[2]) < 1e5 else str(int(self.number(m[1], m[2]) * x)) for x in (0.8, 1.2))), raw)
        raw = re.sub(r"(\d+)\s*\+", r"at least \1 ", raw)
        raw = self._dates(numerals(raw))
        raw = self._ranges(raw)
        prices = [c for c in schema.columns() if c.kind == "number" and "price" in c.concepts and c.table not in schema._transaction]
        if not (prices and all({"rent", "rental"} & set(c.tokens) for c in prices)):
            raw = re.sub(r"\bfor sale\b", " ", raw)
        if "home" not in self.ix.vocab:
            raw = re.sub(r"\b(?:home|ghar) (?:pe |par )?(deliver\w*)", r"\1", raw)
        self.toks = []
        held = {x for t in schema.tables.values() for c in t.columns.values() for x in c.tokens}
        for w in words(raw):
            if stem(w) in KIND_OF and stem(w) not in self.ix.vocab and KIND_OF[stem(w)] in held:
                w = KIND_OF[stem(w)]  # 'safe for cats' and a column called pet_safe
            if w == "bhk" and "bedroom" in held:
                w = "bedroom"
            if w.endswith("y") and stem(w) not in self.ix.vocab and len(w) > 4:  # 'is it spicy' asks about spice_level
                w = next((x for x in (w[:-1] + "e", w[:-1]) if x in held), w)
            if len(w) > 3 and stem(w) not in self.ix.vocab and w + "ing" in held and w + "ing" not in RECORDS:  # 'how often do I water it' and a column called watering
                w += "ing"
            after_number = self.toks and self.toks[-1].text[:1].isdigit()
            if w in SHORT and stem(w) not in self.ix.vocab and not after_number:
                w = SHORT[w]
            if len(w) > 5 and stem(w) not in self.ix.vocab and w not in FILLER and stem(w) not in WORD_CONCEPTS and stem(w) not in NOUNS and w not in SERVICE_OF:
                kin = [v for v in self.ix.vocab if len(v) > 3 and v[:4] == w[:4] and root(v) == root(w)]  # 'decoration' for a stored 'Decor'
                w = min(kin, key=len) if kin else w
            fixed = repair(w, self.ix.vocab)
            if fixed and stem(fixed) not in self.ix.vocab and self.toks and self.toks[-1].text in ("to", "in", "at", "from", "near", "of", "any", "have", "sell"):
                fixed = None  # 'deliver to Thane': an unknown name is not a misspelt small word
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

    def _ranges(self, raw):
        """'In January', 'this week' and 'next month' as first and last day."""
        day, one = self.today, dt.timedelta(days=1)
        first = lambda y, m: dt.date(y + (m - 1) // 12, (m - 1) % 12 + 1, 1)
        def put(a, b):
            self.ranges.append((a, b))
            return f" rangeq{'abcdef'[len(self.ranges) - 1]} "
        def month(m):
            k = MONTHS.index(m[1][:3]) + 1
            y = day.year + (k < day.month)
            return put(first(y, k), first(y, k + 1) - one)
        raw = re.sub(r"\b(?:in |for |during |of )?(january|february|march|april|june|july|august|september|october|november|december)\b", month, raw, count=2)
        raw = re.sub(r"\b(?:in|during|for) (jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)\b", month, raw, count=2)
        monday = day - dt.timedelta(days=day.weekday())
        for pat, a, b in ((r"this week|is hafte", day, monday + 6 * one), (r"next week|agle hafte", monday + 7 * one, monday + 13 * one), (r"this month|is mahine", day, first(day.year, day.month + 1) - one),
                          (r"next month|agle mahine", first(day.year, day.month + 1), first(day.year, day.month + 2) - one), (r"this weekend", monday + 5 * one, monday + 6 * one)):
            raw = re.sub(rf"\b(?:{pat})\b", lambda m: put(a, b), raw)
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
        quoted = None if mine or self.about_flag() or counting and self.table_for(stem(counting[1])) else self.policy(strict=True)
        if quoted:
            return quoted
        self.nouns()
        self.services()
        self.operations()
        self.yes_no_columns()
        self.ages()
        self.values()
        tabs = {f.column.rpartition(".")[0] for f in self.plan.filters}
        if self.hint and tabs and all(self.s.distance(self.hint, t) >= 99 for t in tabs) and not any(h and h[1] == self.hint and self.toks[i].stem not in ANYTHING for i, h in self.noun_at.items()):
            self.hint = None  # 'decor options': a word like 'options' does not choose the table
            self.noun_at = {i: None if h and self.toks[i].stem in ANYTHING else h for i, h in self.noun_at.items()}
            for i, t in enumerate(self.toks):
                if self.free(i) and t.stem in ANYTHING:
                    self.take(i, i + 1, "small talk")
        self.many()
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
        self.plan.links = seen + [Link(said=x, role="small talk") for x in self.context]
        return self.plan

    def about_flag(self):
        """'Which medicines need a prescription' reads the yes/no column of each medicine, not the general rule on prescriptions."""
        for i, t in enumerate(self.toks):
            hit = self.boolean(i)
            if hit and hit[0].table not in self.s._transaction:
                label = self.s.tables[hit[0].table].label
                named = any(f"{hit[0].table}.{label}" in self.ix.lookup(x.stem) for k, x in enumerate(self.toks) if not i <= k < hit[1] and x.text not in FILLER and not self.table_for(x.stem))
                if named or PRONOUN.search(self.text) or re.search(r"\b(which|kaun\w*|kon\w*|list|show|how many|kitn[ei])\b", self.text) and any((self.table_for(x.stem) or (0, ""))[1] == hit[0].table for x in self.toks):
                    return True
        return False

    # ---- policies and FAQ rows
    def policy(self, strict):
        content = [t for i, t in enumerate(self.toks) if (t.text not in FILLER and t.stem not in FILLER) or t.text == "not" or (t.text == "name" and self.after(i) == "on") or (t.text == "check" and self.after(i) in ("in", "out"))]
        if not content:
            return None
        n = len(self.toks)
        label_named = any(self.is_label(c) for i in range(n) for j in range(i + 2, min(n, i + 6) + 1) for c, _ in self.ix.exact.get(tuple(t.stem for t in self.toks[i:j]), []))
        blocked, goods = False, self.catalog()
        best, bringing = None, re.search(r"\b(allow|allowed|carry|bring|take|come|stay|travel|enter)\b", self.text)
        for t in self.s.tables.values():
            if not t.text_pair:
                continue
            for topic, body in t.pairs:
                tw, bw = {stem(w) for w in words(topic)} - (FILLER - {"check"}), {stem(w) for w in words(body)}
                top = body_hits = 0
                extra = []
                for tok in content:
                    if any(close(tok.stem, w) or KIND_OF.get(tok.stem) == w and bringing for w in tw):
                        top += tok.stem not in ("policy", "rule", "term", "info")
                    elif any(close(tok.stem, w) for w in bw):
                        body_hits += 1
                    elif tok.stem == "night" and re.search(r"\d\s*[ap]m\b", body, re.I):
                        pass
                    elif tok.stem == "discount" and re.search(r"(percent|%) off", body, re.I):
                        pass
                    elif tok.stem in SOFT_TEXT and (re.search(r"\d|free|not|no ", body, re.I)):
                        pass
                    elif tok.stem in set(t.tokens) | ANYTHING | {"policy", "rule", "term"} or goods and tok.stem == self.s.tables[goods].noun and not re.search(r"\b(which|kaun\w*|kon\w*|how many|kitn\w+|list|show)\b", self.text):
                        pass  # 'how do I return a product'
                    else:
                        extra.append(tok)
                if not top and body_hits < 2:
                    continue
                if not top and any(self.stored_value(tok) for tok in content):
                    continue  # 'vaccination price' is about the stored category, not a boarding rule that asks for vaccination papers
                if not top and label_named:
                    continue  # 'day pass timings' is about the Day Pass, not about a rule that happens to mention it
                if not self.speaks_to(topic, body):
                    blocked = blocked or bool(top and not extra)
                    continue
                if any(_place(self.s, k) for x in extra for k in self.ix.lookup(x.stem)):
                    continue  # a general delivery rule does not say whether this city is served
                whole = len(tw) >= 2 and all(any(close(x.stem, w) for x in content) for w in tw)
                if whole and len(extra) == 1 and not extra[0].text.isdigit() and not self.table_for(extra[0].stem):
                    pass  # the whole topic was named; the odd word is mentioned in the reply
                elif extra and (strict or not all(self.ix.lookup(x.stem) for x in extra)):
                    continue
                score = top * 2 + body_hits - 1.5 * len(extra) + top / (1 + len(tw))
                if best is None or score > best[0]:
                    best = (score, t, topic, extra, top)
        if not best or best[0] <= 0 or blocked and not best[4]:  # the delivery rule gives no time, so a returns rule that mentions delivery days may not stand in
            return None
        _, t, topic, extra, _ = best
        for x in self.toks:
            x.link = None
        for i, x in enumerate(self.toks):
            self.take(i, i + 1, "small talk" if x.text in FILLER else "text", "" if x.text in FILLER else f"{t.name}: {topic}")
        self.plan = Plan(op="text", entity=t.name, text_row=[t.name, topic], note=", ".join(x.text for x in extra))
        return self.done()

    def stored_value(self, tok):
        """The word on its own is a value of an ordinary table, such as a category."""
        return any(not self.s.tables[c.rpartition(".")[0]].text_pair for c, _ in self.ix.exact.get((tok.stem,), []))

    def speaks_to(self, topic, body):
        """A policy only answers 'how much' if it mentions money, and 'how long' or 'when' if it mentions time."""
        both = f"{topic} {body}".lower()
        if (re.search(r"\bhow much\b(?! time)|\bkitne (ka|ki|ke|rupaye|paise)\b|\b(price|cost|costs|fee|fees|charge|charges|rate|kitna lagega)\b", self.text)
                and not re.search(r"\b(free|fees?|charge[sd]?|cost|costs|price|pay|paid|rs|inr|rupees?|percent|refund(ed)?)\b|₹|%|\b\d{2,}\b(?!:|\s*(-|to )?\s*\d*\s*(minutes?|hours?|days?|weeks?|months?|years?|am|pm|km|kg)\b)", both)):
            return False
        if (re.search(r"\bhow (long|soon|many days)\b|\bhow much time\b|\bkitne (din|time|ghante)\b|\bkitna time\b|\b(when|kab|timings?)\b", self.text)
                and not re.search(r"\b(minutes?|hours?|days?|weeks?|months?|years?|am|pm|midnight|noon|before|after|same day|daily|(mon|tues|wednes|thurs|fri|satur|sun)days?)\b|\d:\d\d", both)):
            return False
        return True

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
        core = [x for x in c.tokens if x not in AUX]
        said = [x for x in core if any(close(y.stem, stem(x)) for y in self.toks)]
        return bool(core) and (len(said) == len(core) or any(zipf_frequency(x, "en") < 3.8 for x in said))  # 'dolby' alone names dolby_sound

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
        if not best and w in STAFF | {"specialist", "expert"}:  # 'skin specialist' where the table is called vets
            people = [t.name for t in self.s.tables.values() if set(t.tokens) & STAFF and t.label and t.name not in self.s._transaction]
            if len(people) == 1:
                best = (2.4, people[0])
        if not best:  # 'which screens have dolby' where most halls are called 'Screen n' and nothing in that table is for sale
            for t in self.s.tables.values():
                c = t.columns[t.label] if t.label else None
                hits = self.ix.word.get(w, {}).get(c.key, ()) if c else ()
                if len(hits) >= 2 and 2 * len(hits) >= len(c.values) and not t.person and t.name not in self.s._transaction and not any("price" in x.concepts for x in t.columns.values()):
                    best = (2.55, t.name)
        if not best and w in ANYTHING and self.catalog():
            best = (2.6, self.catalog())
        return best

    def nouns(self):
        self.noun_at = {i: self.table_for(t.stem) for i, t in enumerate(self.toks)}
        for i in range(len(self.toks) - 1):  # 'cake workshop fee' asks about workshops; 'cake' only describes them
            a, b = self.noun_at[i], self.noun_at[i + 1]
            if a and b and a[0] > 2.5 and b[0] > 3 and a[1] != b[1] and any(k.startswith(b[1] + ".") for k in self.ix.lookup(self.toks[i].stem)):
                self.noun_at[i] = None
        hits = [(h[0], -i, h[1]) for i, h in self.noun_at.items() if h and not self.exact_value(i)
                and not (i and self.toks[i - 1].text.isdigit() and "capacity" in WORD_CONCEPTS.get(self.toks[i].stem, []))]  # 'for 4 guests' is a size
        if hits:
            self.hint = max(hits)[2]
            named = {-i: t for _, i, t in hits}
            people = next((named[i] for i in named if self.s.tables[named[i]].person and named.get(i - 1) == self.hint), None)
            if people:
                self.hint = people  # 'pet owners' is about owners
        for i, t in enumerate(self.toks[:-1]):  # 'which cars do you have parts for' asks for cars
            if t.text in ("which", "what", "kaunsa", "kaunsi", "kaunse", "konsa", "konsi") and self.noun_at.get(i + 1) and not self.exact_value(i + 1):
                self.hint = self.noun_at[i + 1][1]
                break

    def services(self):
        """'Do you deliver to Mumbai' is about delivery. Without a column or policy on that, no other fact may stand in for it."""
        s, topic = self.s, None
        about_record = self.hint in s._transaction or any(t.text[:1].isdigit() for t in self.toks) or (self.prev and self.prev.entity in s._transaction)
        for i, t in enumerate(self.toks):
            topic = SERVICE_OF.get(t.stem)
            if not topic or not self.free(i):
                continue
            if topic == "renting" and not re.search(r"\b(can|could|do|may|want|to|on|for|chahiye|milega|milta|pe|par)\b", self.text):
                continue  # 'rent of the honda city' is a price
            family = {w for w, k in SERVICE_OF.items() if k == topic}
            speaks = [x.name for x in s.tables.values() if family & set(x.tokens) or any(family & set(c.tokens) for c in x.columns.values())]
            sold = any(col.rpartition(".")[0] not in s._transaction for w in family for col in self.ix.word.get(w, {}))
            if about_record and speaks:
                continue
            open_to_all = [x for x in speaks if x not in s._transaction or topic == "renting"]
            if not open_to_all and not sold:
                self.lack(i, topic)
                self.plan.unsupported = True
                continue
            if topic == "delivery" and open_to_all:  # the place must be one that delivery is recorded for
                self.delivers = set(open_to_all)
        prices = [c for c in s.columns() if c.kind == "number" and "price" in c.concepts and c.table not in s._transaction]
        k = next((i for i, t in enumerate(self.toks) if t.text in ("buy", "purchase", "kharidna")), None)
        if k is not None and self.free(k) and prices and all({"rent", "rental"} & set(c.tokens) for c in prices):
            self.lack(k, "anything for sale")  # every price here is a rent
            self.plan.unsupported = True
        if re.search(r"\b(?:i|we) (?:want to |wanna |can |need to )?sell\b|\b(?:can|could|may) (?:i|we) sell\b|\b(?:do|will|would) (?:you|u) (?:buy|purchase)\b", self.text):
            k = next(i for i, t in enumerate(self.toks) if t.text in ("sell", "buy", "purchase"))
            if self.free(k):
                self.lack(k, "whether we buy from customers")
                self.plan.unsupported = True

    def many(self):
        """'3 bottles of the syrup kitne ke': a number of one named item, when a price is asked."""
        if not (self.how_much or self.total or any("price" in WORD_CONCEPTS.get(t.stem, []) for t in self.toks)) or self.count:
            return
        named = lambda k: 0 <= k < len(self.toks) and self.toks[k].link and self.toks[k].link.role == "condition" and self.is_label(self.toks[k].link.to.split(" = ")[0])
        for i, t in enumerate(self.toks):
            if not (self.free(i) and t.text.isdigit() and 2 <= int(t.text) <= 999):
                continue
            j = i + 1
            if self.free(j) and self.toks[j].stem in ("person", "adult", "passenger", "guest", "traveller"):
                each = self.pick("price", number=True)
                if each and set(each.tokens) & {"fare", "ticket", "person", "head"}:  # only when the price is for one person
                    self.plan.times, self.times_col = int(t.text), each
                    self.take(i, j + 1, "operation", f"{t.text} x {each.key}")
                    return
            if self.free(j) and self.toks[j].stem in PERIOD and (each := self.pick("price", number=True)) and {self.toks[j].stem, PERIOD[self.toks[j].stem]} & set(each.tokens):
                self.plan.times, self.times_col = int(t.text), each  # 3 hours at an hourly rate
                self.take(i, j + 1, "operation", f"{t.text} x {each.key}")
                return
            if self.free(j) and self.toks[j].stem in PACKS:
                j += 1
            k = j + 1 if j < len(self.toks) and self.toks[j].text == "of" else j
            back = i - 2 if i and self.toks[i - 1].text in ("ke", "ka", "ki", "for", "x") else i - 1
            col = self.pick("price", number=True) if named(k) or (named(back) and not (j < len(self.toks) and self.toks[j].text in UNIT_WORDS)) else None
            if col:
                self.plan.times = int(t.text)
                self.take(i, j, "operation", f"{t.text} x {col.key}")
                while named(k):
                    k += 1
                if self.free(k) and self.toks[k].stem in PACKS:
                    self.take(k, k + 1, "small talk")
                self.times_col = col
                return

    def exact_value(self, i):
        """Is this word a whole stored value? 'Cake' kept as an add-on type does not stop 'cake' from naming the table of cakes."""
        w, home = self.toks[i].stem, self.noun_at.get(i)
        cols = {k.rpartition(".")[0] for x in {w} | VALUE_SYN.get(w, set()) for k, _ in self.ix.exact.get((x,), [])}
        return bool(cols) and not (home and home[0] > 3 and not cols & {home[1], *self.s.parents(home[1])})

    def generic(self, k, table):
        """A word that names the kind of thing a table holds, by the table's name or by a category."""
        t = self.toks[k]
        home = self.noun_at.get(k)
        return bool(home and home[0] > 2.4 and home[1] == table) or any(not self.is_label(c) and c.rpartition(".")[0] in [table] + self.s.parents(table) for c, _ in self.ix.exact.get((t.stem,), []))

    def narrowed(self, i, j, col, ids):
        """'Cheapest chocolate cake' means every chocolate cake, not the one item stored as 'Chocolate Cake'."""
        table = col.rpartition(".")[0]
        if j - i < 2 or not self.is_label(col) or any(t.text.isdigit() for t in self.toks):
            return False
        rest = [k for k in range(i, j) if not self.generic(k, table)]
        if not rest or len(rest) == j - i or not (self.sup or self.count or self.toks[j - 1].text != self.toks[j - 1].stem):
            return False
        wide = set.intersection(*(self.ix.lookup(self.toks[k].stem).get(col, set()) for k in rest))
        kinds = any(not self.is_label(c) and c.rpartition(".")[0] in [table] + self.s.parents(table) for c, _ in self.ix.exact.get(tuple(self.toks[k].stem for k in rest), []))
        return kinds or wide > ids

    # ---- operations
    def operations(self):
        p = self.plan
        self.count = self.how_much = self.total = self.average = self.diff = self.per = self.details = False
        self.out_of_stock, self.sup = False, None
        for i, j, _ in self.find(r"difference(?: between)?|differ|farak|fark|how much (?:more|less|cheaper|costlier)(?: expensive)?(?: is)?|kitna (?:mehnga|sasta)"):
            self.diff = True
            self.take(i, j, "operation", "difference")
        for i, j, m in self.find(r"kitne (?:ka|ki|ke|me|mein|rupaye|paise)|kitna (?:ka|padega|padta|lagega|hoga|hua|hai|cost|charge)|kitni (?:ki)|kya (?:rate|price|bhav)|how much(?: is| are| does| do| for| will| would)*"):
            self.how_much = True
            self.take(i, j, "operation", "how much")
        for i, j, _ in self.find(r"how many|kitne|kitni|kitna|(?<!phone )(?<!mobile )(?<!contact )(?<!order )number of|no of|count of|count"):
            if self.toks[i].text == "number" and i and self.toks[i - 1].stem in PEOPLE | PLACES | STAFF:
                continue  # 'customer number of SW-303' asks for a phone number
            self.count = True
            self.take(i, j, "operation", "count")
        for i, j, _ in self.find(r"(?:in |for )?(?:each|every|per|har)(?= \w)"):
            if j < len(self.toks) and self.toks[j].stem in PERIOD and any(c.kind == "number" and "price" in c.concepts and {self.toks[j].stem, PERIOD[self.toks[j].stem]} & set(c.tokens) for c in self.s.columns()):
                self.take(i, j + 1, "small talk")  # 'cheapest car per day' and a column called daily_rate
                continue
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
                if after and after not in UNIT_WORDS and not any((after,) == k for k in self.ix.exact) and any(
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
        for i, j, m in self.find(r"(second|2nd|dusra|dusri|third|3rd|teesra|teesri)(?= (?:sab|sas|che|low|high|most|lea|old|new|long|short|best|lat|exp|cost|large|big|small|meh))"):
            p.position = 2 if m[1] in ("second", "2nd", "dusra", "dusri") else 3
            self.take(i, j, "operation", m[1])
        if not self.sup:  # 'first bus', 'last class' go by the clock
            for i, j, m in self.find(r"(first|last|pehli|pehla|aakhri|akhri)(?= \w)"):
                clock = next((c for c in self.time_columns("start") if c.kind == "time"), None) if self.noun_at.get(j) or self.ix.lookup(self.toks[j].stem) else None
                if clock:
                    self.clock = clock
                    self.sup = (i, j, "min" if m[1] in ("first", "pehli", "pehla") else "max", "clock")
                    self.take(i, j, "operation", "earliest" if self.sup[2] == "min" else "latest")
        versus = [(r"cheaper|sasta|sasti|less expensive", "min", "price"), (r"costlier|more expensive|pricier|mehnga|mehngi", "max", "price"), (r"heavier", "max", "weight"), (r"lighter", "min", "weight"), (r"better rated|better", "max", "rating"), (r"longer", "max", "duration"), (r"shorter|quicker|faster", "min", "duration")]
        for pat, way, concept in (versus if re.search(r"\b(or|vs|versus|ya)\b", self.text) and not re.search(r"\bthan\b", self.text) else []) + SUPERLATIVE:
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
            if t.stem in UNIT_WORDS and i and self.toks[i - 1].text[:1].isdigit():
                continue  # the 'kg' of '2 kg' is not every size sold by the kg
            if t.stem in PERIOD.keys() | PACKS and i and self.toks[i - 1].text[:1].isdigit():
                continue  # '3 nights' is not the 'Bonfire Night', and '3 strips' is not the pack 'Strip of 15'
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
                if self.is_label(col) and t.text != t.stem:  # 'laptops' are not a 'Laptop Stand', and 'puppies' are not 'Puppy Kibble'
                    names = {v: [stem(w) for w in words(re.split(r"\(|,| - | with | for | in ", c.values[v])[0]) if not w[:1].isdigit()] for v in ids}
                    same = {t.stem} | VALUE_SYN.get(t.stem, set())
                    heads = {v for v, ws in names.items() if ws and (ws[-1] in same or len(ws) > 1 and ws[-2] in same and (len(ws[-1]) < 4 or ws[-1] in PACKS | {"panel", "set", "pair", "combo", "kit", "double", "single", "large", "small", "regular"}))}
                    ids = heads or (ids if len(ids) > 1 else ())
                    if not ids:
                        continue
                cands.append((i, i + 1, 2 if self.is_label(col) else 1.2, col, set(ids)))
        if re.search(r"\b(time|timings?|schedule|samay|baje|when|kab)\b", self.text):  # 'yoga timing': the thing that has a time of its own
            timed = {c.table for c in self.s.columns() if c.kind == "time" and "start" in c.concepts}
            cands = [(i, j, sc + 3 * (col.rpartition(".")[0] in timed and self.is_label(col)), col, ids) for i, j, sc, col, ids in cands]
        cands = [c for c in cands if self.right_way(c[0], c[1], c[3]) and not self.narrowed(c[0], c[1], c[3], c[4])]
        cands = [c for c in cands if not (c[1] - c[0] == 1 and self.noun_at.get(c[0]) and self.noun_at[c[0]][0] > 3 and not self.exact_value(c[0]))]
        named = {k for i, j, _, col, _ in cands if self.is_label(col) for k in range(i, j) if self.toks[k].stem not in PACKS}
        cands = [c for c in cands if not (c[1] - c[0] == 1 and self.toks[c[0]].stem in PACKS and named)]  # 'how many pieces of X' is not about '3 Piece Suit'
        cands = [c for c in (self.unqualified(*c) for c in cands) if c]
        records = self.hint in self.s._transaction or any(self.free(i) and t.text[:1].isdigit() and not (i + 1 < n and self.toks[i + 1].stem in UNIT_WORDS) for i, t in enumerate(self.toks)) or bool(self.prev and self.prev.entity in self.s._transaction)
        cands = [c for c in cands if records or c[3].rpartition(".")[0] not in self.s._transaction]  # someone's order status says nothing about the shop
        if getattr(self, "delivers", None):
            cands = [c for c in cands if not _place(self.s, c[3]) or c[3].rpartition(".")[0] in self.delivers]
        flagged = {(k, c.table) for k in range(n) if self.free(k) for c in self.s.columns() if c.kind == "bool" and c.table not in self.s._transaction and [stem(x) for x in c.tokens if x not in AUX] == [self.toks[k].stem]}
        others = {c[3].rpartition(".")[0] for c in cands if self.is_label(c[3]) and (c[0], c[3].rpartition(".")[0]) not in flagged}
        cands = [c for c in cands if not (c[1] - c[0] == 1 and any(k == c[0] and tab in others | {self.hint} and c[3].rpartition(".")[0] != tab for k, tab in flagged))]  # 'does the Pearl Banquet have a stage' reads its yes/no column, not an add-on called Stage
        cands = [c for c in cands if not (c[1] - c[0] == 1 and (c[0], c[3].rpartition(".")[0]) in flagged and any(o[3] == c[3] and not o[0] <= c[0] < o[1] for o in cands))]  # 'fasting for lipid profile' is not a second test
        columns = {(k, c.table) for k in range(n) for c in self.s.columns() if c.tokens == [self.toks[k].stem] and not c.is_id}
        cands = [c for c in cands if not (c[1] - c[0] == 1 and len(self.toks) > 1 and any(k == c[0] and tab != c[3].rpartition(".")[0] and any(o[3].rpartition(".")[0] == tab and self.is_label(o[3]) and not o[0] <= k < o[1] for o in cands) for k, tab in columns)
                 and not any((x,) in self.ix.exact for x in {self.toks[c[0]].stem}))]  # 'the salt in Acidease' is a column of medicines, not the Salt Lake branch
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

    def right_way(self, i, j, col):
        """'From Goa to Pune' is not the bus from Pune to Goa: the word next to the place says which column it belongs to."""
        c, word = self.s.col(col), lambda k: self.toks[k].text if 0 <= k < len(self.toks) else ""
        ways = {x for o in self.s.tables[c.table].columns.values() for x in o.tokens}
        if not (ways & ORIGIN and ways & TARGET and set(c.tokens) & (ORIGIN | TARGET)):
            return True
        leaving = word(i - 1) == "from" or word(j) in ("se", "from") or (word(j) == "to" and word(i - 1) != "to")
        going = word(i - 1) == "to" or word(j) in ("ke", "tak", "jana") or (word(i - 1) == "se" and not leaving)
        return not (leaving and set(c.tokens) & TARGET or going and set(c.tokens) & ORIGIN)

    def unqualified(self, i, j, score, col, ids):
        """Drop stored values where a word like 'half' or 'non' stands before the matched word and the customer did not say it."""
        said, keep = {t.text for t in self.toks} | {t.stem for t in self.toks}, set()
        mine = set().union(*({t.stem} | VALUE_SYN.get(t.stem, set()) for t in self.toks[i:j]))
        for k in ids:
            ws = words(self.s.col(col).values[k])
            if not any(a in QUALIFIERS and a not in said and stem(b) in mine for a, b in zip(ws, ws[1:])):
                keep.add(k)
        return (i, j, score, col, keep) if keep else None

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
                col, nums = self.measured(UNIT_WORDS.get(unit, unit), nums)
                if not col and (sizes := self.stored_sizes(UNIT_WORDS.get(unit, unit), op, nums)):
                    p.filters.append(Filter(column=sizes[0], op="in", values=sizes[1], said=" ".join(t.text for t in self.toks[i:j])))
                    self.take(i, j, "condition", f"{sizes[0]} = {', '.join(sizes[1][:3])}")
                    continue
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
            if t.text.startswith("rangeq") and (col := self.pick("date", dates=True)) and not any("birth" in x for x in col.tokens):
                a, b = self.ranges["abcdef".index(t.text[-1])]
                p.filters.append(Filter(column=col.key, op="between", values=[a.isoformat(), b.isoformat()], said=f"{a} to {b}"))
                self.take(i, i + 1, "condition", f"{col.key} from {a} to {b}")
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
                col, same = self.measured(UNIT_WORDS[nxt], [num], exact=True)
                if col:
                    p.filters.append(Filter(column=col.key, op="eq", values=same, said=f"{t.text} {nxt}"))
                    self.take(i, i + 2, "condition", f"{col.key} = {same[0]}")
                    continue
                if sizes := self.stored_sizes(UNIT_WORDS[nxt], "eq", [num]):
                    p.filters.append(Filter(column=sizes[0], op="in", values=sizes[1], said=f"{t.text} {nxt}"))
                    self.take(i, i + 2, "condition", f"{sizes[0]} = {', '.join(sizes[1][:3])}")
                    continue
            if "capacity" in WORD_CONCEPTS.get(nxt, []) and self.free(i + 1):
                col = self.pick("capacity", number=True)
                if col:
                    p.filters.append(Filter(column=col.key, op="gte", values=[num], said=f"{t.text} {nxt}"))
                    self.take(i, i + 2, "condition", f"{col.key} >= {num}")
                    continue
            counted = next((c for c in self.s.columns() if nxt and self.free(i + 1) and nxt in c.tokens and c.kind == "number" and not c.is_id and not c.concepts & {"price", "stock"}
                            and c.table not in self.s._transaction and not self.s.tables[c.table].person and min((self.s.distance(p, c.table) for p in self.tables_in_play()), default=0) < 2), None)
            if counted:  # '3 bedroom houses' and a column called bedrooms
                p.filters.append(Filter(column=counted.key, op="eq", values=[num], said=f"{t.text} {nxt}"))
                self.take(i, i + 2, "condition", f"{counted.key} = {num}")
                continue
            before = self.toks[i - 1] if i else None  # 'floor 2'
            record = before and (self.table_for(before.stem) or [0, None])[1] in self.s._transaction  # 'order 51790' is its number, not order_total
            if before and not record and before.link is None and before.text not in FILLER and not (self.noun_at.get(i - 1) and self.noun_at[i - 1][0] > 3):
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

    def measured(self, unit, nums, exact=False):
        """The column kept in this unit, or in another unit of the same kind with the numbers converted to it."""
        col = self.pick(None, unit=unit, number=True)
        if col:
            return col, nums
        for family in FAMILIES[:EXACT_FAMILIES] if exact else FAMILIES:
            for other, size in family.items() if unit in family else ():
                col = self.pick(None, unit=other, number=True) if other != unit else None
                if col:
                    out = [round(v * family[unit] / size, 4) for v in nums]
                    return col, [int(v) if v == int(v) else v for v in out]
        return None, nums

    def ages(self):
        """'Toys for a 4 year old': the age has to lie between the lowest and highest age kept for the item."""
        for i, j, m in self.find(r"(?:age[ds]? )?(\d+) (?:years?|yrs?|saal|sal)(?: old| olds| ke| ki| ka)?(?: (?:kid|kids|child|children|bacche|bachche|bachchon|boy|girl|baby)(?: ke liye)?)?|(?:age[ds]?|umar) (\d+)"):
            if not re.search(r"old|sa+l|age|umar|kid|child|bac+h|boy|girl|baby", m[0]):
                continue
            age, best = int(m[1] or m[2]), {}
            for c in self.s.columns():
                if "age" in c.tokens and c.kind == "number" and c.table not in self.s._transaction and not self.s.tables[c.table].person:
                    side = "gte" if set(c.tokens) & {"max", "maximum", "to", "upto", "end", "high"} else "lte" if set(c.tokens) & {"min", "minimum", "from", "start", "low"} else None
                    if side:
                        best.setdefault(c.table, []).append((c, side))
            if not best:
                continue
            play = self.tables_in_play()
            table = min(best, key=lambda t: min((self.s.distance(p, t) for p in play), default=0))
            for c, side in best[table]:
                self.plan.filters.append(Filter(column=c.key, op=side, values=[age], said=m[0]))
            self.take(i, j, "condition", f"{' and '.join(c.key for c, _ in best[table])} around {age}")

    def stored_sizes(self, unit, op, nums):
        """Sizes kept as text, such as '500 g' next to '1 kg': pick the stored values that satisfy the comparison."""
        family = next((f for f in FAMILIES if unit in f), None)
        ok = {"eq": lambda v: v == nums[0], "lt": lambda v: v < nums[0], "lte": lambda v: v <= nums[0], "gt": lambda v: v > nums[0], "gte": lambda v: v >= nums[0], "between": lambda v: nums[0] <= v <= nums[-1]}[op]
        best = None
        for c in self.s.columns() if family else ():
            if c.kind != "text" or c.private or c.long_text or c.table in self.s._transaction or not c.values:
                continue
            read = {v: re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-z]+)\s*", v.lower()) for v in c.values}
            sizes = {v: float(m[1]) * family[u] / family[unit] for v, m in read.items() if m and (u := UNIT_WORDS.get(stem(m[2]))) in family}
            d = min((self.s.distance(p, c.table) for p in self.tables_in_play()), default=0)
            hit = [v for v, x in sizes.items() if ok(x)]
            if len(sizes) >= 0.6 * len(c.values) and hit and d < 4 and (best is None or d < best[0]):
                best = (d, c.key, hit)
        return best[1:] if best else None

    # ---- columns
    def pick(self, concept, *, word=None, number=False, dates=False, unit=None, after=None, text=False) -> Column | None:
        """The best column for an idea, close to the tables already in play."""
        play, best = self.tables_in_play(), None
        word_mrp = re.search(r"\b(mrp|list price|original|full price)\b", self.text)
        business = [t for t in play if t in self.s._transaction]
        for c in self.s.columns():
            t = self.s.tables[c.table]
            if t.text_pair or (number and c.kind != "number") or (dates and c.kind != "date"):
                continue
            if c.table in self.s._transaction and c.table not in play and not business:
                continue  # an old order line is not today's price
            if concept == "capacity" and "price" in c.concepts:
                continue  # cost_per_person is not a group size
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
            if concept == "price" and not word_mrp:  # what is paid today, when the table keeps a list price beside it
                sc += 0.7 * bool(set(c.tokens) & {"sale", "selling", "offer", "final", "net"} and not c.nulls)
            if best is None or sc > best[0] + 1e-9:
                best = (sc, c)
        return best[1] if best else None

    def yes_no_columns(self):
        """'fasting required' names a yes/no column in full, so it is not the test called 'Fasting Blood Sugar'."""
        self.flags = []
        for i in range(len(self.toks) - 1):
            for c in self.s.columns():
                if c.kind == "bool" and self.free(i) and self.free(i + 1) and self.toks[i].text not in FILLER and self.toks[i].stem != self.toks[i + 1].stem and {self.toks[i].stem, self.toks[i + 1].stem} <= set(c.tokens):
                    neg = i > 0 and self.free(i - 1) and self.toks[i - 1].text in NEGATORS
                    self.plan.filters.append(Filter(column=c.key, op="is", values=[not neg], said=f"{self.toks[i].text} {self.toks[i + 1].text}"))
                    self.flags.append(c)
                    self.take(i - neg, i + 2, "condition", f"{c.key} = {'no' if neg else 'yes'}")

    def columns(self):
        self.asked: list[Column] = []
        self.soft_stock = False
        for i, t in enumerate(self.toks):
            if not self.free(i):
                continue
            nxt = self.toks[i + 1].stem if self.free(i + 1) else None
            if i and self.toks[i - 1].text in ("per", "a", "har") and any({t.stem, PERIOD.get(t.stem)} & set(c.tokens) for c in self.asked if c.kind == "number"):
                self.take(i, i + 1, "asked", "the price is per " + t.text)  # 'rent per day' and a column called daily_rate
                continue
            boolean = self.boolean(i)
            if boolean:
                c, j, yes = boolean
                neg = i > 0 and self.toks[i - 1].text in NEGATORS and self.free(i - 1)
                if i > 1 and self.toks[i - 1].stem in HOLDS and self.free(i - 1) and self.free(i - 2) and self.toks[i - 2].text in ("not", "dont", "doesnt"):
                    neg = 2  # 'do not have wifi'
                if self.free(j) and self.toks[j].text in NEGATED_AFTER:
                    neg, j = False, j + 1
                    yes = not yes
                if c in self.flags:  # 'safe for pets' is one yes/no column, said in two words
                    self.take(i, j, "condition", f"{c.key} = yes")
                    continue
                self.plan.filters.append(Filter(column=c.key, op="is", values=[yes != bool(neg)], said=" ".join(x.text for x in self.toks[i:j])))
                self.flags.append(c)
                self.take(i - neg, j, "condition", f"{c.key} = {'yes' if yes != bool(neg) else 'no'}")
                continue
            if self.count and i and self.toks[i - 1].link and self.toks[i - 1].link.to == "count" and (t.stem in UNIT_WORDS or t.text in ("din", "mahine", "ghante", "hafte", "saal")):
                unit = UNIT_WORDS.get(t.stem) or {"din": "days", "mahine": "months", "ghante": "hours", "hafte": "weeks", "saal": "years"}[t.text]
                col = self.pick(None, unit=unit, number=True)  # 'how many days' asks for a length of time, not a row count
                if col:
                    self.count = False
                    self.asked.append(col)
                    self.take(i, i + 1, "asked", col.key)
                    continue
            if t.stem == "offer" and i and self.toks[i - 1].text in ("you", "u", "they", "we") and self.after(i) not in ("on", "for", "in"):
                self.take(i, i + 1, "small talk")  # 'do you offer ...' is a verb; 'any offers on ...' asks for a discount
                continue
            if t.stem in STOCK_WORDS:
                col = self.pick("stock", number=True)
                sale = self.sale_flag(col)
                if sale:  # a yes/no column says whether it can be had now
                    if not any(f.column == sale[0].key for f in self.plan.filters):
                        self.plan.filters.append(Filter(column=sale[0].key, op="is", values=[sale[1]], said=t.text))
                        self.flags.append(sale[0])
                    self.take(i, i + 1, "condition", f"{sale[0].key} = {'yes' if sale[1] else 'no'}")
                    continue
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
                money = [c for c in self.s.tables[table[1]].columns.values() if c.kind == "number" and not c.is_id and "price" in c.concepts] if "price" in WORD_CONCEPTS.get(t.stem, []) else []
                if len(money) == 1:  # a table called fares holds the fare
                    self.take(i, i + 1, "asked", money[0].key)
                    self.asked += [c for c in money if c not in self.asked]
                    self.hint = None if self.hint == table[1] else self.hint
                    continue
                if not (table[0] < 3.1 and t.stem != self.s.tables[table[1]].noun and direct and self.pick(None, word=t.stem)):
                    self.take(i, i + 1, "table", table[1])
                    if table[1] != self.hint and self.s.tables[table[1]].label:
                        self.other_table = table[1]
                    continue
            if t.text in FILLER and t.text not in ("offer", "offers", "name", "number", "open", "company") or t.text in ("on", "where", "when", "kab", "kahan", "kaha"):
                continue
            col = None
            if t.stem in ("time", "timing", "hour", "open", "opening", "close", "closing", "samay", "schedule", "khulta", "khula", "opens", "closes", "khulega", "khulti", "shuru", "start", "leave", "depart", "departure", "arrive", "arrival", "reach", "nikalti", "pahunchegi"):
                if any(x.stem in SERVICE_OF and SERVICE_OF[x.stem] == "delivery" for x in self.toks) and self.hint not in self.s._transaction:
                    took = next((c for n in sorted(getattr(self, "delivers", ())) for c in self.s.tables[n].columns.values()
                                 if c.kind == "number" and "duration" in c.concepts and not c.is_id), None)  # not the shop's opening hours
                    if took:
                        self.asked.append(took)
                        self.take(i, i + 1, "asked", took.key)
                    else:
                        self.lack(i, "delivery times")
                    continue
                got = self.time_columns(t.stem)
                if got:
                    self.asked += [c for c in got if c not in self.asked]
                    self.take(i, i + 1, "asked", ", ".join(c.key for c in got))
                    continue
            if t.stem in ("day", "din", "weekday") and not self.count:  # 'zumba class days'
                play = self.tables_in_play()
                week = [c for c in self.s.columns() if c.kind == "text" and c.values and c.table not in self.s._transaction and all(re.match(r"(?i)(mon|tue|wed|thu|fri|sat|sun|daily|week|all)", v) for v in c.values)
                        and play and min(self.s.distance(p, c.table) for p in play) < 3]
                if week:
                    self.asked.append(min(week, key=lambda c: min(self.s.distance(p, c.table) for p in play)))
                    self.take(i, i + 1, "asked", self.asked[-1].key)
                    continue
            if t.text in ("free", "muft") and (not i or self.toks[i - 1].text in FILLER or (k := self.toks[i - 1].link) and (k.role == "table" or (n := self.s.col(k.to.split(" = ")[0])) and self.is_label(n.key) and any("price" in c.concepts for c in self.s.tables[n.table].columns.values()))) and (nxt is None or self.toks[i + 1].text in FILLER or self.noun_at.get(i + 1)):
                col = self.pick("price", number=True)
                if col and self.tables_in_play():
                    if any(f.op == "in" and self.is_label(f.column) for f in self.plan.filters):
                        self.asked.append(col)  # 'is the workshop free': show what it costs
                        self.take(i, i + 1, "asked", col.key)
                    else:
                        self.plan.filters.append(Filter(column=col.key, op="eq", values=[0], said=t.text))
                        self.take(i, i + 1, "condition", f"{col.key} = 0")
                    continue
            if t.stem == "number" and not self.count:  # a shop's number is its phone number
                phone = self.pick("phone")
                if phone and not phone.private and (not self.hint or self.s.distance(self.hint, phone.table) < 2):
                    self.asked.append(phone)
                    self.take(i, i + 1, "asked", phone.key)
                    continue
                if not self.hint in self.s._transaction and any(set(self.s.tables[x].tokens) & (STAFF | PLACES) for x in self.tables_in_play()):
                    self.lack(i, "a phone number")
                    continue
            if t.stem in ("size", "value", "period", "level", "range") and self.asked and i and self.toks[i - 1].link and self.toks[i - 1].link.role == "asked":
                self.take(i, i + 1, "asked", self.asked[-1].key)  # 'screen size' and a column called screen_inches
                continue
            if direct:
                col = self.pick(None, word=t.stem, after=nxt)
            for con in WORD_CONCEPTS.get(t.stem, []) if not col else []:
                found = None if col else self.pick(con, after=nxt)
                if found and con == "duration" and t.stem in UNIT_WORDS and found.unit and found.unit != UNIT_WORDS[t.stem] and not any(found.unit in f and UNIT_WORDS[t.stem] in f and t.stem in ("hour", "hr") for f in FAMILIES):
                    found = None  # minutes are no answer to 'which days'
                col = col or found
            if not col and t.stem in ("open", "opening", "close", "closing", "khulta", "khula", "khulti", "khulega", "timing") and re.search(r"\b(when|what time|timings?|kab|baje|hours|till|until)\b", self.text) and self.hint not in self.s._transaction:
                self.lack(i, "opening hours")
                continue
            if col:
                j = i + 2 if nxt and nxt in col.tokens and nxt != t.stem else i + 1
                self.take(i, j, "asked", col.key)
                if col not in self.asked:
                    self.asked.append(col)
                if col.kind == "number" and "discount" in col.concepts and not self.sup and not any(f.op == "in" and self.is_label(f.column) for f in self.plan.filters):
                    self.plan.filters.append(Filter(column=col.key, op="gt", values=[0], said=t.text))  # 'toys on discount'

    def sale_flag(self, stock):
        """The nearest 'is_available' or 'in_stock' column, unless a stock count is at least as near."""
        play = self.tables_in_play() or [self.catalog()]
        near = [(min(self.s.distance(p, t.name) for p in play), t) for t in self.s.tables.values() if t.on_sale and t.name not in self.s._transaction]
        near = [x for x in near if x[0] < 3 and (not stock or x[0] < min(self.s.distance(p, stock.table) for p in play))]
        t = min(near, key=lambda x: x[0])[1] if near else None
        return (t.columns[t.on_sale[0]], t.on_sale[1]) if t else None

    def lack(self, i, name):
        self.take(i, i + 1, "missing", name)
        self.plan.missing.append(name)

    def boolean(self, i):
        """The yes/no column named at word i: (column, end, the value the words mean), or None."""
        t = self.toks[i]
        if t.text in FILLER or len(t.text) < 3 and t.stem not in VALUE_SYN:
            return None
        play, best = self.tables_in_play(), None
        for c in self.s.columns():
            if c.kind != "bool" or c.private or "closed" in c.tokens and re.search(r"\b(when|kab|time)\b", self.text) or c.table in self.s._transaction and self.hint not in self.s._transaction:
                continue
            d = min((self.s.distance(p, c.table) for p in play), default=0)
            got = self.says_flag(c, i) if d <= 3 else None
            if got and (best is None or d < best[0]):
                best = (d, c, *got)
        return best[1:] if best else None

    def says_flag(self, c, i):
        core, sign = [stem(x) for x in c.tokens if x not in AUX], True
        if not core:
            return None
        if core[0] in NEGATORS and len(core) > 1:  # is_non_veg: 'veg' means no
            core, sign = core[1:], False
            if self.toks[i].text in NEGATORS:
                return None
        if self.toks[i].stem != "".join(core) and "".join(core) in VALUE_SYN.get(self.toks[i].stem, ()):
            return i + 1, sign  # 'ac' for AirConditioned
        for n in (3, 2, 1):  # 'sugarfree', 'sugar free' and is_sugar_free are the same words
            if all(self.free(k) for k in range(i, i + n)) and "".join(x.stem for x in self.toks[i:i + n]) == "".join(core):
                return i + n, sign
        # A column about absence (eggless, gluten_free) also answers the opposite question.
        gone = core[0][:-4] if len(core) == 1 and core[0].endswith("less") and len(core[0]) > 6 else core[0] if len(core) == 2 and core[1] in ("free", "less") else None
        if gone:
            if not close(self.toks[i].stem, gone):
                return None
            after = self.free(i + 1) and self.toks[i + 1].text in ("free", "less")
            return i + 1 + after, sign == bool(after)
        if len(core) == 1:  # contains_egg also answers 'eggless' and 'egg free'
            w = self.toks[i].stem
            if w.endswith("less") and close(w[:-4], core[0]):
                return i + 1, not sign
            if close(w, core[0]) and self.free(i + 1) and self.toks[i + 1].text == "free":
                return i + 2, not sign
        if not any(close(self.toks[i].stem, x) for x in core) or not self.spelled_out(c):
            return None
        j = i + 1
        while self.free(j) and any(close(self.toks[j].stem, stem(x)) for x in c.tokens):
            j += 1
        return j, sign

    def time_columns(self, w):
        play = self.tables_in_play()
        want = {"open": {"opening"}, "opening": {"opening"}, "close": {"closing"}, "closing": {"closing"}, "start": {"start"}, "shuru": {"start"},
                "opens": {"opening"}, "khulta": {"opening"}, "khulega": {"opening"}, "khula": {"opening"}, "khulti": {"opening"}, "closes": {"closing"}, "leave": {"start"}, "depart": {"start"}, "departure": {"start"}, "nikalti": {"start"}, "arrive": {"end"}, "arrival": {"end"}, "reach": {"end"}, "pahunchegi": {"end"}}.get(w, {"opening", "closing", "start", "end"})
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
        if p.times > 1:
            p.op, p.entity, p.asks = "lookup", self.times_col.table, [self.times_col.key]
            return
        aged = [f for f in p.filters if "age" in s.col(f.column).tokens and f.op in ("lte", "gte")]
        if aged and any(f.op == "in" and self.is_label(f.column) and len(f.values) == 1 and f.column.rpartition(".")[0] == s.col(aged[0].column).table for f in p.filters):
            p.filters = [f for f in p.filters if f not in aged]  # 'can a 12 year old do the rafting': show the age limit of that item
            self.asked += [s.col(f.column) for f in aged]
        texts = {t.text for t in self.toks}
        stock = self.stock_col
        value_tables = [f.column.rpartition(".")[0] for f in p.filters if f.op in ("in", "not_in")]
        if texts & WHO and any(t in s._transaction or s.tables[t].person for t in self.tables_in_play()):
            self.need(WHO, "whose record it is, which is private")
        elif texts & WHO and not self.hint and not self.asked:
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
                if value_tables and (not col or all(s.distance(value_tables[0], k.rpartition(".")[0]) >= 99 for k in col)):  # name the place itself
                    spots = sorted((s.distance(value_tables[0], t.name), f"{t.name}.{t.label}") for t in s.tables.values()
                                   if t.label and set(t.tokens) & PLACES and t.name not in s._transaction and t.name not in value_tables)
                    col = [k for d, k in spots[:1] if d < 99]
                if col:
                    self.asked += [s.col(k) for k in col]
                    self.mark(("where", "kahan", "kaha"), "asked", ", ".join(col))
                else:
                    self.need(("where", "kahan", "kaha"), "a location")
            elif texts & {"when", "kab"} and not (self.sup and self.sup[3] == "date"):
                got = [c for c in [self.pick("date", dates=True)] if c] or self.time_columns("time")
                got = got or [c for c in [self.pick("date")] if c]
                if not got:  # 'when is the flat available': the only date its table holds
                    days = [c for t in dict.fromkeys(self.tables_in_play()) if t not in s._transaction for c in s.tables[t].columns.values() if c.kind == "date"]
                    got = days if len(days) == 1 and set(days[0].tokens) & ({t.stem for t in self.toks} | {"from", "start", "next"}) else []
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
                if concept == "clock":
                    order = self.clock
                elif concept == "date":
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
                    col = self.pick("size", number=True) or self.pick("floor area", number=True) or self.pick("capacity", number=True)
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
        if entity and not self.hint and not asked_tables and not any("price" in c.concepts for c in s.tables[entity].columns.values()):
            whole = [t for t in dict.fromkeys(f.column.rpartition(".")[0] for f in p.filters) if t != entity and t in s.parents(entity) and t == self.catalog() and all(self.is_label(f.column) for f in p.filters if f.column.startswith(entity + "."))]
            entity = whole[0] if whole else entity  # '3 bhk with gym' asks for homes, not for the gym row
        if entity and value_tables and not self.hint and not asked_tables:
            entity = self.items_table(entity)
        if not entity and stock:
            entity = stock.table
        if not entity and self.flags:
            entity = self.flags[0].table
        if not entity and p.filters and s.tables[p.filters[0].column.rpartition(".")[0]].label:  # 'something under 10000'
            entity = p.filters[0].column.rpartition(".")[0]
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
            sale = self.sale_flag(col)
            if sale and entity:
                p.filters.append(Filter(column=sale[0].key, op="is", values=[not sale[1]], said="out of stock"))
                p.op = "count" if self.count else "list"
                return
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
        if self.total and len({c.key for c in numeric}) > 1 and not any("total" in c.tokens for c in numeric):
            p.missing.append("one total for " + " and ".join(c.title for c in numeric))
            return
        if self.total and numeric:
            exact = [c for c in numeric if "total" in c.tokens] or numeric
            p.op, p.asks = ("lookup" if any(f.op == "eq" and s.col(f.column).is_id for f in p.filters) else "sum"), [exact[0].key]
            return
        if self.count and re.search(r"\bhow many \w+ (?:can|could|may|am) (?:i|we|one|a)\b", self.text) and not stock and not numeric:  # 'how many books can I take' is about a limit, never the size of the catalogue
            cap = [c for c in s.columns() if c.kind == "number" and self.hint and s.tables[self.hint].noun in c.tokens and set(c.tokens) & {"max", "maximum", "limit", "allowed"} and c.table not in s._transaction]
            if cap:
                p.op, p.asks, p.entity = "lookup", [cap[0].key], cap[0].table
            else:
                p.missing.append("a limit for that")
            return
        if self.count and self.hint:  # 'how many books on the family plan' is a limit kept with the plan, not a count of rows
            limit = next((c for f in p.filters if f.op == "in" for c in s.tables[f.column.rpartition(".")[0]].columns.values()
                          if c.kind == "number" and not c.is_id and s.tables[self.hint].noun in c.tokens and c.table != self.hint), None)
            if limit:
                p.op, p.asks, p.entity = "lookup", [limit.key], limit.table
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
        elif (rate := self.shared_price(value_tables)) and not self.flags:  # 'steam press for a lehenga' asks for the price where the two meet
            p.op, p.entity, p.asks = "lookup", rate.table, [rate.key]
        elif p.filters or self.hint:
            p.op = "list"
            self.flag_question()
            shop = entity and not set(s.tables[entity].tokens) & PLACES  # 'do you have an outlet in Thane' is not about stock
            col = next((c for c in s.columns() if shop and c.kind == "number" and "stock" in c.concepts and c.table not in s._transaction and not c.is_id
                        and (c.table == entity or entity in s.parents(c.table))), None)
            if col and value_tables and YESNO.search(self.text) and not self.flags:
                p.op, p.asks, p.entity, p.group_by = "sum", [col.key], col.table, entity
                p.limit, p.note = 8, "availability"
        else:
            p.op = "clarify"

    def scope(self):
        """Ask back when nothing was named, and never list other people's orders to someone who gave no number."""
        plan = self.plan
        if plan.entity in self.s._transaction and not any(self.s.col(f.column).is_id for f in plan.filters):
            if re.search(r"\b(cancel|refund|return|exchange|reschedule|change|modify|postpone)\b", self.text):
                plan.missing.append("a rule about changing or cancelling")  # no policy speaks of it, and a record number would not help
            elif re.search(r"\b(?:do|will|must|should) (?:i|we) (?:need|have|require|book|take)\b|\bis (?:an? |prior )?\w+ (?:needed|required|necessary|compulsory|mandatory)\b|\bzaroori\b", self.text):
                plan.missing.append(f"whether you need one")
        # A business with a few branches can simply list their addresses, numbers or hours.
        few = [self.s.tables[k.rpartition(".")[0]] for k in self.plan.asks]
        if few and all(t.rows <= 12 and set(t.tokens) & PLACES and not t.person for t in few):
            return
        if guard(self.s, self.plan).op == "lookup" and not self.plan.filters and not self.hint:
            self.plan.op = "clarify"

    def shared_price(self, tables):
        """Two named things from different tables, joined only by a table that prices the pair."""
        two = list(dict.fromkeys(tables))
        if len(two) != 2 or not all(self.is_label(f.column) for f in self.plan.filters):
            return None
        for t in self.s.tables.values():
            if t.name not in self.s._transaction and not t.label and {p for p, _, up in self.s.near[t.name] if up} >= set(two):
                money = [c for c in t.columns.values() if c.kind == "number" and not c.is_id and "price" in c.concepts]
                if len(money) == 1:
                    return money[0]
        return None

    def flag_question(self):
        """'Is the Lake View Suite with a balcony?' - report the yes/no cell for one named item instead of filtering by it."""
        named = [f for f in self.plan.filters if f.op == "in" and self.is_label(f.column)]
        if named and len(named[0].values) == 1 and self.flags and self.flags[0].table == named[0].column.rpartition(".")[0]:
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
            if self.free(i) and i and self.toks[i - 1].text == "per" and {t.stem, PERIOD.get(t.stem)} & priced:
                self.take(i, i + 1, "asked", "the price is " + t.text)
        for i, t in enumerate(self.toks):  # 'fits' only says that two tables are linked, which the join already expresses
            if self.free(i) and t.stem in ("fit", "compatible", "suitable") and len(spans) > 1:
                self.take(i, i + 1, "operation", "linked records")
        if (self.plan.asks or self.plan.op in ("rank", "count", "avg", "sum")) and re.search(r"\b(which|what|where|how|kaun\w*|kitn\w+|kahan|kya)\b", self.text) and self.plan.op != "clarify":
            for i, t in enumerate(self.toks):  # 'how many books can i borrow': the verb only says what a customer does with the thing
                if self.free(i) and t.stem in USE and re.search(rf"\b(i|we|to|you|one|someone|members?|guests?) {t.text}\b", self.text):
                    self.take(i, i + 1 + (t.stem == "pick" and self.after(i) == "up"), "small talk")
        for i, t in enumerate(self.toks):
            if not self.free(i):
                continue
            if t.text in ("included", "include", "includes") and self.plan.op in ("list", "sum", "lookup") and not self.flags and self.plan.filters:
                self.lack(i, "what is included")  # selling breakfast does not mean it comes with the room
            elif t.text in FILLER and not (t.text in MEANINGFUL and t.text in ("not", "without", "except", "other", "over", "under", "cheaper") and not self.harmless(i)):
                self.take(i, i + 1, "small talk")
            elif t.stem == "ticket" and any("fare" in self.s.col(k).tokens for k in self.plan.asks):
                self.take(i, i + 1, "small talk")
            elif t.stem in ("ready", "prepare", "prepared", "taiyar", "advance", "notice") and any(self.s.col(k) and self.s.col(k).concepts & {"duration"} for k in self.plan.asks + [f.column for f in self.plan.filters]):
                self.take(i, i + 1, "small talk")
            elif t.stem == "size" and i and self.toks[i - 1].link and self.toks[i - 1].link.role == "condition":
                self.take(i, i + 1, "small talk")  # 'king size beds'
            elif len(t.stem) > 3 and i and self.toks[i - 1].link and self.toks[i - 1].link.role == "condition" and any(x.endswith(t.stem) for f in self.plan.filters for x in self.s.col(f.column).tokens):
                self.take(i, i + 1, "small talk")  # 'low light' and a column called sunlight
            elif t.stem in PLACES and not self.noun_at.get(i) and (i and self.toks[i - 1].text in ("the", "your", "ur", "aapka", "aapki", "aapke") or self.after(i) in ("me", "mein", "mai", "main")):
                self.take(i, i + 1, "small talk")  # 'when does the clinic open': the business itself
            elif t.stem in ("contain", "contains", "bina", "free", "before", "after") and self.flags:
                self.take(i, i + 1, "small talk")
            elif t.stem in ("allow", "allowed", "friendly", "permit", "permitted") and self.flags:
                self.take(i, i + 1, "small talk")  # the yes/no column already says so
            elif t.text == "between" and len(self.plan.filters) > 1:
                self.take(i, i + 1, "small talk")  # 'between Bengaluru and Chennai': both places are already conditions
            elif self.completes(t):
                self.take(i, i + 1, "condition", "typo in a stored name")
            else:
                j = i + 1
                while self.free(j) and self.toks[j].text not in FILLER:
                    j += 1
                said = " ".join(str(self.dates["abcdef".index(x.text[-1])]) if x.text.startswith("dateq") else "to".join(f" {d} " for d in self.ranges["abcdef".index(x.text[-1])]).strip() if x.text.startswith("rangeq") else x.text for x in self.toks[i:j])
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


def guard(schema: Schema, p: Plan) -> Plan:
    """Privacy rules for any plan, whoever made it: the rules, a follow-up merge or a model. Other people's records need their number."""
    index(schema)
    if p.op == "rank" and p.order_by and (c := schema.col(p.order_by)):  # the maximum entry age is entry_age_max, not the highest entry_age_min
        a, b = ("min", "max") if p.descending else ("max", "min")
        twin = c.table + "." + re.sub(a, b, c.name, flags=re.I)
        if a in c.tokens and schema.col(twin):
            p.asks = [twin if k == p.order_by else k for k in p.asks]
            p.order_by = twin
    private = lambda k: bool(schema.col(k)) and (schema.col(k).private or schema.tables[schema.col(k).table].person)
    if any(private(k) for k in p.asks + [f.column for f in p.filters] + [x for x in (p.order_by, p.group_by) if x and schema.col(x)]) or p.group_by in schema.tables and schema.tables[p.group_by].person:
        p.op, p.reason = "handoff", "it involves someone's private details"
        return p
    own = any(f.op in ("eq", "in") and len(f.values) == 1 and (c := schema.col(f.column)).is_id and (c.unique or c.pk) and c.table in schema._transaction for f in p.filters)
    keys = p.asks + [x for x in (p.order_by, p.group_by) if x and schema.col(x)] + [f.column for f in p.filters]
    record = next((t for t in [p.entity] + [k.rpartition(".")[0] for k in keys] if t in schema._transaction), None)
    if record and not own and p.op in ("list", "lookup", "rank", "details", "difference"):
        p.op, p.reason = "clarify", schema.tables[record].noun
    return p


SELF_CONTAINED = re.compile(r"\b(do you|do u|does|have you|is there|are there|got any|any|show|list|which|who|what|where|when|how|kya|kaun|kaunsa|kaunsi|kitna|kitne|kitni|kab|kahan|milega|milegi|hai|chahiye)\b")


def elliptical(schema: Schema, prev: Plan, alone: Plan, message: str, noun: str | None = None) -> bool:
    """Is this message incomplete without the one before it? `alone` is how it reads on its own, `noun` the table it names."""
    text = " ".join(words(message))
    if alone.op in ("smalltalk", "handoff", "text"):
        return False
    label = lambda k: schema.tables[k.rpartition(".")[0]].label == k.rpartition(".")[2]
    kindlike = lambda k: label(k) or "category" in schema.col(k).concepts
    subject = bool(noun) or any(f.op == "in" and kindlike(f.column) and not _place(schema, f.column) for f in alone.filters) or any(k.role == "table" for k in alone.links)
    by_number = any(schema.col(f.column).is_id for f in alone.filters)
    complete = not alone.missing and alone.op != "clarify"
    starter = STARTER.match(text)
    rest = text[starter.end():] if starter else text
    if by_number or re.match(r"(something|anything|any \w+|kuch) (for|to|with)\b", text) and not PRONOUN.search(text):
        return False
    if subject:
        if starter:
            return not (complete and SELF_CONTAINED.search(rest))
        if re.match(r"(is|are|does|do|can)\b", text) or any(stem(w) in ANYTHING for w in text.split()):
            return False  # 'is the Stone House available', 'decor options'
        content = [w for w in text.split() if w not in FILLER]
        # 'beds?' after a question about sofas; 'beds under 30k' is a question of its own
        return complete and len(alone.filters) == 1 and not alone.asks and alone.op in ("list", "sum") and len(content) <= 3 and not SELF_CONTAINED.search(rest) \
            and not noun and not any(k.role == "table" for k in alone.links)
    if (PRONOUN.search(text) and not re.search(r"\bis (it|this|that) (possible|true|ok|okay)\b", text)) or starter:
        return True
    if alone.missing or complete and (len(alone.filters) > 1 or prev.entity in schema._transaction):
        return False  # two conditions, as in '2 bhk in Baner', make a question of their own
    bare = alone.op == "rank" and not alone.filters and re.match(r"(and )?(which|what|kaunsa|kaunsi)( one| wala| wali)?( is| are)?( the| sabse)? ", text)
    if complete and alone.asks and re.match(r"(which|where|who)\b", text) and not bare:
        return False
    near = {prev.entity, *(f.column.rpartition(".")[0] for f in prev.filters), *(schema.parents(prev.entity) if prev.entity else [])}
    near |= {n for t in list(near) if t for n, _, up in schema.near.get(t, []) if not up and not _place(schema, f"{n}.{next(iter(schema.tables[n].columns))}")}
    if bare:
        return True  # 'which is the cheapest' means the cheapest of those just listed
    if alone.asks and any(k.rpartition(".")[0] not in near for k in alone.asks):
        return False  # 'what are your timings' after a question about a sofa
    if alone.asks and alone.filters and complete and {k.rpartition(".")[0] for k in alone.asks} == {f.column.rpartition(".")[0] for f in alone.filters} and _place(schema, alone.filters[0].column):
        return False  # 'timings in pune'
    trait = {"color", "size", "material", "status", "language", "level", "mode", "weight", "date", "model", "brand"}
    if alone.asks and complete and any(f.op == "in" and not _place(schema, f.column) and not schema.col(f.column).concepts & trait for f in alone.filters):
        return False  # 'surgery cost' names its own subject; 'price in blue' does not
    return bool(alone.asks or alone.filters) or alone.op in ("rank", "count", "avg")


def merge(schema: Schema, prev: Plan, new: Plan, message: str, last_item: Filter | None) -> Plan:
    """Apply a follow-up to the previous plan: changed conditions replace old ones on the same column, the rest is kept."""
    text = " ".join(words(message))
    pronoun = PRONOUN.search(text)
    label = lambda k: schema.tables[k.rpartition(".")[0]].label == k.rpartition(".")[2]
    named = any(f.op == "in" and label(f.column) and f.column.rpartition(".")[0] == prev.entity for f in new.filters)
    real_op = new.op in ("rank", "count", "avg", "difference", "text") or (new.op == "sum" and new.note != "availability") or bool(new.asks and new.note != "availability")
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
        out.position = prev.position
        out.group_by, out.entity, out.note = prev.group_by, prev.entity, prev.note
        if new.op == "sum" and prev.op in ("list", "details"):
            out.op, out.asks, out.entity, out.group_by, out.note, out.limit = new.op, new.asks, new.entity, new.group_by, new.note, new.limit
    elif out.op == "lookup" and not out.asks:
        out.asks = prev.asks
    flags = [f for f in new.filters if f.op == "is"]
    if use_item and flags and len(flags) == len(new.filters) and not real_op:  # 'does it have a projector': report the yes or no of that item
        home = last_item.column.rpartition(".")[0]
        if all(f.column.rpartition(".")[0] in [home] + schema.parents(home) for f in flags):
            out.op, out.entity, out.asks, out.filters = "lookup", home, list(dict.fromkeys(f.column for f in flags)), [last_item]
            out.order_by, out.group_by, out.note = None, None, ""
    if out.entity is None or out.op == "count" and new.op != "count":
        out.entity = prev.entity
    out.links = new.links + [Link(said="(earlier message)", role="condition", to=f"{f.column} = {', '.join(map(str, f.values[:3]))}") for f in old]
    out.missing = [m for m in new.missing if m != "what to count"]
    return out


def _place(schema, key):
    c = schema.col(key)
    return bool({"store", "branch", "city", "area", "warehouse", "location", "site", "outlet", "centre", "center", "counter", "showroom", "campus", "locality", "zone"} & (set(c.tokens) | set(schema.tables[c.table].tokens)))
