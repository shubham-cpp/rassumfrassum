#!/bin/bash
# workspace/will*Files go only to servers whose fileOperations filters
# match a file of the request (scheme, glob, ignoreCase, matches).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
mkdir "$dir/src" && touch "$dir/lib"

ops() { # ops RENAME_FILTERS DELETE_FILTERS: a fileOperations capability
    printf '{"workspace": {"fileOperations": {"willRename": {"filters": %s},
        "willCreate": {"filters": %s}, "willDelete": {"filters": %s}}}}' \
        "$1" "$1" "$2"
}
S1=$(ops '[{"scheme": "file", "pattern": {"glob": "**/*.py"}}]' \
    '[{"pattern": {"glob": "**/src", "matches": "folder"}}]')
S2=$(ops '[{"pattern": {"glob": "**/*.ts", "options": {"ignoreCase": true}}}]' \
    '[{"pattern": {"glob": "**/{src,lib}", "matches": "file"}}]')

"$PYTHON" ../yoyo.py ./client.py "$dir" --rass-- \
    -- "$PYTHON" ./server.py --name s1 --caps "$S1" --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --caps "$S2" --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from test2 import read_record

def got(s):
    out = []
    for r in read_record(f'{sys.argv[1]}/{s}.rec'):
        if r.get('dir') == 'in' and 'Files' in str(r.get('method')):
            f = r['params']['files'][0]
            out.append(f.get('oldUri', f.get('uri')).rsplit('/', 1)[-1])
    return out

s1, s2 = got('s1'), got('s2')
assert s1 == ['a.py', 'c.py', 'src'], s1
assert s2 == ['A.TS', 'c.py', 'lib'], s2
PY
echo "file-ops-filters: ok"
