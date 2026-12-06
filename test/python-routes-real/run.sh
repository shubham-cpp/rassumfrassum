#!/bin/bash
# The kate-python routes against real pyrefly and ruff (SPEC-preset-
# routing Testing Strategy): formatting and organize-imports go to
# ruff, rename to pyrefly.  Skipped unless both are on PATH.
set -e
cd "$(dirname "$0")"
. ../env.sh

for exe in pyrefly ruff; do
    command -v $exe >/dev/null 2>&1 || { echo "$exe not found, skipping" >&2; exit 77; }
done
export PROJECT=$(mk_tmp)
log="$PROJECT.log"
"$PYTHON" ../yoyo.py ./client.py --rass-- --log-level debug ./preset.py 2>"$log" || {
    tail -40 "$log"; exit 1; }
# who got each request: rass logs "[NAME] --> METHOD[ID]" per request
# sent; NAME is the label, or the serverInfo name (pyrefly-lsp)
sent() { grep -cE "\\[$1[^] ]*\\] --> $2\\[" "$log" || true; }
for want in 'ruff textDocument/formatting 1' 'pyrefly textDocument/formatting 0' \
    'ruff textDocument/codeAction 2' 'pyrefly textDocument/codeAction 0' \
    'pyrefly textDocument/rename 1' 'ruff textDocument/rename 0'; do
    set -- $want
    n=$(sent $1 $2)
    [ "$n" = $3 ] || { echo "$1 got $2 $n times, want $3"; grep -E -- "--> " "$log" | cut -c1-160; exit 1; }
done
echo "python-routes-real: ok"
