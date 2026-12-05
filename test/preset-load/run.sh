#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"$PYTHON" ./check.py

# End to end: an unknown preset name is one config-error line, exit 2,
# not a FileNotFoundError traceback.
err=$(mktemp)
rc=0
HOME=$(mktemp -d) XDG_CONFIG_HOME= timeout 20 "$PYTHON" -m rassumfrassum no-such-preset-xyz \
    </dev/null >/dev/null 2>"$err" || rc=$?
fail=0
[ "$rc" = 2 ] || { echo "unknown preset: rc=$rc, want 2" >&2; fail=1; }
[ "$(cat "$err")" != "" ] && head -n1 "$err" |
    grep -q "^rass: fatal: config error: preset 'no-such-preset-xyz' not found" ||
    { echo "unknown preset: want the config-error line" >&2; fail=1; }
grep -q Traceback "$err" && { echo "unknown preset: traceback" >&2; fail=1; }
[ $fail = 0 ] || cat "$err" >&2
exit $fail
