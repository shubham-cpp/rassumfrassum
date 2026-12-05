#!/bin/bash
# Without tomllib (Python 3.10) a TOML preset fails clearly; .py presets work
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
mkdir -p "$HOME"
"$PYTHON" check.py "$tmp" || exit 1

if "$PYTHON" -c 'import sys; sys.exit(sys.version_info >= (3, 11))'; then
    printf 'version = 1\n[[servers]]\ncmd = ["true"]\n' > "$tmp/p.toml"
    cd "$tmp" || exit 1
    rass ./p.toml </dev/null >/dev/null 2>err
    rc=$?
    [ $rc = 2 ] || { echo "FAIL: rc $rc"; cat err; exit 1; }
    ver=$("$PYTHON" -c 'import platform; print(platform.python_version())')
    want="$tmp/p.toml: TOML presets need Python >= 3.11 (running $ver); use a .py preset"
    grep -qF "$want" err || { echo "FAIL: message:"; cat err; exit 1; }
    echo "ok CLI on $ver"
else
    echo "note: CLI part runs only on Python 3.10 (the 3.10 lane)"
fi
echo "toml-py310: ok"
