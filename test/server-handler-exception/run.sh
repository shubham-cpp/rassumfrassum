#!/bin/bash
# An exception in a logic hook while handling a server's message is
# logged with the server's label, the message is dropped, and the
# reader goes on (SPEC-core-protocol §1.6).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" REPLY_MS=$(scaled_ms 2000) \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --request-timeout-ms "$(scaled_ms 6000)" \
    --logic-class custom_logic.BoomLogic ./toys.py \
    2>"$dir/stderr" || fail "session"

grep -q "ERROR: \[s1\] .*boom.*boom in on_server_notification" "$dir/stderr" \
    || fail "no error naming s1 and 'boom'"
grep -q "ERROR: \[s1\] .*boom in on_server_response" "$dir/stderr" \
    || fail "no error naming s1 for the definition reply"
grep -q "WARN: \[s1\] dropping a non-object message" "$dir/stderr" \
    || fail "no warning for s1's non-object message"
grep -q "WARN: \[s1\] dropping a message: parse error" "$dir/stderr" \
    || fail "no warning for s1's bad JSON"
echo "server-handler-exception: ok"
