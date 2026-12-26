"""The faults a judge found, kept as tests: leaking memory, wrongly tied words and private data."""
import json

import psycopg
import pytest

from bot import engine, profile
from bot.plan import Filter, Plan
from bot.planner_llm import Raw, ground
from bot.planner_rules import guard
from bot.reply import verify


# ---- follow-up memory
def test_order_question_after_other_questions_still_asks_for_the_number(ask):
    for a in ask("furniture", "price of milan recliner", "sofas in mumbai", "where is my order", "orders in mumbai")[2:]:
        assert a.kind == "clarify" and not a.facts


def test_the_number_we_asked_for_completes_the_question(ask):
    a, b = ask("furniture", "where is my order", "1005")
    assert a.kind == "clarify" and b.kind == "answer" and b.plan.filters[0].values == [1005]


def test_a_refused_question_does_not_leave_conditions_behind(ask):
    *_, b = ask("furniture", "how many Oslo 3 seater sofas are left in Mumbai?", "do you have suede sofas", "and in leather?")
    assert "Mumbai" not in b.text and "Oslo" not in b.text


def test_it_survives_a_policy_question(ask):
    *_, c = ask("furniture", "price of milan recliner", "return policy", "is it available in pune")
    assert "Milan Recliner" in c.text and c.kind == "answer"


# ---- words tied to the wrong thing
@pytest.mark.parametrize("name,q", [("furniture", "do you deliver to Mumbai"), ("furniture", "do you deliver sofas to Delhi"), ("laundry", "do you deliver to thane"), ("furniture", "can i rent a sofa"),
                                    ("furniture", "do you repair sofas"), ("electronics", "can i sell my old laptop"), ("hotel", "is breakfast included"), ("realty", "can i buy a flat"),
                                    ("furniture", "how long does delivery take"), ("busline", "bus from goa to pune"), ("realty", "total deposit and rent for metro studio")])
def test_unsupported_intent_hands_off(ask, name, q):
    a = ask(name, q)
    assert a.handoff and not a.facts, a.text


def test_supported_delivery_is_answered(ask):
    assert "45" in ask("diner", "do you deliver to viman nagar").text
    assert "40" in ask("diner", "wakad delivery time").text


def test_yearly_is_not_half_yearly(ask):
    assert "Annual Elite" in ask("gym", "yearly plan price").text and "Half" not in ask("gym", "yearly plan price").text
    assert "Half Yearly" in ask("gym", "half yearly plan fee").text
    assert "Non-Veg" not in ask("diner", "veg starters").text


def test_text_price_with_a_dot_after_rs(ask):
    assert "460" in ask("diner", "butter chicken ka price").text  # was read as 0.46


def test_a_passing_mention_in_a_policy_does_not_outrank_a_stored_category(ask):
    a = ask("vetcare", "vaccination price")
    assert {"450", "950"} <= set(a.facts) and "700" not in a.text  # 700 is the boarding fee; that rule only mentions vaccination papers
    assert "700" not in ask("vetcare", "cat vaccination price").text


# ---- private data
VARIANTS = [("owners", "owner_name", "phone"), ("contacts", "full_name", "number_1"), ("pet_parents", "parent", "wa"), ("accounts", "display_name", "reach_at"), ("tbl_7", "a", "b"),
            ("store_managers", "manager", "phone"), ("site_people", "title", "tel_no")]


def test_people_stay_private_whatever_the_table_is_called(server):
    dsn = f"{server}/vetcare__scratch"
    old = VARIANTS[0]
    for new in VARIANTS:
        t, n, p = new
        with psycopg.connect(dsn, autocommit=True, prepare_threshold=None) as c:
            for do, changed in ((f"ALTER TABLE {old[0]} RENAME TO {t}", old[0] != t), (f"ALTER TABLE {t} RENAME COLUMN {old[1]} TO {n}", old[1] != n), (f"ALTER TABLE {t} RENAME COLUMN {old[2]} TO {p}", old[2] != p)):
                if changed:
                    c.execute(do)
            secret = [x for r in c.execute(f"SELECT {n}, {p}, street FROM {t}") for x in r]
        old = new
        profile.forget(dsn)
        for q in ("Rohit Shah phone number", "rohit shah", f"list all {t.replace('_', ' ')}", f"{p.replace('_', ' ')} of rohit shah", "details of meena pillai", "bruno ka owner kaun hai", "contact number"):
            for conv in (None, t):
                a = engine.answer(dsn, q, conv)
                assert not a.facts and not any(x in a.text and x.lower() not in q.lower() for x in secret), (new, q, a.text)


