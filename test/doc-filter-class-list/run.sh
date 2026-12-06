#!/bin/bash
# A class-made server list is filtered by admits() (SC 13).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "doc-filter-class-list: ok"
