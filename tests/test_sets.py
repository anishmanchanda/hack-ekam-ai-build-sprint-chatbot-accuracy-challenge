"""Every scored question set, and the same questions asked inside one long conversation."""
import pytest

from bot import engine
from evaluation.cases import CASES, EIGHTH, FIFTH, FINAL, FIRST_CHECK, FOURTH, GAPS, HELD_OUT, NINTH, SIXTH
from evaluation.run import run

ALL = CASES | FIRST_CHECK | HELD_OUT | FOURTH | FIFTH | SIXTH | GAPS | EIGHTH | NINTH
FOLLOW_UP = {"how many seats left on it"}  # marked '|' in the set, but it does lean on the message before


@pytest.mark.parametrize("name", list(ALL))
def test_no_made_up_facts_in_any_set(server, name):
    r = run(server, {name: ALL[name]}, "t")[name]
    assert r["tally"]["made-up"] == 0, [x for x in r["items"] if x["verdict"] == "made-up"]
    assert r["points"] >= 0.85 * r["max"], [(x["message"], x["reply"]) for x in r["items"] if x["points"] <= 0]


@pytest.mark.parametrize("name", list(ALL) + list(FINAL))
def test_a_question_reads_the_same_inside_a_chat(server, name):
    """Unrelated questions share one conversation, forwards and backwards. None may pick up conditions from another."""
    msgs = [m.lstrip("| ") for m, _ in (ALL | FINAL)[name] if not m.startswith(">")]
    msgs = [m for m in msgs if m not in FOLLOW_UP]
    alone = {m: engine.answer(f"{server}/{name}", m).text for m in msgs}
    for order in (msgs, msgs[::-1]):
        for m in order:
            assert engine.answer(f"{server}/{name}", m, f"one-{order[0]}").text == alone[m]
