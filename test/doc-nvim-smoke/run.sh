#!/bin/bash
# The README's Neovim snippet, unmodified, starts one initialized
# rass-python client in headless Neovim, and rass logs no errors.
# Run under 'uv run' so the project's ty and ruff are on PATH; exits 77
# (skip) when nvim, ty or ruff is missing.
cd "$(dirname "$0")"
. ../env.sh
here=$PWD
for tool in nvim ty ruff; do
    command -v $tool >/dev/null || { echo "SKIP: no $tool on PATH"; exit 77; }
done
"$PYTHON" -c 'import rassumfrassum' 2>/dev/null ||
    { echo "SKIP: $PYTHON cannot import rassumfrassum"; exit 77; }

tmp=$(mk_tmp)
mkdir -p "$tmp/bin" "$tmp/proj/.git"
# The snippet's 'rass' must be this tree's, not an installed one
cat > "$tmp/bin/rass" <<EOS
#!/bin/sh
PYTHONPATH='$PYTHONPATH' exec '$PYTHON' -m rassumfrassum "\$@"
EOS
chmod +x "$tmp/bin/rass"

# The fenced block after the nvim-python marker, as-is
awk '/<!-- snippet: nvim-python /{m=1; next}
     m && /^```/{ if (in_) exit; in_=1; next }
     in_' ../../README.md > "$tmp/init.lua"
grep -q "vim.lsp.enable('rass-python')" "$tmp/init.lua" ||
    { echo "FAIL: snippet not found in README.md"; exit 1; }
printf 'def f(x: int) -> int:\n    return x\n' > "$tmp/proj/a.py"

# Every place nvim, rass, ty or ruff might write goes under $tmp
export XDG_STATE_HOME="$tmp/state" XDG_CONFIG_HOME="$tmp/config" \
    XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache" TMPDIR="$tmp"
export PATH="$tmp/bin:$PATH" RASS_SMOKE_OUT="$tmp/verdict" \
    RASS_SMOKE_MS=$(scaled_ms 15000)
(cd "$tmp/proj" &&
    timeout $(( $(scaled_ms 30000) / 1000 )) nvim --headless --clean \
        -u "$tmp/init.lua" -c "luafile $here/check.lua" a.py) \
    </dev/null >"$tmp/nvim.out" 2>&1

fail=0
verdict=$(cat "$tmp/verdict" 2>/dev/null)
if [ "$verdict" = "ok=true clients=1 initialized=true" ]; then
    echo "ok one initialized rass-python client"
else
    echo "FAIL: want 'ok=true clients=1 initialized=true', got '$verdict'"; fail=1
    cat "$tmp/nvim.out"
fi
log="$tmp/state/nvim/lsp.log"
# Neovim logs each stderr chunk of the server as [ERROR]
if grep -q '"stderr"' "$log" 2>/dev/null; then
    echo "FAIL: rass wrote to stderr at --log-level warn:"
    grep '"stderr"' "$log" | head -20; fail=1
else
    echo "ok no rass stderr in lsp.log"
fi
[ $fail = 0 ] && echo "doc-nvim-smoke: ok"
exit $fail
