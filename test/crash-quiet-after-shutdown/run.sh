#!/bin/bash
# Servers that exit right after answering 'shutdown' are not deaths:
# no showMessage, rc 0; also for Kate's id-less 'shutdown'
# (SPEC-crash-isolation §1).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in id no-id; do
    MODE=$mode S1_ARGS="--exit-after shutdown" S2_ARGS="--exit-after shutdown" \
        "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
        ../crash-secondary-keeps-session/toys.py
done
echo "crash-quiet-after-shutdown: ok"
