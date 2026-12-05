#!/bin/bash
# check is read-only: workspace/applyEdit is refused; --root is the
# rootUri, the workspace folder and the children's cwd
cd "$(dirname "$0")"
. ../env.sh

here=$PWD
dir=$(mk_tmp)
(cd fixture && sha256sum * | sort) >"$dir/before.sha"
rc=0
(cd "$dir" && CHECK_RO_RECORD=$dir/rec rass check --json \
    --settle-ms "$(scaled_ms 1000)" --root "$here/fixture" \
    "$here/toys.py" "$here/fixture/a.py" >out.json 2>err) || rc=$?
[ $rc = 0 ] || { echo "FAIL: exit $rc, want 0" >&2; cat "$dir/out.json" "$dir/err" >&2; exit 1; }
(cd fixture && sha256sum * | sort) >"$dir/after.sha"
rc=0
"$PYTHON" assert.py "$dir" "$here/fixture" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
