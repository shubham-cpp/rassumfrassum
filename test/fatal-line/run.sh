#!/bin/bash
# fatal() (SPEC-logging §2): every rass-decided failure exit prints one
# 'rass: fatal:' line, at every log level including silent.
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

fail() { echo "FAIL: $*"; exit 1; }

# run_rass ARGS...: rass's stderr in $err, exit code in $rc
run_rass() {
    err=$(rass "$@" </dev/null 2>&1 >/dev/null)
    rc=$?
}

path=$("$PY" -c 'import os; print(os.environ["PATH"])')
want="rass: fatal: cannot launch server 'no-such-ls' (no-such-ls --stdio): 'no-such-ls' not found in PATH=$path"

# 1. silent: stderr is exactly the launch-error line
run_rass --log-level silent -- no-such-ls --stdio
[ $rc = 1 ] || fail "(1) rc=$rc, want 1: $err"
[ "$err" = "$want" ] || fail "(1) got '$err', want '$want'"

# 2. warn: the line appears once
run_rass --log-level warn -- no-such-ls --stdio
[ $rc = 1 ] || fail "(2) rc=$rc, want 1: $err"
[ "$(grep -cxF "$want" <<<"$err")" = 1 ] || fail "(2) want the line once: $err"
[ "$(grep -c '^rass: fatal: ' <<<"$err")" = 1 ] || fail "(2) want one fatal line: $err"

# 3. Usage error, no servers: exactly one usage line at silent
run_rass --log-level silent
[ $rc = 1 ] || fail "(3) rc=$rc, want 1: $err"
[ "$(wc -l <<<"$err")" = 1 ] && grep -q '^rass: fatal: no servers given; usage: rass \[OPTIONS\] -- <server>' <<<"$err" ||
    fail "(3) want one usage fatal line: '$err'"

# 4. One line per failing server, each naming argv[0] as given
run_rass --log-level silent -- no-a -- no-b
[ $rc = 1 ] || fail "(4) rc=$rc, want 1: $err"
[ "$(grep -c '^rass: fatal: cannot launch server' <<<"$err")" = 2 ] &&
    grep -q "^rass: fatal: cannot launch server 'no-a'" <<<"$err" &&
    grep -q "^rass: fatal: cannot launch server 'no-b'" <<<"$err" ||
    fail "(4) want one line each for no-a and no-b: $err"

echo "PASS"
