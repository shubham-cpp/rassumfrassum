#!/bin/bash
# x.toml and x.py with the same content give equal Presets (TP-6)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
"$PYTHON" check.py pairs
