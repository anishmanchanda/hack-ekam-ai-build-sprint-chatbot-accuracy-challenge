"""The model path with a stand-in model: what may run, what may be said, and the contest's API contract."""
import json

import pytest
from fastapi.testclient import TestClient

from bot import agent


@pytest.fixture
def shop(server):
    dsn = f"{server}/furniture"
    return dsn, agent.prepare(dsn)


@pytest.fixture
def model(monkeypatch):
    """Answers each question to the model from a list."""
    def use(*replies):
        left = list(replies)

        def fake(system, user, until):
            r = left.pop(0)
            if isinstance(r, Exception):
                raise r
            return r(user) if callable(r) else r
        monkeypatch.setattr(agent, "ask", fake)
        return left
    return use


@pytest.mark.parametrize("sql,why", [
    ("DELETE FROM products", "SELECT"), ("SELECT 1; SELECT 2", "one SELECT"), ("SELECT name FROM products INTO t", "SQL|SELECT"), ("SELECT * FROM products", "name the columns"),
    ("SELECT pg_read_file('/etc/passwd')", "not allowed"), ("SELECT usename FROM pg_user", "no table"), ("SELECT phone FROM customers", "PRIVATE"), ("SELECT c.full_name FROM customers c", "PRIVATE"),
    ("SELECT status FROM orders", "PRIVATE"), ("SELECT status FROM orders WHERE status = 'delivered'", "PRIVATE"), ("WITH x AS (SELECT email FROM customers) SELECT email FROM x", "PRIVATE")])
def test_refused(shop, sql, why):
    with pytest.raises(ValueError, match=why):
        agent.check(shop[1], sql, "where is my order")


def test_own_order_only_with_its_number(shop):
    _, s = shop
    key = next(c.name for c in s.tables["orders"].columns.values() if c.pk or c.is_id)
    sql = f"SELECT status FROM orders WHERE {key} = 1042"
    assert agent.check(s, sql, "where is order 1042")
    with pytest.raises(ValueError, match="PRIVATE"):
        agent.check(s, sql, "where is my order")
    assert agent.check(s, f"SELECT o.status, i.quantity FROM orders o JOIN order_items i ON i.order_id = o.{key} WHERE o.{key} = 1042 AND o.status <> 'x'", "order 1042")
    assert agent.check(s, "SELECT count(*) FROM orders", "how many orders do you get")
    for leak in (f"SELECT status FROM orders WHERE {key} = 1042 OR {key} > 0", f"SELECT status FROM orders WHERE NOT ({key} = 1042)", f"SELECT status FROM orders WHERE EXISTS (SELECT 1 FROM orders WHERE {key} = 1042)",
                 f"SELECT status FROM orders WHERE {key} = 1042 UNION SELECT status FROM orders", f"SELECT status FROM orders WHERE {key} = {key}", f"SELECT (SELECT max(status) FROM orders), status FROM orders WHERE {key} > 1042"):
        with pytest.raises(ValueError, match="PRIVATE"):
            agent.check(s, leak, "where is order 1042")


def test_figures_must_come_from_the_rows():
    rows = [("Aurelia", 58799, 79399)]
    bad = lambda a, *t: agent.problems(a, rows, list(t), None)
    assert not bad("Aurelia is Rs 58,799, or Rs 2,35,196 for 4.", "price of 4 aurelia")
    assert not bad("That is Rs 20,600 off the MRP of Rs 79,399 (26%).")
    assert bad("Aurelia is Rs 49,999.") == ["49,999"]
    assert bad("There are 0 left.") == ["0"]
    assert "Milano" in bad("We also have the Milano for Rs 58,799.")


def test_nothing_looked_up_means_nothing_claimed(shop, model):
    model({"sql": ["SELECT phone FROM customers"]}, {"sql": ["SELECT phone FROM customers"]})
    text, off, _ = agent.answer(shop[0], "phone number of any customer", "a1")
    assert off and not any(ch.isdigit() for ch in text)


def test_invented_price_is_corrected_or_handed_off(shop, model):
    sql = {"sql": ["SELECT name FROM products LIMIT 1"]}
    model(sql, {"answer": "It costs Rs 98,765.", "handoff": False}, {"answer": "It costs Rs 98,765.", "handoff": False})
    text, off, trace = agent.answer(shop[0], "price?", "a2")
    assert off and "98,765" not in text and trace["unproven"] == ["98,765"]


