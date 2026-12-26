#!/bin/sh
# Serves the demo on http://localhost:$PORT (default 8000). Installs what is missing first; works offline afterwards.
set -e
cd "$(dirname "$0")"
. ./install.sh
[ -f .env ] && { set -a; . ./.env; set +a; }
PORT="${PORT:-8000}"
DEMO_DB_PORT="${DEMO_DB_PORT:-$((PORT + 1))}"
node demo/pgserver.mjs "$DEMO_DB_PORT" .data/seed &
DB=$!
APP=""
trap 'kill $DB $APP 2>/dev/null' EXIT
trap 'exit 0' INT TERM
export DEMO_PG="postgresql://demo@127.0.0.1:$DEMO_DB_PORT"
echo "open http://localhost:$PORT"
.venv/bin/python -m uvicorn bot.app:app --host "${HOST:-127.0.0.1}" --port "$PORT" --no-access-log &
APP=$!
wait $APP
