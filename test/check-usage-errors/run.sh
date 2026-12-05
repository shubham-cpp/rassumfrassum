#!/bin/bash
# rass check: usage errors exit 2, --help exits 0 with usage on stdout
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
# A config home with no presets, so an unknown name is unknown everywhere
export XDG_CONFIG_HOME="$dir/xdg" HOME="$dir/home"
mkdir -p "$XDG_CONFIG_HOME" "$HOME"
fail=0
expect() {  # expect RC WHAT -- ARGS...: run rass check ARGS, want RC
    local want=$1 what=$2; shift 3
    local rc=0
    rass check "$@" >"$dir/out" 2>"$dir/err" || rc=$?
    if [ "$rc" != "$want" ]; then
        echo "FAIL: $what: rc=$rc, want $want" >&2
        sed 's/^/  out: /' "$dir/out" >&2
        sed 's/^/  err: /' "$dir/err" >&2
        fail=1
    fi
}

expect 2 'unknown preset' -- rass-check-no-such-preset
grep -q PRESET_NOT_FOUND "$dir/out" ||
    { echo "FAIL: unknown preset: no PRESET_NOT_FOUND on stdout" >&2; fail=1; }
expect 2 'unknown preset, --json' -- --json rass-check-no-such-preset
"$PYTHON" - "$dir/out" <<'PY' || fail=1
import json, sys
doc = json.load(open(sys.argv[1]))
codes = [f['code'] for f in doc['findings']]
assert doc['schema'] == 'rass-check/1', doc
assert doc['exit_code'] == 2, doc
assert 'PRESET_NOT_FOUND' in codes, codes
PY

expect 2 'missing --settings file' -- --settings "$dir/no-such.json" \
    -- "$PYTHON" -c pass
expect 2 'missing --root dir' -- --root "$dir/no-such-dir" \
    -- "$PYTHON" -c pass
grep -q 'not a directory' "$dir/err" ||
    { echo "FAIL: missing --root dir: no message" >&2; fail=1; }
expect 2 'no servers' --
expect 2 'empty preset' -- "$PWD/empty.py"
expect 2 'bad flag' -- --no-such-flag x

expect 0 '--help' -- --help
grep -q '^usage: rass check' "$dir/out" ||
    { echo "FAIL: --help: no usage on stdout" >&2; fail=1; }

# A user preset named check is shadowed: one info line says so
mkdir -p "$XDG_CONFIG_HOME/rassumfrassum"
cp empty.py "$XDG_CONFIG_HOME/rassumfrassum/check.py"
expect 2 'shadowed check preset' -- --
grep -q "check.py.*shadowed\|shadowed.*check.py" "$dir/err" ||
    { echo "FAIL: no info line about the shadowed check preset" >&2
      sed 's/^/  err: /' "$dir/err" >&2; fail=1; }

[ $fail = 0 ] && gio trash "$dir" 2>/dev/null
exit $fail
