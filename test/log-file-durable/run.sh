#!/bin/bash
# warn+ records reach the log file before _log returns (SPEC-logging §3),
# so they survive a SIGKILL of rass.
cd "$(dirname "$0")"
. ../env.sh
PY="$PYTHON"

skip_on_windows

TMP=$(mk_tmp)

out=$("$PY" ../driver.py --after-init kill --stderr "$TMP/err" -- \
    ./preset.py --log-file "$TMP/x.log") || fail "driver: $out"
grep -qx 'rass-rc -9' <<<"$out" || fail "rass was not SIGKILLed: $out"
grep -q "optional server 'no-such-ls' not started" "$TMP/x.log" ||
    fail "the WARN line is not in the file: $(cat "$TMP/x.log" 2>&1)"
echo "log-file-durable: ok"
