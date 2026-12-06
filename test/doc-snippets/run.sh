#!/bin/bash
# Snippet checker: self-tests on a clean fixture and injected faults,
# then the real docs, which must pass.
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
check() { (cd "$tmp" && "$PYTHON" "$OLDPWD/check_snippets.py" "$@"); }

cat > "$tmp/clean.md" <<'EOT'
# Using rass

See [the protocol](#protocol-notes), [the eglot docs][eglot] and
[below](#kate-setup).  Servers such as [ty] work.

A marker inside a code block is an example, not a snippet:

```text
<!-- snippet: example lang=json -->
not a fence
```

## Protocol notes

<a name=kate-setup></a>
<!-- snippet: kate-basic lang=json kind=kate-settings tested=untested -->
```json
{"servers": {"python": {"command": ["rass", "python"],
  "path": ["/home/USER/.local/bin"], "url": "https://example.org"}}}
```

<!-- snippet: kate-27 lang=json kind=kate-settings tested=unverified -->
```json
{"servers": {"python": {"servers": {"rass": {"command": ["rass", "python"],
  "priority": 100}, "pylsp": {"disabled": true}}}}}
```

<!-- snippet: preset lang=toml tested=untested -->
```toml
version = 1
[[servers]]
cmd = ["ty", "server"]

[language-server.rass-python]
command = "rass"
args = ["--log-level", "warn", "python"]
```

<!-- snippet: shell lang=sh tested=untested -->
```sh
rass --log-level=warn --quiet-server tslint
rass check --client kate python a.py
python3 -m rassumfrassum -- ty server -- ruff server --bogus
```

<!-- snippet: mine lang=sh preset=user tested=untested -->
```sh
rass ~/presets/mine.py
```

Shell blocks need no marker:

```bash
rass python -- codebook-lsp serve
```

<!-- snippet: routes lang=python tested=untested -->
```python
routes = {'format': 'ruff', 'hover': 'primary'}
```

<!-- snippet: nvim lang=lua tested=untested -->
```lua
vim.lsp.config('rass', { cmd = { 'rass', 'python' } })
```

<!-- snippet: eglot lang=elisp tested=untested -->
```elisp
(add-to-list 'eglot-server-programs '(python-mode "rass" "python"))
```

[eglot]: https://github.com/joaotavora/eglot
[ty]: https://github.com/astral-sh/ty
EOT

fail=0
expect() {  # expect RC NAME FILE [GREP]
    out=$(check "$3"); rc=$?
    if [ "$rc" != "$1" ]; then
        echo "FAIL: $2: rc=$rc, want $1"; echo "$out"; fail=1
    elif [ -n "$4" ] && ! grep -q -- "$4" <<<"$out"; then
        echo "FAIL: $2: no '$4' in output"; echo "$out"; fail=1
    else
        echo "ok $2"
    fi
}
inject() {  # inject NAME SED-EXPR: a copy of clean.md with one fault
    sed "$2" "$tmp/clean.md" > "$tmp/$1.md"
}

expect 0 "clean fixture passes" clean.md
inject badjson 's/"rass", "python"\]/"rass", "python",]/'
expect 1 "broken JSON fails" badjson.md "invalid JSON"
inject dangling 's/#protocol-notes/#protocol-note/'
expect 1 "dangling anchor fails" dangling.md "dangling anchor #protocol-note"
inject unused 's/the eglot docs\]\[eglot\]/the eglot docs/'
expect 1 "unused reference fails" unused.md "unused reference \[eglot\]"
# An inline link whose text is a label is not a use of that definition
inject inline 's|\[the eglot docs\]\[eglot\]|[eglot](https://example.org)|'
expect 1 "inline link is not a reference use" inline.md "unused reference \[eglot\]"
inject undefined 's/the eglot docs\]\[eglot\]/the eglot docs][eglott]/'
expect 1 "undefined reference fails" undefined.md "undefined reference \[eglott\]"
inject comment 's|"command"|"//": 1, "command"|'
expect 1 "kate-settings // fails" comment.md 'contains "//"'
inject home 's|/home/USER|/home/alice|'
expect 1 "/home/<name> fails" home.md "/home/alice"
inject shape 's|\["rass", "python"\]|"rass python"|'
expect 1 "string command fails" shape.md "not a list of strings"
inject k27 's|"rass": {"command": \["rass", "python"\],|"rass": {"cmd": [],|'
expect 1 "Kate 27 server without command fails" k27.md "servers.python.servers.rass.command"
inject k27off 's|"pylsp": {"disabled": true}|"pylsp": {"disabled": false}|'
expect 1 "Kate 27 enabled entry needs a command" k27off.md "servers.python.servers.pylsp.command"
inject orphan 's/^```json$/text/'
expect 1 "orphan marker fails" orphan.md "orphan snippet marker"
inject stale 's/Using rass/Using rass (see presets.py)/'
expect 1 "forbidden string fails" stale.md 'presets\\.py'
if "$PYTHON" -c 'import tomllib' 2>/dev/null; then
    inject badtoml 's/^version = 1$/version = /'
    expect 1 "broken TOML fails" badtoml.md "invalid TOML"
fi
if command -v luac >/dev/null; then
    inject badlua "s/'python' } })/'python' }/"
    expect 1 "broken Lua fails" badlua.md "invalid Lua"
fi
if command -v emacs >/dev/null; then
    inject badel "s/\"python\"))/\"python\")/"
    expect 1 "unbalanced elisp fails" badel.md "unbalanced elisp"
else
    expect 0 "missing emacs skips and reports" clean.md "skip: emacs not found"
fi

# argv lint: each argv source, unknown flags, bad choices, presets
inject flagsh 's/^rass --log-level=warn/rass --log-levle=warn/'
expect 1 "unknown flag in a shell line fails" flagsh.md "unknown flag --log-levle"
inject flagel 's/"rass" "python"/"rass" "--log-levle" "info" "python"/'
expect 1 "unknown flag in elisp fails" flagel.md "unknown flag --log-levle"
inject presetlua "s/'rass', 'python'/'rass', 'ts'/"
expect 1 "unbundled preset in Lua fails" presetlua.md "preset 'ts' is not bundled"
inject presetjson 's/"command": \["rass", "python"\],/"command": ["rass", "ts"],/'
expect 1 "unbundled preset in Kate JSON fails" presetjson.md "preset 'ts' is not bundled"
if "$PYTHON" -c 'import tomllib' 2>/dev/null; then
    inject choice 's/"--log-level", "warn", "python"\]/"--log-level", "loud", "python"]/'
    expect 1 "bad --log-level value in Helix TOML fails" choice.md "'loud' is not one of"
fi
inject checkflag 's/check --client kate/check --clinet kate/'
expect 1 "unknown 'rass check' flag fails" checkflag.md "unknown flag --clinet"
inject checkpreset 's/check --client kate python/check --client kate ts/'
expect 1 "unbundled preset after 'rass check' fails" checkpreset.md "preset 'ts' is not bundled"
inject unmarked 's/ lang=sh preset=user / lang=sh /'
expect 1 "user preset without preset=user fails" unmarked.md "preset '~/presets/mine.py' is not bundled"
inject bare 's/^rass python -- codebook/rass pyhton -- codebook/'
expect 1 "unmarked bash block is linted" bare.md "preset 'pyhton' is not bundled"
inject modflag 's/rassumfrassum -- ty server/rassumfrassum --bogus -- ty server/'
expect 1 "python3 -m rassumfrassum is linted" modflag.md "unknown flag --bogus"
inject init 's/^rass check --client kate python a.py/rass __init__/'
expect 1 "__init__ is not a preset" init.md "preset '__init__' is not bundled"
inject fullpath 's|"command": \["rass", "python"\],|"command": ["/home/USER/.local/bin/rass", "ts"],|'
expect 1 "rass by full path is linted" fullpath.md "preset 'ts' is not bundled"
expect 0 "missing-flag report does not fail" clean.md "undocumented flag --delay-ms"
if grep -q "undocumented flag --help" <<<"$out"; then
    echo "FAIL: --help reported as undocumented"; fail=1
fi

inject badpy "s/routes = {'format': 'ruff', 'hover': 'primary'}/routes = {'format': 'ruff',/"
expect 1 "invalid Python fails" badpy.md "invalid Python: line 1"

inject choicesh 's/--log-level=warn --quiet-server/--log-level=loud --quiet-server/'
expect 1 "bad --log-level= value in a shell line fails" choicesh.md "'loud' is not one of"

# The real docs must be clean.
if out=$("$PYTHON" check_snippets.py); then
    echo "ok README.md and doc/editors.md"
else
    echo "FAIL: real docs:"; echo "$out"; fail=1
fi
[ $fail = 0 ] && echo "doc-snippets: ok"
exit $fail
