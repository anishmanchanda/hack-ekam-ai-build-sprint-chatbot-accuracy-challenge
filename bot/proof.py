"""Is the reply made of facts we hold? problems() lists what in a reply can't be traced to the rows, the policies or the conversation.

evidence() works out what may be said, misplaced() checks that a figure belongs to the thing the sentence names. No model is used here.
"""
import calendar
import datetime as dt
import re
from decimal import Decimal, InvalidOperation
from itertools import combinations
from types import SimpleNamespace

from wordfreq import zipf_frequency

from . import db
from .lexicon import GENERAL

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
now_date = lambda: dt.datetime.now(IST).date()


NUM = re.compile(r"(?:(?<![\w.])|(?<=\brs)|(?<=\brs\.)|(?<=\binr))\d+(?:,\d+)*(?:\.\d+)?", re.I)


def number(x):
    try:
        return Decimal(x.replace(",", "").rstrip(".")).normalize()
    except InvalidOperation:
        return None


MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|(?-i:May)|may(?!\s+[a-z])|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
SPAN = re.compile(r"\s*(%|per ?cent|(calendar |working |full )?(day|week|month|year|night|hour|minute|hr|min)s?\b|(din|ghant[ae]|hafte|mahin[ae]|saal|raat)\b)", re.I)
WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {"fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50}
WORD_N = re.compile(rf"\b({'|'.join(WORDS)})\b", re.I)
UNITS = {"hr": "hour", "ghante": "hour", "ghanta": "hour", "min": "minute", "din": "day", "night": "day", "raat": "day", "hafte": "week", "mahine": "month", "mahina": "month", "saal": "year"} | {u: u for u in "hour minute day week month year".split()}
DUE = r"\b(so|by|before|until|till?|tak|within|after|today|aaj|check(?:s|ing)?[ -]?out|return\w*|valid|cover\w*|expir\w*|ends?|last|latest|deadline|late|(?:day|night|week|month|hour|year)s?|din|hafte|mahine)\b"  # words that lead to a date worked out from another
LOOSE = {"", "to", "or", "and", "aur", "se", "calendar", "working", "full"}  # what may stand between a number and its unit
TIMES = {"k": 1000, "thousand": 1000, "hazaar": 1000, "hazar": 1000, "lakh": 100000, "lac": 100000, "crore": 10000000, "cr": 10000000}
SHORT = re.compile(r"\s?(k|thousand|hazaa?r|lakh|lac|crore|cr)s?\b", re.I)
OPENERS = GENERAL | set("""nahin dono kal aaj yahan wahan hamare hamara hamari humare humara iska iski iske uska uski uske isme ismein usme sabse bilkul maaf kripya agar lekin filhal namaste
theek sirf har sabhi pehle phir jaldi kyunki isliye toh matlab yaani dhanyavaad shukriya""".split())
DAY = re.compile(rf"\b(?P<iso>\d{{4}}-\d\d-\d\d)\b|\b(?P<dmy>\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{4}})\b|\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{MON}),?(?:\s+(?P<y>\d{{4}})\b)?|\b(?P<m2>{MON})\s+(?:(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*[%:])(?:,?\s+(?P<y2>\d{{4}})\b)?|(?P<y3>\d{{4}})\b)", re.I)
CLOCK = re.compile(r"(?<![\w:.,])(\d{1,2})(?:[:.]([0-5]\d))?\s*(?:(a|p)\.?m\b\.?|(baje|o'?clock)\b)|(?<![\w:.,])([01]?\d|2[0-4]):([0-5]\d)(?::\d\d)?\b(?!\s*[ap]\.?m)", re.I)


def said_days(text):
    """Dates a person writes: (start, end, date, was the year given, is it only a month). Without a year, the nearest one is meant."""
    out, today = [], now_date()
    for x in DAY.finditer(text):
        g = x.groupdict()
        try:
            if g["iso"]:
                day, full = dt.date.fromisoformat(g["iso"]), True
            elif g["dmy"]:
                d, m, y = map(int, re.split(r"[/-]", g["dmy"]))
                day, full = dt.date(y, m, d), True
            else:
                m, d, y = MONTHS[(g["m"] or g["m2"])[:3].lower()], int(g["d"] or g["d2"] or 1), g["y"] or g["y2"] or g["y3"]
                day, full = min((dt.date(int(y) if y else today.year + k, m, d) for k in ((0,) if y else (0, 1, -1))), key=lambda v: abs((v - today).days)), bool(y)
        except ValueError:
            day, full = None, True
        out.append((x.start(), x.end(), day, full, bool(g["y3"])))
        at = x.start()
        while day and not g["y3"] and (more := re.search(r"(?<![\w.,:])(\d{1,2})(?:st|nd|rd|th)?\s*(?:,|and|&|to|-|–|aur|or|se)\s*$", text[:at])):  # 6, 9 and 16 January
            at = more.start()
            try:
                out.append((at, more.end(1), day.replace(day=int(more[1])), full, False))
            except ValueError:
                break
    return out


def said_times(text):
    """Times of day: (start, end, the minutes of the day it can mean)."""
    out = []
    for x in CLOCK.finditer(text):
        h, m, half = int(x[1] or x[5]), int(x[2] or x[6] or 0), (x[3] or "").lower()
        if h > 24 or half and not 0 < h < 13:
            continue
        out.append((x.start(), x.end(), {(h % 12 + 12 * (half == "p")) * 60 + m} if half else {h * 60 + m, h % 12 * 60 + m, (h % 12 + 12) * 60 + m} if h < 13 else {h * 60 + m}))
        first = re.search(r"(?<![\w:.,])(\d{1,2})(?:[:.]([0-5]\d))?\s*(?:-|–|to|se)\s*$", text[:x.start()])  # 5 to 8 PM
        if first and int(first[1]) < 24:
            h, m = int(first[1]), int(first[2] or 0)
            out.append((first.start(), first.end(), {h * 60 + m, (h % 12) * 60 + m, (h % 12 + 12) * 60 + m}))
    return out


def blank(text, spans):
    for a, b in spans:
        text = text[:a] + "~" * (b - a) + text[b:]
    return text


def plain_text(text):
    """The text without its dates and times, whose digits are not quantities."""
    return blank(text, [x[:2] for x in said_days(text) + said_times(text)])


def figures(text, pattern=r"\d[\d,]*(?:\.\d+)?"):
    """(start, end, value, the unit after it) of the numbers in a text, 15k and 'two' included."""
    text = plain_text(text)
    for m in re.finditer(pattern, text, re.I):
        n, k = number(m[0]), SHORT.match(text[m.end():])
        if n is not None:
            unit = re.match(r"\s*([a-z]+)", text[m.end() + (k.end() if k else 0):], re.I)
            yield m.start(), m.end(), (n * TIMES[k[1].lower()]).normalize() if k else n, unit[1].lower().rstrip("s") if unit else ""
    for m in WORD_N.finditer(text):
        unit = re.match(r"\s*([a-z]+)", text[m.end():], re.I)
        yield m.start(), m.end(), Decimal(WORDS[m[1].lower()]), unit[1].lower().rstrip("s") if unit else ""


def later(d, months):
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def numeric(v):
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) and Decimal(str(v)).is_finite()


