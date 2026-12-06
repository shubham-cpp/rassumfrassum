#!/bin/bash
# diagnostics.ignore on the push paths P1-P3 and pull paths P4, P5 (SPEC-doc-filters §6, SC 8).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
DIAG_MODE=push "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
DIAG_MODE=stream "$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics ./preset.py
# P4: a client pull, P5: rass's own streaming pull
DIAG_MODE=pull "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
DIAG_MODE=spull "$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics ./preset.py
echo "diag-ignore: ok"
