# Spec: check-command — V1

Status: approved 2026-12-04 (round 3: R2, R12 and the C-/D- cites of `revision-decisions.md` applied; slim V1 per D11)

Module id: `check-command`. Build step 2, right after `server-spec` → `logging` → `core-protocol` (D14, B-m4).
Research: `spec/research/05-check-command.md`, `07-lsp-spec-audit.md` §9 "#5".
Depends on (hard): `server-spec` (`ServerSpec`, executable resolution, `launch`, `run_multiplexer`, exceptions), `logging` (`protect_stdout()`, stderr ring buffer, `fatal()`), `core-protocol` (`killpg` reaper, lifecycle intercept, `stop` event and signal schedule, `Server.shutdown_ms`), and `upstream-fixes` harness H for the tests (`--spawn-grandchild`, `--pid-file`, `--record`, `pid_alive`, `read_record`). Soft: `response-aggregation` (hover fan-out, two-server hover case) and `preset-routing` (Routes section) (C-22).
Inherits `spec/CONVENTIONS.md`. Names, constants and exceptions are cited from CONVENTIONS §Interfaces and are not restated.

## Assumptions

1. **In-process.** `rass check` imports the preset and runs the real `run_multiplexer` in its own event loop. A fake client talks to it over in-memory streams (`client_reader`/`client_writer`, server-spec), and a recording subclass wraps the preset's logic class.
2. **From `server-spec` (check owns none of these):** `ServerSpec` (`label`, `cmd`, `env`, `cwd`, `optional`), `Server.label`, the executable resolution that raises `ServerLaunchError` (reasons `not-found`, `not-executable`, `bad-cwd`, `os-error`), `LaunchFailed`, `ServerCrashed(label, returncode)`, `run_multiplexer` (never calls `sys.exit`) and `launch(spec, *, new_process_group=...)`.
3. **From `logging`:** stderr is always drained into the crash ring buffer. `protect_stdout()` returns the saved stdout fd, and `fatal()` prints the fatal line. check reads the stderr tail from that ring buffer and never drains stderr itself.
4. **Owned here:** only R3, the `on_launch=None` parameter of `run_multiplexer` (CONVENTIONS signature: `opts` keyword-only, plus `on_launch` and `stop`). It is called once with each launched `InferiorProcess`, right after its launch succeeds (`rassum.py:137-139`). Normal mode passes `None`. check passes its own `stop` event (§6).
5. **crash-isolation may or may not have landed.** Before it does, any server death ends the session with `ServerCrashed`. After it does, only a primary death ends it. check handles both with the same rule (§6): report the crash and stop.
6. **POSIX first.** On Windows the shebang check reports `unsupported`, and POSIX-only tests `exit 77`.

## Objective

When rass "doesn't work" in an editor, the user sees nothing: the editor knows only about rass, not the servers behind it.

`rass check` runs the same preset under the environment the editor has and reports, per server: whether it can start (and why not), how long `initialize` takes, its `serverInfo`, the `workspace/configuration` sections it asks for, what it logs at warn/error, and its stderr tail. It exits non-zero when the setup is broken.

User stories (US1 and US2 are real incidents on this machine):
- **US1. Desktop PATH.** `rass check --env-from-systemd kate-css` reports, before anything is spawned, that `vscode-css-language-server` resolves but its `#!/usr/bin/env node` interpreter is not on the systemd PATH. Today rass prints only "died unexpectedly" and "Fatal error" (`rassum.py:588`, `main.py:171`).
- **US2. Null config.** `rass check --client kate kate-css style.css` shows that css asked for `css`/`editor` and got `null`, and then logged a type-1 `Cannot read properties of null (reading 'validProperties')`. It adds a `CONFIG_ANSWERED_NULL` hint pointing at `--settings`.
- **US3. One broken server.** If one of three servers is missing, the other two are still started and reported.
- **US4. Scripting.** `rass check --json …` prints one `rass-check/1` document. Exit codes are 0–3, plus 130/143 on a signal (§8).

## Tech Stack

No change. Standard library only. `systemctl` is run only for `--env-from-systemd`. Profiles are Python dicts in `check.py`, so there is no `pyproject.toml` change.

## Commands

```bash
rass check --help
rass check kate-css style.css
rass check --env-from-systemd --client kate --settings ~/.config/kate/lspclient/settings.json kate-css style.css
rass check --json -- python server.py --name s1 -- ruff server     # ad-hoc servers
python -m rassumfrassum check …                                     # same; used by tests
bash test/check-ok/run.sh
```

## Project Structure

```
src/rassumfrassum/check.py   main(argv) -> int: args, env, pre-flight, live session, report, cleanup
src/rassumfrassum/main.py    argv[0] == "check" → sys.exit(check.main(argv[1:])), before parse_server_commands (main.py:67)
src/rassumfrassum/rassum.py  R3: on_launch hook
test/check-*/                scenarios (Testing Strategy)
```

## Code Style

