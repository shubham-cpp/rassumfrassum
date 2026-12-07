#!/bin/bash
# TOML preset errors: one bad file per error kind, exact rass-authored text
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
"$PYTHON" check.py "$tmp"
