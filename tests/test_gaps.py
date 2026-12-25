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
