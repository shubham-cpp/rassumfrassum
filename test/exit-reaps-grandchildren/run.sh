#!/bin/bash
# After a clean exit, rass kills what is left of each server's process
# group: s1 exits on 'exit', but its grandchild (a 600 s sleeper) must
# not outlive the session (SPEC-core-protocol §2.4).
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

timeout "$(scaled_ms 30000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../lifecycle-shutdown-exit/server.py --name s1 --lsp-exit \
    --spawn-grandchild --pid-file "$dir/s1.pid" \
    2>"$dir/stderr" || fail "session"

[ "$(wc -l <"$dir/s1.pid")" -ge 2 ] || fail "no grandchild pid recorded"
grandchild=$(sed -n 2p "$dir/s1.pid")
# EXIT_GRACE_S + TERM_GRACE_S, with room
"$PYTHON" - "$grandchild" "$(scaled_ms 3000)" <<'PY' || fail "grandchild (pid $grandchild) still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
pid, bound = int(sys.argv[1]), int(sys.argv[2]) / 1000
end = time.monotonic() + bound
while pid_alive(pid):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.05)
PY
echo "exit-reaps-grandchildren: ok"
