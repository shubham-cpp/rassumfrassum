#!/bin/bash
# s2 sends workspace/configuration and dies before the client replies:
# the late reply is consumed with a debug line, the logic never sees
# it, nothing is written to s2, and the session goes on
# (SPEC-crash-isolation §2 #5).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
S2_ARGS="--ask-then-die" "$PYTHON" ../yoyo.py ./client.py \
    --rass-- ../crash-secondary-keeps-session/toys.py --log-level debug \
    >"$dir/out" 2>&1 || { cat "$dir/out"; exit 1; }
fail() { echo "FAIL: $*"; cat "$dir/out"; exit 1; }
grep -q "reply to workspace/configuration for dead s2 dropped" "$dir/out" ||
    fail "no debug line for the dropped reply"
! grep -n "\[s2\] s->\|Unknown request\|Traceback\|never retrieved" \
    "$dir/out" || fail "the late reply went somewhere"
gio trash "$dir" 2>/dev/null || true