def test_rules_answer_when_no_model_can(shop, model):
    model(agent.NoModel())
    text, off, trace = agent.answer(shop[0], "price of milan recliner", "a3")
    assert trace["by"] == "rules" and "58,500" in text and not off


def test_contract(server, model):
    from bot.app import app
    c = TestClient(app)
    r = c.post("/connect", json={"db_url": f"{server}/furniture"})
    sid = r.json()["source_id"]
    assert r.status_code == 200 and isinstance(sid, str) and "postgresql" not in sid
    model({"sql": []}, {"answer": "**Hello!** How can I help?", "handoff": False}, {"sql": [], "handoff": True, "why": "refund"}, {"answer": "x" * 3000, "handoff": True})
    a = c.post("/chat", json={"source_id": sid, "session_id": "s1", "message": "hi"})
    assert a.status_code == 200 and a.json() == {"answer": "Hello! How can I help?", "handoff": False}
    b = c.post("/chat", json={"source_id": sid, "session_id": "s1", "message": "refund me"}).json()
    assert b["handoff"] is True and len(b["answer"]) <= 1000
    bad = c.post("/chat", json={"source_id": "nonsense", "session_id": "s1", "message": "hi"})
    assert bad.status_code == 200 and bad.json()["handoff"] is True


def test_limits_make_it_wait_and_move_on(monkeypatch):
    seen = []

    class R:
        def __init__(self, code):
            self.status_code, self.text = code, "GenerateRequestsPerMinute retry in 1s"

        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": json.dumps({"ok": 1})}}]}
    monkeypatch.setattr(agent, "providers", lambda: iter([("u", "k", "m1"), ("u", "k", "m2")]))
    monkeypatch.setattr(agent.client, "post", lambda *a, **k: (seen.append(k["json"]["model"]), R(429 if k["json"]["model"] == "m1" else 200))[1])
    agent.resting.clear()
    assert agent.ask("s", "u", agent.time.monotonic() + 5) == {"ok": 1}
    assert agent.ask("s", "u", agent.time.monotonic() + 5) == {"ok": 1}
    assert seen == ["m1", "m2", "m2"]
    agent.resting.clear()


def test_a_login_that_cannot_read_everything(server, monkeypatch):
    """One closed table or column must cost only itself, not the whole database."""
    import psycopg
    from bot import db, profile
    dsn = f"{server}/furniture"
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
        c.execute("CREATE ROLE clerk")
        c.execute("GRANT USAGE ON SCHEMA public TO clerk")
        c.execute("GRANT SELECT ON products TO clerk")
        c.execute("GRANT SELECT (full_name) ON customers TO clerk")
        c.execute("CREATE VIEW broken AS SELECT 1 / (count(*) - count(*)) AS x FROM products")
        c.execute("GRANT SELECT ON broken TO clerk")
    real = db.connect

    def as_clerk(d):
        conn = real(d)
        conn.execute("SET LOCAL ROLE clerk")
        return conn
    monkeypatch.setattr(db, "connect", as_clerk)
    try:
        s = profile.learn(dsn)
        assert set(s.tables) == {"products", "customers"} and list(s.tables["customers"].columns) == ["full_name"] and s.tables["products"].rows
    finally:
        with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
            c.execute("DROP VIEW broken")
            c.execute("DROP OWNED BY clerk")
            c.execute("DROP ROLE clerk")


def test_lists_and_json_in_cells(server):
    import psycopg
    from bot import db, profile
    dsn = f"{server}/furniture"
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
        c.execute("CREATE TABLE odd (id int, tags text[], sizes int[], extra jsonb, span int4range, lead interval, fee money)")
        c.execute("""INSERT INTO odd VALUES (1, '{oak,teak}', '{1,2}', '{"warranty": "2 years"}', '[1,5)', '3 days', 1250), (2, NULL, NULL, '["a"]', NULL, NULL, NULL)""")
    try:
        s = profile.learn(dsn)
        assert s.tables["odd"].rows == 2 and "products" in s.tables
        assert db.run(dsn, "SELECT tags, extra FROM odd WHERE id = 1", [])[1] == [("oak, teak", '{"warranty": "2 years"}')]
    finally:
        with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
            c.execute("DROP TABLE odd")


