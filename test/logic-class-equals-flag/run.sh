#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"
fail=0

# Choice order: --logic-class, then the preset's class, then LspLogic
"$PY" ../yoyo.py ./client.py from-preset --rass-- ./preset.py ||
    { echo "FAIL: no flag: the preset's class is not used"; fail=1; }
"$PY" ../yoyo.py ./client.py from-server --rass-- \
    --logic-class=LspLogic ./preset.py ||
    { echo "FAIL: --logic-class=LspLogic did not win"; fail=1; }
"$PY" ../yoyo.py ./client.py from-server --rass-- \
    --logic-class LspLogic ./preset.py ||
    { echo "FAIL: --logic-class LspLogic did not win"; fail=1; }
"$PY" ../yoyo.py ./client.py from-server --rass-- \
    --logic-class=rassumfrassum.frassum.LspLogic ./preset.py ||
    { echo "FAIL: dotted --logic-class did not win"; fail=1; }

# A bad name is a config error: exit 2, one fatal line, nothing launched
for bad in Nope rassumfrassum.nosuchmod.X os.path.join; do
    err=$(mktemp)
    rc=0
    timeout 20 "$PY" -m rassumfrassum --logic-class="$bad" ./preset.py \
        </dev/null >/dev/null 2>"$err" || rc=$?
    [ "$rc" = 2 ] || { echo "FAIL: --logic-class=$bad: rc=$rc, want 2"; fail=1; }
    head -n1 "$err" | grep -q '^rass: fatal: config error: ' ||
        { echo "FAIL: --logic-class=$bad: no config-error line"; fail=1; }
    grep -q -- "$bad" "$err" ||
        { echo "FAIL: --logic-class=$bad: the name is not in the message"; fail=1; }
    grep -q 'Launching' "$err" &&
        { echo "FAIL: --logic-class=$bad: servers were launched"; fail=1; }
    grep -q Traceback "$err" &&
        { echo "FAIL: --logic-class=$bad: traceback"; fail=1; }
    [ $fail = 0 ] || cat "$err" >&2
done

[ $fail = 0 ] && echo "logic-class-equals-flag: ok"
exit $fail
