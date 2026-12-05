#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"$PYTHON" ./check.py

# End to end: a config error exits 2 with one 'rass: fatal: config
# error:' line naming the origin, and launches nothing.
err=$(mktemp)
rc=0
timeout 20 "$PYTHON" -m rassumfrassum ./bad_preset.py </dev/null >/dev/null 2>"$err" || rc=$?
fail=0
[ "$rc" = 2 ] || { echo "bad preset: rc=$rc, want 2" >&2; fail=1; }
head -n1 "$err" | grep -q '^rass: fatal: config error: ' ||
    { echo "bad preset: stderr does not start with the fatal line" >&2; fail=1; }
[ "$(grep -c '^rass: fatal: ' "$err")" = 1 ] ||
    { echo "bad preset: want exactly one fatal line" >&2; fail=1; }
grep -q "preset bad_preset.py servers()\[0\]: argv must be a list, got 'ruff server'" "$err" ||
    { echo "bad preset: origin or reason missing" >&2; fail=1; }
grep -q 'Launching' "$err" && { echo "bad preset: something was launched" >&2; fail=1; }
if [ $fail = 0 ]; then
    command -v gio >/dev/null && gio trash "$err" 2>/dev/null || true
else
    cat "$err" >&2
fi
exit $fail
