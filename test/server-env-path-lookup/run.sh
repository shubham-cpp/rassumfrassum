#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi
if command -v fake-ls >/dev/null; then
    echo "FAIL: fake-ls must not be on the test's own PATH"
    exit 1
fi
"$PY" ../yoyo.py ./client.py --rass-- ./preset.py ||
    { echo "FAIL: server-env-path-lookup"; exit 1; }
echo "server-env-path-lookup: ok"
