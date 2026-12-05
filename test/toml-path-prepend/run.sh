#!/bin/bash
# [env] PATH.prepend: a server found only in the prepended dir launches;
# prepending a dir already on PATH leaves PATH unchanged.
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
# Hermetic PATH (with a trailing-slash twin rass must keep).  Use the real
# interpreter: shims such as mise's rewrite PATH for their children.
PYTHON=$("$PYTHON" -c 'import sys; print(sys.executable)')
export PYTHON PATH="/usr/bin:/bin:/tmp/dup:/tmp/dup/"
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
bin="$HOME/bin"
mkdir -p "$bin"
# The toy server, under a name that exists only in $bin
cat > "$bin/rass-prepend-toy" <<EOT
#!/bin/sh
exec "$PYTHON" "$PWD/server.py" "\$@"
EOT
chmod +x "$bin/rass-prepend-toy"
command -v rass-prepend-toy && { echo "FAIL: toy already on PATH"; exit 1; }

record_path() {  # the PATH the toy server saw
    "$PYTHON" -c 'import sys
from rassumfrassum.test2 import read_record
print([r for r in read_record(sys.argv[1]) if "env" in r][0]["env"]["PATH"])' "$1"
}

# 1. ~/bin is expanded and prepended; the server launches from it.
cat > "$tmp/p.toml" <<EOT
version = 1
[env]
PATH.prepend = ["~/bin"]
[[servers]]
cmd = ["rass-prepend-toy", "--report-env", "PATH", "--record", "$tmp/rec1"]
EOT
"$PYTHON" ../yoyo.py ./client.py --rass-- "$tmp/p.toml" || exit 1
got=$(record_path "$tmp/rec1")
[ "$got" = "$bin:$PATH" ] || { echo "FAIL: PATH"; diff <(tr : "\n" <<<"$got") <(tr : "\n" <<<"$bin:$PATH"); exit 1; }
echo "ok launched from the prepended dir"

# 2. Already on PATH: PATH is left exactly as it was.
cat > "$tmp/q.toml" <<EOT
version = 1
[env]
PATH.prepend = ["$bin"]
[[servers]]
cmd = ["rass-prepend-toy", "--report-env", "PATH", "--record", "$tmp/rec2"]
EOT
before="/usr/bin:$bin:$PATH"
PATH="$before" "$PYTHON" ../yoyo.py ./client.py --rass-- "$tmp/q.toml" || exit 1
got=$(record_path "$tmp/rec2")
[ "$got" = "$before" ] || { echo "FAIL: PATH changed: $got"; exit 1; }
echo "ok PATH unchanged for an entry already on it"
echo "toml-path-prepend: ok"
