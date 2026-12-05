#!/bin/bash
# Per-server didChangeWatchedFiles filtering by pattern and kind
# (SPEC-core-protocol §5.2, §5.3)
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

if ! REC_DIR="$dir" "$PYTHON" ../yoyo.py ./client.py "$dir" --rass-- \
    ./toys.py 2>"$dir/stderr"; then
    tail -c 3000 "$dir/stderr"
    echo "FAIL (outputs in $dir)"
    exit 1
fi
echo "watched-files-per-server: ok"