The recording subclass is built at run time around the preset's real logic class. It always calls `super()`, returns the result unchanged, and deep-copies whatever it stores.

```python
def make_recording_logic(base: type[LspLogic], rec: Recorder) -> type[LspLogic]:
    class RecordingLogic(base):  # observe only; SPEC-check-command §5
        async def on_server_response(self, method, req_params, payload, is_error, server):
            rec.response(server.label, method, deepcopy(payload), is_error)  # before super(): pristine
            return await super().on_server_response(method, req_params, payload, is_error, server)
    RecordingLogic.__qualname__ = f"Recording[{base.__qualname__}]"
    return RecordingLogic
```

All report text goes through one `emit()` that writes to the saved stdout fd (§7).

## Design

### 1. CLI

```
rass check [options] PRESET [FILE ...]
rass check [options] [--files FILE ...] -- cmd1 args [-- cmd2 args ...]
```

- Dispatch is on `argv[0] == "check"` in `main.main()`, before any other parsing; `main.py:70-131` is untouched. A user preset named `check` stays reachable as `rass ./check.py` (a `/` means a path, `preset.py:49`). If `~/.config/rassumfrassum/check.py` exists, `rass check` prints one info line saying so.

| Flag | Default | Meaning |
|---|---|---|
| `--root DIR` | cwd | rootUri and the children's cwd (server-spec `cwd`). |
| `--client {generic,kate}` | `generic` | Client profile (§4). |
| `--settings FILE` | none | Answers for `workspace/configuration`. Accepts Kate `lspclient/settings.json` or a plain object. |
| `--settings-key LANG` | languageId of the first FILE | Which Kate `servers.<LANG>.settings` block to use. |
| `--path PATHSTR` | — | Replace PATH, after the env source and before preset import. |
| `--env-from-systemd` | off | Base env is `systemctl --user show-environment`. |
| `--timeout-ms N` | 20000 | `initialize` timeout (the `initialize_timeout_ms` option, `main.py:93-98`). |
| `--settle-ms N` | 3000 | How long to collect logs and diagnostics after `didOpen`. |
| `--position L:C` | heuristic | 1-based position for the hover sample. |
| `--json` | off | One JSON document; no human report. |
| `--verbose` | off | rass's own log and live server stderr go to stderr. Otherwise rass logs at `silent`. |
| `--files FILE ...` | none | FILEs to open in the ad-hoc `--` form, where positional FILEs would be read as server argv. Same as positional FILEs after PRESET. |
| `--logic-class`, `--stream-diagnostics`, `--drop-tardy` | as `main.py` | Passed through. `--route` joins them once preset-routing exists (§5.3). |

15 flags at step 2: 13 rows, one of which carries three pass-through flags (C-31).

### 2. Pipeline

1. Parse args. A usage error gives exit 2.
2. `saved = protect_stdout()` (logging). From here on, nothing but `emit()` reaches fd 1, so a preset `print()` cannot corrupt `--json`.
3. **Env.** `os.environ` becomes the base env (inherited, or systemd), then `--path` is applied. Snapshot `PATH_before`.
4. **Import the preset** with the normal `load_preset` (`preset.py:37-68`). Snapshot `PATH_after` and record the PATH entries the preset added or removed. A missing preset is `PRESET_NOT_FOUND` (exit 2). An import error is `PRESET_IMPORT_ERROR` with the last 10 traceback lines (exit 1).
5. **Pre-flight** each `ServerSpec` (§3). Failed servers are `not-started` and left out of the live session.
6. **Live session** (skipped if `servers[0]` failed pre-flight, §3) with the servers that passed: `initialize`, `initialized`, `didChangeConfiguration` (if `--settings`); per FILE `didOpen`, wait `--settle-ms`, one hover, `didClose`; then the profile's `shutdown` and `exit`.
7. Routes section (§5.3), findings, report, exit code.
8. `finally`: cleanup (§6).

### 3. Pre-flight

For each `ServerSpec.cmd[0]`, using the PATH in effect after preset import:

- **Executable.** Use server-spec's resolution; its `ServerLaunchError` becomes an error finding: `not-found` → `SERVER_BINARY_MISSING` (lists the dirs searched, and hints at any well-known dir not on PATH that has it: `~/.local/share/nvim/mason/bin`, `~/.local/bin`, `~/.npm-global/bin`, `~/.cargo/bin`, `~/go/bin`); `not-executable` → `SERVER_NOT_EXECUTABLE`; `bad-cwd`/`os-error` → `LAUNCH_ERROR`.
- **Shebang.** Read at most 256 bytes; if they start with `#!`, strip a trailing CR and parse. `/usr/bin/env [-S] [VAR=val …] NAME [args]` resolves `NAME` on the effective PATH; an absolute interpreter must exist and be executable. A missing interpreter is `INTERPRETER_MISSING` (error). ELF/Mach-O magic or no shebang means no interpreter. Not recursive.
- **Children's env.** Children get the effective env explicitly, through `ServerSpec.env` as server-spec passes it to `launch`.
- **Failed primary: no promotion** (R12, D-13). If `servers[0]` failed pre-flight, the live session is skipped and every other server is `not-started`; the primary's error finding says what to fix. Promoting the next server would shift positions that logic classes bind (`Vue3Logic`: `self.vue = servers[0]`, `presets/vue.py:163-164`; server-spec rule 5). A failed secondary is left out and the rest run. If no server passed, the live session is skipped.

