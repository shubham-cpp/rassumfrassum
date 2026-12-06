#!/bin/bash
# A preset routes() function plus --route: the CLI wins its key, the
# preset wins the rest, RA defaults elsewhere (SPEC-preset-routing §8).
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- --route rename=s1 ./preset.py
echo "preset-routes: ok"
