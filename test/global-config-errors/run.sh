#!/bin/bash
# A bad rass.toml is one fatal line before any server starts; on Python
# 3.10 a rass.toml is skipped with a warning (SPEC-global-config §4; SC 5-6)
cd "$(dirname "$0")"
. ../env.sh
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2; exit 77
fi
tmp=$(mk_tmp)
cfg="$tmp/rass.toml"
export RASS_CONFIG="$cfg" GC_OUT="$tmp/ran"
# The toy server leaves a mark if it ever starts
printf '#!/bin/sh\ntouch "$GC_OUT"\n' > "$tmp/gc-toy"; chmod 755 "$tmp/gc-toy"
fail() { echo "FAIL: $*" >&2; cat "$tmp/err" >&2; exit 1; }
run() {  # run PYTHON-ARGS...
    rm_mark; rc=0
    timeout "$(scaled_ms 10000)e-3" "$@" --log-level warn -- "$tmp/gc-toy" \
        < /dev/null > /dev/null 2> "$tmp/err" || rc=$?
}
rm_mark() { [ -e "$GC_OUT" ] && mv "$GC_OUT" "$tmp/ran.old.$RANDOM"; true; }

if "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    check() {  # check TOML WANT: rass exits 2 with exactly one line WANT
        printf '%b' "$1" > "$cfg"
        run "$PYTHON" -m rassumfrassum
        [ $rc = 2 ] || fail "$2: exit $rc, want 2"
        [ "$(wc -l < "$tmp/err")" = 1 ] || fail "$2: not one line"
        grep -qF "rass: fatal: config error: $cfg: $2" "$tmp/err" || fail "want: $2"
        [ -e "$GC_OUT" ] && fail "$2: a server started"
        true
    }
    check 'version = 1\n[env]\nPATH.prepnd = ["/a"]\n' "env.PATH.prepnd: unknown key (did you mean 'prepend'?)"
    check 'version = 1\n[env]\nPATH.prepend = "/a"\n' 'env.PATH.prepend: expected a list of strings, got a string (use a list)'
    check 'version = 2\n' 'version: unsupported value 2; this rass understands version 1'
    check 'version = 1\n[env\n' '2:5: TOML syntax error'
    echo "ok fatal errors"
    # Simulated Python 3.10: no tomllib
    no_toml=(-c 'import sys; sys.modules["tomllib"] = None
from rassumfrassum.main import main
sys.argv[0] = "rass"; main()')
    printf 'version = 1\n[env]\nPATH.prepend = ["/a"]\n' > "$cfg"
    run "$PYTHON" "${no_toml[@]}"
else
    printf 'version = 1\n[env]\nPATH.prepend = ["/a"]\n' > "$cfg"
    run "$PYTHON" -m rassumfrassum
fi
# Python 3.10 (real or simulated): one warning, then the run goes on
grep -qF "$cfg ignored: TOML needs Python 3.11+" "$tmp/err" || fail "no 3.10 warning"
[ -e "$GC_OUT" ] || fail "3.10: the server did not start"
# Even an invalid file is only skipped there (it cannot be read)
printf 'version = 2\n' > "$cfg"
if "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    run "$PYTHON" "${no_toml[@]}"
else
    run "$PYTHON" -m rassumfrassum
fi
[ -e "$GC_OUT" ] || fail "3.10 invalid file: the server did not start"
# RASS_CONFIG naming a missing file is an error everywhere
RASS_CONFIG="$tmp/nope.toml" run "$PYTHON" -m rassumfrassum
[ $rc = 2 ] || fail "missing RASS_CONFIG: exit $rc, want 2"
grep -qF "rass: fatal: config error: RASS_CONFIG=$tmp/nope.toml: no such file" "$tmp/err" || fail "missing RASS_CONFIG message"
echo "ok 3.10 warning, missing RASS_CONFIG"
command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
