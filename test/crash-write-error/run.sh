#!/bin/bash
# s2 closes its stdin on didSave: the next write to it fails, and that
# is its death, 'write failed' (SPEC-crash-isolation §1).  No
# BrokenPipeError reaches the log.
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
S2_ARGS="--close-stdin-on textDocument/didSave" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py \
    >"$dir/out" 2>&1 || { cat "$dir/out"; exit 1; }
if grep -q "BrokenPipeError" "$dir/out"; then
    cat "$dir/out"; echo "BrokenPipeError in the log"; exit 1
fi
echo "crash-write-error: ok"
