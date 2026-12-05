#!/bin/bash
# s2 answers hover with a broken frame: that is its death, 'framing
# error', and the hover is answered by s1 (SPEC-crash-isolation §1).
set -e
cd "$(dirname "$0")"
. ../env.sh

S2_ARGS="--bad-frame-on textDocument/hover" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
