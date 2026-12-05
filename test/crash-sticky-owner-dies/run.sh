#!/bin/bash
# The sticky semantic-tokens owner dies: requests answer null, never
# falling through to s3, whose legend the client never saw
# (SPEC-crash-isolation §3).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
SRV=../semantic-tokens-owner/server.py
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" $SRV --name s1 \
    -- "$PYTHON" $SRV --name s2 --tokens --crash-on textDocument/didSave \
    -- "$PYTHON" $SRV --name s3 --tokens --record "$dir/s3.jsonl"
"$PYTHON" - "$dir/s3.jsonl" <<'PY'
import json, sys
methods = [json.loads(x).get('method') or '' for x in open(sys.argv[1])]
assert not [m for m in methods if 'semanticTokens' in m], methods
assert 'textDocument/didSave' in methods, methods
PY
echo "crash-sticky-owner-dies: ok"
