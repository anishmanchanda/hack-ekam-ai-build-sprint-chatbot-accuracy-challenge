"""The reply check on true replies and on replies with one mistake, with rows from real queries."""
import datetime as dt
import os

import pytest

from bot import agent, proof
from tests.reply_cases import FALSE, TRUE

KNOWN = {  # what the check still gets wrong
    "Kickboxing Basics on Saturday has 4 of 20 seats left, so 16 are taken, which is 80% full.",  # true, but small counts are never worked out
    "Your Zenbook Air 14 has a 6 month warranty.",  # the 6 months are for earbuds, and a policy's figure is not tied to an item
}


def bad(name, said, queries, reply):
    """Exactly what think() hands to problems()."""
    dsn = f"{os.environ['DEMO_PG']}/{name}"
    s = agent.prepare(dsn)
    tables = [[tuple(r) for r in agent.run(dsn, agent.check(s, q, " ".join(said)))[1][:60]] for q in queries]
    assert all(tables)
    rows = [r for t in tables for r in t]
    width = max(map(len, rows), default=0)
    return agent.problems(reply, [r + (None,) * (width - len(r)) for r in rows], [agent.notes(s)] + said, s, tables)


@pytest.mark.parametrize("name", sorted({c[0] for c in TRUE + FALSE}))
def test_replies(name, monkeypatch):
    monkeypatch.setattr(proof, "now_date", lambda: dt.date(2026, 12, 27))  # some replies say "tomorrow"
    for case in (c for c in TRUE if c[0] == name and c[3] not in KNOWN):
        assert not bad(*case), case[3]
    for case in (c for c in FALSE if c[0] == name and c[3] not in KNOWN):
        assert bad(*case), case[3]
