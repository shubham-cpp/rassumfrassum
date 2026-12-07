#!/bin/bash
# A reply that arrives while rass is still writing a fanned-out request
# to its other targets is aggregated, not relayed raw: the client gets
# exactly one answer (SPEC-core-protocol §3.4).
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py ||
    { echo "FAIL: request answered more than once"; exit 1; }
echo "no-double-reply-race: ok"
