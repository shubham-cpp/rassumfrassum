#!/bin/bash
# Servers get rass's pid as initialize's processId, not the editor's
# (SPEC-core-protocol §2.7).
#
# So a toy's --record file names rass's pid.  CP-12 and CP-13 get it
# with:
#   rass_pid=$("$PYTHON" -c 'import sys; from rassumfrassum.test2 import read_record; print(next(r["params"]["processId"] for r in read_record(sys.argv[1]) if r.get("method") == "initialize" and r.get("dir") == "in"))' "$dir/s1.rec")
cd "$(dirname "$0")"
. ../env.sh
exec "$PYTHON" ../yoyo.py ./client.py --rass-- -- "$PYTHON" ./server.py --name s1
