#!/bin/bash
# The hover sample: per targeted server result/error/timeout, the rest
# not-routed; two hover servers (CK-20); --position; FILE_SKIPPED; the --files form
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
settle=$(scaled_ms 300)

check() { # NAME WANT-RC ARGS...
    local name=$1 want=$2 rc=0
    shift 2
    mkdir -p "$dir/$name"
    CHECK_HS_RECORD_DIR="$dir/$name" rass check --settle-ms "$settle" "$@" \
        >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    [ $rc = "$want" ] || {
        echo "FAIL: $name: exit $rc, want $want" >&2
        cat "$dir/$name".* >&2
        exit 1
    }
}
start=$("$PYTHON" -c 'import time; print(time.monotonic())')
long=$(scaled_ms 1500)
check error 1 --json --settle-ms "$long" "$PWD/toys.py" sample.py
# didOpen, then --settle-ms, then the hover
"$PYTHON" -c "import time; took = time.monotonic() - $start
assert took >= $long / 1000, f'FAIL: no settle: {took:.2f}s'" || exit 1
check human 1 "$PWD/toys.py" sample.py
check position 1 --json --position 3:5 "$PWD/toys.py" sample.py
CHECK_HS_MODE=silent check silent 0 --json --settle-ms "$(scaled_ms 500)" \
    "$PWD/toys.py" sample.py
CHECK_HS_MODE=pair check pair 1 --json "$PWD/toys.py" sample.py
printf '# caf\xe9: Latin-1, not UTF-8\nVALUE = 1\n' >"$dir/latin1.py"
CHECK_HS_MODE=null check null 1 --json "$PWD/toys.py" sample.py
check latin1 0 --json "$PWD/toys.py" "$dir/latin1.py"
py=$("$PYTHON" -c "import sys; print(sys.executable)")
mkdir -p "$dir/adhoc"
check adhoc 0 --json --files sample.py -- "$py" "$PWD/server.py" --lsp-exit \
    --record "$dir/adhoc/s1.jsonl"

rc=0
"$PYTHON" assert.py "$dir" "$PWD" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
