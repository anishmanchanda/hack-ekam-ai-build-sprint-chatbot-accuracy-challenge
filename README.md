# No Cell, No Claim

A customer-support bot that connects to a PostgreSQL database it has never seen and answers questions from it. Every price, date, name and count in a reply is copied from a query result. If any part of a question can't be tied to the data, the bot hands off to a person and says what is missing.

Built for the Ekam AI Build Sprint: Chatbot Accuracy Challenge.

## Run it

You need Python 3.10 to 3.13 and Node.js 20 or newer. You don't need PostgreSQL for the demo.

```sh
./run.sh            # demo on http://localhost:8000 (PORT=9000 ./run.sh to change it)
./test.sh           # installs what it needs and runs every test
evaluation/all.sh   # scores every question set and rewrites evaluation/results.json
```

The first run installs packages into `.venv` and `node_modules` in this folder. After that it works offline. The demo database uses the next port up (8001); set `DEMO_DB_PORT` to change it.

**Try this in the demo**

1. Ask "price of milan recliner". The highlighted part of the reply is a cell from the query result.
2. Press **Drop price columns in a copy** and ask again. The same code now hands off.
3. Ask "how many Oslo 3 seater sofas are left in Mumbai?", then "and in Pune?". Only the city changes.
4. Ask "do you have suede sofas". The bot names the word it can't tie to the data.
5. Choose another database from the list, or connect your own.

## How a message becomes a reply

| Step | File | What happens |
|---|---|---|
| Learn the database | `bot/profile.py` | Reads tables, types and keys. Works out missing joins from matching values. Recognises numbers and dates stored as text, units, policy tables and private columns. |
| Plan | `bot/planner_rules.py` | Ties each word to an operation, table, column or stored value, or marks it as small talk. Handles typos, common Hinglish and follow-ups. The result is a typed plan (`bot/plan.py`), never SQL. |
| Coverage check | `bot/planner_rules.py` | A word that fits nowhere goes to `missing`, and the bot hands off. |
| SQL | `bot/compile.py` | Builds one SELECT with bound values. Conditions that could repeat rows go into `EXISTS`, so joins can't inflate a total. |
| Run | `bot/db.py` | Read-only transaction, time limit, row limit. |
| Reply | `bot/reply.py` | Fills fixed wording with cells. A last check blocks any cell value not in the result, and any number in the wording that isn't the customer's own. |

The bot asks for an order number instead of listing orders, and it never shows contact details of other customers.

## Results

Contest scoring: correct +2, right hand-off +1, wrong or vague 0, made-up −3. All runs below use the rule planner only, with no model.

**These are our own measurements on generated data, not official scores.** The databases, messages and reference SQL in `demo/` and `evaluation/` were written for this project.

| First run on two unseen databases | Messages | Points | Correct | Right hand-off | Needless hand-off or vague | Wrong | Made up |
|---|---|---|---|---|---|---|---|
| Final pair: library, car rental | 50 | **78 / 92** | 35 | 8 | 6 | 1 | 0 |
| Second pair: electronics, salon | 50 | 58 / 92 | 25 | 8 | 9 | 8 | 0 |
| First pair: tours, pet shop | 50 | 67 / 91 | 31 | 8 | 8 | 2 | 1 |

After each round the failures were fixed by general cause, and the next pair was written after that. Each first run is saved unedited in `evaluation/held_out_*_run.json`. The final pair is the fairest guide to a new database, but it is only 50 messages, and the same author wrote the bot and the questions.

With the current code all 13 databases together score 526 of 530 on 288 messages. Every one of those sets has been used to find faults, so that figure says little about new data.

In strict scoring, a confident wrong answer to an answerable question also costs 3 points. The final pair's first run scores 75 of 92 that way.

## API

```
POST /chat
{"connection_string": "postgresql://user:pass@host/db", "message": "price of milan recliner", "conversation_id": "abc"}

{"reply": "Milan Recliner: price 58,500.", "handoff": false, "kind": "answer", "conversation_id": "abc"}
```

- `kind` is `answer`, `none` (a factual no), `handoff`, `clarify` or `smalltalk`.
- `"debug": true` adds the plan, SQL and rows.
- `POST /schema` returns what was learned. `GET /health` is a liveness check.
- Send the same `conversation_id` for follow-ups.

**The official API format was not available when this was built.** The request format above is a guess. To match the real spec, change `ChatIn` and `chat` in `bot/app.py`.

## Load the practice workbook

```sh
.venv/bin/python -m demo.load_excel practice.xlsx postgresql://user:pass@localhost/practice
```

Each sheet becomes a table. Then paste the same connection string under "Your own PostgreSQL" in the demo.

## Optional model

The bot is complete without a model. If you set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` (any OpenAI-compatible endpoint; see `.env.example`), a model is asked only when the rules can't tie every word. `LLM2_*` is a fallback provider. The model returns the same typed plan, and code checks each table, column, value and word before using it. With a model on, table names, column names, sample values and the message go to that provider. Contact columns and customer tables' values are left out.

This path has been tested only against a local stand-in, never a real provider. Its effect on accuracy is not measured.

## Deploy

`Dockerfile` builds the API and page without the demo databases. The image has not been built or deployed yet. Set `API_KEY` if callers can send an `X-API-Key` header: without it, anyone who can reach the server can make it connect to a database address of their choice.

## Known limits

- The rules know a fixed vocabulary. Unusual verbs ("borrow", "pick up") cause needless hand-offs.
- Not supported: comparing with another item's price ("cheaper than the Oslo"), "second cheapest", quantity times price, clock times ("after 6 pm") and room availability by date.
- Questions that need an opinion hand off, unless a rating column exists.
- A customer with no order number is asked for one, even if the database could identify them another way.
- Follow-up memory is in one process. Run a single worker.
- Schemas are cached for 10 minutes, so new products can take that long to be recognised.
- The demo and tests use PGlite, which is PostgreSQL 17 compiled to WebAssembly. A native PostgreSQL server has not been tested.

## Disclosure

- An AI coding agent wrote most of the code, tests and sample data.
- No code from earlier projects or other participants is used.
- Libraries: FastAPI, Uvicorn, psycopg, Pydantic, sqlglot, RapidFuzz, wordfreq, openpyxl, httpx, pytest, PGlite and jsdom.
