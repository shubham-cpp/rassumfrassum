#!/bin/bash
# s2 alone serves definition and dies on it: -32803 naming s2; the
# next definition is null, and hover still works (SPEC-CI §2 #3).
set -e
cd "$(dirname "$0")"
. ../env.sh

S2_ARGS="--definition --crash-on textDocument/definition" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- ../crash-secondary-keeps-session/toys.py
