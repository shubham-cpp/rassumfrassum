#!/bin/bash
# dynamicRegistration is stripped from what servers see (§6)
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

if ! "$PYTHON" ../yoyo.py ./client.py "$dir" --rass-- \
    -- "$PYTHON" ../silent-targets/server.py --name s1 --record "$dir/s1.rec" \
    2>"$dir/stderr"; then
    tail -c 3000 "$dir/stderr"
    echo "FAIL (outputs in $dir)"
    exit 1
fi
echo "dynamic-registration-stripped: ok"
