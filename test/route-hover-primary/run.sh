#!/bin/bash
# hover: primary supersedes merge_hover (SPEC-preset-routing Objective, SC 7).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in one; do
    export ROUTE_REC=$(mk_tmp) ROUTE_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
done
echo "route-hover-primary: ok"
