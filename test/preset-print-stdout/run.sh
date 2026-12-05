#!/bin/bash
# stdout protection (SPEC-logging §6): a preset's print() and its
# subprocesses' stdout go to rass's stderr, never into the protocol.
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; exit 1; }

"$PY" ./check.py 2>"$TMP/err" || fail "session: $(tail -c 3000 "$TMP/err")"
for m in PRESET-IMPORT PRESET-SERVERS PRESET-CHILD; do
    grep -qx "$m" "$TMP/err" || fail "$m is not on stderr"
done

# --help and --version still print to stdout
rass --help 2>/dev/null | grep -q '^usage: rass' || fail "--help not on stdout"
rass --version 2>/dev/null | grep -q '^rass ' || fail "--version not on stdout"

# fd 1 closed: one fatal line, rc 1
if [[ "$OSTYPE" != "msys" && "$OSTYPE" != "cygwin" && -z "$WINDIR" ]]; then
    # The real interpreter: a shim (mise) may put /dev/null on a closed fd 1
    real=$("$PY" -c 'import sys; print(sys.executable)')
    err=$("$real" -m rassumfrassum --log-level silent -- "$PY" ./server.py 2>&1 >&- </dev/null)
    rc=$?
    [ $rc = 1 ] || fail "(closed fd 1) rc=$rc, want 1: $err"
    [ "$err" = "rass: fatal: stdout is closed; no protocol channel" ] ||
        fail "(closed fd 1) got '$err'"
fi
echo "preset-print-stdout: ok"
