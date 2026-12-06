#!/bin/bash
# Streaming pulls go only to servers in the URI's set (SPEC-doc-filters §5, SC 7).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics ./preset.py
echo "doc-filter-neighbours: ok"
