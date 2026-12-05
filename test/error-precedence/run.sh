#!/bin/bash
# Fan-out error precedence is wired into the aggregation: ServerCancelled
# beats RequestFailed, else the first error in launch order is labelled.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- ./toys.py \
    2>"$dir/stderr" || { tail -c 3000 "$dir/stderr"; echo "FAIL (outputs in $dir)"; exit 1; }
echo "error-precedence: ok"
