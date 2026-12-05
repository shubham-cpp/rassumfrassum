#!/bin/bash
# --server-stderr (SPEC-logging §4): child stderr is always drained;
# 'log' forwards it as '[label] line' and survives an over-long line;
# 'discard' shows nothing; 'inherit' leaves it to the editor (raw).
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; exit 1; }

# session NAME SERVER-ARGS RASS-ARGS...: rass's stderr in $TMP/err-NAME
session() {
    local name=$1 sargs=$2; shift 2
    RASS_TEST_SERVER_ARGS="$sargs" timeout "$(scaled_ms 30000 | awk '{print $1/1000}')" \
        "$PY" ../yoyo.py ./client.py --rass-- ./toys.py "$@" 2>"$TMP/err-$name" ||
        fail "($name) session failed: $(tail -c 2000 "$TMP/err-$name")"
}

# log: a 200 000-byte line, then the marker; the drain survives
session log "--long 200000 --mark MARK-log"
grep -q '\] \[s1\] LONG' "$TMP/err-log" || fail "(log) no [s1] LONG line"
grep -q '\] \[s1\] MARK-log$' "$TMP/err-log" || fail "(log) no [s1] MARK-log line"
long=$(grep -n '\] \[s1\] LONG' "$TMP/err-log" | head -1 | cut -d: -f1)
mark=$(grep -n '\] \[s1\] MARK-log$' "$TMP/err-log" | cut -d: -f1)
[ "$long" -lt "$mark" ] || fail "(log) MARK-log before LONG"
grep -q 'Error reading stderr' "$TMP/err-log" && fail "(log) the drain failed"

# discard: 300 000 bytes before initialize is answered; nothing shown
session discard "--spew 300000 --mark MARK-discard" --server-stderr discard
grep -q '\[s1\] \(MARK\|ssss\)' "$TMP/err-discard" && fail "(discard) server stderr shown"

# --quiet-server is the same as discard
session quiet "--spew 300000 --mark MARK-quiet" --quiet-server
grep -q '\[s1\] \(MARK\|ssss\)' "$TMP/err-quiet" && fail "(quiet) server stderr shown"

# inherit: the server writes straight to rass's stderr, no prefix
session inherit "--mark MARK-inherit" --server-stderr inherit
grep -qx 'MARK-inherit' "$TMP/err-inherit" || fail "(inherit) no raw MARK-inherit line"

echo "server-stderr-modes: ok"
