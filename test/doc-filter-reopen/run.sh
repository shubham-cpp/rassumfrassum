#!/bin/bash
# didOpen on a tracked URI keeps its server set (SPEC-doc-filters §3).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in eglot kate; do
    export DF_REC=$(mk_tmp) REOPEN_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
done
echo "doc-filter-reopen: ok"
