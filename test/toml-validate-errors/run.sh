#!/bin/bash
# TOML preset errors: one bad file per error kind, exact rass-authored text
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
"$PYTHON" check.py "$tmp"
