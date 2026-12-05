# Spec: server-spec — V1

Status: approved 2026-12-04 (round 3, revised against `spec/revision-decisions.md` D3, D7, D9 and R0, R11, R12)

Module id `server-spec` (see `spec/capability-map.md`). Inherits `spec/CONVENTIONS.md` and states only deltas. Names, signatures, exceptions and constants are those of CONVENTIONS §Interfaces; this spec cites them and does not restate them. Research: 03 §1.2–1.3, §3.1, §7; 05 §4.1–4.3; 06 F5, F6, F12, F13.

## Assumptions

1. `upstream-fixes` has landed (D1, D14 step 0). server-spec builds on: U5 (`supported()`), U6 (stderr always drained), U7 (`didChangeConfiguration` strips `rass` and applies the per-server overlay), U12 (minimal `--logic-class=X` fix). It does not re-own them.
2. Python presets stay the primary format. TOML (`toml-presets`) compiles to the same `ServerSpec`s and only serialises the keys defined here (D13).
3. Server death is still fatal (`ServerCrashed`, exit 1) until `crash-isolation`. The library raises instead of calling `sys.exit`.
4. Build order inside step 1 is server-spec → logging → core-protocol (D14). `fatal()` belongs to logging, which lands after this module (see §Errors and exit).

## Objective

Give every server a stable identity and a precise launch description, which later modules build on.

- `servers()` entries may be argv lists (today) or dicts with exactly the keys `cmd`, `name`, `env`, `cwd`, `optional`.
- `Server.label` is set once at normalisation and never mutated. `serverInfo.name` is kept separately (F13).
- `Server.supports(cap)` is the only capability reader, built on U5's `supported()`.
- Launch: per-server `env`/`cwd`, executable resolved on the child's effective PATH, each child in its own process group (D3).
- Launch-failure policy (D7): fatal unless `optional`.
- `Preset.path_prepend`, so the user's `_mason.setup_path` (`~/.config/rassumfrassum/_mason.py:14-18`) can go now (D9).
- The logic class is passed as an object (F5). Preset modules get unique module names.
- Library hygiene: `run_multiplexer(...)` with injectable client streams, and no `sys.exit` in `rassum.py` (`:719`).
- F12: Windows preset paths (`C:\x\y.py`) are paths (`preset.py:49`).

## Tech Stack / Commands / Structure / Code Style (deltas)