### 4. Environment and client profiles

**Env sources.** The default is to inherit. `--env-from-systemd` parses the `KEY=VALUE` lines and unescapes `$'…'` values. If `systemctl` is missing or fails, the result is exit 2. The env applies to `os.environ` (check is one-shot) and so to the children. JSON `env.source` is `inherit` or `systemd`, plus `path_override: bool`.

**Profiles:**

| Aspect | `generic` | `kate` (26.08.3) |
|---|---|---|
| `clientInfo` | `{name: "rass-check", version}` | absent |
| `general.positionEncodings` | `["utf-16"]` | absent |
| `workspace.configuration` / `workspaceFolders` | true / `[root]` | true / omitted (rootUri + rootPath) |
| Other capabilities | a full set | Kate's set (research 05 §5) |
| `shutdown` | request with an id; wait up to `SHUTDOWN_REPLY_TIMEOUT_S` for the reply, then `exit` | **id-less** `{"method":"shutdown"}`, then `exit` at once (`lspclientserver.cpp:1723-1737`) |
| `null` reply | `window/workDoneProgress/create`, `client/registerCapability`, `client/unregisterCapability`, every `*/refresh` | exactly `window/workDoneProgress/create`, `client/registerCapability`, `workspace/semanticTokens/refresh` (`:2249-2313`) |
| MethodNotFound | any other unknown request | everything else, including `workspace/diagnostic/refresh`, `workspace/inlayHint/refresh`, `workspace/codeLens/refresh` |

