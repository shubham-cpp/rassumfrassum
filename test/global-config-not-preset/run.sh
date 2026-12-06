#!/bin/bash
# rass.toml in a config dir is never found as a preset (SPEC-global-config §1; SC 4)
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
unset RASS_CONFIG  # the lookup reads $XDG_CONFIG_HOME/rassumfrassum/rass.toml
mkdir -p "$HOME" "$XDG_CONFIG_HOME/rassumfrassum"
printf 'version = 1\n' > "$XDG_CONFIG_HOME/rassumfrassum/rass.toml"
fail() { echo "FAIL: $*" >&2; cat "$tmp/err" >&2; exit 1; }
rc=0
rass rass < /dev/null > /dev/null 2> "$tmp/err" || rc=$?
[ $rc = 2 ] || fail "rass rass: exit $rc, want 2"
grep -q "preset 'rass' not found" "$tmp/err" || fail "rass rass: no not-found error"
rc=0
rass check rass > "$tmp/out" 2> "$tmp/err" || rc=$?
[ $rc = 2 ] || fail "rass check rass: exit $rc, want 2"
grep -q "PRESET_NOT_FOUND.*preset 'rass' not found" "$tmp/out" || { cat "$tmp/out" >&2; fail "rass check rass: no PRESET_NOT_FOUND"; }
# Path forms still load a file the user names, whatever its name
rc=0
rass check "$XDG_CONFIG_HOME/rassumfrassum/rass.toml" > "$tmp/out" 2> "$tmp/err" || rc=$?
grep -q "PRESET_NOT_FOUND" "$tmp/out" && fail "path form: not found"
echo "ok rass.toml is not a preset"
command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
