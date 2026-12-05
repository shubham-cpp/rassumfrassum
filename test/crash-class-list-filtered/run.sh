#!/bin/bash
# A logic class's server list still passes admits(): once s2 is dead,
# hover goes to s1 alone (SPEC-crash-isolation §2 #3, F-14).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- --logic-class all_logic.AllLogic \
    -- "$PYTHON" ../crash-secondary-keeps-session/server.py --name s1 --hover-name \
    -- "$PYTHON" ../crash-secondary-keeps-session/server.py --name s2 --hover-name \
    --crash-on textDocument/didSave --record "$dir/s2.jsonl"
# s2 got nothing after the fatal didSave
"$PYTHON" - "$dir/s2.jsonl" <<'PY'
import json, sys
lines = [json.loads(x) for x in open(sys.argv[1])]
assert lines[-1] == {'exit': 3}, lines[-1]
assert lines[-2].get('method') == 'textDocument/didSave', lines[-2]
PY
echo "crash-class-list-filtered: ok"
