#!/bin/bash
# Lint/type ratchet for build step 0 (UF-2; removed by UF-22).
#
# Fails if ruff findings, unformatted files or basedpyright errors exceed
# the counts in lint-baseline.txt, or if any Python file added since the
# baseline commit is unformatted or has ruff findings.
cd "$(dirname "$0")/.." || exit 2
. test/lint-baseline.txt

count() { grep -oE "$1" | grep -oE '[0-9]+' | head -1; }

ruff_now=$(uv run -q ruff check src test --statistics 2>&1 | count 'Found [0-9]+ error')
fmt_now=$(uv run -q ruff format --check src test 2>&1 | count '[0-9]+ files? would be reformatted')
pyright_now=$(uv run -q basedpyright src 2>&1 | count '[0-9]+ errors?')

rc=0
check() {
    local name=$1 now=${2:-0} max=$3
    if [ "$now" -gt "$max" ]; then
        echo "FAIL $name: $now > baseline $max"
        rc=1
    else
        echo "ok   $name: $now (baseline $max)"
    fi
}
check ruff "$ruff_now" "$ruff"
check unformatted "$fmt_now" "$unformatted"
check basedpyright "$pyright_now" "$pyright"

new_files=$( {
    git diff --name-only --diff-filter=A "$base" -- 'src/*.py' 'test/*.py'
    git ls-files --others --exclude-standard -- 'src/*.py' 'test/*.py'
} | sort -u | { if [ -n "${carried:-}" ]; then grep -v "^${carried}"; else cat; fi; })
if [ -n "$new_files" ]; then
    # shellcheck disable=SC2086
    if ! uv run -q ruff check $new_files >/dev/null 2>&1; then
        echo "FAIL new files have ruff findings:"
        uv run -q ruff check --output-format concise $new_files
        rc=1
    fi
    # shellcheck disable=SC2086
    if ! uv run -q ruff format --check $new_files >/dev/null 2>&1; then
        echo "FAIL new files are not formatted:"
        uv run -q ruff format --check $new_files
        rc=1
    fi
    [ $rc = 0 ] && echo "ok   new files clean: $(echo $new_files | wc -w)"
fi
exit $rc
