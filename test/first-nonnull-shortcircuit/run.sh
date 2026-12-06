#!/bin/bash
# signatureHelp and documentHighlight go to every capable server and
# answer with the first non-empty reply by rank, as soon as every
# higher-ranked server has answered; stragglers get $/cancelRequest.
# A signatureHelp triggerCharacter goes only to the servers that list
# it (SPEC-RA §3 FIRST rows, §10).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

SLOW_MS=$(scaled_ms 500) BOUND_MS=$(scaled_ms 1000) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record

METHODS = ('textDocument/signatureHelp', 'textDocument/documentHighlight')


def seen(s):
    """(method, line) of each request S got, and the ids cancelled."""
    reqs, cancels, ids = [], set(), {}
    for r in read_record(f'{sys.argv[1]}/{s}.rec'):
        if r.get('dir') != 'in':
            continue
        if r.get('method') in METHODS:
            key = (r['method'], r['params']['position']['line'])
            reqs.append(key)
            ids[r['id']] = key
        elif r.get('method') == '$/cancelRequest':
            cancels.add(ids.get(r['params']['id']))
    return reqs, cancels


(r1, c1), (r2, c2) = seen('s1'), seen('s2')
for m in METHODS:
    for line in (0, 1, 2):
        assert r1.count((m, line)) == 1 and r2.count((m, line)) == 1, (m, r1, r2)
    # s1 answered first and is top-ranked: s2 is cancelled
    assert (m, 2) in c2, (m, c2)
    assert not c1, c1
sig = METHODS[0]
# '<' is only in s2's retriggerCharacters; '#' is nobody's: all
assert (sig, 3) not in r1 and r2.count((sig, 3)) == 1, (r1, r2)
assert r1.count((sig, 4)) == 1 and r2.count((sig, 4)) == 1, (r1, r2)
PY
echo "first-nonnull-shortcircuit: ok"
