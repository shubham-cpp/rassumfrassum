#!/bin/bash
# --path, the PATH a preset adds, and a preset that fails to import
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

dir=$(mk_tmp)
chmod 755 bin/env-path-ls
rc=0
CHECK_EP_PYTHON=$PYTHON rass check --json --path /usr/bin:/bin "$PWD/preset.py" \
    >"$dir/ok.out" 2>"$dir/ok.err" || rc=$?
[ $rc = 0 ] || { echo "FAIL: exit $rc, want 0" >&2; cat "$dir"/ok.* >&2; exit 1; }
rc=0
rass check --json "$PWD/bad_preset.py" >"$dir/bad.out" 2>"$dir/bad.err" || rc=$?
[ $rc = 1 ] || { echo "FAIL: bad preset: exit $rc, want 1" >&2; cat "$dir"/bad.* >&2; exit 1; }
rc=0
"$PYTHON" assert.py "$dir/ok.out" "$dir/bad.out" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
