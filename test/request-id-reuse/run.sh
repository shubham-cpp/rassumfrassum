#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ../definition-aggregation/server.py --name s1 --has-definition --as-link \
    -- "$PYTHON" ../definition-aggregation/server.py --name s2 --has-definition --in-dict
