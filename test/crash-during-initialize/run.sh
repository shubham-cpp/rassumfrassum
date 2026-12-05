#!/bin/bash
# s2 dies on initialize (run 1) or at launch, before the client sends
# initialize (run 2): initialize is answered by s1 alone, the Warning
# comes only after the client's initialize, and the session works
# (SPEC-crash-isolation §5, queueing).
set -e
cd "$(dirname "$0")"
. ../env.sh

S2_ARGS="--crash-on initialize" WANT_RC=3 \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
S2_ARGS="--exit-at-start" WANT_RC=4 QUIET_MS=$(scaled_ms 1000) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
