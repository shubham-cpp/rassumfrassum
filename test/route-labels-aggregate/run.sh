#!/bin/bash
# A label list targets all named candidates in rank order (SPEC-preset-routing §1, SC 3).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in one; do
    export ROUTE_REC=$(mk_tmp) ROUTE_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
done
echo "route-labels-aggregate: ok"
