#!/bin/bash
# Code-action kinds (SPEC-preset-routing §3, SC 6).
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "codeaction-kinds: ok"
