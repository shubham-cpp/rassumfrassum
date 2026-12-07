#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1 does NOT have definitionProvider, won't receive definition requests
# s2 has definitionProvider, returns random locations as LocationLink (list)
# s3 has definitionProvider, returns random locations as Location (dict)
# s4 has definitionProvider, returns const locations as LocationLink (list)
# s5 has definitionProvider, returns const locations as Location (dict)
# s4 and s5 return identical locations, so one gets deduplicated
# Expected: request goes to s2, s3, s4, s5; result has 3 unique definitions
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --has-definition --as-link \
    -- "$PYTHON" ./server.py --name s3 --has-definition --in-dict \
    -- "$PYTHON" ./server.py --name s4 --has-definition --as-link --const \
    -- "$PYTHON" ./server.py --name s5 --has-definition --in-dict --const
