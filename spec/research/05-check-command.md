# 05 — `rass check`: a built-in diagnostic command

Status: research (no implementation). Date: 2026-12-04.
Code refs are to `src/rassumfrassum/*` at the current checkout. External refs are to
Kate v26.08.3 (`addons/lspclient/`), eglot.el 1.26, lsp-mode.el (master),
Neovim `runtime/lua/vim/lsp/health.lua`, Helix `helix-term/src/health.rs`, and lsp-devtools/pytest-lsp.

---

## 1. Motivation

When rass "doesn't work" today, the only evidence the user has is what the editor shows, which
is usually nothing. Kate shows a server as running and nothing else. Eglot shows
"Reconnecting" or a timeout. The tools available are `--log-level event` plus reading
JSON-RPC by hand, or the ad-hoc `spec/research/lspprobe.py` prototype. That prototype hard-codes
a PATH, emulates only Kate, and has no per-server attribution.

Many of rass's failure modes can't be seen from the client side, because rass merges
N servers into one:

- `serverInfo` gets merged with `+` and `,` (`frassum.py:771-824`). If no server sends one, it disappears, and nothing says which server is which.
- Forwarded `window/logMessage` lose the server they came from (`frassum.py:514`). The same happens to server→client requests (`rassum.py:619-632`).
- Routing is code, not data (`frassum.py:110-234`). Only reading the source tells you that hover goes to the primary server only.
- A missing binary aborts the whole multiplexer with `Fatal error: [Errno 2] No such file or directory` (`main.py:170-172`). The message doesn't name the binary or the PATH that was searched.

### Concrete issues `rass check` would have caught or shortened

| Issue / incident | What happened | What `check` would have shown |
|---|---|---|
| upstream #3 (timeouts) | Stale pipx install. Owner asked "what does bare `rass python` show". | rass version and install path in the header; per-server init time and timeout. |
| upstream #42 (eslint init) | Mason names the binary `vscode-eslint-language-server`; the settings needed an `experimental` key. | `which` result per candidate; the `workspace/configuration` sections asked (`''` for ESLint) and the answer sent. |
| upstream #16 (tailwind) | Tailwind asks `workspace/configuration` and crashes on `[null]`. | "Config sections requested: tailwindCSS, editor → answered null" plus the server's error logMessage, attributed. |
| upstream #48 (Nix) | rass's wrapper prepends a bare python to PATH, so child servers see the wrong interpreter. | "PATH used" for each child, and the resolved interpreter for shebang scripts. |
| upstream #12 (eslint errors not reported) | No diagnostics from ESLint. | Diagnostics per server with timing; ESLint's logMessage ("No ESLint configuration found"). |
| upstream #24 (nixd+nil "Reconnecting") | Owner had to ask for logs. | Startup outcome per server, stderr tail, and the exit code of a dead server. |
| upstream #60 (initialize without `textDocument` gave a KeyError) | rass crashed on a minimal client. | `--client generic-minimal` emulation would have reproduced it. |
| upstream #66 (tsgo rejects null `previousResultId`) | Pull-diagnostic params shape. | A sample pull `textDocument/diagnostic` request with an error reply attributed to tsgo. |
| upstream #9 (ruff format timeout) | Formatting routed to a slow or wrong server. | Routing table says "formatting → first capable server: X", plus timing for the dry-run. |
| upstream #1 (completion went to one server) | Routing. | Routing table. |
| Local: Kate + `kate-css` | Under the desktop (systemd) PATH, `vscode-css-language-server` is found, but its `#!/usr/bin/env node` shebang fails with `env: 'node': No such file or directory`. rass then dies with "Server … died unexpectedly" and "Fatal error". | "interpreter: node → NOT FOUND on PATH" before anything is started. |
| Local: `kate-css` without settings | css server answered `null` config and logged `Cannot read properties of null (reading 'validProperties')` as `window/logMessage` type 1. Zero diagnostics, and Kate showed nothing. | Error-level logMessage attributed to `vscode-css-language-server`, with a hint that its config answer was null. |
| Local: hover in `kate-css`/`kate-ts` | Default `LspLogic` sends hover to the primary only. The user had to write `_mason.hover_to_all`. | Routing table row `textDocument/hover → primary (css)` and "capable but not asked: tailwindcss". |
| Local: Python | `ruff`/`pyrefly` are not on the systemd PATH, only via Mason, which the preset prepends at import time. | PATH shown *after* preset import, with a diff against the inherited PATH. |

Side findings made while researching (not part of `check`, recorded for the spec):

- `frassum.py:552` compares against `'textDocument/diagnostics'`, which is a typo for `textDocument/diagnostic`.
- In `main.py:105`, `--stream-diagnostics` defaults to `False`, but the help and README say it is enabled by default.
- A missing preset raises a raw `FileNotFoundError` traceback (`preset.py:37-68`).
- In the local `kate-python` run, ruff logged "client exited without proper shutdown sequence" even though the driver sent `shutdown` then `exit` through rass. Either exit forwarding or the timing deserves a look.

---

## 2. Prior art

| Tool | What it does | Starts servers? | Lessons for rass |
|---|---|---|---|
| **Neovim `:checkhealth vim.lsp`** (`runtime/lua/vim/lsp/health.lua`) | `check_active_clients` prints the version or `? (no serverInfo.version response)`, root dir, cmd and settings. `check_enabled_configs` prints `'%s' is not executable` via `vim.fn.executable`. It also checks position encodings, file watchers and log size. | No. It reports already-running clients and statically checks configs. | Use the OK/WARN/ERROR line format. Say explicitly when serverInfo is missing. Check executables statically *before* starting. |
| **Helix `hx --health [lang]`** (`health.rs`, `probe_protocols` around 382-407) | Per language: `which(cmd)` gives ✓ plus the path, or `'cmd' not found in $PATH`. It respects workspace trust. | No, only `which`. | A fast static mode is valuable on its own. A summary table per language is easy to scan. Exit non-zero for CI. |
| **lsp-mode `lsp-doctor`** (line ~10144) | Checks only Emacs performance settings (native JSON, GC, read-process-output-max). | No. | The name is popular but the content is mostly irrelevant here. |
| **lsp-mode `lsp-describe-session`** (~9611) | Tree of workspaces → servers → capabilities. | Uses the live session. | The per-server capability tree is the part people actually use. Copy it. |
| **lsp-mode `lsp-log-io` / Eglot `eglot-events-buffer`** (eglot.el:1701) | Full JSON-RPC IO log. | Live session. | Offer `--trace FILE` to dump the raw exchange; don't put it inline. |
| **lsp-devtools** (`agent`, `record`, `inspect`, `client`) | A proxy agent records traffic; there is a TUI inspector and a TUI client. | `client` does. | Capture format and the TUI are out of scope, but the agent model is close to "subprocess plus parse". |
| **pytest-lsp** | Ships recorded client capabilities as `{clientInfo, capabilities}` JSON (`emacs_v29.1.json` for Eglot, `neovim_v0.6.1..v0.11.0`, `vscode_v1.65.2`). `checks.py` validates server results against client caps. | Yes. | Reuse the snapshot format for `--client FILE`. Its server-vs-client-caps checks (e.g. snippet completion items sent to a client without snippetSupport) are a good V2 lint. |
| **Kate LSP Client output tab** | Shows server stderr and `window/logMessage`. The binary-missing message is "Failed to find server binary … Please check your PATH" (`lspclientservermanager.cpp:878-910`). | Live. | Kate's message is good, but rass hides the inner binaries from Kate, so rass has to say it itself. |

