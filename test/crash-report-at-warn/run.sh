#!/bin/bash
# A server death at --log-level warn shows an E line with the label,
# exit code, uptime and stderr tail, then one fatal line (SPEC-logging §5).
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

# Same limitation as server-crash
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; cat "$TMP/err"; exit 1; }

"$PY" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- ./toys.py \
    --log-level warn 2>"$TMP/err" || fail "session"

# The report: an E line naming s1 and 101, the panic in its tail
report=$(awk '/^E\[/ { on = 1 } /^rass: fatal:/ { on = 0 } on' "$TMP/err")
head -1 <<<"$report" | grep -q "s1.*101" || fail "no E line with s1 and 101"
grep -q "FAKE-PANIC" <<<"$report" || fail "the report has no stderr tail"
# ...followed by exactly one fatal line
[ "$(grep -c '^rass: fatal: ' "$TMP/err")" = 1 ] || fail "want one fatal line"
last=$(grep -n '^E\[' "$TMP/err" | tail -1 | cut -d: -f1)
fatal=$(grep -n '^rass: fatal: ' "$TMP/err" | cut -d: -f1)
[ "$last" -lt "$fatal" ] || fail "the fatal line is not after the report"
grep -qx "rass: fatal: server 's1' exited with code 101" "$TMP/err" ||
    fail "the fatal line is not the server-exit line"
echo "crash-report-at-warn: ok"
