#!/bin/bash
# The advertised capabilities follow the SPEC-RA §5 rules and do not
# depend on which server answers initialize first.
set -e
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

run() {
    OUT="$dir/$1" "$PYTHON" ../yoyo.py ./client.py --rass-- \
        -- "$PYTHON" ./server.py --name s1 "${@:2}" \
        -- "$PYTHON" ./server.py --name s2
}
run fast
run slow --initialize-delay "$(scaled_ms 300)"
cmp "$dir/fast" "$dir/slow" || { echo "FAIL: caps differ by arrival ($dir)"; exit 1; }
echo "caps-merge-semantics: ok"
