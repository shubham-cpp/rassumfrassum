#!/bin/bash
cd "$(dirname "$0")"
. ../env.sh

# rass can't make its fatal exit on Windows while the stdin-reading
# executor thread is blocked (see the FIXME in test2.py)
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

run() {
    "$PYTHON" ../yoyo.py --expect-rass-rc "$1" ./client.py --rass-- \
        -- "$PYTHON" ./server.py --name s1 --crash-after-init
}

# rass exits 1 when its server crashes; the client drains and exits 0
run 1 || { echo "FAIL: --expect-rass-rc 1 should pass"; exit 1; }

out=$(run 0 2>&1)
rc=$?
[ $rc = 1 ] || { echo "FAIL: --expect-rass-rc 0 gave rc=$rc, want 1"; exit 1; }
grep -q 'client rc=0 rass rc=1' <<<"$out" ||
    { echo "FAIL: both rcs not printed: $out"; exit 1; }
echo "harness-yoyo: ok"
