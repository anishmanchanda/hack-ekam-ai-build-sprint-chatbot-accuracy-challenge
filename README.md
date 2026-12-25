# No Cell, No Claim

A customer-support bot that connects to a PostgreSQL database it has never seen and answers questions from it. Every price, date, name and count in a reply is copied from a query result. When part of a question can't be tied to the data, the bot is built to hand off to a person and say what is missing. It can still tie a word to the wrong column: the first runs below count how often that happened.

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
5. Choose `diner` and ask "do you deliver to viman nagar", then "do you deliver to Delhi". The first is answered, the second hands off.
6. Choose `vetcare` and ask "Rohit Shah phone number". The number is in the database and is not shown.
7. Choose another database from the list, or connect your own.

## How a message becomes a reply

| Step | File | What happens |
|---|---|---|
| Learn the database | `bot/profile.py` | Reads tables, types and keys. Works out missing joins from matching values. Recognises numbers and dates stored as text, units (a `price_paise` column is compared and shown in rupees, and "1 kg" finds 1,000 in `weight_grams`), yes/no flags kept as booleans, 0/1 or Y/N, withdrawn items, policy tables and private columns. |
| Plan | `bot/planner_rules.py` | Ties each word to an operation, table, column or stored value, or marks it as small talk. Handles typos and common Hinglish. A message uses the one before it only if it is incomplete without it, such as "and in blue?". A delivery, rental, repair or similar question needs a column or policy on that subject. The result is a typed plan (`bot/plan.py`), never SQL. |
| Coverage check | `bot/planner_rules.py` | A word that fits nowhere goes to `missing`, and the bot hands off. |
| Privacy guard | `guard` in `bot/planner_rules.py` | Checks every plan just before it runs, whether it came from the rules, a follow-up or a model. |
| SQL | `bot/compile.py` | Builds one SELECT with bound values. Conditions that could repeat rows go into `EXISTS`, so joins can't inflate a total. |
| Run | `bot/db.py` | Read-only transaction, time limit, row limit. |
| Reply | `bot/reply.py` | Fills fixed wording with cells. A last check blocks any cell value not in the result, and any number in the wording that isn't the customer's own. |

### Privacy

- Orders, bookings and similar records are shown only to someone who gives that record's number. This also holds in the middle of a conversation. Anyone who knows a number can see that record's status and dates, but not whose it is.
- Contact details are recognised by column name and by what is stored (phone numbers, email addresses). They count as private unless the table describes a place of business. A table counts as one if its name says so (`outlets`, `branches`, `village_offices`) or if it holds opening hours. A table of places with another name and no hours has its numbers withheld.
- `tests/test_gaps.py` renames the people table and its columns seven ways, down to `tbl_7(a, b)`, and checks that no name, phone or address comes out.
- Not covered: a table of customers' names with no contact column and an unusual name can still be taken for ordinary data.

## Results

Contest scoring: correct +2, right hand-off +1, wrong or vague 0, made-up −3. All runs use the rule planner only, with no model.

**These are our own measurements on generated data, not official scores.** The databases, messages and reference SQL in `demo/` and `evaluation/` were written for this project, by the same author as the bot.

Each pair of databases was written, scored once, and then used to fix faults. Each first run is saved in `evaluation/held_out_*_run.json`. The order of work is our own account: the commit history is too coarse to prove it.

| First run on two new databases | Messages | Points | Correct | Right hand-off | Needless hand-off or vague | Wrong | Made up |
|---|---|---|---|---|---|---|---|
| 9: pharmacy, homestay (newest) | 56 | **75 / 99** | 31 | 13 | 6 | 6 | 0 |
| 8: toy store, event halls | 55 | 71 / 98 | 30 | 11 | 10 | 4 | 0 |
| 7: plant nursery, coworking | 50 | 63 / 87 | 25 | 13 | 7 | 5 | 0 |
| 6: cinema, laundry | 49 | 57 / 85 | 24 | 12 | 7 | 5 | 1 |
| 5: home rentals, buses | 50 | 38 / 88 | 15 | 11 | 20 | 3 | 1 |
| 4: vet hospital, restaurant | 56 | 69 / 98 | 28 | 13 | 9 | 6 | 0 |
| 3: library, car rental | 50 | 78 / 92 | 35 | 8 | 6 | 1 | 0 |
| 2: electronics, salon | 50 | 58 / 92 | 25 | 8 | 9 | 8 | 0 |
| 1: tours, pet shop | 50 | 67 / 91 | 31 | 8 | 8 | 2 | 1 |

