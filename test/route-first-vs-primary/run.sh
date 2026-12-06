#!/bin/bash
# A primary without the capability: the first capable server answers and advertises; 'first' fans out (SPEC-preset-routing §6, SC 4).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in default primary; do
    export ROUTE_REC=$(mk_tmp) ROUTE_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
done
echo "route-first-vs-primary: ok"