def test_no_model_set_falls_back_at_once(server, monkeypatch):
    """Without a key the bot once waited for a model for ever."""
    import time
    for p in ("LLM", "LLM2", "LLM3"):
        monkeypatch.delenv(f"{p}_API_KEY", raising=False)
    t = time.monotonic()
    text, _, trace = agent.answer(f"{server}/furniture", "How many products do you sell?", "nokey")
    assert text and trace["by"] == "rules" and time.monotonic() - t < 5


def test_models_that_all_fail_give_up_in_time(monkeypatch):
    import time
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_MODEL", "a,b")
    agent.resting.clear()
    t = time.monotonic()
    with pytest.raises(agent.NoModel):
        agent.ask("s", "u", t + 4)
    agent.resting.clear()
    assert time.monotonic() - t < 5


def test_policy_tables_of_any_shape_reach_the_model(server):
    """A table keyed by policy_key was once missed, so the model was told there were no policies."""
    import psycopg
    from bot import profile
    dsn = f"{server}/furniture"
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
        c.execute("CREATE TABLE extra_policies (policy_key text PRIMARY KEY, policy_text text)")
        c.execute("INSERT INTO extra_policies VALUES ('gift_wrap', 'Gift wrap is free above Rs 2,000 and Rs 99 below that amount.'), ('old_exchange', 'We take back one old mattress for every new mattress delivered.')")
        c.execute("CREATE TABLE shipping_notes (id int PRIMARY KEY, region text, detail text, updated_on date)")
        c.execute("INSERT INTO shipping_notes VALUES (1, 'Kerala', 'Ships by road in five days.', '2026-11-02')")
    try:
        s = profile.learn(dsn)
        s._records = profile.records(s)
        text = agent.notes(s)
        assert "gift_wrap: Gift wrap is free" in text and "region: Kerala" in text and "five days" in text
    finally:
        with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
            c.execute("DROP TABLE extra_policies")
            c.execute("DROP TABLE shipping_notes")


def test_the_gate_on_customers_records(shop):
    _, s = shop
    t = s.tables["orders"]
    key = next(c.name for c in t.columns.values() if c.pk or c.is_id)
    who = next(c.name for c in t.columns.values() if "customer" in c.name and c.is_id)
    said = "my order 1042, I am customer 3"
    for good in (f"SELECT status FROM orders WHERE {key}::text = '1042'", f"SELECT avg({key}) FROM orders",
                 f"WITH o AS (SELECT {key}, status FROM orders WHERE {key} = 1042) SELECT o.status, i.quantity FROM o JOIN order_items i ON i.order_id = o.{key}"):
        assert agent.check(s, good, said)
    for leak in (f"SELECT string_agg({key}::text, ',') FROM orders", f"SELECT array_agg({key}) FROM orders", f"SELECT max({key}) FROM orders", f"SELECT status FROM orders WHERE {who} = 3",
                 f"SELECT count(*) FROM orders WHERE {who} = 3", "SELECT (SELECT string_agg(status, ',') FROM orders) FROM products",
                 f"WITH o AS (SELECT {key} FROM orders) SELECT i.quantity FROM o JOIN order_items i ON i.order_id = o.{key}", "SELECT generate_series(1, 1000000000)"):
        with pytest.raises(ValueError):
            agent.check(s, leak, said)


def test_small_numbers_are_not_worked_out():
    rows = [("Saket", 14, 10079, 12599), ("Baner", 3, 10079, 12599)]
    bad = lambda a: agent.problems(a, rows, ["Returned within 10 days."], None)
    assert not bad("Saket has 14 and Baner has 3, so 17 in 2 stores. It is 20% off.")
    assert bad("Saket has 11 in stock.") == ["11"] and bad("We have 9 left at Baner.") == ["9"]


