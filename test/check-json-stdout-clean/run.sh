#!/bin/bash
# --json stdout is one clean rass-check/1 document; internal errors exit 3
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)

# expect RC NAME ARGS...: rass check ARGS, fail unless it exits RC
expect() {
    local want=$1 name=$2 rc=0
    shift 2
    rass check "$@" >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    if [ "$rc" != "$want" ]; then
        echo "FAIL: $name: exit $rc, want $want" >&2
        cat "$dir/$name.out" "$dir/$name.err" >&2
        exit 1
    fi
}

expect 0 clean --json "$PWD/preset.py"
"$PYTHON" validate.py "$dir/clean.out" 0 || exit 1
grep -q 'PRESET-PRINT' "$dir/clean.err" || { echo "FAIL: preset print lost" >&2; exit 1; }
# The chatter is in the report's stderr tail, not loose on stdout
"$PYTHON" - "$dir/clean.out" <<'PY' || exit 1
import json, sys
(s1,) = json.load(open(sys.argv[1]))['servers']
assert 'CHATTER: server starting' in s1['stderr_tail'], s1['stderr_tail']
PY

# A bad --logic-class is a usage error, not a crash
expect 2 nologic --json --logic-class no_such_mod.Logic "$PWD/preset.py"
"$PYTHON" validate.py "$dir/nologic.out" 2 || exit 1
grep -q 'no_such_mod' "$dir/nologic.err" || { echo "FAIL: no reason" >&2; exit 1; }
grep -q 'Traceback' "$dir/nologic.err" && { echo "FAIL: traceback" >&2; exit 1; }

# An internal error: exit 3, a traceback, and still one JSON document
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
expect 3 internal --json --logic-class bad_logic.BadLogic "$PWD/preset.py"
"$PYTHON" validate.py "$dir/internal.out" 3 || exit 1
"$PYTHON" - "$dir/internal.out" <<'PY' || exit 1
import json, sys
r = json.load(open(sys.argv[1]))
assert 'CHECK-INTERNAL-BOOM' in r['internal_error'], r['internal_error']
PY
grep -q 'Traceback' "$dir/internal.err" || { echo "FAIL: no traceback" >&2; exit 1; }
grep -q 'CHECK-INTERNAL-BOOM' "$dir/internal.err" || { echo "FAIL: no error" >&2; exit 1; }

# Human mode: exit 3, nothing on stdout but no crash dump there either
expect 3 internal-human --logic-class bad_logic.BadLogic "$PWD/preset.py"
grep -q 'Traceback' "$dir/internal-human.out" && { echo "FAIL: traceback on stdout" >&2; exit 1; }
grep -q 'CHECK-INTERNAL-BOOM' "$dir/internal-human.err" || { echo "FAIL: no error" >&2; exit 1; }

command -v gio >/dev/null && gio trash "$dir" 2>/dev/null
echo ok