Summary: every editor has either a static `which` check (nvim, Helix) or a live session dump
(lsp-mode, Eglot, Kate). None of them does a synthetic end-to-end session with an emulated
client, so this is where `rass check` can add something. It has to, because the inner servers
are invisible to the editor.

---

## 3. Proposed CLI & output

### 3.1 Invocation

```
rass check [options] <preset>            [file ...]
rass check [options] -- cmd1 args -- cmd2 args   [--files file ...]
```

Positional dispatch: `main.py:70-131` has no subcommands today and the first positional is the
preset. Proposal: if `argv[1] == "check"`, dispatch to `rassumfrassum.check.main(argv[2:])`
before the existing argparse runs. This leaves the existing CLI untouched. A preset literally
named `check` stays reachable as `rass ./check.py`, because a `/` means a path (`preset.py:37-68`),
or as `rass -- …`. Document the shadowing. An alternative that avoids it is a separate entry
point, `rass-check`, which could be offered as well.

Options:

| Option | Default | Meaning |
|---|---|---|
| `--root DIR` | cwd | Workspace root: rootUri, workspaceFolders, and the cwd of the children. |
| `--client {generic,kate,eglot,lsp-mode,minimal}` or `--client FILE.json` | `generic` | Initialize params and server→client behaviour (see §5). |
| `--settings FILE.json` | none | Answers for `workspace/configuration` and the payload for `didChangeConfiguration`. Accepts Kate's `lspclient/settings.json` (picks `servers.<lang>.settings`, see `--settings-key`) or a plain object. |
| `--settings-key LANG` | inferred from the first file's extension | Which Kate `servers.<lang>` block to use. |
| `--path PATHSTR` | inherited | Replace PATH for the check (applied before preset import). |
| `--env-from-pid PID` | — | Copy the environment from `/proc/PID/environ`, e.g. a running Kate. Linux only. |
| `--env-from-systemd` | — | Use `systemctl --user show-environment`, i.e. what a desktop-launched editor gets. |
| `--static` | off | Don't start anything: resolve binaries and interpreters, print the static routing table, exit. |
| `--timeout-ms N` | 20000 (same as `--initialize-timeout-ms`, `main.py:93`) | Per-server initialize deadline. |
| `--settle-ms N` | 3000 | How long to wait for push diagnostics after didOpen. |
| `--requests LIST` | `diagnostics,hover,completion,definition,documentSymbol,formatting` | Which sample requests to run per file. |
| `--position L:C` | heuristic (first identifier) | Position used for hover, completion and definition. |
| `--json` | off | Machine output on stdout. Human output goes to stderr or is suppressed. |
| `--trace FILE` | — | Write the full JSON-RPC exchange (client↔rass and rass↔server) as JSONL. |
| `--strict` | off | Treat warnings as failures (exit 1). |
| `--logic-class`, `--stream-diagnostics`, `--drop-tardy`, `--delay-ms` | as in `main.py` | Passed through so the check uses exactly the configuration it is checking. |

### 3.2 Human output (mock, based on the real `kate-ts` and `kate-css` runs)

```
rass check — rassumfrassum 0.x.y (/home/u/.local/share/pipx/venvs/rassumfrassum/…)  python 3.13.1
preset   kate-ts  (/home/u/.config/rassumfrassum/kate-ts.py)
logic    _mason.HoverAll_TypeScriptLogic  (base: rassumfrassum.presets.tslint.TypeScriptLogic)
root     /tmp/proj-ts            client: kate (26.08)          settings: ~/.config/kate/lspclient/settings.json [typescript]
env      systemd user session    PATH changed by preset import: +/home/u/.local/share/nvim/mason/bin

SERVERS
  #  name                          executable                                            interp            init    result
  0  vtsls 0.3.0                   ~/.local/share/nvim/mason/bin/vtsls                   node (linuxbrew)  251 ms  ok
  1  vscode-eslint-language-server ~/.local/share/nvim/mason/bin/vscode-eslint-language… node (linuxbrew)  240 ms  ok   (no serverInfo)
  2  tailwindcss-language-server   ~/.local/share/nvim/mason/bin/tailwindcss-language-… node (linuxbrew)  233 ms  ok   (no serverInfo)

CAPABILITIES            vtsls  eslint  tailwind   → merged
  hover                   ✓      ·       ✓          ✓
  completion (trig)       ✓ .”'  ·       ✓ "':-     ✓
  definition              ✓      ·       ·          ✓
  documentSymbol          ✓      ·       ·          ✓
  formatting              ✓      ✓       ·          ✓
  codeAction              ✓      ✓       ✓          ✓
  diagnostic (pull)       ·      ✓       ·          ✓
  executeCommand          12     4       0          16
  positionEncoding        utf-16 utf-16  utf-16     utf-16

ROUTING (static; logic = HoverAll_TypeScriptLogic)
  textDocument/hover          → vtsls, tailwind        (all capable)       [customised by preset]
  textDocument/completion     → vtsls, tailwind        (all capable; filtered by triggerCharacter)
  textDocument/definition     → vtsls                  (all capable)
  textDocument/formatting     → vtsls                  (first capable)     ! eslint also capable, not asked
  textDocument/documentSymbol → vtsls                  (first capable)
  textDocument/codeAction     → vtsls, eslint, tailwind
  workspace/executeCommand    → by command owner       (conditional)
  textDocument/diagnostic     → eslint                 (conditional: needs open doc)
  <anything else>             → vtsls                  (primary)

WORKSPACE/CONFIGURATION asked
  eslint    section ''           → answered: whole settings object (Kate semantics)
  tailwind  section editor       → null
  tailwind  section tailwindCSS  → {…3 keys}

FILES  index.ts
  diagnostics   vtsls 2 @ 2.2 s · eslint 0 · tailwind —
  hover         vtsls {} 18 ms · tailwind null 9 ms
  completion    vtsls 41 items 63 ms · tailwind null 5 ms
  definition    vtsls 1 loc 22 ms
  documentSymbol vtsls 3 sym 15 ms
  formatting    vtsls 0 edits 30 ms (dry-run, not applied)

LOG (errors & warnings, attributed)
  tailwind  warn   No matching project for document /tmp/proj-ts/index.ts
  tailwind  warn   Your LSP client does not support watching files …

STDERR tail (last 5 lines per server)  — none

RESULT  OK, 2 warnings      (exit 0; --strict → 1)
```

