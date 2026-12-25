#!/bin/sh
# Installs what it needs into this folder, runs every automated test, exits non-zero on failure.
# The three files run side by side, each with its own demo database on its own port.
cd "$(dirname "$0")" || exit 1
set -e
. ./install.sh
set +e
LOGS=".cache/test-logs"
mkdir -p "$LOGS"
t() { TEST_PORT_FROM=$2 .venv/bin/python -m pytest -q -p no:cacheprovider "tests/$1.py" >"$LOGS/$1" 2>&1; }
t test_bot 13782 & A=$!
t test_sets 13786 & B=$!
t test_gaps 13788 & C=$!
FAILED=0
for P in $A $B $C; do wait "$P" || FAILED=1; done
cat "$LOGS"/test_*
[ $FAILED = 0 ] && echo "ALL TESTS PASSED" || echo "TESTS FAILED"
exit $FAILED
