#!/bin/bash
cd "$(dirname "$0")"
. ../env.sh
PY="$PYTHON"

skip_on_windows
if command -v fake-ls >/dev/null; then
    echo "FAIL: fake-ls must not be on the test's own PATH"
    exit 1
fi
"$PY" ../yoyo.py ../session.py --rass-- ./preset.py ||
    { echo "FAIL: server-env-path-lookup"; exit 1; }
echo "server-env-path-lookup: ok"
