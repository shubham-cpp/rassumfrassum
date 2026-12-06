#!/bin/bash
# definition-likes and references come back as Location[] for a
# client without linkSupport, deduped on (uri, range), on the fan-out
# path and the single-responder path (SPEC-RA §3, §6 step 3).
set -e
cd "$(dirname "$0")"
. ../env.sh

PATHS=fanout "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
PATHS=single "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1
# [emacs] A client with definition.linkSupport gets links
LINKS=1 PATHS=fanout "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
LINKS=1 PATHS=single "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1
echo "location-shape: ok"
