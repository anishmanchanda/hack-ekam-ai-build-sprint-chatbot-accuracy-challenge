# No Cell, No Claim

A support bot for any PostgreSQL database. It answers from the data or hands off to a person. A model writes the query and wording; code decides what may run and be said.

**Live API:** https://no-cell-no-claim.onrender.com · **Video:** https://youtu.be/6YVceJFURkk

## How a message is answered

1. **Connect.** `bot/profile.py` reads tables, keys, values and units, works out missing joins, and marks private columns and records.
2. **Plan.** The model sees that summary, the policies, the conversation and stored values close to the customer's words, then writes SELECTs or hands off.
3. **Check the query.** Read-only, no private columns. Orders need the number the customer gave. If an item is missing or out of stock, it looks for alternatives.
4. **Word the reply** from the rows and policies.
5. **Check the reply** (`bot/proof.py`). Every number must come from a row, a policy, the customer, or simple arithmetic on them. Names are checked less strictly. One retry, then a hand-off.

If no model answers in time, a weaker [rule planner](docs/RULE_PLANNER.md) answers.

## Run it

```sh
cp .env.example .env    # any OpenAI-compatible provider
./run.sh
./test.sh
```

`POST /connect {"db_url"}` returns `source_id`: the address, encrypted. `POST /chat {"source_id", "session_id", "message"}` returns `answer` and `handoff`.

## Results and limits

179 automated tests pass.

On 27 Dec 2026 Claude read the replies to the 30 practice questions against the organisers' answers: all agree, though 20 and 21 leave out a detail. Median 2.0 s, slowest 11.6 s ([replies](evaluation/practice_run.json)). Not a blind score: we had fixed faults these questions showed. One run earlier, busy models caused one needless hand-off.

Free model limits slow it.

## AI use

Claude (Anthropic) and OpenAI Codex wrote most of the code, tests and text. The bot calls Google Gemini. No earlier code reused.
