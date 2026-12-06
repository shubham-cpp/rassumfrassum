#!/bin/bash
# rass applies rass.toml to every launch form; --no-config skips it
# (SPEC-global-config §1, §3; SC 1-3)
cd "$(dirname "$0")"
. ../env.sh
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2; exit 77
fi
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML needs Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
mkdir -p "$tmp/A" "$tmp/B" "$tmp/C"
# The toy server records its PATH and exits; only $tmp/A has it
printf '#!/bin/sh\nprintf "%%s\\n" "$PATH" > "$GC_OUT"\n' > "$tmp/A/gc-toy"
chmod 755 "$tmp/A/gc-toy"
export GC_OUT="$tmp/path.out"
base=/usr/bin:/bin
fail() { echo "FAIL: $*" >&2; exit 1; }
run() {  # run RASS-ARGS...: rass with stdin closed; output in $tmp/err
    : > "$GC_OUT"
    rc=0
    PATH=$base timeout "$(scaled_ms 10000)e-3" "$PYTHON" -m rassumfrassum \
        --log-level warn "$@" < /dev/null > /dev/null 2> "$tmp/err" || rc=$?
}

# SC 1: a -- server found only in A
printf 'version = 1\n[env]\nPATH.prepend = ["%s"]\n' "$tmp/A" > "$tmp/rass.toml"
export RASS_CONFIG="$tmp/rass.toml"
run -- gc-toy
[ "$(cat "$GC_OUT")" = "$tmp/A:$base" ] || fail "-- launch: PATH=$(cat "$GC_OUT")"
run --no-config -- gc-toy
[ $rc = 1 ] || fail "--no-config: exit $rc, want 1"
grep -q "'gc-toy' not found in PATH=$base" "$tmp/err" || { cat "$tmp/err" >&2; fail "--no-config: no not-found error"; }
[ -s "$GC_OUT" ] && fail "--no-config: the server ran"
RASS_CONFIG= run -- gc-toy
[ $rc = 1 ] || fail "RASS_CONFIG=: exit $rc, want 1"
echo "ok -- launch, --no-config, RASS_CONFIG="

# SC 2, 3: a preset run; global [A] + preset [B] gives B:A:...; append C;
# an entry already on PATH does not move
cat > "$tmp/preset.py" <<PY
path_prepend = ['$tmp/B']


def servers():
    return [['gc-toy']]
PY
printf 'version = 1\n[env]\nPATH.prepend = ["%s", "/bin"]\nPATH.append = ["%s", "/usr/bin"]\n' \
    "$tmp/A" "$tmp/C" > "$tmp/rass.toml"
run "$tmp/preset.py"
want="$tmp/B:$tmp/A:$base:$tmp/C"
[ "$(cat "$GC_OUT")" = "$want" ] || fail "preset: PATH=$(cat "$GC_OUT"), want $want"
# preset plus -- servers: both see the same PATH
run "$tmp/preset.py" -- gc-toy
[ "$(cat "$GC_OUT")" = "$want" ] || fail "preset + --: PATH=$(cat "$GC_OUT")"
echo "ok preset order"

command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
