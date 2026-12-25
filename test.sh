#!/bin/sh
# Installs what it needs into this folder, runs every automated test, exits non-zero on failure.
set -e
cd "$(dirname "$0")"
. ./install.sh
.venv/bin/python -m pytest -q -p no:cacheprovider tests "$@"
