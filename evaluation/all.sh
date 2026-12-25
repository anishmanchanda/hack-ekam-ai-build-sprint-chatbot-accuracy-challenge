#!/bin/sh
# Starts the demo database, scores every set with the current code and writes evaluation/results.json.
set -e
cd "$(dirname "$0")/.."
. ./install.sh
P="${DEMO_DB_PORT:-13781}"
node demo/pgserver.mjs "$P" .data/seed >/dev/null &
DB=$!
trap 'kill $DB' EXIT
sleep 1
.venv/bin/python -m evaluation.run --base "postgresql://demo@127.0.0.1:$P" --set all --out evaluation/results.json "$@"
