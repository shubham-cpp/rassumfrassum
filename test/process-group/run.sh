#!/bin/bash
# Servers run in their own process group (same session); on Linux they
# get SIGTERM when rass dies, even by SIGKILL (PDEATHSIG).
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; cat "$TMP/err" 2>/dev/null; exit 1; }

# The servers stop reading stdin after initialize, so only a signal
# ends them once rass is gone
out=$("$PY" ../driver.py --after-init kill --stderr "$TMP/err" \
    --run "\"$PY\" ./check_groups.py $TMP/s1.pid $TMP/s2.pid" -- \
    -- "$PY" ./server.py --name s1 --pid-file "$TMP/s1.pid" --stall-stdin \
    -- "$PY" ./server.py --name s2 --pid-file "$TMP/s2.pid" --stall-stdin) ||
    fail "driver: $out"
echo "$out"
grep -qx 'rass-rc -9' <<<"$out" || fail "rass was not SIGKILLed: $out"

pids=$(cat "$TMP/s1.pid" "$TMP/s2.pid")
if [[ "$OSTYPE" == linux* ]]; then
    sleep "$(awk -v s="$TIMEOUT_SCALE" 'BEGIN { print 1 * s }')"
    alive=$("$PY" -c 'import sys
from rassumfrassum.test2 import pid_alive
print(" ".join(p for p in sys.argv[1:] if pid_alive(int(p))))' $pids)
    if [ -n "$alive" ]; then
        kill $alive 2>/dev/null
        fail "servers outlived a SIGKILLed rass: $alive"
    fi
else
    kill $pids 2>/dev/null
fi
echo "process-group: ok"