So on a database it has never seen, expect roughly 43% to 85% of the points. The newest pair is the best single guide, at 76%. If a wrong answer to an answerable question also costs 3 points, that run scores 57 of 99.

With the current code all 27 databases together score 1,150 of 1,159 on 643 messages. Every one of those sets has been used to find faults, so that figure says little about new data.

`bakery` and `sweetshop` rebuild faults a reviewer reported: prices in paise, weights in grams, flags, withdrawn items, outlet phone numbers and "cake" as both a noun and part of a name. The bot was changed to pass them, so they are regression tests and not evidence of accuracy. `tests/test_gaps.py` also keeps the same bakery facts nine different ways and expects the same answers each time.

Unrelated questions are also asked inside one long conversation, forwards and backwards, and each must give the same reply as when asked alone. Now no reply changes, leaving out one message that really is a follow-up (`tests/test_sets.py`).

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

**The API format above is a guess.** The official one was not available when this was built. To match the real spec, change `ChatIn` and `chat` in `bot/app.py`.

## Load the practice workbook

```sh
.venv/bin/python -m demo.load_excel practice.xlsx postgresql://user:pass@localhost/practice
```

Each sheet becomes a table. Then paste the same connection string under "Your own PostgreSQL" in the demo.

## Optional model

The bot is complete without a model. If you set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` (any OpenAI-compatible endpoint; see `.env.example`), a model is asked only when the rules can't tie every word. `LLM2_*` is a fallback provider. The model returns the same typed plan, and code checks each table, column, value and word before using it. With a model on, table names, column names, sample values and the message go to that provider. Contact columns and customer tables' values are left out.

The model is not asked about services that nothing in the database mentions, and its plans pass the same privacy guard.

This path has been tested only against a local stand-in, never a real provider, because none was reachable where this was built. **Its effect on accuracy is not measured.** To measure it, set the three variables and run:

```sh
evaluation/all.sh --out evaluation/results_model.json
```

The file records the model's name and how many messages it planned.

## Deploy

There is no live endpoint and no video yet. The contest requires both.

`Dockerfile` builds the API and page without the demo databases. The image has not been built or deployed yet. Set `API_KEY` if callers can send an `X-API-Key` header: without it, anyone who can reach the server can make it connect to a database address of their choice.

## Known limits

- The rules know a fixed vocabulary, so unusual wording ("my plant died after 3 days") causes needless hand-offs. This is the largest source of lost points on new databases.
- An item marked inactive or discontinued is left out of lists, counts and "cheapest". If it is asked for by name, the reply says it is no longer offered.
- Where only item names hold a word (no category column), "cheapest cake" covers only items with "cake" in the name.
- Not supported: comparing with another item's price ("cheaper than the Oslo"), clock times ("after 6 pm") and room availability by date.
- Questions that need an opinion hand off, unless a rating column exists.
- A customer with no order number is asked for one, even if the database could identify them another way.
- Follow-up memory is in one process. Run a single worker.
- Schemas are cached for 10 minutes, so new products can take that long to be recognised.
- The demo and tests use PGlite, which is PostgreSQL 17 compiled to WebAssembly. A native PostgreSQL server has not been tested.

## Disclosure

- An AI coding agent wrote most of the code, tests and sample data.
- No code from earlier projects or other participants is used.
- Libraries: FastAPI, Uvicorn, psycopg, Pydantic, sqlglot, RapidFuzz, wordfreq, openpyxl, httpx, pytest, PGlite and jsdom.
