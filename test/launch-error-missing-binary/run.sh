#!/bin/bash
# Launch errors (D7): every executable and cwd is checked before anything
# is spawned, each error is one 'rass: fatal:' line, and rass exits 1.
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

TMP=$(mk_tmp)
fail() { echo "FAIL: $*"; exit 1; }

# run_rass ARGS...: rass's stderr in $err, exit code in $rc
run_rass() {
    err=$(rass --log-level warn "$@" </dev/null 2>&1 >/dev/null)
    rc=$?
}
# fatal_lines: the 'rass: fatal:' lines of $err
fatal_lines() { grep '^rass: fatal: ' <<<"$err"; }

# 1. A missing primary: the exact line, and PATH is the search path
run_rass -- "$PY" server.py --pid-file "$TMP/p1" -- no-such-ls --stdio
[ $rc = 1 ] || fail "(1) rc=$rc, want 1: $err"
path=$("$PY" -c 'import os; print(os.environ["PATH"])')
want="rass: fatal: cannot launch server 'no-such-ls' (no-such-ls --stdio): 'no-such-ls' not found in PATH=$path"
[ "$(fatal_lines)" = "$want" ] || fail "(1) got '$err', want '$want'"
[ -e "$TMP/p1" ] && fail "(1) the healthy server was spawned"

# 2. Two missing servers: both reported, nothing spawned
run_rass -- "$PY" server.py --pid-file "$TMP/p2" -- no-a -- no-b
[ $rc = 1 ] || fail "(2) rc=$rc, want 1: $err"
[ "$(fatal_lines | wc -l)" = 2 ] &&
    grep -q "^rass: fatal: cannot launch server 'no-a' (no-a): 'no-a' not found" <<<"$err" &&
    grep -q "^rass: fatal: cannot launch server 'no-b' (no-b): 'no-b' not found" <<<"$err" ||
    fail "(2) want one fatal line each for no-a and no-b: $err"
[ -e "$TMP/p2" ] && fail "(2) the healthy server was spawned"

# 3. A missing cwd
run_rass ./preset_badcwd.py
[ $rc = 1 ] || fail "(3) rc=$rc, want 1: $err"
fatal_lines | grep -q ": cwd '/nonexistent/rass-cwd' does not exist$" ||
    fail "(3) want a bad-cwd line: $err"

# 4. Not executable
printf '#!/bin/sh\n' >"$TMP/not-exec"
chmod -x "$TMP/not-exec"
run_rass -- "$PY" server.py --pid-file "$TMP/p4" -- "$TMP/not-exec"
[ $rc = 1 ] || fail "(4) rc=$rc, want 1: $err"
[ "$(fatal_lines)" = "rass: fatal: cannot launch server 'not-exec' ($TMP/not-exec): '$TMP/not-exec' is not executable" ] ||
    fail "(4) want a not-executable line: $err"
[ -e "$TMP/p4" ] && fail "(4) the healthy server was spawned"

# 5. Spawn failure after resolve: s1 is started, then s2's interpreter
# is missing.  s1 ignores stdin, so only rass terminating it ends it.
printf '#!/nonexistent/interp\n' >"$TMP/bad-interp"
chmod +x "$TMP/bad-interp"
marker="rass-s1-$$-$RANDOM"
run_rass -- bash -c 'exec -a "$1" sleep 600' bash "$marker" -- "$TMP/bad-interp"
[ $rc = 1 ] || fail "(5) rc=$rc, want 1: $err"
[ "$(fatal_lines | wc -l)" = 1 ] &&
    fatal_lines | grep -q "^rass: fatal: cannot launch server 'bad-interp' ($TMP/bad-interp): " ||
    fail "(5) want one fatal line for bad-interp: $err"
if pgrep -f "$marker" >/dev/null; then
    pkill -f "$marker"
    fail "(5) s1 still running after rass exited"
fi

# 6. The same in a live loop, where nothing else would end s1
"$PY" ./check.py "$TMP/bad-interp" || fail "(6) check.py"

echo "launch-error-missing-binary: ok"
