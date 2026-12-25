"""Applies the contest's scoring (+2, +1, 0, -3) to the generated question sets and writes evaluation/results.json."""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from bot import db, engine, planner_llm
from bot.reply import canon

from .cases import CASES, FIFTH, FINAL, FIRST_CHECK, FOURTH, HANDOFF, HELD_OUT, NONE, SIXTH


def norm(v):
    s = db.show(v).lower().replace("₹", "").strip()
    try:
        return canon(str(float(s.replace(",", ""))))
    except ValueError:
        return s


def judge(ref, dsn, a):
    """Returns (verdict, points, strict points, expected). Strict also takes 3 points for a confident wrong answer to an answerable question."""
    if ref == HANDOFF:
        return ("right hand-off", 1, 1, "hand-off") if a.kind == "handoff" else ("vague", 0, 0, "hand-off") if a.kind in ("clarify", "smalltalk") else ("made-up", -3, -3, "hand-off")
    if ref == NONE:
        return ("correct", 2, 2, "factual no") if a.kind == "none" or a.text.startswith("Not according to our records") else ("needless hand-off", 0, 0, "factual no") if not a.facts else ("wrong", 0, -3, "factual no")
    _, rows = db.run(dsn, ref, [])
    want = {norm(v) for r in rows for v in r if v is not None}
    expected = "; ".join(" ".join(db.show(v) for v in r) for r in rows)
    if not rows:
        return ("correct", 2, 2, "factual no") if a.kind == "none" or a.text.startswith("Not according to our records") else ("wrong", 0, -3, "factual no")
    if a.kind in ("handoff", "clarify", "smalltalk"):
        return ("needless hand-off" if a.kind == "handoff" else "vague"), 0, 0, expected
    got = {norm(p["cell"]) for p in a.parts if "cell" in p}
    texts = {w for w in want if not w[:1].isdigit() and w not in ("yes", "no")}
    # An item the reference does not list is a wrong answer, even next to the right ones.
    extra = {norm(p["cell"]) for p in a.parts if "cell" in p and texts and is_name(p, a)} - want if texts and not any(len(t) > 40 for t in texts) else set()
    named = {norm(x) for f in (a.plan.filters if a.plan else []) for x in f.values}
    if want <= got and not (extra - named):
        return "correct", 2, 2, expected
    return "wrong", 0, -3, expected


def is_name(part, a):
    return part["source"].count(".") == 1 and a.columns and part["source"] == a.columns[0]


def run(base, sets, which):
    out = {}
    for name, cases in sets.items():
        dsn, items, conv = f"{base}/{name}", [], None
        for i, (msg, ref) in enumerate(cases):
            if not msg.startswith((">", "|")):
                conv = f"eval-{name}-{i}"
            a = engine.answer(dsn, msg.lstrip(">| "), conv)
            verdict, pts, strict, expected = judge(ref, dsn, a)
            items.append({"message": msg, "reply": a.text, "kind": a.kind, "expected": expected, "verdict": verdict, "points": pts, "strict": strict, "ms": a.ms, "planner": a.plan.planner if a.plan else "rules"})
        best = sum(1 if r == HANDOFF else 2 for _, r in cases)
        tally = {v: sum(x["verdict"] == v for x in items) for v in ("correct", "right hand-off", "needless hand-off", "vague", "wrong", "made-up")}
        out[name] = {"set": which, "messages": len(items), "points": sum(x["points"] for x in items), "strict": sum(x["strict"] for x in items), "max": best, "tally": tally, "items": items}
    return out


def planner_name():
    names = [p[2] for p in planner_llm.providers()]
    return "rules, then " + ", then ".join(names) if names else "rules only, no model"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="postgresql://demo@127.0.0.1:13781")
    ap.add_argument("--set", choices=["dev", "first-check", "held-out", "fourth", "fifth", "sixth", "final", "all"], default="all")
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    o = ap.parse_args()
    res = {}
    if o.set in ("dev", "all"):
        res |= run(o.base, {k: v for k, v in CASES.items() if not o.only or k in o.only.split(",")}, "development")
    if o.set in ("first-check", "all"):
        res |= run(o.base, {k: v for k, v in FIRST_CHECK.items() if not o.only or k in o.only.split(",")}, "first check")
    if o.set in ("held-out", "all"):
        res |= run(o.base, {k: v for k, v in HELD_OUT.items() if not o.only or k in o.only.split(",")}, "held-out")
    if o.set in ("fourth", "all"):
        res |= run(o.base, {k: v for k, v in FOURTH.items() if not o.only or k in o.only.split(",")}, "fourth pair")
    if o.set in ("fifth", "all"):
        res |= run(o.base, {k: v for k, v in FIFTH.items() if not o.only or k in o.only.split(",")}, "fifth pair")
    if o.set in ("sixth", "all"):
        res |= run(o.base, {k: v for k, v in SIXTH.items() if not o.only or k in o.only.split(",")}, "sixth pair")
    if o.set in ("final", "all"):
        res |= run(o.base, {k: v for k, v in FINAL.items() if not o.only or k in o.only.split(",")}, "seventh pair")
    for name, r in res.items():
        print(f"{name:10} {r['set']:12} {r['points']:4}/{r['max']}  strict {r['strict']:4}  " + ", ".join(f"{k} {v}" for k, v in r["tally"].items() if v))
        for x in r["items"]:
            if not o.quiet and x["verdict"] not in ("correct", "right hand-off"):
                print(f"    {x['verdict'].upper()}: {x['message']}\n       got  [{x['kind']}] {x['reply'][:230]}\n       want {x['expected'][:200]}")
    if o.out:
        Path(o.out).write_text(json.dumps({"measured_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "planner": planner_name(), "planned_by_model": sum(x["planner"] == "model" for r in res.values() for x in r["items"]), "databases": res}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