- Stdlib only (`difflib`, `shutil.which`, `shlex`, `ctypes` for Linux `prctl`). No new commands.
- New flat module `src/rassumfrassum/serverspec.py`: `ServerSpec`, `normalize_servers`, `supported` (moved unchanged from U5's `util.py`; `frassum.py` re-exports it, `util.py` does not), the CONVENTIONS exceptions, `resolve_executable`, `launch`. It imports nothing from `frassum`/`rassum`.
- `util.PresetResult` is removed (internal, research 03 §8). The `ServerCommand(s)` aliases stay.
- User configuration errors are `SpecError` naming the origin (`preset kate-ts.py servers()[2]`, `CLI server 1`), never a bare `KeyError`/`TypeError`.

## Design

### 1. `ServerSpec` and `normalize_servers`

`ServerSpec` fields and the label format: CONVENTIONS. `env` is an overlay on `os.environ` (`None` = unset), `cwd` is expanded and made absolute at normalise time, and `origin` is the message prefix.

```python
ALLOWED_KEYS = frozenset({'cmd', 'name', 'env', 'cwd', 'optional'})
# Error text only, not a registry. A module that lands adds its key to
# ALLOWED_KEYS and its validation to normalize_servers, and deletes its row.
FUTURE_KEY_OWNER = {'languages': 'doc-filters', 'documents': 'doc-filters',
                    'exclude': 'doc-filters', 'diagnostics': 'doc-filters'}
RESERVED_LABELS = frozenset({'primary', 'first', 'all', 'none'})  # route words
LABEL_RE = re.compile(r'[A-Za-z0-9_.@/+-]+')                      # explicit names

def normalize_servers(entries, *, origins=None, windows=os.name == 'nt'
                      ) -> list[ServerSpec]: ...     # raises SpecError
def default_label(argv0: str, *, windows: bool = os.name == 'nt') -> str: ...
    # basename (ntpath on Windows, where .exe/.cmd/.bat/.com is also stripped)
```

Rules (violations are `SpecError` naming the origin):

1. A list/tuple of `str` with length ≥ 1 means `{'cmd': entry}`. A bare `str` entry is an error ("argv must be a list, got 'ruff server'"); today it is exec'd character by character.
2. `cmd` is required. There is no `command` alias (D9, B-n3). Any key not in `ALLOWED_KEYS` is an error:
   - in `FUTURE_KEY_OWNER`: "`server 'ruff': key 'languages' is provided by doc-filters, not available yet`";
   - otherwise: the allowed keys plus a `difflib.get_close_matches` hint (`command` → "did you mean 'cmd'").
3. `name` fully matches `LABEL_RE`, is not in `RESERVED_LABELS` (case-insensitive), and is unique among explicit names (the error names both origins).
4. `env`: mapping `str -> str | None`. `cwd`: `str`/`PathLike`, `expanduser`'d and absolute; existence is checked at launch. `optional`: `bool`.
5. The **first entry (the primary) may not be `optional`**. The primary is `servers[0]` for every logic class (`presets/vue.py:163-164`), and letting it shift silently is worse than an error.
6. **Labels.** Explicit `name` is used as is. Otherwise base = `default_label(cmd[0])`. The entry keeps the bare base if no explicit name equals it, no earlier entry took it and it is not reserved; else `f"{base}#{index}"`, index = zero-based launch position. Examples: `ty`,`ruff` → `ty`,`ruff` (today `ruff#1`); three `python` → `python`,`python#1`,`python#2` (as today, so `test/rass-init-opts/client.py:24` keeps working); explicit `ruff` + argv `ruff server` at index 1 → `ruff`,`ruff#1`.

### 2. `Preset` (`preset.py`)

`Preset` fields: CONVENTIONS. server-spec owns it (A-n7).

- `load_preset(name_or_path) -> Preset` raises `SpecError`. Each file runs under a unique module name `f"_rass_preset_{n}_{stem}"` (sanitised) in `sys.modules`. `_preset_module` (`preset.py:75`, `:80`) goes away.
- `logic_class()` must return a subclass of `LspLogic`, else `SpecError`.
- `looks_like_path(s)`: `/`, `os.sep` or `os.altsep` in `s`, or `s` ends in `.py` (F12).
- **`path_prepend`**: a preset module may define `path_prepend: list[str]`. Default `[]`.
  - After the module is imported and **before** `servers()` is called, each entry is `expanduser`'d and prepended to `os.environ['PATH']`, in list order, so the first entry ends up first.
  - An entry already present in PATH (exact string match after expansion) is a **no-op**: it is neither added nor moved (A-m16, the `_mason.setup_path` semantics).
  - `os.environ` is changed (not only the child env) so `servers()`, preset subprocesses (`npm root -g`) and resolution all see it.
  - Migration for the user (manual, rass never touches `~/.config`): `path_prepend = ['~/.local/share/nvim/mason/bin']` replaces `_mason.setup_path()`.

### 3. `Server` (`frassum.py:25-33`, replaced)

`Server` is `@dataclass(eq=False)` holding `spec`, `caps`, `cookie`, `sync_kind`, `server_info` (raw `initialize` `result.serverInfo`). Semantics of `label`/`name`/`display_name`/`matches`: CONVENTIONS. Spelled out here (B-Q6):

| Property | Before `initialize` result | After |
|---|---|---|
| `label` | spec label | same (immutable) |
| `display_name` | label | `serverInfo.name`, else label |
| `name` (read-only) | label | `display_name` |
| aliases for `matches` | label, `default_label(cmd[0])` | + `serverInfo.name` |

- `name` has no setter. Assignment raises `AttributeError` (old OQ5, resolved: read-only).
- `frassum.py:577-578` stores `server.server_info` instead of assigning `server.name`.
- `supports(cap)`: dotted path into `caps` (`'workspace.workspaceFolders.supported'`), `supported()` on the value, a missing intermediate gives False.
- `LspLogic` gains `by_label: dict[str, Server]` and `server(label) -> Server | None`. Positional access (`vue.py:163-164`) keeps working.

**Callers of `name` migrated to `matches()`:**

| Site | Today | After |
|---|---|---|
| `presets/tslint.py:67` | `'eslint' in server.name.lower()` | `server.matches('(?i)eslint')` (B-m12) |
| `frassum.py:365` `_RANGED_ONLY_SERVERS` (`:76`) | `server.name in {...}` | `any(server.matches(f'^{re.escape(n)}$') for n in _RANGED_ONLY_SERVERS)` (A cross-spec 7, #55) |
| `rass` overlays: `:408` (`workspace/configuration`), `:762` (`initializationOptions`), U7's `didChangeConfiguration` site | `re.search(pattern, server.name)` | `server.matches(pattern)` |

The overlay change is the only server-spec addition to U7's F4 fix: an overlay keyed by label or executable basename now also matches after `initialize`.

**Capability call sites switched to `s.supports(cap)`** (B-m1: server-spec owns them; U5 may already have touched some):

| Site | Today | After |
|---|---|---|
| `frassum.py:168` codeAction, `:186` completion, `:218` pull diagnostic, `:942` pull-and-stream | truthy | `supports` (`{}` now routed; `:942` still reads options) |
| `frassum.py:178` location requests, `:207` rename/formatting/rangeFormatting/documentSymbol | `is not None` (or U5's `supported`) | `supports` |
| `presets/vue.py:202` hover/signatureHelp | `is not None` | `supports` |

`frassum.py:193` (reads `triggerCharacters`) is option access and stays.

### 4. Launch (`launch`, replaces `rassum.py:105-124`)

Signature: CONVENTIONS (`launch(spec, *, new_process_group=...)`).

1. `resolve_executable(spec)`: `cmd[0]` without a separator → `shutil.which(cmd[0], path=<effective PATH>)`. With a separator → relative to `spec.cwd` if set, else the process cwd, and it must exist and be executable. The effective env is `os.environ` **at launch time** plus the overlay, or `None` (inherit) when `env` is empty.
2. `cwd` must exist (else reason `bad-cwd`).
3. `create_subprocess_exec(resolved, *cmd[1:], env=..., cwd=..., ...)`, with `executable=` where needed so the child's `argv[0]` stays `cmd[0]`. `OSError` → `ServerLaunchError` reason `os-error`.
4. **Process group** (D3; POSIX default on, no-op on Windows):
   - Python ≥ 3.11: `process_group=0`. Python 3.10: `preexec_fn=os.setpgrp`.
   - It is a new process **group, not a session**: the controlling terminal is kept, so SIGHUP still reaches children and their stderr may still write to the terminal.
   - Linux only, best effort: the pre-exec hook also calls `prctl(PR_SET_PDEATHSIG, SIGTERM)` through a `ctypes` function resolved **in the parent** before spawning, then checks `os.getppid()` against rass's pid and sends itself SIGTERM if rass already died. Any `ctypes` failure skips this silently. On ≥ 3.11 Linux uses `process_group=0` plus a `preexec_fn` that only calls `prctl`.
   - The fork happens on the event-loop thread, so PDEATHSIG fires on rass's exit, including SIGKILL. PDEATHSIG is tied to the thread that forked, not the process: if `launch` ever ran in an executor thread, children would get SIGTERM when that thread ends. `launch` therefore stays on the loop thread (Boundaries), and a comment at the `prctl` call says why (R12, C Q8). On macOS a child that never reads EOF on stdin survives a SIGKILLed rass; this is documented in `editor-docs`.
   - Terminal Ctrl-C now reaches only rass. Reaping the groups (`killpg`) is core-protocol's (D3). Until it lands, children end on stdin EOF (and PDEATHSIG on Linux).
5. Logs `Launching {label}: {shlex.join(cmd)}`; cwd and env **keys** at debug, never values.
6. `InferiorProcess.name` returns `server.label`, so `[label]` log prefixes are stable from launch to exit.

### 5. Launch-failure policy (D7)

1. Resolve every executable and cwd first. Collect `ServerLaunchError`s.
2. If any non-optional server failed: raise `LaunchFailed(errors)` with **all** non-optional errors, before spawning anything.
3. Each optional failure: one `warn()` line (`optional server 'eslint' not started: <reason text>`), and the server is dropped from the list. Once crash-isolation exists it also queues one `showMessage`, sent after `initialize` is read (D5). Until then the WARN alone.
4. Spawn in order. A spawn failure of a non-optional server terminates the children already started and raises `LaunchFailed`. An optional one is handled as in 3.
5. Launch indexes and labels are fixed at normalise time, so dropping an optional server does not renumber the others.

crash-isolation does not change this policy (D7).

### 6. Errors and exit

Exception set: exactly CONVENTIONS §Exceptions (`ServerLaunchError.cmd`, `ServerCrashed(label, returncode)`).

`ServerLaunchError.__str__` is the one launch-error text (B-M14), with `shlex.join(cmd)` in parentheses:

| reason | text after `cannot launch server '<label>' (<cmd>): ` |
|---|---|
| not-found | `'<cmd[0]>' not found in PATH=<path>` |
| not-executable | `'<resolved>' is not executable` |
| bad-cwd | `cwd '<cwd>' does not exist` |
| os-error | `<detail>` |

`main.py` maps errors to exit codes. Every line goes through logging's `fatal(msg)` (CONVENTIONS), which prints `rass: fatal: <msg>` whatever the level:

| Error | `msg` | Exit |
|---|---|---|
| `SpecError` | `config error: <text>` | 2 |
| `LaunchFailed` | `str(err)`, one line per error | 1 |
| `ServerCrashed` | `server '<label>' exited with code <returncode>` | 1 |
| other `MultiplexerError` | `str(e)` | 1 |

Example: `rass: fatal: cannot launch server 'eslint' (vscode-eslint-language-server --stdio): 'vscode-eslint-language-server' not found in PATH=/usr/bin:/bin`.

server-spec lands before logging, so it ships a private `_fatal(msg)` in `main.py` with the same output. logging replaces it with `fatal()`, and the scenario text does not change.

### 7. `main.py` / `rassum.py`

- `run_multiplexer` signature (R12; the CONVENTIONS row carries the same text): `run_multiplexer(specs, logic_class, *, opts, client_reader, client_writer, on_launch=None, stop=None) -> int`.
  - `opts` is **keyword-only**: the parsed runtime options (`delay_ms`, `stream_diagnostics`, timeouts…). Keyword-only keeps `rass check`'s call site unambiguous (D-14).
  - `stop` is an `asyncio.Event` or `None`. `main` installs the SIGTERM/SIGINT handlers and sets it; when it is set, `run_multiplexer` runs the D2 signal schedule and `main` returns `128+signum` (C-12). server-spec adds the parameter; core-protocol implements the schedule. Until then nothing sets it.
  - It returns the exit code and never calls `sys.exit`.
  - `rassum.py:586-589` raises `ServerCrashed(label, returncode)`, `:716-719` re-raises, and the `importlib` block (`rassum.py:141-152`) is deleted. `main()` does `sys.exit(asyncio.run(run_multiplexer(...)))`.
- `--logic-class` defaults to `None`. Choice order: the parsed `--logic-class` value (`resolve_logic_class`: `LspLogic` → `frassum` attribute, `pkg.mod.Class` → import, else `SpecError`); then the preset's class object; then `LspLogic`. This replaces U12's minimal fix and the token scan at `main.py:152-155`.
- `main.py:149` becomes `normalize_servers(preset.servers + cli, origins=...)`. Order and primary selection are unchanged.

## Backward compatibility

List-of-argv presets, `--` syntax, bundled presets, today's `rass` overlay keys and the README's `--logic-class` forms keep working.

## Behaviour changes

For sign-off; `capability-map.md` §Behaviour changes is built from this section (R0).

**(a) User-visible changes**

1. Non-colliding non-primary servers lose `#N` (`ruff#1` → `ruff`) in log prefixes and pre-`initialize` overlays.
2. `false` caps no longer get requests (vscode-css `documentFormattingProvider:false`, research 03 §1.4); `{}` caps get codeAction/completion/diagnostic.
3. Overlays also match label and executable basename after `initialize`.
4. `Server.name` is read-only.
5. Bad `servers()` entries and unknown keys give `rass: fatal: config error: …`, exit 2, instead of a traceback or a garbage exec. A bare-string server entry (`'ruff server'`) is now an error; today it is exec'd character by character.
6. Children run in their own process group: terminal Ctrl-C reaches only rass. Until core-protocol's `killpg` lands, children end on stdin EOF.
7. Linux: children get `PDEATHSIG` (SIGTERM), so they die when rass dies, including on SIGKILL.
8. Nothing is spawned if any non-optional binary or cwd is missing; every failure is reported. Today the earlier servers start first and rass fails at the missing one.
9. Launch errors print as `rass: fatal: …` instead of `Fatal error: …`.
10. `--logic-class=X` and `--logic-class X` both win over the preset's class; an unknown name exits 2 with `rass: fatal: config error:`.
11. Side effects of item 1 (rule 6) for a server that sends no `serverInfo`, whose `Server.name` falls back to the label (SS-0, E-34):
    - the diagnostic `source` fallback (`frassum.py` `d['source'] = server.name`) reads `ruff`, not `ruff#1`;
    - progress and stream token text (`frassum.py` `f"{source.name}-{id(source)}"` and `f"{server.name}-{id(server)}"`) changes the same way. Token namespacing itself stays core-protocol's (Out of Scope).

**(b) Existing scenarios whose expectations change at this step**

None. `logic-class-object` (U12) is extended with assertions, not changed. `rass-init-opts` keeps `python#1`. `server-crash` still expects rc 1 (crash-isolation changes it).

## Testing Strategy

Conventions harness (upstream-fixes H). Pure tests are `run.sh` → `python check.py` with plain asserts.

Labels in scenarios (G4): scenarios that assert labels use `python`/`python#1` until SS-6; from SS-6 on, they launch servers from a scenario-local `toys.py` preset with dict entries (`{'name': 's1', 'cmd': [PY, 'server.py', ...]}`, `PY = sys.executable`).

| Scenario | Asserts |
|---|---|
| `test/server-spec-normalize/` (pure) | Argv and dict entries give the expected `ServerSpec`s; rule 6 gives exactly its examples. Each of these raises `SpecError` naming the origin: duplicate explicit name, reserved name `All`, invalid char `a b`, bare-string entry, empty `cmd`, non-str env value, `optional=True` on the first entry. `command` → "did you mean 'cmd'". `languages` → "provided by doc-filters, not available yet". `default_label('C:\\x\\Ruff.EXE', windows=True) == 'Ruff'`. |
| `test/server-identity/` (pure) | `supports('workspace.workspaceFolders.supported')` walks dicts; a missing intermediate is False. Before `server_info` is set, `name == label`; after, `name == serverInfo.name`. `name = 'x'` raises `AttributeError`. A server labelled `vscode-eslint-language-server` (no serverInfo) and one with explicit name `eslint` both get `TypeScriptLogic`'s ESLint enrichment (`tslint.py:67`); one labelled `vtsls` does not (B-m12). |
| ~~`test/supported-false-not-routed/`~~ | Dropped (SS-0, E-7): upstream-fixes' `capability-false` (U5) already proves that `false` is not routed and `{}` is. `server-identity` adds a unit assert on the `vue.py` path instead (SS-5). |
| `test/server-label-dict-entries/` | Preset returns `[{'name': 'alpha', 'cmd': [...'--name', 's1']}, [... '--name', 's2']]`. initializationOptions, `workspace/configuration` and `didChangeConfiguration` overlays keyed `^alpha$` reach s1 only, including after s1 reports `serverInfo.name='s1'`. Key `^s2$` also matches (serverInfo alias). |
| `test/logic-class-object/` (extends U12's scenario; R11, D-15) | U12's assertions stay. Added: a `logic_class()` built in a factory and never stored in module globals (the `hover_to_all` pattern without `_mason.py:37-41`) takes effect, and the preset module is loaded under a unique `_rass_preset_*` name. |
| `test/logic-class-equals-flag/` | Same preset. No flag: `"from-preset"`. `--logic-class=LspLogic` and `--logic-class LspLogic`: `"from-server"`. `--logic-class=Nope`: exit 2, stderr line starts `rass: fatal: config error:`. |
| `test/preset-load/` (pure) | Two files both defining `class Logic(LspLogic)` give distinct classes; `'_preset_module' not in sys.modules`. `looks_like_path` is True for `C:\x\y.py`, `./a`, `a.py`, False for `kate-ts`. `path_prepend=['~/b', '/a']` with PATH `/a:/usr/bin` gives `<home>/b:/a:/usr/bin` (`/a` not moved), and `servers()` sees it. |
| `test/server-env-cwd/` | Dict entry with `env={'RASS_T': 'x', 'RASS_UNSET': None}` and a tmp `cwd`. The fake server reports env and cwd: `x`, absent, tmpdir. A list-form server inherits cwd and has no `RASS_T`. |
| `test/server-env-path-lookup/` | `fake-ls` exists only in a dir prepended to the entry's `env.PATH`. The session initialises. Skips (`exit 77`) on Windows. |
| `test/launch-error-missing-binary/` | `rass -- python server.py -- no-such-ls --stdio`, stdin `/dev/null`: exit 1 and stderr contains the exact line `rass: fatal: cannot launch server 'no-such-ls' (no-such-ls --stdio): 'no-such-ls' not found in PATH=$PATH` (the line logging's `fatal-line` scenario also asserts). `rass -- no-a -- no-b`: both lines, and no `--pid-file` written (nothing spawned). A dict entry with a missing `cwd` reports `bad-cwd`. A binary that resolves but fails to spawn reports the spawn failure, and a file on PATH that is not executable reports `not-executable` (SS-0, E-9). Survives crash-isolation unchanged (D7). |
| `test/optional-server-missing/` | Preset: s1 + `{'cmd': ['no-such-ls'], 'optional': True}` + s3. Session initialises; hover reaches s1; stderr has one `optional server 'no-such-ls' not started` WARN line; s3 keeps label `python#2`; rass exit 0 after shutdown/exit. |
| `test/process-group/` | POSIX only (`exit 77` on Windows). Toy servers with `--pid-file`. Each child's `os.getpgid(pid) == pid` and `!= getpgid(rass)`, and `os.getsid(pid) == os.getsid(rass)` (same session). Linux only: `kill -KILL` rass, then after a `TIMEOUT_SCALE`d wait both child pids are gone even though the toy server is run with `--stall-stdin` (PDEATHSIG). |
| `test/multiplexer-in-process/` (pure, asyncio) | `run_multiplexer` with in-memory client streams and a **single** (primary) fake server started with `--crash-on initialized`: `ServerCrashed` carries the label and a non-zero `returncode`, and no `SystemExit` occurs. Primary death stays fatal after crash-isolation (D5), so this expectation does not change. A clean shutdown/exit returns 0. |

Existing scenarios stay green unchanged, notably `rass-init-opts`, `server-crash`, `vue`, `tslint`, `python-preset` and `textdocumentsync-mixed` (Ruby LSP reopen, now via `matches()`). Manual: the user's five `kate-*.py` presets start under `lspprobe.py`; `kate-css` still hovers via Tailwind after `_mason.py:37-41` is deleted and `setup_path()` is replaced by `path_prepend`.

## Boundaries (deltas)

- **Always:** every yes/no capability check in `src/` goes through `Server.supports`/`supported`. Every lookup by server identity uses `label` or `matches()`, never `name` equality. Config errors name the label/origin, and the PATH where relevant.
- **Ask first:** adding a key to `ALLOWED_KEYS` outside the module that owns it; changing suffix numbering after V1 ships; making the primary optional.
- **Never:** implement `languages`/`documents`/`exclude`/`diagnostics` semantics here; log env **values**; create a new session (`start_new_session`) for children; call `sys.exit` in `rassum.py`. Never move `launch` off the event-loop thread (PDEATHSIG is tied to the forking thread); the `prctl` call carries a comment saying so (R12).

## Success Criteria

1. `servers()` may mix argv lists and dicts with keys `cmd`, `name`, `env`, `cwd`, `optional`. Existing presets run unchanged (`test/run-all.sh` green, no existing expectation changed).
2. `Server.label` is assigned once by `normalize_servers`; no other code path assigns it (`server-label-dict-entries`). Labels follow rule 6 exactly (`server-spec-normalize`).
3. `Server.name` is the label before `initialize` and `display_name` after, and is read-only (`server-identity`).
4. `tslint.py` identifies ESLint through `matches()` (`server-identity`), and the Ruby LSP reopen still applies (`textdocumentsync-mixed`).
5. Every capability check in the call-site table uses `supports`. No server advertising `false` receives that request, and `{}` is routed (`capability-false`, plus the `vue.py` assert in `server-identity`).
6. Any key outside `ALLOWED_KEYS`, including `command`, exits 2 with one `rass: fatal: config error:` line naming the future owner module or a did-you-mean hint (`server-spec-normalize`). `grep -n 'RESERVED_KEYS\|register_spec_key' src/` is empty.
7. `env` overlays and `None` unsets reach the child, `cwd` is applied, and `cmd[0]` resolves on the child's effective PATH (`server-env-cwd`, `server-env-path-lookup`).
8. `path_prepend` prepends missing entries in order and leaves present ones in place (`preset-load`).
9. On POSIX each child leads its own process group in rass's session. On Linux, children die after rass is SIGKILLed (`process-group`).
10. A missing non-optional binary exits 1 with exactly one `rass: fatal: cannot launch server …` line per failing server, and nothing is spawned (`launch-error-missing-binary`). A missing optional server gives one WARN line and the session works (`optional-server-missing`).
11. `rassum.py` contains no `sys.exit` and no `importlib`; `grep -n _preset_module src/` is empty. `run_multiplexer` accepts injected streams, returns an exit code and raises `ServerCrashed(label, returncode)` (`multiplexer-in-process`). A logic class not reachable by dotted name works (`logic-class-object`).
12. `--logic-class=X` and `--logic-class X` both override the preset's class (`logic-class-equals-flag`).
13. ruff check/format and basedpyright `standard` pass on `src`.

## Out of Scope (Deferred)

- Dropping `false` caps from the advertised `initialize` result: response-aggregation (merge table work).
- Dynamic registrations in `Server.supports`: none; `dynamicRegistration` is stripped (core-protocol).
- `routes`, `--route`: preset-routing. `languages`/`documents`/`exclude`/`diagnostics`: doc-filters (each adds its key when it lands).
- `initialization_options`, `settings` keys: cut (D13); the `rass` overlay covers per-server overrides.
- `killpg` reaping, signal handlers: core-protocol (D3).
- Optional-server `showMessage`, keep-going on a secondary crash: crash-isolation (D5).
- Stderr ring buffer, crash report, `[label]` attribution: logging.
- Progress/stream token namespacing (`frassum.py:467`, `:934` use `name`): core-protocol.
- Launching npm `.cmd` shims on Windows: resolution finds them; launching needs `cmd /c` and has no user yet.
- Migrating `Vue3Logic` from `servers[0]/[1]` to `self.server(label)`: after bundled presets adopt explicit names.
- Preset dir on `sys.path` (the `kate-*.py` `sys.path.insert` hack): no V1 owner; the hack works.

## Open Questions

1. ~~**Exit status 2 for config errors**~~ Resolved (SS-0): 2, matching argparse usage errors. It is in the signed-off capability-map server-spec row.
2. **Optional primary.** Rule 5 forbids it. The alternative is "first launched server becomes primary". *Recommended:* keep the error; no user preset needs it.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-m3, B-M3, B-M4 | Fixed: `new_process_group` launch option, group not session, 3.10/3.11 mechanics, Linux PDEATHSIG; killpg stays core-protocol | §4, `process-group` |
| A-m7, B-m2, B-M6 | Fixed: exceptions and `run_multiplexer` cited from CONVENTIONS; server-spec owns them, check-command keeps only R3 | §6, §7 |
| A-m16 | Fixed: `path_prepend` is a no-op for present entries | §2 |
| A-n7 | Fixed: server-spec owns `Preset` | §2 |
| A cross-spec 4, B-M5, B §5 OQ6 | Fixed: D7 policy, `optional` key, WARN now, showMessage later | §5, `optional-server-missing` |
| A cross-spec 6 | Fixed: names cited from CONVENTIONS (`ServerLaunchError.cmd`, `ServerCrashed.returncode`) | §6 |
| A cross-spec 7 | Fixed: `_RANGED_ONLY_SERVERS` via `matches()` | §3 |
| A-m2 | Fixed for this spec: `multiplexer-in-process` uses a primary crash, `launch-error-missing-binary` stays valid under D7; crash-isolation lists the rest | Testing |
| B-M14 | Fixed: one launch-error format, emitted through `fatal()`, asserted verbatim here and in logging | §6, `launch-error-missing-binary` |
| B-m1 | Fixed: server-spec owns the `supports()` call sites; `supported()` comes from U5 | §3 |
| B-m6, B §5 OQ2 | Fixed: unknown keys are errors naming the future owner; `RESERVED_KEYS`/`register_spec_key`/`extra` removed | §1 |
| B-m12, B-Q6 | Fixed: `name` semantics table; `tslint.py:67` → `matches()` with a test | §3, `server-identity` |
| B-n3, B §5 OQ1 | Fixed: `cmd` only | §1 |
| B-n2 | Fixed: F4 overlay is U7's; this spec only switches matching to `matches()` | §3 |
| B-n4 | No action needed: the CONVENTIONS sample now uses `s.supports(cap)` (C §7.2); §3 uses `Server.supports` | — |
| B C2, B §4 "Add" (env, PATH prepend) | Fixed | §2, §4 |
| A missing scope (rass SIGKILLed) | Fixed on Linux (PDEATHSIG); macOS documented | §4 |
| B-m8 | Fixed (round 3, after D-26): `## Behaviour changes` section with the missing visible changes; capability-map is built from it | Behaviour changes |
| C-12 | Fixed: `stop=` event in the signature; `main` owns the handlers, core-protocol the schedule (R12) | §7 |
| C-21, D-14, D-28 | Fixed: `opts` keyword-only, signature with `stop=` stated (R12); stale OQ1 deleted | §7, Open Questions |
| C Q8 | Fixed: `launch` stays on the loop thread; Boundaries rule and code comment (R12) | §4, Boundaries |
| D-15 | Fixed: `logic-class-object` extends U12's scenario instead of redefining it (R11) | Testing |
| D-05, D-26, D §3.4 | Fixed: bare-string entries, nothing spawned on a missing binary, Linux PDEATHSIG, Ctrl-C listed; (b) list added (R0, R5) | Behaviour changes |
| C §7.2 (B-n4 stale) | Fixed: row corrected | Review disposition |
