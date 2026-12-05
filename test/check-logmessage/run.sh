#!/bin/bash
# logMessage/showMessage and publishDiagnostics recording; log findings
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
settle=$(scaled_ms 500)
for mode in json human; do
    flag=; [ $mode = json ] && flag=--json
    rc=0
    rass check $flag --settle-ms "$settle" "$PWD/toys.py" sample.py \
        >"$dir/$mode.out" 2>"$dir/$mode.err" || rc=$?
    [ $rc = 0 ] || { echo "FAIL: $mode: exit $rc, want 0" >&2; cat "$dir/$mode".* >&2; exit 1; }
done
rc=0
"$PYTHON" assert.py "$dir" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
