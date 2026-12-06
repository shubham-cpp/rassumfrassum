#!/bin/bash
# rass check's ROUTES section (SPEC-check-command §5.3, SC 16): run 1,
# the preset's hover: all; run 2, no preset routes and --route hover=s2;
# run 3, a logic class that intercepts hover.
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
# check NAME HOVER ARGS...: text and --json agree on hover -> HOVER
check() {
    local name=$1 hover=$2 rc=0
    shift 2
    rass check --json "$@" "$PWD/preset.py" >"$dir/$name.json" 2>"$dir/$name.err" || rc=$?
    [ "$rc" = 0 ] || { echo "FAIL: $name: rc $rc"; cat "$dir/$name.json" "$dir/$name.err"; exit 1; }
    "$PYTHON" assert.py "$dir/$name.json" "$hover"
    rass check "$@" "$PWD/preset.py" >"$dir/$name.txt" 2>&1 || {
        echo "FAIL: $name: text run"; cat "$dir/$name.txt"; exit 1; }
    for want in '^ROUTES$' "^  hover: .* -> ${hover//,/, }\$" '^  code-action: default -> s2$'; do
        grep -q -- "$want" "$dir/$name.txt" || {
            echo "FAIL: $name: text lacks $want"; cat "$dir/$name.txt"; exit 1; }
    done
}
check preset s1,s2
CHECK_ROUTES_NONE=1 check cli s2 --route hover=s2
# An intercepted family shows `code`; a routed family nobody serves
# still has its row
out=$(CHECK_ROUTES_NONE=1 PYTHONPATH="$PWD/../route-intercepts:$PYTHONPATH" \
    rass check --logic-class intercept_logic.InterceptLogic \
    --route code-action=s2 --route format=none "$PWD/preset.py" 2>&1) || { echo "FAIL: code: $out"; exit 1; }
for want in '^  hover: default -> code$' '^  code-action: s2 -> s2$' \
    '^  format: none -> (none)$'; do
    grep -q -- "$want" <<<"$out" || { echo "FAIL: code: lacks $want"; echo "$out"; exit 1; }
done
echo "check-routes: ok"
