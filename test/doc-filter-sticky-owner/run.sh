#!/bin/bash
# A sticky owner not given the document: no target (SC 13).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-sticky-owner: ok"