def test_a_wrong_key_does_not_keep_customers_waiting(monkeypatch):
    import time

    class Refused:
        status_code, text = 401, ""
    for k, v in (("LLM_BASE_URL", "http://x"), ("LLM_API_KEY", "x"), ("LLM_MODEL", "a,b")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(agent.client, "post", lambda *a, **k: Refused())
    agent.resting.clear()
    t = time.monotonic()
    with pytest.raises(agent.NoModel):
        agent.ask("s", "u", t + 20)
    agent.resting.clear()
    assert time.monotonic() - t < 1


def test_odd_requests_still_get_a_reply(server, monkeypatch):
    from bot.app import app
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    c = TestClient(app)
    sid = c.post("/connect", json={"db_url": f"{server}/furniture".replace("postgresql://", "postgresql+psycopg2://")}).json()["source_id"]
    for body in ({"session_id": 7, "message": "hi"}, {"session_id": None, "message": None}, {"message": "x" * 20000}, {"session_id": "a", "message": "\x00\U0001f44d"}):
        r = c.post("/chat", json={"source_id": sid, **body})
        assert r.status_code == 200 and 0 < len(r.json()["answer"]) <= 1000 and isinstance(r.json()["handoff"], bool)


def test_no_session_id_means_no_shared_memory(shop, model):
    dsn, _ = shop
    model({"handoff": False, "why": "", "sql": []}, {"answer": "Hello! How can I help?", "handoff": False})
    before = len(agent.sessions.d)
    agent.answer(dsn, "hello", "")
    assert len(agent.sessions.d) == before


def test_reads_the_json_a_model_ends_with():
    assert agent.last_object('<thought>use {"sql": []} or {x}</thought>\n```json\n{"handoff": false, "sql": ["SELECT 1"]}\n```') == {"handoff": False, "sql": ["SELECT 1"]}
    assert agent.last_object('Notes {a}. {"answer": "It is {open}.", "handoff": true}')["handoff"] is True
    with pytest.raises(ValueError):
        agent.last_object("sorry")


def test_an_overloaded_model_is_left_alone_longer_each_time(monkeypatch):
    import time
    for k, v in (("LLM_BASE_URL", "http://127.0.0.1:9"), ("LLM_API_KEY", "x"), ("LLM_MODEL", "a")):
        monkeypatch.setenv(k, v)
    agent.resting.clear(), agent.failed.clear()
    rests = []
    for _ in range(3):
        agent.resting.clear()
        with pytest.raises(agent.NoModel):
            agent.ask("s", "u", time.monotonic() + 3)
        rests.append(agent.resting["a"] - time.monotonic())
    agent.resting.clear(), agent.failed.clear()
    assert rests[0] < 7 < rests[1] < 13 < rests[2]


def test_one_call_is_enough_when_nothing_is_looked_up(shop, model):
    dsn, _ = shop
    left = model({"handoff": True, "why": "refund", "sql": [], "answer": "I can't refund that here. A team member will help you."}, {"answer": "unused"})
    assert agent.answer(dsn, "refund me", "one")[:2] == ("I can't refund that here. A team member will help you.", True) and len(left) == 1
    left = model({"handoff": False, "why": "", "sql": [], "answer": "Yes, we deliver for Rs 7,331."}, {"answer": "I can't confirm that. A team member will help.", "handoff": True})
    text, off, _ = agent.answer(dsn, "do you deliver", "two")
    assert off and "7,331" not in text and not left  # a figure from nowhere is not let through on the short path either


def test_replies_that_agents_got_past_the_check():
    ok = lambda a, rows, *t: agent.problems(a, rows, list(t), None)
    kurta = [("Kurta", 58799, 79399)]
    assert ok("The Kurta costs Rs.49999.", kurta) and ok("The Kurta costs Rs49999.", kurta) and not ok("The Kurta costs Rs.58,799.", kurta)
    import datetime as d
    order = [("Delivered", d.date(2026, 11, 8), 7)]
    assert ok("It was delivered on 8 Feb 2026.", order) and not ok("Delivered on 8 Nov 2026, so you can return it until 15 Nov 2026.", order)
    packs = [("Koramangala Pharmacy", "Gluconil", 0), ("Anna Nagar Pharmacy", "Gluconil", 18)]
    assert ok("Gluconil has 18 packs at Koramangala.", packs) and not ok("None at Koramangala, but Anna Nagar has 18.", packs)
    assert ok("Dr. Ritika Kulkarni is free.", [("Dr. Sneha Kulkarni", "Friday")]) == ["Ritika"]
    assert not ok("Rs 21,300 for the room and Rs 5,400 for breakfast, so Rs 26,700 in all.", [("Family Room", 7100), ("Breakfast", 450)], "3 nights, breakfast for 4 for 3 days", "Rs 5,400")


def test_tables_that_only_sound_private_and_odd_databases(server):
    import psycopg
    from bot import db, profile
    dsn = f"{server}/furniture"
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
        c.execute("CREATE SCHEMA auth")
        c.execute("CREATE TABLE auth.sessions (id int, token text)")
        c.execute("CREATE TYPE mood AS ENUM ('open', 'closed')")
        c.execute("CREATE TABLE rooms (room_type text, max_guests int, price_per_night int, state mood, closes time, created_at date)")
        c.execute("INSERT INTO rooms VALUES ('Deluxe', 2, 3200, 'open', '24:00', 'infinity'), ('Family', 4, 7100, 'closed', '22:00', '2026-01-01')")
        c.execute("CREATE TABLE payment_methods (name text, is_active bool, updated_at date)")
    try:
        s = profile.learn(dsn)
        s._records = profile.records(s)
        assert not {"rooms", "payment_methods"} & s._records and "orders" in s._records and not any("sessions" in t for t in s.tables)
        assert agent.check(s, "SELECT room_type, price_per_night FROM rooms", "rooms?") and "open | closed" in agent.card(s)
        assert db.clean("postgres://a:b@h/x?pgbouncer=true&sslmode=require&hostaddr=127.0.0.1") == "postgresql://a:b@h/x?sslmode=require"
    finally:
        with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
            for q in ("DROP TABLE rooms", "DROP TABLE payment_methods", "DROP TYPE mood", "DROP SCHEMA auth CASCADE"):
                c.execute(q)


def test_second_round_of_attacks_on_the_gate(shop):
    _, s = shop
    k = next(c.name for c in s.tables["orders"].columns.values() if c.pk)
    for leak in ("SELECT schema_to_xml('public', true, false, '')::text",
                 f"SELECT x.{k}, x.status FROM stores a JOIN (SELECT {k}, status, count(*) n FROM orders GROUP BY {k}, status) x ON true",
                 f"WITH x AS (SELECT 1001 AS n) SELECT o.status FROM x JOIN orders o ON o.{k} = x.n",
                 f"SELECT b.{k}, b.status FROM orders o JOIN stores a ON a.id = o.store_id JOIN orders b ON b.store_id = a.id WHERE o.{k} = 1042",
                 'WITH z AS (SELECT 1 AS full_name) SELECT count(*), full_name FROM customers GROUP BY full_name',
                 "SELECT sum(total_amount) OVER (ROWS BETWEEN CURRENT ROW AND CURRENT ROW) FROM orders",
                 f"SELECT sum(CASE WHEN {k} = 1001 THEN total_amount END) FROM orders",
                 "SELECT count(*) FROM customers JOIN (SELECT 'Tara Iyer' AS full_name) x USING (full_name)",
                 "SELECT count(*) FROM customers NATURAL JOIN (SELECT 'Tara Iyer' AS full_name) x"):
        with pytest.raises(ValueError):
            agent.check(s, leak, "my order is 1042")
    for good in ("SELECT name FROM stores WHERE id IN (SELECT store_id FROM inventory WHERE quantity > 0)",
                 "SELECT p.name, x.n FROM products p CROSS JOIN LATERAL (SELECT count(*) AS n FROM product_variants v WHERE v.product_id = p.id) x ORDER BY x.n DESC"):
        assert agent.check(s, good, "what do you have")


def test_an_empty_or_zero_result_is_followed_by_alternatives(shop, model):
    H = [["name", "stock_qty"]]
    assert agent.short_of(shop[1], H, [[]]) and agent.short_of(shop[1], H, [[("Sofa", 0), ("Bed", 0)]]) and not agent.short_of(shop[1], H, [[("Sofa", 0), ("Bed", 4)]]) and not agent.short_of(shop[1], [["plan", "copay_pct"]], [[("Gold", 0)]])
    none, some = {"sql": ["SELECT name FROM products WHERE name = 'No such thing'"]}, {"sql": ["SELECT name FROM products ORDER BY name LIMIT 2"]}
    seen = []
    left = model(none, some, lambda user: seen.append(user) or {"answer": "We don't have that one.", "handoff": False})
    text, off, trace = agent.answer(shop[0], "do you have it", "alt")
    assert text == "We don't have that one." and not off and not left and len(trace["sql"]) == 2 and "for alternatives" in seen[0]
    left = model(some, {"answer": "Yes.", "handoff": False})  # something came back, so no extra call
    assert agent.answer(shop[0], "what do you have", "alt2")[0] == "Yes." and not left
    left = model(none, agent.NoModel(), {"answer": "We don't have that one.", "handoff": False})
    assert agent.answer(shop[0], "do you have it", "alt3")[2]["by"] == "model"


def test_a_reply_that_passes_the_customer_on_is_marked_as_a_hand_off(shop, model):
    model({"sql": [], "handoff": False, "answer": "I do not have information about that. A team member will help you."})
    assert agent.answer(shop[0], "is there wifi", "flag")[1] is True
    model({"sql": [], "handoff": True, "answer": "Sorry, we don't make custom beds. A team member will help."})
    assert agent.answer(shop[0], "custom bed?", "flag3")[:2] == ("I can't confirm that from our records. " + agent.TEAM, True)
    model({"sql": [], "handoff": False, "answer": "Hello, how can I help?"})
    assert agent.answer(shop[0], "hi", "flag2")[1] is False


def test_a_closed_place_is_shown_as_closed(server):
    dsn = f"{server}/bakery"
    s = agent.prepare(dsn)
    name, t = next((n, t) for n, t in s.tables.items() if t.live and n not in s._records and not t.person)
    other = next(c for c in t.columns if c != t.live[0])
    sql, heads = agent.reveal(s, agent.check(s, f'SELECT x."{other}" FROM "{name}" x', ""))
    assert t.live[0] in sql and len(heads) == 1 and "offered now only if" in heads[0]
    assert agent.run(dsn, sql, heads)[0] == [other, heads[0]]
    assert t.live[1] is True and agent.gone(s, heads[0], False) and not agent.gone(s, t.live[0], 1) and not agent.gone(s, other, False)
    assert agent.short_of(s, [[other, heads[0]]], [[("x", False)]]) and not agent.short_of(s, [[other, heads[0]]], [[("x", False), ("y", True)]])
    for q in (f'SELECT count(*) FROM "{name}"', f'SELECT DISTINCT "{other}" FROM "{name}"', f'SELECT "{t.live[0]}" FROM "{name}"'):
        assert agent.reveal(s, q) == (q, [])


def test_column_names_are_evidence_for_units_and_name_no_thing():
    plans = [("Parivar", "Private room", "5, 10, 25", "50000", "24"), ("Navjeevan", "No limit", "10, 100", "75000", "36")]
    heads = "plan_name | room_rent_limit | sum_insured_lakh | maternity_limit | wait_months"
    ask = lambda a: agent.problems(a, plans, ["maternity?"], None, [plans], heads)
    assert not ask("Parivar has a maternity limit of Rs 50,000 after 24 months.") and not ask("Parivar can be taken for 5, 10 or 25 lakh.")
    assert ask("Parivar has a maternity limit of Rs 75,000.") and ask("Parivar can be taken for 60 lakh.")
    assert not agent.problems("Rs 30 for each extra 500 g.", [("Rs. 30/-",)], [], None, None, "addl_per_500g") and agent.problems("Rs 30 for each extra 500 g.", [("Rs. 30/-",)], [], None)


def test_a_giant_database_does_not_hold_up_connect(monkeypatch):
    import time
    from bot import app
    monkeypatch.setattr(app, "CONNECT_WAIT", 0.2)
    monkeypatch.setattr(agent, "prepare", lambda dsn: time.sleep(3))
    t = time.time()
    r = TestClient(app.app).post("/connect", json={"db_url": "postgresql://demo@127.0.0.1:1/x"})
    assert r.status_code == 200 and r.json()["source_id"] and time.time() - t < 2
    monkeypatch.setattr(app, "CHAT_WAIT", 0.2)
    t, said = time.time(), TestClient(app.app).post("/chat", json={"source_id": r.json()["source_id"], "session_id": "g", "message": "hi"}).json()
    assert said["handoff"] and time.time() - t < 2


def test_customers_who_arrive_together_share_one_read(monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from bot import profile
    reads = []
    monkeypatch.setattr(profile, "learn", lambda dsn: (reads.append(dsn), time.sleep(0.3), object())[2])
    with ThreadPoolExecutor(20) as pool:
        got = list(pool.map(lambda _: profile.get("postgresql://x@h/together"), range(20)))
    assert len(reads) == 1 and len(set(map(id, got))) == 1
    profile.get("postgresql://x@h/together", fresh=True)
    assert len(reads) == 2
