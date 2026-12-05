#!/bin/bash
# The primary's death ends the session: one Error showMessage, EOF,
# rc 1, its crash report, and no server left (SPEC-crash-isolation §4).
# Also with s1's stdout held open by a leftover child.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

# Run 2: a leftover child holds s1's stdout; the exit watcher sees it
S1_ARGS="--crash-on textDocument/hover --hold-stdout" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- ./toys.py \
    2>"$dir/stderr" || fail "session (--hold-stdout)"
S1_ARGS="--crash-on textDocument/hover" S2_ARGS="--pid-file $dir/s2.pid" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- ./toys.py \
    2>"$dir/stderr" || fail "session"
grep -q "^rass: fatal: server 's1' exited with code 3" "$dir/stderr" ||
    fail "no fatal line for s1"
[ "$(grep -c '^rass: fatal: ' "$dir/stderr")" = 1 ] || fail "fatal lines"
grep -q "server 's1' (.*) exited with code 3 after .*stderr lines:" \
    "$dir/stderr" || fail "no crash report for s1"

pid=$(head -1 "$dir/s2.pid")
# 3x TERM_GRACE_S, plus slack
"$PYTHON" - "$pid" "$(scaled_ms 3000)" <<'PY' || fail "s2 (pid $pid) still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
pid, bound = int(sys.argv[1]), int(sys.argv[2]) / 1000
end = time.monotonic() + bound
while pid_alive(pid):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.05)
PY
echo "crash-primary-exits: ok"
