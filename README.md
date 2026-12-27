# No Cell, No Claim

A support bot for any PostgreSQL database: it answers from data or hands off to a person. A model writes the query and wording; code checks both.

**Live API:** https://no-cell-no-claim.onrender.com · **Video:** https://youtu.be/6YVceJFURkk

## How a message is answered

1. **Connect.** `bot/profile.py` reads tables, keys, values and units, infers missing joins and marks private data.
2. **Plan.** The model sees that summary, policies, conversation and similar stored values, then writes SELECTs or hands off.
3. **Check the query.** Read-only, no private columns. Orders need the number the customer gave. Missing or out-of-stock items trigger a search for alternatives.
4. **Word the reply** from rows and policies.
5. **Check the reply** (`bot/proof.py`). Every number must come from a row, policy, the customer or simple arithmetic. Names are checked loosely. One retry, then a hand-off.

Without a timely model answer, a weaker [rule planner](docs/RULE_PLANNER.md) replies.

## Run it

```sh
cp .env.example .env    # any OpenAI-compatible provider
./run.sh
./test.sh
```

`POST /connect {"db_url"}` returns `source_id`: the address, encrypted. `POST /chat {"source_id", "session_id", "message"}` returns `answer` and `handoff`.

## Results and limits

180 tests pass.

On 27 Dec Claude compared replies to the 30 practice questions with the organisers' answers: all agree, though two omit a detail. Median 2.0 s, slowest 11.6 s ([replies](evaluation/practice_run.json)). Not blind: we fixed faults these questions showed. The run before had one needless hand-off.

The reply check is weak: on 100 new Claude-written replies about unseen shops, it kept 41 of 50 true but stopped only 11 of 50 false ([cases](evaluation/reply_check_blind.json)). It often misses real figures on the wrong item.

Free model limits slow it.

## AI use

Claude (Anthropic) and OpenAI Codex wrote most of the code, tests and text. The bot calls Google Gemini. No earlier code reused.
