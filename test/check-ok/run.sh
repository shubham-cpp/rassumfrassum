#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

dir=$(mk_tmp)

# check RUN-NAME [ARGS...]: rass check ARGS toys.py; fail unless exit 0
check() {
    local name=$1 rc=0
    shift
    mkdir -p "$dir/$name"
    CHECK_OK_RECORD_DIR="$dir/$name" rass check "$@" "$PWD/toys.py" \
        >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    if [ "$rc" != 0 ]; then
        echo "FAIL: $name: rass check exited $rc" >&2
        cat "$dir/$name.out" "$dir/$name.err" >&2
        exit 1
    fi
}

check json --json
"$PYTHON" assert.py "$dir/json.out" "$dir/json" || exit 1

CHECK_OK_NO_SERVER_INFO=1 check noinfo --json
"$PYTHON" assert.py "$dir/noinfo.out" "$dir/noinfo" no-info || exit 1

# rass's own log lines start with a level letter and [HH:MM:SS.mmm]
logline='^[a-z]?\[[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}\] '
if grep -Eq "$logline" "$dir/json.err"; then
    echo "FAIL: rass logged to stderr without --verbose:" >&2
    cat "$dir/json.err" >&2
    exit 1
fi

check verbose --verbose
grep -Eq "${logline}Launching s1" "$dir/verbose.err" || {
    echo "FAIL: --verbose: no rass log line on stderr" >&2
    cat "$dir/verbose.err" >&2
    exit 1
}
grep -q '\[alpha\] Started!' "$dir/verbose.err" || {
    echo "FAIL: --verbose: no server stderr on stderr" >&2
    cat "$dir/verbose.err" >&2
    exit 1
}
grep -q '^  s1: ok (alpha 1.0.0)' "$dir/verbose.out" || {
    echo "FAIL: human report lacks s1's serverInfo" >&2
    cat "$dir/verbose.out" >&2
    exit 1
}

# Human report: sections, no colour when not a TTY
check human
for want in SERVERS FINDINGS RESULT 'rass on PATH:' 'logic class: LspLogic'; do
    grep -q "$want" "$dir/human.out" || {
        echo "FAIL: human report lacks $want" >&2; cat "$dir/human.out" >&2; exit 1; }
done
if grep -q $'\e\[' "$dir/human.out"; then
    echo "FAIL: colour when stdout is not a TTY" >&2; exit 1
fi

# Colour on a TTY, unless NO_COLOR (skipped without script(1))
if command -v script >/dev/null; then
    py=$("$PYTHON" -c 'import sys; print(sys.executable)')
    cmd="$py -m rassumfrassum check $PWD/toys.py"
    mkdir -p "$dir/tty"
    CHECK_OK_RECORD_DIR="$dir/tty" script -qec "$cmd" /dev/null >"$dir/tty.out" 2>&1 || true
    grep -q $'\e\[' "$dir/tty.out" || {
        echo "FAIL: no colour on a TTY" >&2; cat -v "$dir/tty.out" >&2; exit 1; }
    grep -q 'RESULT: exit 0' "$dir/tty.out" || {
        echo "FAIL: TTY run did not finish" >&2; cat -v "$dir/tty.out" >&2; exit 1; }
    CHECK_OK_RECORD_DIR="$dir/tty" NO_COLOR=1 script -qec "$cmd" /dev/null >"$dir/nocolor.out" 2>&1 || true
    if grep -q $'\e\[' "$dir/nocolor.out"; then
        echo "FAIL: colour despite NO_COLOR" >&2; cat -v "$dir/nocolor.out" >&2; exit 1
    fi
    grep -q 'RESULT: exit 0' "$dir/nocolor.out" || {
        echo "FAIL: NO_COLOR run did not finish" >&2; cat "$dir/nocolor.out" >&2; exit 1; }
else
    echo "note: script(1) unavailable; colour check skipped" >&2
fi

command -v gio >/dev/null && gio trash "$dir" 2>/dev/null || true
echo ok
