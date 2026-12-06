#!/bin/bash
# A preset label route sends the format family to s3 only and
# advertises s3's capability objects (SPEC-preset-routing §1, §2, SC 2).
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
"$PYTHON" - "$ROUTE_REC" <<'PY'
import json, sys
def methods(label):
    return [json.loads(x).get('method') for x in open(f'{sys.argv[1]}/{label}.jsonl')]
fmt = ('textDocument/formatting', 'textDocument/rangeFormatting')
for label in ('s1', 's2'):
    assert not set(fmt) & set(methods(label)), (label, methods(label))
assert all(m in methods('s3') for m in fmt), methods('s3')
PY
echo "route-named-format: ok"
