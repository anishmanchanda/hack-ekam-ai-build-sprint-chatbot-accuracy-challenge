# No Cell, No Claim

A support bot for any PostgreSQL database. It answers from the data or hands off to a person. A model writes the query and the wording. Code decides what may run and what may be said.

**Live API:** https://no-cell-no-claim.onrender.com · **Video:** to follow

## How a message is answered

1. **Connect.** `bot/profile.py` reads tables, keys, stored values and units, works out missing joins, and marks private columns and customers' records.
2. **Plan.** The model sees that summary, the policy texts, the conversation and stored values close to the customer's words. It writes up to three SELECTs, or hands off.
3. **Check the query.** Read-only, known tables, no private columns. Orders and bookings need the number the customer gave.
4. **Word the reply** from the rows and policies only.
5. **Check the reply** (`bot/proof.py`). Every number must come from a row, a policy, the customer, or simple arithmetic on them. Names are checked too, less strictly. One retry, then a hand-off.

If no model answers in time, a rule planner without a model takes over ([details](docs/RULE_PLANNER.md)). It is weaker.

## Run it

```sh
cp .env.example .env    # any OpenAI-compatible provider
./run.sh                # http://localhost:8000
./test.sh
```

`POST /connect {"db_url"}` returns `source_id`. `POST /chat {"source_id", "session_id", "message"}` returns `answer` and `handoff`. The `source_id` is the address, encrypted. Nothing from a database is written to disk.

## Results and limits

174 automated tests pass (`./test.sh`). The model path has only been tried on part of the official practice questions so far, so no accuracy figure is claimed yet.

Free model limits slow it down under heavy load.

## AI use

Claude (Anthropic) and OpenAI Codex wrote most of the code, tests and text. The bot calls Google Gemini. No earlier code is reused.
