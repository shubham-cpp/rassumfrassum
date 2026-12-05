#!/bin/bash
# Server.shutdown_ms: a float for a server that answered 'shutdown',
# None for one that never did (SPEC-core-protocol §2.3, E-23).
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
exec "$PYTHON" ./driver.py
