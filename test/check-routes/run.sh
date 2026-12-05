#!/bin/bash
# rass check's ROUTES section (SPEC-check-command §5.3, SC 16).  Soft:
# the rows need select_targets and preset routes (preset-routing, PR-14).
cd "$(dirname "$0")"
. ../env.sh

if ! "$PYTHON" -c 'from rassumfrassum.frassum import select_targets' 2>/dev/null; then
    echo "check-routes: preset-routing not landed (no select_targets), skipping" >&2
    exit 77
fi
echo "FAIL: preset-routing landed: write check-routes (PR-14)" >&2
exit 1
