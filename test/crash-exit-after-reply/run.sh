#!/bin/bash
# s2 exits with rc 0 right after replying to codeAction: its reply is
# still in the result, then it is dead with 'exited (rc 0)'
# (SPEC-crash-isolation §1).  Run 2: a leftover child keeps s2's
# stdout open, so only the process-exit watcher sees the death.
set -e
cd "$(dirname "$0")"
. ../env.sh

for extra in "" "--hold-stdout"; do
    S2_ARGS="--exit-after textDocument/codeAction $extra" \
        "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
done
echo "crash-exit-after-reply: ok"
