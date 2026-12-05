#!/bin/bash
# --log-file PATH / RASS_LOG_FILE (SPEC-logging §1, §3): the session's
# event trace is appended to the file, mode 0600, whatever the stderr
# level; the CLI flag wins over the environment.
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; exit 1; }

# drive NAME RASS_ARGS...: one session, rass's stderr in $TMP/err-NAME
drive() {
    local name=$1; shift
    out=$("$PY" ../driver.py --after-init exit --stderr "$TMP/err-$name" -- \
        "$@" -- "$PY" ./server.py --name s1) || fail "($name) driver: $out"
    grep -qx 'rass-rc 0' <<<"$out" || fail "($name) rass rc: $out"
}

# check_file NAME FILE: stderr empty, an 'e[' initialize line, mode 0600
check_file() {
    [ -s "$TMP/err-$1" ] && fail "($1) stderr not empty: $(cat "$TMP/err-$1")"
    [ -f "$2" ] || fail "($1) no log file $2"
    grep -q '^e\[[0-9-]* [0-9:.]*\] .*initialize' "$2" ||
        fail "($1) no dated e[ initialize line in $2: $(head -5 "$2")"
    if [[ "$OSTYPE" != "msys" && "$OSTYPE" != "cygwin" && -z "$WINDIR" ]]; then
        mode=$("$PY" -c 'import os, sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$2")
        [ "$mode" = 0o600 ] || fail "($1) mode $mode, want 0o600"
    fi
}

# A. the flag
drive A --log-level silent --log-file "$TMP/a.log"
check_file A "$TMP/a.log"

# B. the environment
RASS_LOG_FILE="$TMP/b.log" drive B --log-level silent
check_file B "$TMP/b.log"

# C. both: the CLI wins
RASS_LOG_FILE="$TMP/c-env.log" drive C --log-level silent --log-file "$TMP/c.log"
check_file C "$TMP/c.log"
[ -e "$TMP/c-env.log" ] && fail "(C) the env file was written"

# D. a more verbose stderr level also sets the file level (a preset
# with a cwd, so launching logs a debug line)
out=$("$PY" ../driver.py --after-init exit --stderr "$TMP/err-D" -- \
    ./preset_cwd.py --log-level debug --log-file "$TMP/d.log") || fail "(D) driver: $out"
grep -q '^d\[.*cwd: ' "$TMP/d.log" || fail "(D) no debug line in the file"

# E. append-only: a second session keeps the first one's lines
before=$(wc -l <"$TMP/a.log")
drive E --log-level silent --log-file "$TMP/a.log"
[ "$(wc -l <"$TMP/a.log")" -gt "$before" ] || fail "(E) nothing appended"

echo "log-file: ok"
