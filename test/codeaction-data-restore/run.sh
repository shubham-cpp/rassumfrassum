#!/bin/bash
# Diagnostic data restoration (SPEC-RA §8): Kate drops `data` from the
# diagnostics it echoes in a codeAction context; each target gets back
# its own originals, matched by fingerprint.
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
