#!/bin/bash
# A secondary's crash is its own death: s1 keeps serving (SPEC-CI §1).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
rec="$dir/s2.jsonl"
S2_ARGS="--crash-on textDocument/didChange --record $rec" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py >"$dir/out" 2>&1 ||
    { cat "$dir/out"; exit 1; }
# Nothing is sent to s2 once it is dead
if sed -n '/\[s2\] died/,$p' "$dir/out" | grep -q '\[s2\] -->'; then
    cat "$dir/out"; echo "message sent to dead s2"; exit 1
fi
# s2's record ends at the fatal didChange
"$PYTHON" - "$rec" <<'PY'
import json, sys
lines = [json.loads(x) for x in open(sys.argv[1])]
assert lines[-1] == {'exit': 3}, lines[-1]
assert lines[-2].get('method') == 'textDocument/didChange', lines[-2]
PY
echo "crash-secondary-keeps-session: ok"
