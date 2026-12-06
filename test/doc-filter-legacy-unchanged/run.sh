#!/bin/bash
# Legacy presets (argv entries) and CLI '--' servers are unchanged by
# doc-filters: every server gets every did* (SPEC-doc-filters US2).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py

export DF_REC=$(mk_tmp)
srv=../route-named-format/server.py
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" $srv --name s1 --record "$DF_REC/s1.jsonl" \
    -- "$PYTHON" $srv --name s2 --record "$DF_REC/s2.jsonl" \
    -- "$PYTHON" $srv --name s3 --record "$DF_REC/s3.jsonl"
echo "doc-filter-legacy-unchanged: ok"
