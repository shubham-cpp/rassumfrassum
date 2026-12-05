#!/bin/bash
# s2's completion item, resolved after s2 died: its stash entry is
# gone, so the resolve follows the miss rule (to s1, the only
# resolver), answered once; s2's data never reaches s1
# (SPEC-crash-isolation §2 #6).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.jsonl" \
    -- "$PYTHON" ./server.py --name s2 --exit-after textDocument/completion \
    >"$dir/out" 2>&1 || { cat "$dir/out"; exit 1; }
"$PYTHON" - "$dir/s1.jsonl" <<'PY' || { cat "$dir/out"; exit 1; }
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1])]
res = [r for r in recs
       if r.get('dir') == 'in' and r.get('method') == 'completionItem/resolve'
       and 'params' in r]
assert len(res) == 1, f"s1 got {len(res)} resolves (miss rule: 1)"
assert 's2-secret' not in json.dumps(res), res
PY
gio trash "$dir" 2>/dev/null || true
