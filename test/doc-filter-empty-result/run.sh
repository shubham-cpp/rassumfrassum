#!/bin/bash
# Nobody handles the document: empty replies, no error (SC 5).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-empty-result: ok"