Rules for symbols:

- `✓` means the capability is present and `·` means it is absent.
- A trailing `!` marks something worth a hint: a capable server that the routing doesn't ask, or an error-level log line.
- Colour is used only when stdout is a TTY.
- `NO_COLOR` is honoured.

### 3.3 JSON output (`--json`)

A single object is printed at the end. The schema is versioned:

```jsonc
{
  "schema": "rass-check/1",
  "rass": {"version": "x.y.z", "executable": "…", "python": "3.13.1"},
  "preset": {"name": "kate-ts", "path": "…", "logic_class": "_mason.HoverAll_TypeScriptLogic",
             "logic_mro": ["HoverAll_TypeScriptLogic", "TypeScriptLogic", "LspLogic"]},
  "client": {"name": "kate", "source": "builtin|file", "clientInfo": null},
  "root": "/tmp/proj-ts",
  "env": {"source": "inherit|path|pid:1234|systemd",
          "path_before_preset": ["…"], "path_after_preset": ["…"], "path_added_by_preset": ["…"]},
  "servers": [{
    "index": 0, "name": "vtsls", "argv": ["vtsls", "--stdio"],
    "resolved": "/…/vtsls",
    "interpreter": {"shebang": "/usr/bin/env node", "resolved": "/home/linuxbrew/.linuxbrew/bin/node", "found": true},
    "status": "ok|missing|interp-missing|crashed|timeout|init-error|not-started",
    "init_ms": 251,
    "error": null,                       // JSON-RPC error object or exception text
    "exit_code": null,                   // set if the process died
    "server_info": {"name": "vtsls", "version": "0.3.0"},
    "capabilities": { /* raw ServerCapabilities */ },
    "capability_summary": {"hover": true, "completion": {"triggerCharacters": ["."]}, "…": "…"},
    "config_sections": [{"section": "editor", "scopeUri": null, "answer_kind": "null|object|scalar", "answer_keys": []}],
    "server_requests": [{"method": "client/registerCapability", "count": 1, "answered": "null"}],
    "log": [{"type": 1, "message": "…", "t_ms": 1880}],
    "stderr_tail": ["…"]
  }],
  "merged": {"server_info": {"name": "…", "version": "…"}, "capabilities": {}},
  "routing": [{"method": "textDocument/hover", "targets": ["vtsls", "tailwindcss-language-server"],
               "rule": "all-capable|first-capable|primary|by-command|conditional|none",
               "conditional": false, "capable_not_targeted": [], "source": "static"}],
  "files": [{"path": "index.ts", "languageId": "typescript",
             "diagnostics": [{"server": "vtsls", "count": 2, "first_ms": 2200, "mode": "push|pull|stream"}],
             "requests": [{"method": "textDocument/hover", "responses":
                 [{"server": "vtsls", "ms": 18, "kind": "result|null|error|timeout", "summary": "…"}],
               "merged_ms": 21}]}],
  "findings": [{"level": "error|warn|info", "code": "SERVER_BINARY_MISSING", "server": "…", "message": "…", "hint": "…"}],
  "exit_code": 0
}
```

`findings[].code` is a stable vocabulary that CI and docs can grep for:

- `PRESET_NOT_FOUND`
- `SERVER_BINARY_MISSING`
- `INTERPRETER_MISSING`
- `SERVER_CRASHED`
- `INIT_TIMEOUT`
- `INIT_ERROR`
- `NO_SERVER_INFO` (info)
- `CONFIG_ANSWERED_NULL` (warn)
- `SERVER_LOG_ERROR` (warn)
- `CAPABLE_NOT_ROUTED` (info)
- `NO_ROUTE` (warn)
- `REQUEST_ERROR`
- `REQUEST_TIMEOUT`
- `NO_DIAGNOSTICS` (info)
- `POSITION_ENCODING_MISMATCH` (warn)
- `PRESET_IMPORT_SIDE_EFFECT` (info, e.g. PATH changed)

### 3.4 Exit codes

| Code | Meaning |
|---|---|
| 0 | All servers initialized and no findings at error level (warnings allowed unless `--strict`). |
| 1 | At least one error finding: a server is missing, crashed, timed out or errored at init, or a requested sample request errored. With `--strict`, any warning also counts. |
| 2 | Usage error: bad arguments, preset not found, unreadable settings file. Same convention as argparse. |
| 3 | Internal error in check itself (traceback printed). This keeps it distinct from "your setup is broken". |

Don't use 77: the test harness uses it for "skip" (`test/run-all.sh`), and reusing it could confuse wrappers.

---

## 4. Architecture options & recommendation

### 4.1 What the real pipeline looks like (and where it resists reuse)