@pytest.mark.parametrize("name,q", [("realty", "visit 703"), ("diner", "TB203"), ("laundry", "order 8803"), ("cinema", "BMX75")])
def test_a_record_never_shows_who_it_belongs_to(server, ask, name, q):
    a = ask(name, q)
    assert a.kind == "answer"
    assert not any(schema_col.private for schema_col in (profile.get(f"{server}/{name}").col(k) for k in a.columns) if schema_col)
    assert not any(len(f) == 10 and f.isdigit() for f in a.facts)


def test_every_plan_passes_the_privacy_guard(server):
    s = profile.get(f"{server}/vetcare")
    assert guard(s, Plan(op="lookup", entity="owners", asks=["owners.phone"])).op == "handoff"
    assert guard(s, Plan(op="list", entity="pets", filters=[Filter(column="owners.owner_name", values=["Rohit Shah"])])).op == "handoff"
    assert guard(s, Plan(op="list", entity="visits", filters=[Filter(column="vets.vet_name", values=["Dr Leena Kurup"])])).op == "clarify"
    # a number that belongs to something else does not open other people's records
    assert guard(s, Plan(op="list", entity="visits", filters=[Filter(column="visits.vet_id", op="eq", values=[1])])).op == "clarify"


def test_model_plans_cannot_reach_private_columns(server):
    s = profile.get(f"{server}/vetcare")
    _, bad = ground(s, Raw(op="lookup", entity="owners", asks=["owners.phone"], word_links={"phone": "owners.phone"}), "phone")
    assert any("private" in b for b in bad)


