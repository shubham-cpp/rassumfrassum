#!/bin/bash
# Bad option values and badly typed preset attributes are one error
# line and exit 2, never a Python traceback
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
mkdir -p "$HOME"
fail=0
expect() {  # expect WANT_LINE -- ARGS...: rass ARGS exits 2 with WANT_LINE
    local want=$1; shift 2
    local rc=0
    rass "$@" </dev/null >/dev/null 2>"$tmp/err" || rc=$?
    if [ "$rc" != 2 ] || ! grep -qxF -- "$want" "$tmp/err" ||
        grep -q Traceback "$tmp/err"; then
        echo "FAIL: rass $*: rc=$rc, want 2 and: $want" >&2
        sed 's/^/  err: /' "$tmp/err" >&2
        fail=1
    fi
}

expect "rass: error: argument --request-timeout-ms: must be positive, got 0" \
    -- --request-timeout-ms 0 -- true
expect "rass: error: argument --request-timeout-ms: must be positive, got -5" \
    -- --request-timeout-ms -5 -- true
expect "rass: error: argument --delay-ms: must be non-negative, got -1" \
    -- --delay-ms -1 -- true
expect "rass: error: argument --delay-ms: invalid int value: 'x'" \
    -- --delay-ms x -- true

cd "$tmp" || exit 1
printf 'servers = ["x"]\n' > list.py
expect "rass: fatal: config error: preset list.py: 'servers' must be a function, got ['x']" \
    -- ./list.py
printf 'def servers():\n    return 5\n' > five.py
expect "rass: fatal: config error: preset five.py: servers() must return a list, got 5" \
    -- ./five.py
printf 'def servers():\n    return [["x"]]\nlogic_class = 3\n' > lc.py
expect "rass: fatal: config error: preset lc.py: 'logic_class' must be a function, got 3" \
    -- ./lc.py
printf 'from rassumfrassum.frassum import LspLogic\ndef servers():\n    return [["x"]]\nlogic_class = LspLogic\n' > cls.py
expect "rass: fatal: config error: preset cls.py: 'logic_class' must be a function, got <class 'rassumfrassum.frassum.LspLogic'>" \
    -- ./cls.py
printf 'path_prepend = "/a"\ndef servers():\n    return [["x"]]\n' > pp.py
expect "rass: fatal: config error: preset pp.py: 'path_prepend' must be a list of strings, got '/a'" \
    -- ./pp.py

# rass check reports the same as a finding, without a traceback
rc=0
rass check ./list.py >"$tmp/out" 2>"$tmp/err" || rc=$?
grep -qF "PRESET_IMPORT_ERROR" "$tmp/out" &&
    grep -qF "preset list.py: 'servers' must be a function, got ['x']" "$tmp/out" &&
    ! grep -q Traceback "$tmp/out" "$tmp/err" ||
    { echo "FAIL: rass check ./list.py (rc=$rc)" >&2; cat "$tmp/out" "$tmp/err" >&2; fail=1; }

[ $fail = 0 ] && echo "cli-errors-no-traceback: ok"
exit $fail
