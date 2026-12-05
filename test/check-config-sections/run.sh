#!/bin/bash
# workspace/configuration answers from --settings (Kate semantics), the
# rass overlay, CONFIG_ANSWERED_NULL, and settings usage errors
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
settle=$(scaled_ms 1000)
fail() { echo "FAIL: $*" >&2; cat "$dir"/*.out "$dir"/*.err >&2 2>/dev/null; exit 1; }

# Run 1: no settings; run 2: Kate settings; run 2h: the same, human
rc=0
CHECK_CS_RECORD=$dir/r1.rec rass check --json --settle-ms "$settle" "$PWD/toys.py" >"$dir/r1.out" 2>"$dir/r1.err" || rc=$?
[ $rc = 0 ] || fail "run 1: exit $rc, want 0"
for r in r2:--json r2h:; do
    name=${r%%:*} flag=${r#*:}
    rc=0
    CHECK_CS_RECORD=$dir/$name.rec rass check $flag --settle-ms "$settle" --settings kate-settings.json \
        --settings-key python "$PWD/toys.py" >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    [ $rc = 0 ] || fail "$name: exit $rc, want 0"
done
# Run 3: not JSON; run 4: Kate format, no FILE, no --settings-key
for r in r3:not-json.txt r4:kate-settings.json; do
    name=${r%%:*} file=${r#*:}
    rc=0
    CHECK_CS_RECORD=$dir/$name.rec rass check --json --settings "$file" "$PWD/toys.py" >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    [ $rc = 2 ] || fail "$name: exit $rc, want 2"
done
rc=0
"$PYTHON" assert.py "$dir" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
