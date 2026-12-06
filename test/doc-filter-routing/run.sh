#!/bin/bash
# Per-document server sets (SPEC-doc-filters §3, SC 1, SC 2).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-routing: ok"
