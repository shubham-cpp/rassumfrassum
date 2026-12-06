#!/bin/bash
# Code-action kinds (SPEC-preset-routing §3, SC 6): `full` covers the
# request and response sides, `single` the single-responder path.
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in full single; do
    export ROUTE_REC=$(mk_tmp) ROUTE_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
done
echo "codeaction-kinds: ok"
