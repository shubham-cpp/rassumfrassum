#!/bin/bash
# --route FAMILY=TARGET with server-spec CLI labels (SPEC-preset-routing
# §8, SC 9): the second server's label is BASENAME#1.
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_REC=$(mk_tmp)
second="$(basename "$PYTHON")#1"
caps='{"documentFormattingProvider": true}'
srv=../route-named-format/server.py
"$PYTHON" ../yoyo.py ./client.py --rass-- --route "format=$second" \
    -- "$PYTHON" $srv --name s1 --caps "$caps" --record "$ROUTE_REC/s1.jsonl" \
    -- "$PYTHON" $srv --name s2 --caps "$caps" --record "$ROUTE_REC/s2.jsonl"
rass --help | grep -q -- '--route FAMILY=TARGET'
echo "route-cli: ok"