def amounts(r):
    """The numbers of one row, 'Rs. 280' included, but not the 150 of '150 g'."""
    return [Decimal(str(v)) for v in r if numeric(v)] + [db.text_number(v) for v in r if isinstance(v, str) and re.fullmatch(r"\s*(?:rs\.?|inr|₹|\$|€|£)?\s*\d[\d,]*(?:\.\d+)?\s*(?:/-)?\s*", v, re.I)]


def cells(r):
    """The figures of one row: its numbers, and those inside its texts."""
    return [Decimal(str(v)) for v in r if numeric(v)] + [f[2] for v in r if isinstance(v, str) for f in figures(v, NUM.pattern)]


def moments(r):
    """The dates and the times of day in one row."""
    days = {v.date() if isinstance(v, dt.datetime) else v for v in r if isinstance(v, dt.date) and 1900 < v.year < 2200}  # 9999-12-31 means no end
    clock = {v.hour * 60 + v.minute for v in r if isinstance(v, (dt.time, dt.datetime))}
    for v in r:
        if isinstance(v, str) and len(v) < 60:
            days |= {x[2] for x in said_days(v)} - {None}
            exact = re.fullmatch(r"\s*(\d{1,2}):(\d\d)(:\d\d)?\s*", v)  # a stored 09:00 is the morning
            clock |= {int(exact[1]) * 60 + int(exact[2])} if exact else set().union(*(x[2] for x in said_times(v)))
    return days, clock


