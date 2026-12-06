#!/bin/bash
# The Neovim snippets, unmodified (README's quick start and
# doc/editors.md's full one), each start one initialized rass-python
# client in headless Neovim, and rass logs no errors.  The full
# snippet's RASS_LOG_FILE receives the event trace.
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
mkdir -p "$tmp/bin"
# The snippets' 'rass' must be this tree's, not an installed one
cat > "$tmp/bin/rass" <<EOS
#!/bin/sh
PYTHONPATH='$PYTHONPATH' exec '$PYTHON' -m rassumfrassum "\$@"
EOS
chmod +x "$tmp/bin/rass"
export PATH="$tmp/bin:$PATH" RASS_SMOKE_MS=$(scaled_ms 15000)

fail=0
# smoke NAME FILE: run the fenced block after FILE's NAME marker
smoke() {
    local name=$1 file=$2 d="$tmp/$1"
    mkdir -p "$d/proj/.git"
    awk -v m="<!-- snippet: $name " 'index($0, m) == 1 {m_=1; next}
         m_ && /^```/{ if (in_) exit; in_=1; next }
         in_' "$file" > "$d/init.lua"
    grep -q "vim.lsp.enable('rass-python')" "$d/init.lua" ||
        { echo "FAIL: snippet $name not found in $file"; fail=1; return; }
    printf 'def f(x: int) -> int:\n    return x\n' > "$d/proj/a.py"
    # Every place nvim, rass, ty or ruff might write goes under $d
    (cd "$d/proj" &&
        XDG_STATE_HOME="$d/state" XDG_CONFIG_HOME="$d/config" \
        XDG_DATA_HOME="$d/data" XDG_CACHE_HOME="$d/cache" TMPDIR="$d" \
        RASS_SMOKE_OUT="$d/verdict" \
        timeout $(( $(scaled_ms 30000) / 1000 )) nvim --headless --clean \
            -u "$d/init.lua" -c "luafile $here/check.lua" a.py) \
        </dev/null >"$d/nvim.out" 2>&1
    local verdict
    verdict=$(cat "$d/verdict" 2>/dev/null)
    if [ "$verdict" = "ok=true clients=1 initialized=true" ]; then
        echo "ok $name: one initialized rass-python client"
    else
        echo "FAIL: $name: want 'ok=true clients=1 initialized=true'," \
            "got '$verdict'"
        cat "$d/nvim.out"; fail=1
    fi
    local log="$d/state/nvim/lsp.log"
    # Neovim logs each stderr chunk of the server as [ERROR]
    if grep -q '"stderr"' "$log" 2>/dev/null; then
        echo "FAIL: $name: rass wrote to stderr at --log-level warn:"
        grep '"stderr"' "$log" | head -20; fail=1
    else
        echo "ok $name: no rass stderr in lsp.log"
    fi
}

smoke nvim-python ../../README.md
smoke nvim-full ../../doc/editors.md
# The full snippet's cmd_env sends the event trace to a file
if grep -q '"initialize"' "$tmp/nvim-full/state/nvim/rass.log" 2>/dev/null
then
    echo "ok nvim-full: RASS_LOG_FILE has the event trace"
else
    echo "FAIL: nvim-full: no event trace in \$XDG_STATE_HOME/nvim/rass.log"
    fail=1
fi
[ $fail = 0 ] && echo "doc-nvim-smoke: ok"
exit $fail
