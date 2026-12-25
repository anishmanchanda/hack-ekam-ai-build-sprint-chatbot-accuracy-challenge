#!/bin/sh
# Sourced by run.sh and test.sh. Everything goes into .venv, node_modules and .cache in this folder.
export PIP_CACHE_DIR="$PWD/.cache/pip" npm_config_cache="$PWD/.cache/npm" PIP_DISABLE_PIP_VERSION_CHECK=1
command -v node >/dev/null || { echo "Node.js 20 or newer is needed for the demo database"; exit 1; }
if ! cmp -s requirements.txt .venv/.installed 2>/dev/null; then
  PY=""
  for v in python3.12 python3.13 python3.11 python3.10 python3; do
    command -v $v >/dev/null && $v -c 'import sys; sys.exit(not (3,10) <= sys.version_info[:2] <= (3,13))' && PY=$v && break
  done
  [ -n "$PY" ] || { echo "Python 3.10 to 3.13 is needed"; exit 1; }
  [ -x .venv/bin/python ] || $PY -m venv .venv
  .venv/bin/python -m pip install -q -r requirements.txt
  cp requirements.txt .venv/.installed
fi
[ -d node_modules/@electric-sql/pglite ] && [ -d node_modules/jsdom ] || npm ci --no-audit --no-fund --silent
.venv/bin/python -m demo.businesses >/dev/null
