#!/bin/bash
# s2 owns x.fix and dies: executeCommand x.fix gets -32803 naming s2
# and reaches no other server (SPEC-crash-isolation §2 #7).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
S1_RECORD="$dir/s1.jsonl" "$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py \
    >"$dir/out" 2>&1 || { cat "$dir/out"; exit 1; }
if grep -n "executeCommand" "$dir/s1.jsonl"; then
    echo "FAIL: s1 received x.fix"
    exit 1
fi
gio trash "$dir" 2>/dev/null || true
