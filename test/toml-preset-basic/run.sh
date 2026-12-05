#!/bin/bash
# A TOML preset (path form) runs a session; config errors start no child
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" TOML_BASIC="$PWD"
mkdir -p "$HOME"

"$PYTHON" ../yoyo.py ./client.py --rass-- ./p.toml || exit 1

# servers[2] is rejected by server-spec: exit 2, message with the key
# path on stderr even at --log-level silent, and no child started.
cat > "$tmp/bad.toml" <<EOT
version = 1
[[servers]]
cmd = ["$PYTHON", "$PWD/server.py", "--pid-file", "$tmp/pid0"]
[[servers]]
cmd = ["$PYTHON", "$PWD/server.py", "--pid-file", "$tmp/pid1"]
[[servers]]
name = "not a label"
cmd = ["$PYTHON", "$PWD/server.py", "--pid-file", "$tmp/pid2"]
EOT
for level in warn silent; do
    rass --log-level $level "$tmp/bad.toml" </dev/null >"$tmp/out" 2>"$tmp/err"
    rc=$?
    [ $rc = 2 ] || { echo "FAIL: bad.toml rc $rc at $level"; cat "$tmp/err"; exit 1; }
    grep -qF "$tmp/bad.toml: servers[2]: 'name'" "$tmp/err" ||
        { echo "FAIL: message at $level:"; cat "$tmp/err"; exit 1; }
    [ -s "$tmp/out" ] && { echo "FAIL: stdout not empty"; exit 1; }
done
ls "$tmp"/pid* 2>/dev/null && { echo "FAIL: a child was started"; exit 1; }
echo "toml-preset-basic: ok"
