#!/bin/bash
# SC 9: a Kate-shaped .toml launches the same argv and PATH head as its .py
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
# The real interpreter: shims such as mise's rewrite PATH for children.
PYTHON=$("$PYTHON" -c 'import sys; print(sys.executable)')
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
bin="$HOME/mason/bin"
mkdir -p "$bin" "$XDG_CONFIG_HOME/rassumfrassum"
for exe in pyrefly ruff; do  # toy servers, only in the prepended dir
    cat > "$bin/$exe" <<EOT
#!/bin/sh
case "\$1" in lsp|server) shift;; esac
exec "$PYTHON" "$PWD/server.py" "\$@"
EOT
    chmod +x "$bin/$exe"
done
cfg="$XDG_CONFIG_HOME/rassumfrassum"
for kind in py toml; do  # each alone in the config dir in turn
    mv "$cfg"/kate-python-shaped.* "$tmp/" 2>/dev/null
    cp "kate-python-shaped.$kind" "$cfg/"
    export RASS_KATE_SHAPED_REC="$tmp/rec-$kind"
    "$PYTHON" -m rassumfrassum check --json kate-python-shaped \
        > "$tmp/$kind.json" || { echo "FAIL: check $kind"; cat "$tmp/$kind.json"; exit 1; }
    grep -q "\"path\": \"$cfg/kate-python-shaped.$kind\"" "$tmp/$kind.json" ||
        { echo "FAIL: $kind not resolved from $cfg"; exit 1; }
done
"$PYTHON" compare.py "$tmp/py.json" "$tmp/toml.json" \
    "$tmp/rec-py" "$tmp/rec-toml" "$bin"
