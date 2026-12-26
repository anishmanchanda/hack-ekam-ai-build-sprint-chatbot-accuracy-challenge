#!/bin/sh
# Installs what it needs into this folder, runs every automated test, exits non-zero on failure.
# Six parts run side by side, each with its own demo database on its own port.
cd "$(dirname "$0")" || exit 1
set -e
. ./install.sh
set +e
LOGS=".cache/test-logs"
mkdir -p "$LOGS"
rm -f "$LOGS"/test_*
t() { TEST_PORT_FROM=$2 .venv/bin/python -m pytest -q -p no:cacheprovider "tests/$1.py" -k "$3" >"$LOGS/$1$4" 2>&1; }
t test_bot 13782 "" & A=$!
t test_sets 13784 "made_up" _scores & B=$!
t test_sets 13786 "not made_up" _chat & D=$!
t test_gaps 13788 "" & C=$!
t test_agent 13792 "" & E=$!
t test_proof 13794 "" & F=$!
FAILED=0
for P in $A $B $C $D $E $F; do wait "$P" || FAILED=1; done
cat "$LOGS"/test_*
[ $FAILED = 0 ] && echo "ALL TESTS PASSED" || echo "TESTS FAILED"
exit $FAILED
