"""Asks the 30 practice questions through the real API and prints each reply beside the expected one. Reading them is done by a person.

    PRACTICE=folder-with-the-organisers'-files .venv/bin/python -m evaluation.practice [numbers]      (needs LLM_* set, see README)
"""
import datetime as dt, json, os, pathlib, socket, subprocess, sys, time
import openpyxl
from demo.load_excel import kind
F = pathlib.Path(os.environ["PRACTICE"]); seed = pathlib.Path(".data/seed"); seed.mkdir(parents=True, exist_ok=True); lit = lambda v: "NULL" if v is None else str(v).lower() if isinstance(v, bool) else str(v) if isinstance(v, (int, float)) else "'" + str(v).replace("'", "''") + "'"
if not (seed / "grihasta.sql").exists():
    book, out = openpyxl.load_workbook(F / "grihasta_practice_data.xlsx", data_only=True), [(F / "practice_schema.sql").read_text()]
    order = [l.split("(")[0].split()[-1] for l in out[0].splitlines() if l.startswith("CREATE")]
    for name in order:
        rows = [r for r in book[name].iter_rows(values_only=True) if any(v is not None for v in r)]
        for i in range(1, len(rows), 400):
            out.append(f"INSERT INTO {name} ({', '.join(map(str, rows[0]))}) VALUES " + ",".join("(" + ",".join(map(lit, r)) + ")" for r in rows[i:i + 400]) + ";")
    (seed / "grihasta.sql").write_text("\n".join(out))
os.environ.pop("API_KEY", None)
db = subprocess.Popen(["node", "demo/pgserver.mjs", "13990", ".data/seed"])
time.sleep(1.5)
try:
    from fastapi.testclient import TestClient
    from bot.app import app
    from bot import agent
    c = TestClient(app); t0 = time.time(); sid = c.post("/connect", json={"db_url": "postgresql://demo@127.0.0.1:13990/grihasta"}).json()["source_id"]; print("connect", round(time.time() - t0, 1), "s, card", len(agent.card(agent.prepare("postgresql://demo@127.0.0.1:13990/grihasta"))), "characters")
    pick = set(map(int, sys.argv[1:])); Q = json.loads((F / "practice_examples.json").read_text()); saved = []
    for q in Q:
        if pick and q["no"] not in pick: continue
        t0 = time.time(); r = agent.answer("postgresql://demo@127.0.0.1:13990/grihasta", q["message"], q["session_id"]); ms = time.time() - t0
        print(f"\n{q['no']}. {q['message']}\n   want {'HANDOFF' if q['handoff'] else q['expected_answer']}\n   got  {'HANDOFF ' if r[1] else ''}{r[0]}\n   {ms:.1f}s by {r[2]['by']} refused {r[2]['refused']} unproven {r[2].get('unproven')} why {r[2].get('why')}", flush=True)
        saved.append({**{k: q[k] for k in ("no", "message", "handoff")}, "reply": r[0], "said_handoff": r[1], "sql": r[2]["sql"], "seconds": round(ms, 1), "by": r[2]["by"]})
    if not pick: pathlib.Path("evaluation/practice_run.json").write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
finally:
    db.terminate()
