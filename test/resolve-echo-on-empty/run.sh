#!/bin/bash
# A resolve answered empty by rass (deadline, or a logic override
# routing it to nobody) echoes its params, as a resolve must return
# its item.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --request-timeout-ms "$(scaled_ms 1000)" \
    --logic-class custom_logic.NobodyLogic \
    -- "$PYTHON" ./server.py --silent \
    2>"$dir/stderr" || fail "session"
echo "resolve-echo-on-empty: ok"