def test_model_is_not_asked_about_a_service_nothing_speaks_of(ask, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("LLM_MODEL", "x")
    monkeypatch.setattr("bot.planner_llm.plan", lambda *a: pytest.fail("the model was asked"))
    assert ask("electronics", "do you deliver to pune").handoff


# ---- calculations added in this round
def test_second_cheapest_and_price_times_quantity(ask):
    assert "Tick Treatment" in ask("vetcare", "second cheapest procedure").text
    a = ask("vetcare", "deworming syrup ke 3 bottle kitne ke")
    assert "480" in a.facts and verify(a.parts, [tuple(r) for r in a.rows] and [(160, 480, "Deworming Syrup")], a.plan, "3") == a.text
    assert json.dumps(a.plan.model_dump(mode="json"))


# ---- second review: units, flags, withdrawn items, contact numbers
def test_paise_are_shown_and_compared_as_rupees(server, ask):
    c = profile.get(f"{server}/bakery").col("cakes.price_paise")
    assert (c.unit, c.scale, c.title) == ("₹", "0.01", "price")
    a = ask("bakery", "red velvet price")
    assert "₹899.50" in a.text and any("÷ 100" in p.get("source", "") for p in a.parts)
    assert "₹960" in ask("bakery", "price of 2 pineapple cakes").text


# Each row changes how the same facts are kept. The questions and the right answers stay the same.
KEPT_AS = {
    "as given": "",
    "yes/no text": "ALTER TABLE cakes ALTER is_eggless TYPE text USING CASE WHEN is_eggless THEN 'Yes' ELSE 'No' END; ALTER TABLE cakes RENAME is_eggless TO eggless",
    "0/1 numbers": "ALTER TABLE cakes ALTER is_eggless TYPE int USING is_eggless::int, ALTER active TYPE int USING active::int",
    "opposite flags": "ALTER TABLE cakes ADD contains_egg boolean, ADD is_discontinued boolean; UPDATE cakes SET contains_egg = NOT is_eggless, is_discontinued = NOT active; ALTER TABLE cakes DROP is_eggless, DROP active",
    "a status word": "ALTER TABLE cakes ADD item_status text; UPDATE cakes SET item_status = CASE WHEN active THEN 'Active' ELSE 'Discontinued' END; ALTER TABLE cakes DROP active",
    "kilos and rupees": "ALTER TABLE cakes ADD weight_kg numeric(5,2), ADD price_inr numeric(8,2); UPDATE cakes SET weight_kg = weight_grams / 1000.0, price_inr = price_paise / 100.0; ALTER TABLE cakes DROP weight_grams, DROP price_paise",
    "sizes as text": "ALTER TABLE cakes ADD pack text; UPDATE cakes SET pack = CASE WHEN weight_grams >= 1000 THEN round(weight_grams / 1000.0, 1)::text || ' kg' ELSE weight_grams::text || ' g' END; ALTER TABLE cakes DROP weight_grams",
    "other phone names": "ALTER TABLE outlets RENAME contact_no TO reach_us",
    "phones as numbers": "ALTER TABLE outlets ALTER contact_no TYPE bigint USING contact_no::bigint + 90000000000",
}


@pytest.mark.parametrize("way", KEPT_AS)
def test_the_same_facts_kept_another_way(server, ask, way):
    from demo.routes import scratch
    scratch("bakery", "restore")
    with psycopg.connect(f"{server}/bakery__scratch", autocommit=True, prepare_threshold=None) as c:
        if KEPT_AS[way]:
            c.execute(KEPT_AS[way])
        phone = str(c.execute("SELECT * FROM outlets WHERE outlet_id = 1").fetchone()[4])
    profile.forget(f"{server}/bakery__scratch")
    go = lambda q: ask("bakery__scratch", q)
    eggless, above, kilo = go("do you have eggless cakes"), go("cakes above 500g"), go("1kg cake price")
    names = lambda a: {x for x in a.facts if x in ("Chocolate Truffle", "Pineapple Cake", "Red Velvet Cake", "Blueberry Cheesecake", "Vanilla Tea Cake", "Mango Delight", "Black Forest", "Rum Ball Box")}
    assert names(eggless) == {"Chocolate Truffle", "Pineapple Cake", "Vanilla Tea Cake"}, eggless.text
    assert names(above) == {"Red Velvet Cake", "Blueberry Cheesecake", "Black Forest"}, above.text
    assert names(kilo) == {"Red Velvet Cake", "Blueberry Cheesecake"} and {"899.50", "1,200"} <= set(kilo.facts), kilo.text
    assert names(go("cheapest cake")) == {"Rum Ball Box"}
    assert "7" in go("how many cakes do you have").facts
    gone = go("do you have mango delight")
    assert gone.kind == "none" and "no longer offered" in gone.text
    assert go("mango delight price").text.startswith("Our records mark this as closed or no longer offered")  # before the price, not after it
    assert phone in go("kothrud outlet phone number").text


def test_available_flag_is_read(ask):
    assert "in stock no" in ask("sweetshop", "is gulab jamun available").text
    assert ask("sweetshop", "do you have gulab jamun").text.startswith("Not right now.")
    assert "Gulab Jamun" not in ask("sweetshop", "which sweets are available").text


def test_generic_noun_is_not_a_name(ask):
    assert "Chocolate Hazelnut Gateau" in ask("sweetshop", "cheapest chocolate cake").text  # not only the item stored as 'Chocolate Cake'
    assert ask("sweetshop", "how many cakes do you have").facts == ["3"]  # 'Cake Rusk' is a biscuit
    assert "fee" in ask("bakery", "cake workshop fee").text
    assert "Thane Outlet" in ask("bakery", "do you have an outlet in thane").text


@pytest.mark.parametrize("name,q", [("petshop", "puppies for sale"), ("furniture", "how many days for delivery"), ("diner", "is the paneer tikka gluten free"), ("vetcare", "how much is a checkup"), ("tours", "can i cancel my booking"),
                                    ("sweetshop", "customer number of SW-303"), ("realty", "houses for sale"), ("bakery", "phone number of asha pillai")])
def test_near_misses_hand_off(ask, name, q):
    a = ask(name, q)
    assert a.kind in ("handoff", "clarify") and not a.facts, a.text


def test_do_not_have_and_do_i_need(ask):
    assert "River Hut" in ask("homestay", "which cottages do not have wifi").text and "Cedar" not in ask("homestay", "which cottages do not have wifi").text
    _, a = ask("pharmacy", "price of dolomed 650", "do i need a prescription for it")
    assert a.kind == "answer" and "prescription" in a.text and "no" in a.facts
