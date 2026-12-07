#!/bin/bash
# initialize is not exempt from the request deadline: a silent primary
# gets the client -32803, and closing the client ends rass with rc 0
# and every server reaped.
cd "$(dirname "$0")"
. ../env.sh

for case in single primary both; do
    dir=$(mk_tmp)
    fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $case: $* (outputs in $dir)"; exit 1; }
    RASS_TEST_DIR=$dir RASS_TEST_CASE=$case "$PYTHON" ../yoyo.py --expect-rass-rc 0 \
        ./client.py "$(scaled_ms 8000)" --rass-- \
        --request-timeout-ms "$(scaled_ms 2000)" ./toys.py \
        2>"$dir/stderr" || fail "session"
    wait_dead 8000 $(awk 'FNR == 1' "$dir"/*.pid) ||
        fail "a server is still alive"
    echo "initialize-never-answered: $case ok"
done
