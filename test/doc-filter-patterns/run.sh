#!/bin/bash
# Selectors end to end: pattern, scheme, "*", aliases (SPEC-doc-filters §1, §2, §4; SC 6, SC 11).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-patterns: ok"
