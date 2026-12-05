#!/bin/bash
# s2 dies on codeAction: the reply holds s1's action and does not wait
# for the aggregation timer (SPEC-crash-isolation §2 #3).  Run 1: s2
# dies first, s1 answers later.  Run 2: s1 answers first, s2 dies
# while the timer runs.
set -e
cd "$(dirname "$0")"
. ../env.sh

S1_ARGS="--action-delay $(scaled_ms 200)" \
    S2_ARGS="--crash-on textDocument/codeAction" \
    BOUND_MS=$(scaled_ms 1500) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py

S2_ARGS="--die-in-action $(scaled_ms 300)" \
    BOUND_MS=$(scaled_ms 1500) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