def evidence(rows, texts, tables, stated, cash):
    """What a reply may say. base: numbers in the evidence; made: numbers that follow from it by one sensible step; ratio, more, off: percentages that do; own: numbers in the rows; span: lengths of time, by unit;
    days, clock: dates and times of day; due: dates a length of time leads to; ends, after: times that a length in the row, or in a text, leads to.
    Only figures of one row, or a figure and something the customer or a policy said, are put together, and only when the reply gives one of the two: any two numbers in a long table would make almost anything."""
    base, ratio, more, off, today = set(), set(), set(), set(), now_date()
    for r in rows:
        base |= {number(str(round(n, k))) for n in cells(r) for k in (0, 1, 2)} | {n.normalize() for n in cells(r)}
    own_figures = set(base)
    told = [f for t in texts for f in figures(t)]
    said = {f[2] for f in told}
    shares = {number(n) for t in texts for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|per ?cent)", t)} - {None}
    unit = lambda *names: {int(n) for *_, n, u in told if u in names and n == n.to_integral() and 0 < n < 400}
    spoken = {x[2] for t in texts for x in said_days(t)} - {None}
    for t in texts:
        spoken |= {today + dt.timedelta(1)} if re.search(r"\b(tomorrow|kal)\b", t, re.I) else set()
    hours = unit("hour", "hr", "ghante", "ghanta")
    shift = unit("day", "night", "din", "raat", *LOOSE - {""}) | {n // 24 for n in hours if n % 24 == 0} | {7 * n for n in unit("week", "hafte")}
    months = unit("month", "mahine", "mahina") | {12 * n for n in unit("year", "saal")}
    small = {int(n) for *_, n, u in told if (u in UNITS or u in LOOSE) and n == n.to_integral() and 0 < n < 400}
    small |= {n // 24 for n in small | {int(x) for r in rows for x in cells(r) if x == x.to_integral() and 0 < x < 400} if n % 24 == 0}  # 48 hours is 2 days
    made, spans, days, due, clock, after, ends = set(), set(), {today}, set(), set(), set(), set()
    for t in texts:
        clock |= set().union(*(x[2] for x in said_times(t)))
    for r in rows + [()]:
        own_days, own_clock = moments(r)
        near = own_days | spoken | {today}
        days |= near
        clock |= own_clock
        spans |= {Decimal(abs((a - b).days)) for a in near for b in near if a != b}
        ints = {int(x) for x in r if numeric(x) and x == int(x) and 0 < x < 400}
        for d in near:
            for n in shift | {x for x in ints if x < 32} | {x // 24 for x in ints if x % 24 == 0}:
                (days if d in spoken else due).update({d + dt.timedelta(n), d - dt.timedelta(n)})
            due |= {later(d, n) for n in months | {x for x in ints if x < 121}} if d in own_days | spoken else set()
        for c in own_clock:
            ends |= {(c + n) % 1440 for n in {60 * h for h in ints if h < 13} | ints}
            after |= {(c + k * n) % 1440 for k in (1, -1) for n in {60 * h for h in hours} | unit("minute", "min")}
        made |= {Decimal((a - b) % 1440) for a in own_clock for b in own_clock if a != b}  # how long it takes, in minutes
    base |= said | {Decimal(len(rows))}
    lasting = spans | set(map(Decimal, small))
    span = {"day": set(spans), "minute": set(made)}
    whole = lasting | own_figures | made
    for u, k in (("hour", 60), ("day", 24), ("week", 7), ("year", 12)):  # 48 hours is 2 days, 24 months are 2 years
        span[u] = span.get(u, set()) | {n / k for n in whole if n and n % k == 0}
    made |= lasting
    asked = {f[2] for t in texts if len(t) < 400 and not t.startswith("[") for f in figures(t)}  # the customer's numbers; notes() starts with a [table]
    times, policy = {n for n in stated | asked if n <= 400 and n == n.to_integral()}, {n for n in said if n >= 10} & cash
    rent = {n for *_, n, u in told if u in ("day", "din") and n < 31}
    for r in rows:
        own = list(dict.fromkeys(amounts(r)))[:14]
        for a in own:
            made |= {a * n for n in times if a != 1} | {a + n for n in policy} | {a / 12, a / 7} | {a * n / 30 for n in rent if a >= 1000}
            for q in shares:
                made |= {a * q / 100, a - a * q / 100, a + a * q / 100}
            for b in own:
                if a != b and (a in stated or b in stated):
                    made |= {a * b} | ({a + b, abs(a - b)} if b and a and max(a, b) <= 10 * min(a, b) else set())  # not a price less its weight
                off |= {100 - a / b * 100} if 0 < a < b else set()  # 4,000 instead of 5,000 is 20% off
                if b and (a in stated or b in stated):
                    ratio |= {a / b * 100, 100 - a / b * 100} if a < b else set()
    made |= {n * k for n in policy for k in times}
    for col in ([r[i] for r in t if i < len(r) and r[i] is not None] for t in (tables or [rows]) for i in range(max(map(len, t), default=0))):
        base |= {Decimal(len(col)), Decimal(len(set(col)))}  # "5 stores have it"
        nums = [n for n in map(figure_of, col) if n is not None]  # 'Rs. 280' is a figure too
        if nums:
            base.add(number(str(round(sum(nums), 2))))
            made.add(sum(nums) / len(nums))
            if len(set(nums)) <= 12:
                made |= {abs(a - b) for a in nums for b in nums if a in stated or b in stated}
                off |= {100 - a / b * 100 for a in nums for b in nums if 0 < a < b}
                ratio |= {100 - a / b * 100 for a in nums for b in nums if 0 < a < b and (a in stated or b in stated)}
                more |= {a / b * 100 - 100 for a in nums for b in nums if 0 < b < a and (a in stated or b in stated)}
            made |= {abs(sum(nums) - n) for n in policy}
    tidy = lambda ns: {number(str(round(n, k))) for n in ns for k in (0, 1, 2)}
    return SimpleNamespace(base={b.normalize() for b in base if b is not None}, made=tidy(made), ratio=tidy(ratio), more=tidy(more), off=tidy(off), own=own_figures, span={u: tidy(ns) for u, ns in span.items()}, told=told, days=days, due=due, clock=clock, after=after, ends=ends)


CUT = re.compile(r",\s+|\s+(?:and|aur|but|while|whereas|or|lekin)\s+", re.I)


def figure_of(v):
    return Decimal(str(v)).normalize() if numeric(v) else db.text_number(v).normalize() if isinstance(v, str) and db.text_number(v) is not None else None


def misplaced(answer, tables, known, labels=frozenset()):
    """Figures, dates and times that are in the data, but not for the thing the sentence names: '18 at Koramangala' when the 18 are at Anna Nagar.
    In a sentence about several things, each part that names one of them is held to that one. A word of a column's name (labels) names no thing: 'a limit of 50,000' is not about the plan with 'No limit'."""
    bad, today = [], now_date()
    held = []  # per table: per row, the figures, dates and times in it; per column, its texts and the words that tell them apart
    for t in tables:
        names = {}
        for i in range(len(t[0]) if t else 0):
            vals = {r[i] for r in t if isinstance(r[i], str) and len(r[i]) < 60 and r[i].lower() not in ("yes", "no", "none", "true", "false")}
            toks = {v: {w.rstrip("s") for w in re.findall(r"[a-z0-9]{3,}", v.lower())} for v in vals}
            names[i] = {v: ({x for x in w if not x.isdigit() and x not in labels and x + "s" not in labels and sum(x in o for o in toks.values()) == 1}, re.compile(rf"(?<!\w){re.escape(v.lower())}(?!\w)")) for v, w in toks.items()}
        held.append((t, names, [({figure_of(v) for v in r} - {None}, *moments(r)) for r in t]))

    def named(part, names, dates):
        got = {}
        words = {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", part.lower())}
        for i, vals in names.items():
            whole = {v for v, (_, p) in vals.items() if p.search(part.lower())}
            hit = {v for v, (own, _) in vals.items() if own & words} | {v for v in whole if not any(v != o and v.lower() in o.lower() for o in whole)}
            if hit:
                got[i] = hit
        mine = {x[2] for x in said_days(part) if x[2] in dates}
        return got | ({"day": mine} if mine else {})

    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])|;", answer):
        marks = [(a, b, "day", d) for a, b, d, _, month in said_days(sentence) if d and d != today and not month] + [(a, b, "time", c) for a, b, c in said_times(sentence)]
        marks = [m for m in marks if not re.search(r"\b(by|before|until|till)\s+$", sentence[:m[0]], re.I)]
        clear = plain_text(sentence)
        marks += [(m.start(), m.end(), "n", number(m[0])) for m in NUM.finditer(clear) if number(m[0]) is not None and not SHORT.match(clear[m.end():]) and not re.match(r"\s*(less|more|extra|cheaper|off|zyada|kam|sasta)\b", clear[m.end():], re.I)]
        cuts = [0] + [m.end() for m in CUT.finditer(sentence)] + [len(sentence)]
        parts, words = list(zip(cuts, cuts[1:])), {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", sentence.lower())}
        named_in = []  # per table: what the sentence names, and what each part of it names
        for t, names, facts in held:
            dates = set().union(*(f[1] for f in facts))
            named_in.append((named(sentence, names, dates), [named(sentence[a:b], names, dates) for a, b in parts]))
        for a, b, kind, v in marks:
            if kind == "n" and v in known:
                continue
            at, seen, fits = next(k for k, p in enumerate(parts) if a < p[1]), False, False
            for (t, names, facts), (whole, split) in zip(held, named_in):
                has = [v in f[0] if kind == "n" else v in f[1] if kind == "day" else bool(v & f[2]) for f in facts]
                if not any(has):
                    continue
                seen, want = True, {}
                several = min((k for k, p in enumerate(split) for i in p if len(whole.get(i, ())) > 1), default=None)  # where the list of things starts
                for i, vals in whole.items():
                    if i == "day" and kind == "day":
                        continue
                    if len(vals) > 1:
                        vals, k = split[at].get(i, set()), at - 1
                        if vals and k >= 0 and not split[k].get(i) and any(parts[k][0] <= m[0] < parts[k][1] for m in marks):  # Rs 1, Rs 2 and Rs 3 for A, B and C
                            continue
                        while vals and k >= 0 and not any(parts[k][0] <= m[0] < parts[k][1] for m in marks):  # A and B have 8 each
                            vals, k = vals | split[k].get(i, set()), k - 1
                    elif i not in split[at] and (several is not None and not any(i in p for p in split[:several]) or i != "day" and not any(names[i][v][0] & words for v in vals)):
                        continue  # a colour or town given for one of the others, or "Oslo 2 Seater is ..., and the 3 Seater is ..."
                    if vals:
                        want[i] = vals
                fits = fits or any(h and all((bool(f[1] & v2) if i == "day" else r[i] in v2) for i, v2 in want.items()) for h, r, f in zip(has, t, facts))
            if seen and not fits:
                bad.append(sentence[a:b])
    return bad


def problems(answer, rows, texts, s, tables=None, heads=""):
    """heads: the names of the columns the rows came from. They hold units, such as per_500g and sum_insured_lakh."""
    heads = heads.replace("_", " ").lower()
    texts = texts + [heads] if heads else texts
    paise = [(c.low, c.high) for t in (s.tables.values() if s else ()) for c in t.columns.values() if c.scale and float(c.scale) == 0.01 and c.low is not None]
    if paise:
        rupees = lambda t: [tuple(r) + tuple(Decimal(v) / 100 if type(v) is int and any(a <= v <= b for a, b in paise) else None for v in r) for r in t]
        rows, tables = rupees(rows), None if tables is None else [rupees(t) for t in tables]
    stated = {f[2] for f in figures(answer)}
    cash = {number(x) for x in re.findall(r"(?:\brs\.?|\binr|₹|\$|€|£)\s*(\d[\d,]*(?:\.\d+)?)", answer, re.I)}
    e = evidence(rows, texts, tables, stated, cash)
    base, made, days, clock = e.base, e.made, e.days, e.clock
    bad, fine, clean = [], set(), answer
    known = " ".join([str(v) for r in rows for v in r] + texts).lower()
    held = re.sub(r"[ ()+-]", "", known)
    if s and hasattr(s, "_records"):  # the names of what is sold are the business's own words, even where no query brought them back
        known += " " + " ".join(str(v) for n, t in s.tables.items() if n not in s._records and not t.person for c in t.columns.values() if c.kind == "text" and not (c.private or c.contact or c.long_text) for v in c.values).lower()
    for m in re.finditer(r"\+?(?<!\w)\d{2,}(?:[ -]\d{2,})+(?!\w)|\b[A-Z]{1,5}-?\d{3,}\b|(?<![\w.,])\d{8,}\b", answer):  # phone numbers, PNR4401
        digits = re.sub(r"[ +-]", "", m[0]).lower()
        if len(re.sub(r"\D", "", digits)) < 8 and digits[0].isdigit() or re.match(r"\d{4}-\d\d-\d\d", m[0]):
            continue
        clean = blank(clean, [m.span()])
        if digits not in held and not (digits[0].isalpha() and number(re.sub(r"\D", "", digits)) in base) and (not digits.startswith("91") or digits[2:] not in held):
            bad.append((m[0], None, False))
    for a, b, d, full, month in said_days(clean):  # the day may be right and the month wrong
        week = re.search(rf"\b({'|'.join(WEEK)}),?\s*(?:the\s+)?$", clean[:a], re.I)
        coming = week and week[1].lower() in known and d and 0 <= (d - now_date()).days < 8
        lead = re.split(r"[.!?]\s", clean[:a])[-1]
        told = days | (e.due if re.search(DUE, lead[max((x[1] for x in said_days(lead)), default=0):], re.I) else set())
        if d is None or week and WEEK[d.weekday()] != week[1].lower() or not coming and not any((d.month == x.month) and (month or d.day == x.day) and (d.year == x.year or not full) for x in told):
            bad.append((clean[a:b], None, False))
    for a, b, c in said_times(clean):
        if not c & clock and not (c & (e.after | e.ends) and (re.search(r"\b(by|until|till|before|over|(?:ends?|finish\w*|reach\w*)(?: at| by)?)\s+$", clean[:a], re.I) or re.match(r"\s*(tak|se pehle)\b", clean[b:], re.I))) and not (c & e.ends and re.search(r"(\bto|-|–)\s*$", clean[:a])):
            bad.append((clean[a:b], None, False))
    clean = plain_text(clean)
    if Decimal(24) in base:
        clean = re.sub(r"\b24 ?[x/] ?7\b", "~~~~", clean)
    for m in re.finditer(r"\b(\d+) ?(?:hours?|hrs?|h|ghant[ae]) ?(?:and |aur )?(\d+) ?(?:minutes?|mins?|m)\b", clean):  # 2 hours 18 minutes
        if Decimal(int(m[1]) * 60 + int(m[2])).normalize() not in base | made:
            bad.append((m[0], None, False))
        clean = blank(clean, [m.span()])
    for m in list(NUM.finditer(clean)) + [w for w in WORD_N.finditer(clean) if w[1].lower() != "one" and SPAN.match(clean[w.end():])]:
        n, rest, k = number(m[0]) if m[0][-1].isdigit() else Decimal(WORDS[m[0].lower()]), clean[m.end():], SHORT.match(clean[m.end():])
        if n is None:
            continue
        money = bool(re.search(r"(?:\brs\.?|\binr|₹|\$|€|£|rupees)\s*$", clean[:m.start()], re.I) or re.match(r"\s*(/-|rs\b|rupees|rupaye|inr\b)", rest, re.I))
        if k:  # 1.2 lakh for 1,18,900: right as far as it is written
            unit = TIMES[k[1].lower()]
            v, near = n * unit, min(Decimal(unit) / 2 / 10 ** len(m[0].partition(".")[2]), n * unit / 40)
            hit = next((x for x in base if abs(x - v) <= near), v if v.normalize() in made else None)
            if hit is not None or n in e.own and re.search(rf"\b{k[1]}s?\b", heads, re.I):  # 25, in a column counted in lakh
                fine.add(v if hit is None else hit)
            else:
                bad.append((m[0], v.normalize(), True))
            continue
        weight, long = re.match(r"\s*(kgs?|kilos?|litres?|liters?|l|km)\b", rest, re.I), re.match(r"\s*(hours?|hrs?|ghant[ae])\b", rest, re.I)
        other = weight and n and (n * 1000).normalize() in base or re.match(r"\s*(gm?s?|grams?|ml|met(?:er|re)s?|m)\b", rest, re.I) and (n / 1000).normalize() in base or long and n and (n * 60).normalize() in base
        hour = 0 < n < 13 and n == n.to_integral() and re.search(r"\b(at|from|till?|until|around|by|before|after|between|se)\s+$", clean[:m.start()], re.I) and {int(n) % 12 * 60, int(n) % 12 * 60 + 720} & clock
        day = re.match(r"(st|nd|rd|th)\b", rest) and any(x.day == n for x in days)
        year = re.fullmatch(r"20\d\d", m[0]) and any(x.year == n for x in days)
        after = SPAN.match(rest)
        length = after and re.match(r"\s*(?:(?:calendar|working|full) )?([a-z]+?)s?\b", rest, re.I)
        length = length and UNITS.get(length[1].lower())
        if length:  # "15 hours" is not backed by 15 kg
            good = n in e.own or n in e.span.get(length, ()) or any(v == n and (u in LOOSE or UNITS.get(u) == length) for *_, v, u in e.told) or length == "month" and n * 4 in stated & e.own
        else:
            # "14 left" must be in the data itself. Money and shares may be worked out, and so may larger sums, and 22 kg - 15 kg.
            mine = next((u for a, _, _, u in figures(clean) if a == m.start()), "")
            like = {v for *_, v, u in e.told if u and u == mine}
            sized = re.match(r"\s*(kgs?|kilos?|gm?s?|grams?|ml|l|litres?|liters?|km|cm|mm|inch(?:es)?|ft|feet|sq)\b", rest, re.I)
            good = n in (e.own | {v for *_, v, _ in e.told} if sized else base) or not sized and n and (n >= 100 or money or after) and n in made or after and (n in e.ratio or n in e.off and re.match(r"\s*(%|per ?cent)\s*(off|discount|less|cheaper|lower|saving|kam|sasta)", rest, re.I) or n in e.more and re.match(r"\s*(%|per ?cent)\s*(more|higher|costlier|extra|zyada|mehenga)", rest, re.I)) or any(abs(a - b) == n for a in like for b in like)
        if good or other or hour or day or year:
            fine.add(n)
            continue
        bad.append((m[0], n, money))
    percent = {number(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|per ?cent)", clean)} & fine
    count = {n for n in stated if n in base | made and 1 < n <= 400 and n == n.to_integral()}
    for _ in range(3):  # a total of figures the reply itself gives: 21,300 + 5,400 = 26,700, or 10 of them less 5%
        parts = sorted((f for f in fine if f >= 10), reverse=True)[:12]
        sums = {a + b for a, b in combinations(parts, 2)} | {abs(a - b) for a in parts for b in parts} | {a + b + c for a, b, c in combinations(parts, 3)}
        sums |= {a * 2 for a in parts if a >= 100}  # the fee, and as much again as a deposit
        sums |= {a * k for a in parts + list(count) for k in count} | {a / k for a in parts for k in count} | {a * q / 100 for a in parts for q in percent} | {a - a * q / 100 for a in parts for q in percent}
        sums |= {(a - a * q / 100) * k for a in parts for q in percent for k in count}
        sums = {number(str(round(x, k))) for x in sums for k in (0, 2)}
        right = [x for x in bad if x[1] is not None and x[1] in sums and (x[1] >= 100 or x[2])]
        fine |= {x[1] for x in right}
        bad = [x for x in bad if x not in right]
    bad = [x[0] for x in bad]
    bad += misplaced(answer, tables if tables is not None else [rows], {f[2] for t in texts for f in figures(t)}, set(re.findall(r"[a-z0-9]+", heads)))
    for m in re.finditer(r"[A-Z][a-z]{2,}", answer):
        w, start = m[0].lower(), m.start() == 0 or re.search(r"(?<!Dr)(?<!Mr)(?<!Ms)(?<!Mrs)[.!?]\s+$", answer[:m.start()])
        if w not in known and w.rstrip("s") not in known and not (start and w in OPENERS) and zipf_frequency(w, "en") < (3.0 if start else 4.2) and not re.match(r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun", w):
            bad.append(m[0])
    return list(dict.fromkeys(bad))
