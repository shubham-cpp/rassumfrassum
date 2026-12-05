#!/bin/bash
# A skipped optional server is reported once, as a Warning sent right
# after the client's 'initialize' (SPEC-crash-isolation §5).
set -e
cd "$(dirname "$0")"
. ../env.sh

DELAY_MS=$(scaled_ms 500) "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
echo "optional-skip-message: ok"
