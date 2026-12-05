#!/bin/bash
# The TypeScript server dies (run 1) or never answers (run 2) during a
# tsserver/request: Vue3Logic's broker still answers
# vue-language-server, run 1 long before the request deadline
# (SPEC-crash-isolation §2 #4).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" -c 'from rassumfrassum.presets.vue import Vue3Logic' 2>/dev/null ||
    exit 77
dir=$(mk_tmp)
S2_ARGS="--crash-on workspace/executeCommand" ROUNDS=2 WITHIN_MS=$(scaled_ms 3000) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py \
    --request-timeout-ms 60000 >"$dir/out1" 2>&1 || { cat "$dir/out1"; exit 1; }
S2_ARGS="--silent" WITHIN_MS=$(scaled_ms 5000) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py \
    --request-timeout-ms "$(scaled_ms 1000)" >"$dir/out2" 2>&1 ||
    { cat "$dir/out2"; exit 1; }
if grep -n "Traceback\|never retrieved" "$dir"/out*; then exit 1; fi
gio trash "$dir" 2>/dev/null || true
