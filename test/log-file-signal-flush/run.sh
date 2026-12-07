#!/bin/bash
# SIGTERM (SPEC-logging §2): rass exits 143 through normal interpreter
# exit, so buffered log-file records are flushed, and no fatal line.
cd "$(dirname "$0")"
. ../env.sh
PY="$PYTHON"

skip_on_windows

TMP=$(mk_tmp)

out=$("$PY" ../driver.py --after-init term --stderr "$TMP/err" -- \
    --log-level silent --log-file "$TMP/x.log" -- "$PY" ./server.py --name s1) ||
    fail "driver: $out"
# Both together: the raw returncode, and the buffered line on disk
grep -qx 'rass-rc 143' <<<"$out" || fail "want rass-rc 143: $out"
grep -q '^e\[.*initialize' "$TMP/x.log" ||
    fail "the buffered initialize line is not in the file: $(cat "$TMP/x.log")"
grep -q '^rass: fatal:' "$TMP/err" && fail "a fatal line on SIGTERM: $(cat "$TMP/err")"
echo "log-file-signal-flush: ok"