- **Both profiles answer locally:** `workspace/applyEdit` → `{applied: false, failureReason: "rass check is read-only"}` plus `APPLY_EDIT_REFUSED` (warn); `window/showDocument` → `{success: false}`; `window/showMessageRequest` → `null` (kate: `{}`, as Kate's source sends, C-24); `workspace/workspaceFolders` → `[root]` (kate: `null`).
- **`MAX_REQUESTS = 5`.** Kate's source has `MAX_REQUESTS = 5` for pending server→client request ids; when a new request arrives at the cap, the oldest is evicted (`lspclientserver.cpp:2213`) and its reply is never sent. check answers every request immediately, so it never reaches that cap. The profile records the cap in JSON (`client.max_pending_server_requests: 5`) and in the report header. Simulating eviction is deferred.
- **Config semantics (Kate's, both profiles):** a `section` of `''` or none gives the whole settings object; a dotted section is walked key by key, and a missing key gives `null`; with no `--settings` every item is `null`. The answer passes through rass's `rass` overlay (`frassum.py:387-413`) as in real use. check records `answer_kind` (`null|object|array|scalar`) and `answer_keys` (a count) after the overlay. Values are never printed or put in JSON.
- **`CONFIG_ANSWERED_NULL` (warn).** Raised when a `null` answer is followed within `--settle-ms` by an error-level `logMessage` from the same server.

### 5. Recording

#### 5.1 Hooks

These are existing hooks on the recording subclass. There are no core changes beyond R3. `shutdown` bypasses the hooks (core-protocol §2.1), so per-server `shutdown_ms` is read from core-protocol's `Server.shutdown_ms` after the session (§5.2).

| Hook | Records |
|---|---|
| `on_server_response` (`rassum.py:667-673`) | per server: payload or error and elapsed ms; for `initialize`, `serverInfo` and capabilities |
| `on_client_request` | the server list it returns for each hover, i.e. the **targeted** servers (§5.4) |
| `on_server_notification` (`rassum.py:692-694`) | `logMessage`/`showMessage` (types 1–2 in the report; all, up to 200, in JSON), and `publishDiagnostics` count and first arrival in ms |
| `on_server_request` / `on_client_response` | configuration sections asked and the kind of answer; the methods of `client/registerCapability` |
| `on_launch` (R3) | pid, label, start time; the handle for the stderr tail (logging's ring buffer) and the returncode |

#### 5.2 Per-server summary

Status (`ok | missing | not-executable | interp-missing | launch-error | timeout | init-error | crashed | not-started`), `init_ms`, `serverInfo` as given (or `NO_SERVER_INFO`, info), a capability summary (truthy provider keys, trigger characters, executeCommand count, `positionEncoding`), configuration sections asked, warn/error log lines, `shutdown_ms` (time from rass's `shutdown` sent to the server's reply, from core-protocol; `null` if no reply in `SHUTDOWN_REPLY_TIMEOUT_S`; R2, B-Q4), and the stderr tail (5 lines in the report, up to 50 in JSON). A `logMessage` of type 1 gives `SERVER_LOG_ERROR` (warn). Type 2 gives `SERVER_LOG_WARN` (info).

#### 5.3 Routes section (soft, once `preset-routing` exists)

The section appears only when the preset declares `routes` or `--route` is given (R12, D-12). Every `LspLogic` has a `routes` attribute from response-aggregation on (`NO_ROUTES`), so the attribute is not the gate. Otherwise the section is absent and JSON `routes` is `null`. It replaces preset-routing's dropped `--print-routes` (D10, A-m11, B-C4).

For each family, with the capabilities recorded at `initialize`, a row gives the route word (or `default`) and the targets from `select_targets(method, method_spec(method), candidates(method, spec, None), None)`, the call that drives advertisement. A family in `LspLogic.intercepts` shows `code` instead.

No handler is called on a throwaway instance, and there is no `vars()` diffing. JSON: `routes: [{family, route, targets: [label] | "code"}] | null`.

#### 5.4 Hover sample

One hover per FILE, at `--position` or else at the first identifier (a Unicode identifier, `[^\W\d]\w*`). The heuristic skips lines that are blank, comments (`#`, `//`, `/*`, `--`, `;`) or imports (including `const x = require(…)`), block comments and Python docstrings, and steps over leading keywords (`def`, `class`, `fn`, `export const`, …) so the hover lands on a name.
- Per **targeted** server (R12, C-6): the servers in the list the recorder's `on_client_request` returned for that hover. `{ms, kind: result|null|error|timeout|not-routed, chars}` (`timeout`: a target gave no reply within `--settle-ms`). Every other live server is `not-routed`, with no finding. Before response-aggregation (step 2) hover targets the primary only; from step 3 it reaches every hover-capable server. An error gives `REQUEST_ERROR` (error), a timeout `REQUEST_TIMEOUT` (warn). Non-UTF-8 or over 1 MiB FILEs give `FILE_SKIPPED` (warn).
- languageId comes from a fixed extension table (py, pyi, ts, tsx, js, jsx, vue, css, scss, less, html, json, md, rs, go, lua, sh, toml, yaml, c, cpp, nix).
- check never sends `didChange`, `didSave`, `codeAction`, `executeCommand`, formatting or `*/resolve`.

### 6. Crashes, timeouts and cleanup

- **Crash: report and stop. No re-run.** Before crash-isolation any server death raises `ServerCrashed(label, returncode)` out of `run_multiplexer`. After it, a primary death raises it, and a secondary death is seen as a returncode on the `on_launch` proc. Either way, check marks that server `crashed` with its `returncode` and stderr tail (`SERVER_CRASHED`, error), keeps everything already recorded, skips the remaining samples, and goes straight to shutdown and cleanup. The user can re-run without that server.
- **Init timeout / error.** No `initialize` reply in `--timeout-ms` is `timeout` (`INIT_TIMEOUT`); an error reply is `init-error` (`INIT_ERROR`). Both are errors. `LaunchFailed` (a race after pre-flight) gives `LAUNCH_ERROR` per `ServerLaunchError` in `errors`. The `--timeout-ms` timer is check's own, started when check sends `initialize`; a server with no recorded `initialize` reply when it fires is `timeout`. check also passes `--timeout-ms` as rass's `initialize_timeout_ms`. A primary that times out ends the live session: the samples are skipped and cleanup runs.
- **Signals** (R12, C-12). `check.main` installs the SIGINT/SIGTERM handlers (as `main` does, core-protocol §2.5); the handler records the signum and sets the `stop` event passed to `run_multiplexer(..., stop=...)`, which runs core-protocol's collapsed signal schedule. check then runs cleanup step (2)–(3), prints **no partial report** (human or `--json`), and returns `128 + signum`: 130 for Ctrl-C, 143 for SIGTERM.
- **Cleanup** runs in `finally` on every exit path, signals included: (1) if initialized and no signal arrived, the profile's shutdown and `exit`, with `EXIT_GRACE_S` for the session to end; (2) each `on_launch` proc still alive gets `killpg(SIGTERM)` (check launches with `new_process_group=True`), `TERM_GRACE_S`, then `killpg(SIGKILL)` (Windows: `terminate()`/`kill()`); (3) reap all. When `check.main` returns, no child or grandchild is alive.

### 7. Output

- All output goes through `emit()`, which writes to the fd returned by `protect_stdout()` (CONVENTIONS §stdout). `--help` and usage errors are printed before `protect_stdout()` runs.
- **Human report.** A header (rass version, `sys.executable`, `which rass` on the effective PATH, preset path, logic class, root, profile, env source, PATH added by the preset), then SERVERS, CONFIGURATION, FILES (with FILEs), ROUTES (soft), FINDINGS, RESULT. Colour only when the output is a TTY and `NO_COLOR` is unset.
- **`--json`.** One object, schema `rass-check/1`. Adding fields keeps `/1`; removing or renaming a field moves to `/2`.

```jsonc
{ "schema": "rass-check/1", "exit_code": 0|1|2|3,
  "rass": {"version": str, "python": str, "executable": str, "which_rass": str|null},
  "preset": {"name": str|null, "path": str|null, "logic_class": str},
  "client": {"profile": "generic"|"kate", "max_pending_server_requests": int|null},
  "root": str, "env": {"source": "inherit"|"systemd", "path_override": bool,
                       "path_before_preset": [str], "path_added_by_preset": [str]},
  "servers": [{"index": int, "label": str, "cmd": [str], "resolved": str|null,
               "interpreter": {"name": str, "resolved": str|null}|null, "status": str,
               "init_ms": int|null, "returncode": int|null, "server_info": object|null,
               "capabilities": object|null, "config_sections": [{"section": str|null,
               "answer_kind": str, "answer_keys": int}], "log": [{"type": int, "message": str}],
               "shutdown_ms": int|null, "stderr_tail": [str]}],
  "routes": [{"family": str, "route": str, "targets": [str]|"code"}]|null,
  "files": [{"path": str, "language_id": str, "position": [int, int]|null,
             "hover": [{"server": str, "ms": int|null, "kind": str, "chars": int|null}]}],
  "findings": [{"level": "error"|"warn"|"info", "code": str, "server": str|null,
                "message": str, "hint": str|null}],
  "internal_error": str|null }
```

The finding codes are a closed set (`check.FINDING_CODES`): every code named in this spec, plus `RASS_EXECUTABLE_MISMATCH` (info: the `rass` on the effective PATH is not the running install).

### 8. Exit codes

| Code | Meaning |
|---|---|
| 0 | No error findings (warnings allowed). |
| 1 | At least one error finding: missing binary or interpreter, not executable, launch error, crash, init timeout or error, request error, preset import error. |
| 2 | Usage: bad flags, preset not found, `--settings` unreadable or its key not inferable, `systemctl` unavailable, no servers. |
| 3 | Internal error in check. The traceback goes to stderr. With `--json`, an object with `internal_error` is still printed. |
| 130 / 143 | SIGINT (Ctrl-C) / SIGTERM: cleanup ran, no report printed (§6). |
| 77 | Never produced (`test/run-all.sh` reserves it for skip). |

## Testing Strategy

Each `run.sh` runs `python -m rassumfrassum check … --json > out.json`, then an `assert.py` that asserts on outcomes. Fake servers are `run_toy_server` scripts with the upstream-fixes harness H flags (`--record`, `--pid-file`, `--spawn-grandchild`, `--crash-on`) and `pid_alive`; fixture executables are committed with mode 755. POSIX-only scenarios `exit 77` on Windows. At most one `TIMEOUT_SCALE`'d bound per test.

| Scenario | Setup | Asserts |
|---|---|---|
| `check-unit` | `unit.py` (pure functions, R13) | Shebang parser cases: `env node`, `env -S node --x`, `env A=1 node`, absolute path, CRLF, ELF, none. Also: `show-environment` parser including `$'…'`; Kate config semantics; languageId table; position heuristic; JSON shape validator; the kate profile's shutdown sequence is exactly `[{"jsonrpc":"2.0","method":"shutdown"}, {"jsonrpc":"2.0","method":"exit"}]` (no `id`; C-11); Routes gate (no `routes`, no `--route` → no section). |
| `check-ok` | Two fake servers with different `serverInfo`, from a scenario-local `toys.py` preset with dict entries named `s1`/`s2` | Exit 0. Both `ok` with their own `server_info`, `init_ms` a number, `shutdown_ms` a number or `null`, labels `s1`, `s2`, no error findings, `routes == null` (at every step: no `routes` declared). |
| `check-missing-binary` | Servers come from a scenario-local `toys.py` preset with dict entries named `s1`/`s2`. Run 1: s1 a toy server, s2 `rass-check-no-such-ls`. Run 2 (failed primary): s1 `rass-check-no-such-ls`, s2 a toy server. | Run 1: exit 1; `SERVER_BINARY_MISSING` with the PATH dirs in the message; s2 `missing`; s1 `ok`. Run 2: exit 1; s1 `missing` + `SERVER_BINARY_MISSING`; s2 `not-started`; no live session (no `init_ms`, no `files[].hover`) (R12, D-13). |
| `check-bad-shebang` | Run 1: `bin/bad-interp-ls` with `#!/usr/bin/env rass-check-no-such-interp`. Run 2: `--path "$PWD/empty"` with a `#!/usr/bin/env python3` server given by absolute path. | Exit 1 both times. `INTERPRETER_MISSING` naming the interpreter; status `interp-missing`; `pgrep -f bad-interp-ls` is empty (never spawned). Run 2 is the node-under-systemd case with python3. |
| `check-env-path` | `preset.py` prepends `$TESTDIR/bin` at import; `--path /usr/bin:/bin`; the server exists only in `bin/` | Exit 0. `path_added_by_preset == [bin]`, `path_before_preset == ["/usr/bin","/bin"]`, `resolved` under `bin/`. |
| `check-env` | A fake `bin/systemctl` printing `PATH=/rass-check-marker` is put first on PATH. Servers are given by absolute path (`"$(command -v python3)"`). Run 2 adds `--path /usr/bin:/bin`. Run 3 uses a `systemctl` that exits 1. | Run 1: `env.source == "systemd"`, `path_before_preset == ["/rass-check-marker"]`, servers `ok`. Run 2: `path_override: true`, `path_before_preset == ["/usr/bin","/bin"]`. Run 3: exit 2. |
| `check-init-timeout` | Run 1: s2 `--initialize-delay 3000`; `--timeout-ms 1000`. Run 2: s2 answers `initialize` with an error. Run 3: s1 (primary) `--initialize-delay 60000`; `--timeout-ms 1000`. | Run 1: exit 1. s2 `timeout` + `INIT_TIMEOUT`; s1 `ok`. Run 2: s2 `init-error` + `INIT_ERROR`. Run 3: exit 1; s1 `timeout` + `INIT_TIMEOUT`; no `files[].hover`; check returns within one scaled bound and no recorded pid is alive. |
| `check-crash` | s2 `--spawn-grandchild --pid-file P` writes `MARKER-STDERR`, then crashes after `initialized` | Exit 1. s2 `crashed`, `returncode` not null, `stderr_tail` has `MARKER-STDERR`. s1's `initialize` record is kept. After exit no pid in `P` (s2 and its grandchild) is alive (`pid_alive`, one scaled bound) (C-10). Passes before and after crash-isolation. |
| `check-config-sections` | The server asks for `['', 'a.b', 'c']`. Run 1 has no settings. Run 2: `--settings kate-settings.json --settings-key python` holding `"token": "SECRET-123"`. | Run 1: all `null`, plus `CONFIG_ANSWERED_NULL`. Run 2: `object`, `scalar`, `null`. `SECRET-123` is in neither stdout nor stderr. |
| `check-logmessage` | Servers from a scenario-local `toys.py` preset with dict entries `s1`/`s2`; s2 sends `logMessage` types 1, 2, 3 | `SERVER_LOG_ERROR` with `server: "s2"`, and `SERVER_LOG_WARN`. The type-3 text is not in the human output. |
| `check-hover-sample` | Case 1 (step 2): `sample.py`; s1 returns an error for hover; s2 has no `hoverProvider`. Case 2 (added at step 3, response-aggregation): s1 answers hover, s2 (with `hoverProvider`) returns an error. | Case 1: s1 `error` + `REQUEST_ERROR`; s2 `not-routed` and no `REQUEST_TIMEOUT`; `position` printed. s2 is never a target, so case 1 holds at every later step. Case 2: s1 `kind: result` with `chars > 0`; s2 `error` + `REQUEST_ERROR` (R12, C-6, C-29). |
| `check-readonly` | The server sends `workspace/applyEdit` after `didOpen` and echoes the reply to stderr | `applied: false`; `APPLY_EDIT_REFUSED`; every fixture file's sha256 unchanged and no new files. |
| `check-json-stdout-clean` | The preset `print()`s at import; the servers chatter on stderr | `json.load(stdout)` succeeds, and stdout is exactly one document. |
| `check-kate-profile` | `--client kate`. The server `--record`s what it receives, then sends `workspace/semanticTokens/refresh`, `workspace/diagnostic/refresh`, `window/workDoneProgress/create` and `window/showMessageRequest`. | What the profile wrote is asserted in `check-unit` (id-less `shutdown`, then `exit`). The server's record shows rass's **id'd** `shutdown`, then `exit` (U1 intercepts the id-less one; C-11). The replies are `null`, MethodNotFound (-32601), `null` and `{}`. The initialize params have no `clientInfo`. JSON `max_pending_server_requests == 5`. rc 0. |
| `check-sigint` (POSIX) | s1 `--spawn-grandchild --pid-file P`; the session is held open by s1 `--initialize-delay 60000` (harness H), or by `--settle-ms 60000` plus one FILE once FILE handling lands; `run.sh` sends SIGINT to check once P holds both pids; run 2 sends SIGTERM | Run 1: exit 130; stdout empty (no partial report, also with `--json`); no pid in P alive after one scaled bound. Run 2: exit 143, same checks (R12, C-12). |
| `on-launch-called` | In-process `driver.py`: `run_multiplexer` with two toy servers and `on_launch=rec.append` | `rec` has one entry per server, in launch order, each with a live pid while the session runs. |
| `check-usage-errors` | — | Unknown preset gives 2 + `PRESET_NOT_FOUND`; a missing `--settings` file gives 2; no servers gives 2; `--help` gives 0 with usage on stdout. |
| `check-routes` (soft) | A preset with a `routes` table: hover `all`; codeAction default. Run 2: no `routes` in the preset, `--route hover=s2`. `exit 77` until preset-routing exists. | `routes` has hover → `["s1","s2"]` and codeAction → `default` with the capable targets. Run 2: the section is present with hover → `["s2"]` (R12, D-12). |

**Manual (this machine):** US1's command flags `INTERPRETER_MISSING node` until node is on the systemd PATH, then is clean. US2's command shows the css `validProperties` error attributed to css, with `CONFIG_ANSWERED_NULL`.

## Behaviour changes

Source for `capability-map.md` §Behaviour changes, the single sign-off list (R0).

**(a) User-visible changes at this step.**
- New subcommand `rass check`. It shadows a user preset named `check`, which stays reachable as `rass ./check.py`; when `~/.config/rassumfrassum/check.py` exists, `rass check` prints one info line saying so.
- `run_multiplexer` gains `on_launch` (R3). Normal mode passes `None`: no change to `rass` sessions.

**(b) Existing scenarios whose expectations change at this step.**
- None. No existing or earlier-module scenario runs `rass check`, and `on_launch=None` keeps normal mode unchanged (Success Criterion 1).
- `check-hover-sample` gains case 2 at step 3 (response-aggregation); case 1 is unchanged then. This is an addition, not a change.

## Boundaries

- **Always:** kill every launched process group on every exit path, signals included; answer `workspace/applyEdit` with `applied: false`; observe only through recorder hooks that call `super()`; write only through `emit()`; report the kind of each config answer, never its value.
- **Ask first:** letting R3 change normal-mode behaviour; adding profiles beyond `generic`/`kate`; defaulting `--root` to anything but cwd.
- **Never:** write, create or delete files under `--root`; send edits, `executeCommand`, `didChange` or `didSave`; print `--settings` values or env values other than PATH; re-run the session after a crash; promote a secondary to primary; print a partial report after a signal; exit with 77.

## Success Criteria

1. `rass check …` and `python -m rassumfrassum check …` reach `check.main`. Every existing `test/` scenario is unchanged (`test/run-all.sh` green).
2. A missing binary or shebang interpreter is reported with code, label, interpreter name and the PATH searched, without spawning that server. The other servers still run (`check-missing-binary`, `check-bad-shebang`).
3. PATH is computed after `--env-from-systemd`/`--path` and after preset import, and the preset's additions are reported (`check-env-path`, `check-env`).
4. Per started server, JSON has status, `init_ms`, `shutdown_ms`, raw `server_info`, capabilities, stderr tail and warn/error logs, attributed by `label` (`check-ok`, `check-logmessage`).
5. Timeout, crash (with returncode) and init error are distinct. A crash keeps the other servers' records and stops (`check-init-timeout`, `check-crash`).
6. Config sections are recorded with answer kinds only. No secret reaches any output (`check-config-sections`).
7. The kate profile writes an id-less `shutdown` then `exit` (`check-unit`); the server receives an id'd `shutdown` then `exit`; refresh and `showMessageRequest` replies match Kate 26.08.3 (`check-kate-profile`).
8. `--json` stdout is exactly one valid `rass-check/1` document, even when the preset prints (`check-json-stdout-clean`).
9. Exit codes follow §8 in every scenario, 130/143 included. 77 is never produced.
10. After check returns, no server or grandchild is alive (`check-crash`, `check-bad-shebang`, `check-sigint`).
11. No file under `--root` changes (`check-readonly`).
12. ruff and basedpyright (`standard`) pass. There is no new runtime dependency.
13. Hover is reported only for targeted servers; others are `not-routed` and never produce `REQUEST_TIMEOUT` (`check-hover-sample`).
14. If the primary fails pre-flight, no live session runs and no server is promoted (`check-missing-binary` run 2).
15. Ctrl-C / SIGTERM: cleanup runs, stdout stays empty, exit 130 / 143 (`check-sigint`).
16. The Routes section appears only when the preset declares `routes` or `--route` is given (`check-ok`, `check-routes`).

## Out of Scope (Deferred)

- Routing probe (calling handlers on a throwaway logic, `vars()` diff): the static route table covers the common case (D11).
- Capability-conflict report: useful but not tied to either recorded incident (D11).
- `--env-from-pid`: Linux-only, and systemd covers Kate. Its future test must use `env -i PATH=/rass-check-marker /bin/sleep 30 &` (A-m8, E5).
- `minimal` profile: a regression probe for #60, not a user need (D11).
- Sample requests beyond hover (completion, definition, symbols, formatting): hover proves routing end to end (D11).
- Separate `check_*.py` modules: one file until it outgrows 800 lines (D11).
- `--static` (pre-flight only): pre-flight already runs first, and the live run adds the value.
- `--strict`, `--all-routes`, `--requests`, `--language-id`, `--stderr-lines`: not needed for the two incidents.
- Simulating Kate's `MAX_REQUESTS` eviction: check answers immediately, so the cap is never reached.
- `eglot`/`lsp-mode` profiles and `--client FILE`: no recorded incident.
- `--trace FILE`: needs a write-location policy.
- Real-server scenarios (`check-python-real`, `check-ts-real`): the machine-specific manual checks cover them.
- doc-filters columns (per-language servers): land with doc-filters as additive fields.

## Open Questions

1. *(Resolved, round 3, R12/D-14: check passes `initialize_timeout_ms`, `--logic-class`, `--stream-diagnostics` and `--drop-tardy` through `opts`, which is keyword-only in the CONVENTIONS `run_multiplexer` signature.)*
2. **Subcommand shadowing.** Recommendation: keep `rass check`, with the info line when a user preset named `check` exists.
3. *(Resolved, round 3, R12/D-13: no promotion. If `servers[0]` fails pre-flight, the live session is skipped; §3.)*
4. **Default config answer.** Recommendation: `null`. It is what Kate sends and it reproduced the kate-css failure.
5. **Kate `workspaceFolders`.** Recommendation: omit it (Kate's `useWorkspace=false` default). A project-mode variant can come later.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-m7, B-m2 (R1/R2 already owned by server-spec) | Fixed: R1, R2, R4 deleted; R3 `on_launch` kept | Assumptions 2, 4 |
| A-m8 (`env -i … sleep` fails, E5) | Fixed: `--env-from-pid` deferred with `/bin/sleep` noted. Its replacement `check-env` uses absolute server paths. | Deferred, `check-env` |
| A-m9 (Kate refresh replies, `MAX_REQUESTS`) | Fixed: exact methods listed; cap noted | §4, `check-kate-profile` |
| A-m11, B-C4 (`--print-routes` duplicates check) | Fixed: soft static ROUTES section replaces it | §5.3, `check-routes` |
| A cross-spec 1 (Kate id-less `shutdown`) | Fixed: kate profile sends it; round 3 (C-28): proved in `check-unit` (what the profile wrote) and `check-kate-profile` (the server sees an id'd `shutdown`) | §4, `check-unit`, `check-kate-profile` |
| B-M3 (`new_session` owner), §5 OQ7 | Fixed: server-spec's `launch(new_process_group=...)`; OQ7 deleted | Assumption 2, §6 |
| B-M6 (undefined interfaces: `argv`, `ServerLaunchError` shape, `MultiplexerError`, `describe_route`) | Fixed: `ServerSpec.cmd`, `ServerLaunchError` reasons, `LaunchFailed`, `ServerCrashed(label, returncode)`, `routes`/`select_targets` | Assumption 2, §3, §5.3, §6 |
| B-M8 (stdout under `protect_stdout()`) | Fixed: `emit()` writes through the saved fd; help and usage before | §2 step 2, §7 |
| B-m3 (too many flags, files, re-run loop) | Fixed: one file, 15 flags (13 rows, one with three pass-through flags; corrected in round 3, C-31), two profiles, no re-run | whole spec, Deferred |
| B-m4 (build order) | Taken: step 2. Round 3 (C-29): hover is per targeted server, so `check-hover-sample` passes at step 2; the two-server case is added at step 3 | header, §5.4 |
| A cut (crash re-run) | Taken: report and stop | §6 |
| C-6, C-29 | Fixed: hover reported per targeted server; non-targets `not-routed`; `check-hover-sample` case 1 passes at step 2, case 2 added at step 3 | §5.1, §5.4, Testing |
| C-10 | Fixed: grandchild via harness `--spawn-grandchild --pid-file` and `pid_alive` | `check-crash` |
| C-11, C-28 | Fixed: profile output asserted in `check-unit`; server record asserts id'd `shutdown` then `exit` | `check-unit`, `check-kate-profile` |
| C-12 | Fixed: `check.main` installs handlers, passes `stop`; Ctrl-C cleans up, no partial report, exit 130 (SIGTERM 143); exit-code table row | §6, §8, `check-sigint` |
| C-21, D-14, D-28 | Fixed: stale OQ1 text replaced; `opts` keyword-only per CONVENTIONS | Assumption 4, Open Questions |
| C-22 | Fixed: real dependencies listed (server-spec, logging, core-protocol, harness H; soft RA and preset-routing) | header |
| C-24 | Fixed: `:1723-1737`; Kate answers `showMessageRequest` with `{}`; `MAX_REQUESTS = 5` with eviction at `:2213` | §4, `check-kate-profile` |
| C-31 | Fixed: flag count corrected; `--files` row added | §1 |
| D-05, D §3.4 (check-command row) | Fixed: Behaviour changes section (shadowing of a preset named `check`) | Behaviour changes |
| D-12 | Fixed: Routes gate is "preset declares `routes` or `--route` given", not the `routes` attribute | §5.3, `check-routes`, `check-ok` |
| D-13 (and OQ3) | Fixed: no promotion; live session skipped when `servers[0]` fails pre-flight; `PRIMARY_EXCLUDED` removed | §2, §3, Open Questions, `check-missing-binary` |
| D-27 (B-Q4), R2 | Fixed: per-server `shutdown_ms` reported (from core-protocol's `Server.shutdown_ms`) so the user can measure exit times; editor-docs tells them to run it once | §5.1, §5.2, §7 |