- `main.py:146-155` loads the preset. Line 153-154 turns the logic class into the string `f"{module}.{name}"`, which `rassum.py:142-153` re-imports. This is why `_mason.hover_to_all` has to publish the class into `globals()`. check must go through the same path, otherwise it can disagree with real runs.
- `rassum.py:105-124` `launch_server` calls `create_subprocess_exec(*cmd, stdin/stdout/stderr=PIPE)` with **no `env` and no `cwd`**. Children inherit `os.environ` (after the preset's import-time mutations) and the process cwd.
- `rassum.py:88-102` `forward_server_stderr` writes `[name] line` through `util.log` to `sys.stderr`. Nothing is retained.
- `rassum.py:192-193`: the client streams are hard-wired to `create_stdin_reader()` / `create_stdout_writer()`.
- `rassum.py:586-589` and `717-719`: a dead server raises `RuntimeError`, and then `sys.exit(1)` runs *inside* `run_multiplexer`. That would kill any in-process host.
- `rassum.py:416` `logic.on_client_request` returns targets. `rassum.py:459-467` produces the `-32601 "[rass] no servers to handle"` reply.
- `rassum.py:667-673` calls `logic.on_server_response` **per server, before aggregation**. This is the natural hook for per-server timing and payloads.
- `rassum.py:692` calls `logic.on_server_notification(method, params, proc.server)`, which is per server. Attribution is lost only afterwards, at `frassum.py:514`.
- Server→client requests are remapped at `rassum.py:619-632`. `logic.on_server_request` (`frassum.py:415-442`) does see the server.

So **every attribution point already passes through `LspLogic` hooks with the `Server` object**.
That is the key enabler for the in-process option.

### 4.2 Options

**A. Subprocess black box.** check spawns `rass <preset>` (or `python -m rassumfrassum`) with a
chosen env and cwd, and acts as the client over pipes. This is what `/tmp/…/drive.py` and
`spec/research/lspprobe.py` do.

- Pros: zero refactor, and it tests exactly what the editor runs, including the `rass` launcher, a pipx or Nix wrapper, and issue #48-style PATH pollution.
- Cons:
  - Everything per server is lost: serverInfo (merged), caps (merged), logMessage source, config-request source, and per-server timings.
  - Recovering them means parsing `--log-level event` stderr, a format that isn't an API.
  - A missing binary produces only `Fatal error: [Errno 2]` with no name.
  - A crash of server N kills the whole run, so you never learn about server N+1.

**B. In-process with a fake client over pipes.** check imports rassum and runs
`run_multiplexer(...)` in its own event loop. The client side is an `asyncio` stream pair
(`os.pipe()` + `connect_read_pipe`, or an in-memory `StreamReader` fed by a transport). The
logic class is a dynamically created **recording subclass** of the preset's class.

- Pros: full attribution through the existing hooks; real routing, merging and timeouts; it reuses `test2.LspTestEndpoint` (request/notify/respond/read_*/initialize/byebye) as the mini-client.
- Cons: needs small refactors in `rassum.py` (below). It doesn't exercise the installed launcher, but the header can report `sys.executable` and the `rass` path.

**C. Pure introspection of `LspLogic`.** No processes. Build fake `Server`s with synthetic or
recorded caps and call `on_client_request` per method.

- Pros: instant, safe, works offline.
- Cons: only gives routing. Caps must be invented or replayed from a cache.

Prototype result (`/tmp/rass-check-exp/scripts/routing_probe.py`): with default `LspLogic`,
kate-css's `HoverAll_LspLogic` and kate-ts's `HoverAll_TypeScriptLogic`, calling
`on_client_request` on a fresh instance changed **no** state (`vars(logic)` diffed before and
after) for every probed method except the ones listed in 4.4.

### 4.3 Recommendation

**B as the primary mode, C as the routing section (and as `--static`), and A as a fallback
(`--black-box`) and as the test oracle.**

Minimal refactors needed in `src/`, to be done later, not in this research:

1. **Injectable client streams.** `run_multiplexer(..., client_reader=None, client_writer=None)`. Default to `create_stdin_reader()` / `create_stdout_writer()` (`rassum.py:192-193`).
2. **No `sys.exit` inside the library.** Replace `sys.exit(1)` at `rassum.py:719` with `raise MultiplexerError(...)`, and have `main.py:167-172` map it to exit 1. Better still for check: a dead server marks `proc.dead = True` and the multiplexer keeps going with the others when `opts.keep_going` is set. (Is this also useful for normal runs? Open question.)
3. **`env` and `cwd` on `launch_server`** (`rassum.py:105-124`), passed through to `create_subprocess_exec`. check passes the simulated env and `--root`. Normal runs keep inheriting.
4. **Launch failures are per server.** Wrap `create_subprocess_exec` so that `FileNotFoundError` or `PermissionError` becomes a structured `ServerLaunchError(name, argv, path)` instead of the generic fatal error. This also improves the normal-mode message (issue #3 and the "Fatal error: [Errno 2]" case).
5. **Stderr hook.** `forward_server_stderr` (`rassum.py:88-102`) calls an optional `on_stderr(proc, line)` (or `logic.on_server_stderr`) so check can keep a ring buffer per server.
6. **Timing.** Either `rassum` stamps the send time per (server, id) and passes elapsed ms to `on_server_response`, or the recording subclass stamps it in `on_client_request` and `on_server_response`. The second needs no core change, but the per-server send happens in `process_request` (`frassum.py:729-769`), which is close enough.

The recording subclass (lives in `check.py`, created with `type()` at runtime):

| Hook | Records |
|---|---|
| `on_client_request` (`frassum.py:110`) | The target list per method and id, i.e. the *dynamic* routing table, observed for real. |
| `on_server_response` (`frassum.py:516`) | Per-server payload, error and timing. At `initialize` it records raw caps and serverInfo **before** `server.name` is overwritten (`frassum.py:576-578`). |
| `on_server_notification` (`frassum.py:444`) | logMessage, showMessage and publishDiagnostics, attributed to `server`. |
| `on_server_request` (`frassum.py:415`) | `workspace/configuration` sections and other server→client requests, attributed. |
| `process_responses` (`frassum.py:612`) | Merged result and aggregation time; whether the aggregation timeout fired (`get_aggregation_timeout_ms`, `frassum.py:600-610`). |

Because it subclasses the preset's *actual* class (resolved exactly as `main.py:153` and
`rassum.py:142-153` do), preset overrides such as `Vue3Logic` or `TypeScriptLogic` still run.

### 4.4 Computing the routing table without side effects

Algorithm (mode C, also used in mode B for the "static" section):

1. After the real initialize has finished (mode B), or with cached or synthetic caps (`--static`), take the list of `Server(name, caps)`.
2. For each method in a fixed probe list, create a **throwaway** logic instance. Its callbacks are no-op async functions, and it gets `argparse.Namespace(stream_diagnostics=…, drop_tardy=…, initialize_timeout_ms=…)` as in `/tmp/rass-check-exp/scripts/routing_probe.py`. Give it a deep copy of the servers.
3. Call `await logic.on_client_request(method, deepcopy(params), servers)` with representative params (a `textDocument.uri` under root, a position, `context.triggerCharacter` variants for completion).
4. Diff `vars(logic)` before and after. If it changed, tag the row `stateful`.

Probe list:

- hover
- completion, run twice (no trigger, and each trigger character)
- signatureHelp
- definition, typeDefinition, implementation, declaration
- references
- documentHighlight
- documentSymbol
- formatting, rangeFormatting
- rename
- codeAction
- inlayHint
- semanticTokens/full
- workspace/symbol
- executeCommand, once per known command
- textDocument/diagnostic
- `completionItem/resolve` and `codeAction/resolve` (stash dependent)
- a sentinel `x/unknownMethod`, which shows the default rule

Exclusions and special cases:

- **`initialize`**: never probed. It mutates params, forces `positionEncodings` (`frassum.py:142-160`), and can flip `opts.stream_diagnostics = True` (`frassum.py:147`). vue's version runs subprocesses (`node`, `npm`, `vue-language-server --version`).
- **`shutdown`**: goes to all by definition (`frassum.py:163-164`). Print it as a constant row.
- **`textDocument/diagnostic`**: returns `[]` without a tracked document (`frassum.py:212-231`). With one, it mutates `inflight_pulls` and can publish. Mark it `conditional`. In mode B, report the targets actually observed from the sample request.
- **`workspace/executeCommand`**: depends on `commands_map`, which is filled at initialize (`frassum.py:588-593`). Show it as "by command owner" plus a per-command list from the recorded caps.
- **Resolve requests**: depend on the stash (`frassum.py:125-139`). Show them as "back to the originating server".
- **Classifying the rule**: compare the targets with the capable set and the primary to label the rule `all-capable`, `first-capable`, `primary`, `subset` or `none`. Add `capable_not_targeted` so the hover-to-primary surprise is visible.
- **Detecting preset overrides**: label a row "customised by preset" when `type(logic).on_client_request is not LspLogic.on_client_request` *and* the targets differ from what a plain `LspLogic` gives with the same caps. Running both is cheap.

Once #3 (declarative routes) lands, the table should come from the route data where possible,
and the probing should be kept only for Python overrides. See §7.

---

## 5. Client emulation

Clients differ in ways that change rass's behaviour, not just the servers':

| Aspect | Kate 26.08 (`lspclientserver.cpp:1780-1875`) | Eglot 1.26 (`eglot-client-capabilities`, ~1014-1122) | lsp-mode (`lsp--client-capabilities`, 3894+) | `generic` (proposed) |
|---|---|---|---|---|
| clientInfo | none | `{"name":"Eglot", version}` (1860) | `{"name":"emacs", version}` | `{"name":"rass-check"}` |
| `general.positionEncodings` | **absent** | `["utf-32","utf-8","utf-16"]` | present | `["utf-16"]` |
| pull diagnostics (`textDocument.diagnostic`) | **absent** | present | present | present |
| `$streamingDiagnostics` | absent | **present**, so rass switches to streaming mode (`frassum.py:146-147`) | absent | absent |
| `workspace.configuration` | true | true | true | true |
| `workspaceFolders` | only with `useWorkspace`; sends `workspaceFolders: []` | true | true | true |
| `didChangeWatchedFiles` | **absent** (tailwind complains) | dynamicRegistration true | dynamicRegistration true | false |
| snippetSupport | from config | only if yasnippet is installed | true | false |
| hover contentFormat | `[markdown, plaintext]` | `eglot--accepted-formats` (668): markdown only if `gfm-view-mode` is available | markdown | markdown |
| `processId` | omitted when sandboxed | own pid | own pid | own pid |
| didChangeConfiguration after init | yes, with `settings` (`lspclientservermanager.cpp:576-588`) | yes (`eglot-workspace-configuration`) | yes | if `--settings` is given |
| **`workspace/configuration` semantics** | `''` → whole settings object; dotted path walked; missing part → null (`onConfiguration`, 1346-1370) | top-level exact match only; `''` → nil (3190-3205) | `''` → whole default config; dotted path walked (7248+) | Kate semantics |
| Unknown server→client request | MethodNotFound error (`lspclientserver.cpp:~2314`); null for workDoneProgress/create, registerCapability and semanticTokens/refresh | handled or error | handled | null for the well-known ones, MethodNotFound otherwise |
| Connect timeout | — | `eglot-connect-timeout` 30 s (457) | `lsp-response-timeout` 10 s | `--timeout-ms` |

Recommendations:

- **Built-in profiles are data files.** Store them as JSON in `src/rassumfrassum/check_clients/*.json` using pytest-lsp's `{clientInfo, capabilities}` shape plus a rass extension block. That block holds `config_semantics: kate|eglot|lspmode`, `send_did_change_configuration`, `unknown_request: null|method_not_found`, `root_style` and `snippet` toggles. `--client FILE` accepts any pytest-lsp snapshot. Users can then record their own client with `lsp-devtools record` and feed it in.
- The Kate profile should be the most faithful, because it is the user's real editor. Keep the omission of `positionEncodings` and pull diagnostics. Those omissions are why rass sends Kate push diagnostics and why tailwind warns about watchers.
- With the Eglot profile, check must speak `$/streamDiagnostics`, or the diagnostics section will be empty for the wrong reason.
- `minimal` sends `{capabilities: {}}` with no `textDocument` key. This is a regression probe for upstream #60.
- Configuration answering:
  - default: **null for every section**. That is honest about what a client without settings does, and it reproduced the kate-css "validProperties" failure.
  - `--settings FILE`: use the profile's semantics. Report each section asked and the *kind* of answer (null, object with N keys, scalar). Values are not printed by default (they may be secrets), unless `--show-config-values` is given.
  - The rass overlay on `workspace/configuration` responses (`frassum.py:387-413`) applies automatically in mode B, because the answer flows through the real `on_client_response`. That is another reason to prefer in-process.

---

## 6. Environment simulation

The most common failure mode found in this research is "works in my shell, broken from the desktop editor".

Measured on this machine:

- **systemd user PATH** (what Kate gets when launched from the desktop) has `~/.local/bin`, `/usr/local/bin`, `/usr/bin`, linuxbrew, and `~/.local/share/npm/bin`. It has no Mason and no mise. On it, `node` is linuxbrew's node, which is a different node from the shell's mise node. `ruff` and `pyrefly` are not on it.
- Even the interactive shell PATH lacks Mason. The user's presets fix this at import time (`_mason.setup_path()` prepends `~/.local/share/nvim/mason/bin` to `os.environ['PATH']`).
- The Mason binaries `vscode-css-language-server`, `vtsls`, `tailwindcss-language-server` and the eslint server are `#!/usr/bin/env node` scripts. `ruff` and `pyrefly` are ELF. So "binary found" is not the same as "binary runs": with `PATH=/usr/local/bin:/usr/bin:/bin`, rass died with `env: 'node': No such file or directory`.

Design:

1. **The environment source** is one of inherit (default), `--path`, `--env-from-pid PID`, or `--env-from-systemd`, applied to `os.environ` **before** the preset is imported, because presets read and mutate PATH at import time (`_mason`, `tslint.py`'s `shutil.which`, vue's `_find_tsdk`/`_vue_server_info` running `node`/`npm`).
   - `--env-from-pid` reads `/proc/PID/environ` (NUL-separated). It needs the same uid, and it is Linux only. On macOS, print "unsupported" and suggest `launchctl getenv PATH`.
   - Convenience: `--env-from kate` finds the newest `kate` pid with `pgrep -x kate`. Kate wasn't running during this research, which is itself an argument for `--env-from-systemd` as the offline approximation.
2. **Snapshot PATH before and after preset import** and report the diff (`PRESET_IMPORT_SIDE_EFFECT`).
3. **Static resolution per server argv[0]**, using `shutil.which(argv0, path=effective_PATH)`:
   - Not found: `SERVER_BINARY_MISSING`, listing the PATH dirs that were searched. Also look in well-known locations not on the effective PATH (`~/.local/share/nvim/mason/bin`, `~/.local/bin`, `~/.npm-global/bin`, `~/.local/share/npm/bin`, mise and asdf shims, `~/.cargo/bin`, `~/go/bin`) and add a hint such as "found at X, but X's directory isn't on the PATH your editor uses".
   - Found: read the first 256 bytes. For `#!`, parse the interpreter:
     - `/usr/bin/env [-S] NAME` → `which(NAME, path=PATH)`
     - absolute path → `os.access(X_OK)`
     Report the interpreter path and, cheaply and only if enabled, `--version` (`node --version` takes about 30 ms). If it is missing: `INTERPRETER_MISSING`. This catches the local Kate failure before anything is spawned.
   - Also report when the same name resolves differently under the inherited PATH and the simulated one, e.g. "node: shell → mise 24.x, simulated → linuxbrew 26.x".
4. **Children get the simulated env explicitly.** This requires the `env=` refactor (§4.3 item 3). Without it, check would have to mutate the global `os.environ`, which is acceptable for a one-shot process but worse for tests.
5. **Issue #48 (Nix wrapper PATH pollution)** is visible only if the check runs *through the same launcher*. Mode B runs inside whatever Python launched `rass check`. Because `rass check` is invoked via the same `rass` wrapper, the wrapper's PATH changes are inherited and get shown. `--black-box` mode covers the case where the editor uses a different `rass`. Print `sys.executable` and `shutil.which('rass')` in the header so a mismatch (an old pipx install, issue #3) is obvious.

---

## 7. Composition with #2, #3 and #4

(#2 = per-method aggregation strategies, #3 = declarative routes, #4 = per-server language filters.)

- **#2 aggregation strategies** (e.g. first-non-null, merge-all, concat, prefer-primary):
  - The routing table gains a column `strategy` next to `targets`, e.g. `hover → vtsls, tailwind  [merge-all]`.
  - In mode B, the sample requests record each server's response and the merged one. check can then flag "strategy first-non-null discarded tailwind's non-null result" and "aggregation timeout fired (3000 ms) before tsserver answered" (`get_aggregation_timeout_ms`, `frassum.py:600-610`).
  - The JSON `routing[]` entry gets `"strategy"` and `"timeout_ms"`.
- **#3 declarative routes** (routes as data in the preset):
  - check should read the route table **directly** and print it with provenance (`preset route`, `LspLogic default`, `Python override`). Probing (§4.4) remains only for logic classes that still override `on_client_request` in Python.
  - check becomes the natural validator for route data: unknown method names, server names that don't exist, a server routed a method it lacks the capability for (`ROUTE_TO_INCAPABLE`), and rules shadowed by an earlier rule.
  - `rass check --static` can run without servers by using cached caps (open question: where to cache them).
- **#4 language filters** (server X only for languageIds / globs):
  - The routing table must depend on the document, so probe per sample file, or per languageId if no files are given. Show it as a matrix: methods × languageId → servers.
  - Warn when a file passed to check matches **no** server (`NO_SERVER_FOR_FILE`), and when a server is never selected for any probed language.
  - didOpen fan-out is also filtered (`on_client_notification`, `frassum.py:236-328`), so the diagnostics section should say "not sent to eslint (filtered: css)" rather than "eslint 0".
- **Order of work:** check V1 doesn't depend on #2, #3 or #4. Build the routing section on the "targets + rule label" abstraction so #2, #3 and #4 only add columns. Ideally the recording subclass is the *only* coupling point. If #3 turns routing into data, the probe becomes a lookup without changing the output schema (`source: "static" | "declared" | "observed"`).

---

## 8. Edge cases

- **Preset import side effects:**
  - Presets execute arbitrary Python at import (`preset.py:71-82`, `servers()`/`logic_class()` at 65-68). vue runs `node`, `npm` and `vue-language-server --version`.
  - check cannot sandbox this. It should report the time taken and the PATH diff.
  - `--static` still imports the preset, so it is "static" only for the LSP servers.
- **Logic class resolved by string re-import** (`main.py:153-154`): a class defined inside a function and not published in module globals fails at `rassum.py:142-153`. check should detect this early and print a clear message (the `_mason.hover_to_all` `globals()` trick). `_preset_module` is the `sys.modules` name (`preset.py:71-82`), so the report should show the file path, not the module name.
- **The same binary twice:** names become `basename#1` (`rassum.py:105-124`). Use index plus name in the output.
- **`server.name` replaced by `serverInfo.name`** at init (`frassum.py:576-578`). Record both, as `argv0` and `server_info.name`.
- **No serverInfo** (css, eslint, tailwind): show `(no serverInfo)`, not an error. If *all* lack it, the merged serverInfo is missing (`frassum.py:771-824`).
- **A server that never answers initialize:** the rass aggregation timeout is `initialize_timeout_ms` (`frassum.py:600-610`). check must distinguish "timed out" from "crashed" (process exit code) from "replied with an error".
- **A server that exits after initialize** (crash on didOpen or didChangeConfiguration): today this triggers the fatal path at `rassum.py:586-589`/`717-719`. check needs keep-going to report the others.
- **A server that sends requests before initialize returns** (e.g. `window/workDoneProgress/create`, `workspace/configuration` during init): the client side must answer while awaiting the initialize response. `LspTestEndpoint.request` must not block on reading only the response.
- **Servers that need a real project** (tailwind "No matching project", eslint without a config, tsserver without tsconfig): make "no diagnostics" an `info` finding, not an error, and include the server's own log line.
- **Pull vs push vs stream diagnostics** depend on the client profile: Kate gives push only, Eglot gives stream. With `--stream-diagnostics`, rass sends `$/streamDiagnostics`. The collector must handle all three.
- **Large files:** cap `didOpen` text (e.g. 1 MB) and warn above that.
- **Binary or non-UTF-8 files:** skip with a warning.
- **languageId inference** from the extension: use a small table, and allow `--language-id`. Kate's own mapping is per server config.
- **Positions:** for the default sample position, pick the first identifier token after any leading comments/imports, or take `--position`. Report "hover null at L:C" with the position so it isn't misread as "hover broken". In the experiments, hover returned `{}` or null at naive positions in css and ts.
- **Formatting dry-run:** request `textDocument/formatting` and report the edit count, but never apply it. rass doesn't write files, and neither does check.
  - Code actions: don't call `workspace/executeCommand` or `codeAction/resolve` with commands, because these can make servers write files (e.g. eslint fix-all, organize imports via `workspace/applyEdit`).
  - If a server sends `workspace/applyEdit` anyway, answer `{applied: false, failureReason: "rass check is read-only"}` and record a finding.
- **Windows:** `stdio.py` uses executor-based readers (issue #5). Mode B with injected streams avoids stdio entirely, which is a plus. `/proc` is unavailable. Shebang parsing doesn't apply; use `PATHEXT` resolution through `shutil.which`.
- **A preset named `check`**: see §3.1.
- **Non-TTY:** no colour or box drawing.
- **`--json` must keep stdout clean.** Preset or server output must never reach stdout, and rass's `util.log` writes to stderr (`util.py:~41-47`), which is fine. In-process mode must also prevent anything from writing to `sys.stdout` (e.g. a preset `print()`): redirect `sys.stdout` to stderr during preset import.

---

## 9. Risks & gotchas

1. **Exit and shutdown cleanliness.**
   - In the local `kate-python` run, ruff logged "client exited without proper shutdown sequence" after the driver sent `shutdown` and `exit` through rass. Before relying on graceful shutdown, check how `exit` is forwarded (`frassum.py:236-328` / `rassum.py`).
   - Child cleanup must be guaranteed. On any exit path: send `shutdown`, wait ≤2 s, `exit`, wait ≤1 s, then `terminate()`, then `kill()`.
   - Servers spawn grandchildren (tsserver under vtsls, node workers). Use `start_new_session=True` for children in check mode and `os.killpg` on timeout. This needs the launch refactor; record it as a requirement.
   - In the experiment, a second-server launch failure left no orphan of the first, which is good. Keep a test for it.
2. **Observer effect.** The recording subclass must not change behaviour:
   - It must call `super()` first and return its result unchanged.
   - It must deep-copy anything it stores, because rass mutates params in place (e.g. `initialize`).
   - A test should run every existing `test/*` scenario with the recording subclass injected and expect identical output.
3. **The `sys.exit` and global-state coupling.** `util._current_log_level` is global, logging goes to `sys.stderr`, and `sys.exit` sits in library code. Running mode B more than once in one process (e.g. in tests) needs those fixed or worked around.
4. **Logic-class duplication.** Building a throwaway logic for routing probes means calling the preset class's `__init__` again. A preset could have side effects in `__init__`. None of the current ones do, but document the expectation.
5. **Settings leakage.** `--settings` may hold tokens. JSON output reports keys and kinds by default, not values.
6. **Timing noise.** The first run of node servers is slower (cold cache). Report the numbers but don't threshold them for exit codes, except for the init timeout.
7. **False confidence.** check emulates a client; it isn't one. Point out profile drift: Kate's caps change per release. Version the built-in profiles, e.g. `kate-26.08.json`.
8. **Security.** check runs the servers in `--root`. Servers such as eslint and tsserver execute project code or plugins from `node_modules`. Helix gates health on workspace trust (`health.rs:14`). `rass check` with a root the user didn't choose (the default is cwd) carries the same risk as opening the folder in the editor. Document it, and never default `--root` to anything except cwd.
9. **Divergence between modes A and B.** Keep a CI test asserting that both modes produce the same merged initialize result and the same diagnostics on the fake-server fixtures.

---

## 10. Test plan

Use the existing harness style (`test/<name>/run.sh`, fake `server.py` with flags, `run-all.sh`
mapping 0/77/124). check tests don't need `yoyo.py`, since check is its own client.

Unit tests (pure Python, mode C):

- Routing probe over default `LspLogic` with synthetic caps:
  - hover → primary only
  - definition → all capable
  - formatting → first capable
  - completion filtered by triggerCharacter
  - unknown method → primary
- Probe has no side effects: assert `vars(logic)` is unchanged for every probed method.
- Rule classifier (`all-capable`, `first-capable`, `primary`, `subset`, `none`) and `capable_not_targeted`.
- Shebang parser: `#!/usr/bin/env node`, `#!/usr/bin/env -S node --flag`, an absolute interpreter, CRLF, no shebang, ELF magic.
- Config semantics for the kate, eglot and lspmode profiles: `''`, `a`, `a.b`, missing paths.
- JSON output validates against the `rass-check/1` schema (store it as a JSON Schema file in tests).

Integration tests with fake servers (`test/check-*/run.sh`):

- `check-ok`: two fake servers → exit 0. The JSON has two servers with `status: ok`, and both serverInfos come out unmerged.
- `check-missing-binary`: `-- python server.py -- does-not-exist-ls` → exit 1. Expect `SERVER_BINARY_MISSING` naming the binary and PATH, while server 0 is still reported.
- `check-interp-missing`: a temporary script with `#!/usr/bin/env nonexistent-interp` → `INTERPRETER_MISSING` before launch.
- `check-slow-init`: reuse `--initialize-delay` from the existing slow-initialize test with `--timeout-ms 500` → `INIT_TIMEOUT` for that server, and the others are still OK.
- `check-crash`: reuse the server-crash fake → `SERVER_CRASHED` with an exit code and a stderr tail, and no orphans. Assert that `pgrep -f` with a unique marker argument finds nothing after exit.
- `check-config`: a fake server that requests `workspace/configuration` for `['', 'a.b', 'c']`. Assert the sections are recorded and the answers follow each profile's semantics, plus the rass overlay (existing rass-workspace-config fixture).
- `check-logmessage`: a fake server emits a type-1 logMessage → `SERVER_LOG_ERROR` attributed to the right server.
- `check-routing-preset`: a preset with a logic subclass that routes hover to all → the row is marked "customised by preset".
- `check-applyedit`: a fake server sends `workspace/applyEdit` → answered `applied:false`, a finding is recorded, and no file changes (hash the fixture tree before and after).
- `check-env-path`: `--path /nonexistent` with a preset that prepends a dir at import → the PATH diff is reported and the binary is found only via the preset's dir.
- `check-json-stdout-clean`: a preset that `print()`s at import, `--json` → stdout parses as JSON.
- `check-eglot-stream`: `--client eglot` → diagnostics are collected via `$/streamDiagnostics`.
- `check-minimal-client`: `--client minimal` → initialize succeeds (regression for #60).

Real-server tests (exit 77 when the binary is missing, like the existing python-preset and tslint tests):

- `check-python-real`: `rass check python main.py` with ruff and pyright or pyrefly. Expect diagnostics from both, and hover attributed to the primary.
- `check-ts-real`: `tslint` preset. vtsls serverInfo is present and eslint's is absent; the `''` config section is recorded.

Manual acceptance (on this machine):

- `rass check --env-from-systemd --client kate --settings ~/.config/kate/lspclient/settings.json kate-css style.css` should flag nothing once node is on the systemd PATH. With `--path /usr/bin:/bin`, it should flag `INTERPRETER_MISSING node` for three servers.

---

## 11. V1 scope vs deferred

**V1 (small, high value)**

- The `rass check` subcommand dispatched before argparse, mode B (in-process), with the four refactors: injectable streams, no `sys.exit` in the library, `env`/`cwd` on launch, and per-server launch errors (plus the stderr hook).
- Static pre-flight: resolve binaries and shebang interpreters with the effective PATH, and the PATH diff around preset import.
- `--path`, `--env-from-systemd`, `--env-from-pid` (Linux).
- Per-server status, init time, serverInfo, stderr tail, logMessages (warn and error only), and a capabilities table.
- A static routing table via throwaway-instance probing, with rule labels and `capable_not_targeted`.
- `workspace/configuration` sections recorded. Answers are null by default, or come from `--settings` with Kate semantics. Values are not printed.
- Client profiles `generic`, `kate` and `minimal`.
- Optional files: didOpen, diagnostics (push) for `--settle-ms`, then hover, completion, definition, documentSymbol and formatting (dry-run), each with per-server timings.
- Human output and `--json` (`rass-check/1`), plus exit codes 0/1/2/3.
- Guaranteed cleanup of the process group.

**Deferred**

- The `eglot` and `lsp-mode` profiles (they need the streaming diagnostics collector and dynamic registration handling), and `--client FILE` with pytest-lsp snapshots.
- `--black-box` (mode A) as a user-facing option. Keep it only as a test oracle at first.
- `--trace FILE` JSONL.
- Pull diagnostics sampling and `textDocument/diagnostic` routing observation.
- Server-result validation against client caps, à la pytest-lsp `checks.py`.
- Cached caps for `--static` routing without starting servers.
- Windows specifics: PATHEXT and no `/proc`.
- A `--watch` or re-run mode, and a TUI.
- Integration with #2/#3/#4 columns (added when those land).
- A keep-going mode for normal (non-check) runs.
- An `--env-from kate` pid auto-discovery helper.

---

## 12. Open questions

1. Should the subcommand be `rass check` (shadows a preset named `check`), `rass --check`, or a separate `rass-check` entry point? Upstream's taste for a minimal CLI may decide.
2. Is upstream OK with the refactors (injectable streams, no `sys.exit`, `env`/`cwd`, structured launch errors)? Items 2 and 4 also improve normal-mode errors, which is an easier sell.
3. Should a server dying after init be fatal in normal mode, or should rass keep going with the rest? check needs keep-going. Normal mode currently exits (`rassum.py:717-719`).
4. Default config answering: null (honest, and reproduces failures) or `{}` (more servers behave)? Proposal: null, with a hint when a server then logs an error.
5. Should check auto-discover Kate's `settings.json` when `--client kate` is used, or always require `--settings`?
6. What position heuristic should the sample requests use, or should hover and completion run only when `--position` is given?
7. Should the routing table be printed for *every* LSP method, or only the ones where at least one server is capable?
8. Where should cached server caps live for `--static` (XDG cache keyed by argv and binary mtime)? Is caching worth its staleness risk?
9. Is the ruff "client exited without proper shutdown sequence" seen locally a rass bug in `exit` forwarding or a timing artefact of the driver? It needs a focused look before check relies on graceful shutdown.
10. Should the side findings be filed separately: `frassum.py:552` `textDocument/diagnostics` typo, `--stream-diagnostics` default vs docs (`main.py:105`), and the raw preset-not-found traceback?

---

### Appendix: experiment artefacts (not in repo)

- `/tmp/rass-check-exp/scripts/routing_probe.py` — mode-C prototype (throwaway logic, state diff).
- `/tmp/rass-check-exp/scripts/drive.py` — mode-A prototype: asyncio client, Kate caps, Kate config semantics, timings.
- `/tmp/rass-check-research/src/` — fetched Kate, Eglot, lsp-mode, nvim health and Helix health sources used for the citations above.

Measured results:

| Preset | Init | serverInfo | Config sections asked | First diagnostics |
|---|---|---|---|---|
| kate-python | 78 ms | `pyrefly-lsp+ruff 1.5.0,0.17.6` | `python` ×2 | 0.15 s, from both servers |
| kate-css (Kate settings) | 0.37 s | none | `editor`, `tailwindCSS`, `css` | 1.88 s |
| kate-css (null config) | — | — | — | none; css logMessage error |
| kate-ts | 0.25 s | vtsls only | `''`, `editor`, `tailwindCSS` | TS at 2.2 s; none from ESLint (no config) |
