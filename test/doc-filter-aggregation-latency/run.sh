#!/bin/bash
# Push completeness uses the document's server set (SPEC-doc-filters §5, SC 4).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
export DF_AGG_MS=$(scaled_ms 6000)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-aggregation-latency: ok"
