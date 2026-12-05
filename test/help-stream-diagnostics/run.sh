#!/bin/bash
# --stream-diagnostics is off unless asked for; its help must say so
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
export PYTHONPATH="../../src${PYTHONPATH:+:$PYTHONPATH}"

help=$("${PYTHON:-python}" -m rassumfrassum --help) || exit 1
if ! grep -A1 -- '--stream-diagnostics' <<<"$help" | grep -q 'default: disabled'; then
    echo "Expected '(default: disabled)' in:"
    grep -A1 -- '--stream-diagnostics' <<<"$help"
    exit 1
fi
