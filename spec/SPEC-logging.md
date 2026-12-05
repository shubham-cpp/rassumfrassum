# Spec: logging — V1

Status: approved 2026-12-04 (round 3; slimmed per `spec/revision-decisions.md` D10, revised against R0, R5, R12)

Module id `logging` (see `spec/capability-map.md`). Inherits `spec/CONVENTIONS.md` and states only deltas. Names (`fatal()`, constants, exceptions) are those of CONVENTIONS §Interfaces.
Research: `06-editor-integration-logging-toml.md` (b), F1–F3, F14; `07-lsp-spec-audit.md` P13; `01-crash-isolation.md` (ring buffer).
Depends on: `upstream-fixes` U6 and U11, `server-spec`. Consumed by: `core-protocol` (`flush_logs()` in its signal handler), `crash-isolation` (ring buffer, crash report), `check-command` (stderr tail, saved protocol fd).

## Assumptions

1. **U6 and U11 are owned by `upstream-fixes`** (D1) and have landed. U6: child stderr is always drained, and discarded under `--quiet-server` (the hang threshold is about **192 KiB**, review A E3). U11: error-level messages are visible at `--log-level warn` via an `error()` helper. This module builds on both and does not re-own them.
2. `server-spec` has landed: `Server.label` is stable, `ServerLaunchError.__str__` is the launch-error text, and `main.py` emits fatal lines through a private `_fatal()` that this module replaces with `fatal()`.
3. The default `--log-level` stays `event`, and the default child stderr handling stays "forward at INFO with a `[label]` prefix".
4. No thread is added. The file sink writes synchronously (D10).
5. Windows `os.dup2(2, 1)` also updates `STD_OUTPUT_HANDLE` (the MS CRT `_dup2` does this for fds 0–2). This is verified by `preset-print-stdout` on windows-latest and is not assumed beyond that.

## Objective

Make rass diagnosable from every editor without corrupting the protocol.

Defects addressed (verified at `e503f74`):

- **No final word on failure.** "Fatal error" (`main.py:171`, `rassum.py:718`) and the usage message (`main.py:158-160`) go through `log` = `info` (`util.py:70`). At `warn` or `silent` a non-zero exit is unexplained.
- **F3:** stdout is the protocol channel (`stdio.py:104-106` Unix, `:75-76` Windows). A `print()` in a preset, or a preset's subprocess, writes into it.
- **F14:** the only sink is stderr (`util.py:41-47`). Neovim logs every stderr chunk at ERROR; Kate shows it in the Output tab.
- **Crash context:** "Server … died unexpectedly" (`rassum.py:588`) carries no exit code and no stderr tail.
- **P13:** with N servers, forwarded `window/logMessage`, `$/logTrace`, `window/showMessage` and `window/showMessageRequest` do not say which server sent them.

User stories:

- **Kate user at `--log-level warn`:** ty panics. Kate's Output tab shows the exit code and the last stderr lines including the panic, then `rass: fatal: server 'ty' exited with code 101`.
- **Kate user debugging:** sets `RASS_LOG_FILE=/tmp/rass.log` in the environment (no `AllowedServerCommandLines` re-approval) and gets a full event trace, while the editor stays quiet.
- **Any user at `silent`:** a missing binary still prints exactly one `rass: fatal: …` line.
- **Eglot user with two servers:** `*Messages*` shows `[ruff] …` vs `[basedpyright] …`. A single-server session is not prefixed.
- **Preset author:** a stray `print()` or `subprocess.run("npm root -g")` goes to rass's stderr, never into the JSON-RPC stream.

## Tech Stack (delta)

None. Standard library only: `os`, `io`, `atexit`, `collections.deque`, `msvcrt` (Windows only).

## Commands (delta)

```bash
rass --log-level warn --log-file /tmp/rass.log python    # manual
RASS_LOG_FILE=/tmp/rass.log rass --log-level silent python
```

## Project Structure (delta)

```
src/rassumfrassum/util.py       fatal(), flush_logs(); _log fans out to stderr + file sink
src/rassumfrassum/logsetup.py   NEW: log-file sink, protect_stdout(), attribute_message()
src/rassumfrassum/srvstderr.py  NEW: StderrRing, drain_stderr(), exit_report()
src/rassumfrassum/stdio.py      create_stdout_writer(proto) takes the saved protocol file
src/rassumfrassum/main.py       --log-file, --server-stderr; protect_stdout(); _fatal → fatal
src/rassumfrassum/rassum.py     drain via srvstderr; exit report at the :588 site
src/rassumfrassum/frassum.py    attribute_message() before forwarding (:514, on_server_request)
```

## Code Style (delta)

Keep the prefix-letter format (`util.py:41-47`). `fatal()` is not a level: it bypasses the level check.

```python
def fatal(msg: str) -> None:
    """One line to stderr at any level, incl. silent (CONVENTIONS fatal)."""
    line = f"rass: fatal: {msg}"
    print(line, file=sys.stderr, flush=True)
    _file_sink(line, flush=True)
```

## Design

### 1. Flags and env

| Flag | Env | Default | Meaning |
|---|---|---|---|
| `--log-level L` | — | `event` (unchanged) | stderr level: `silent\|warn\|info\|event\|debug\|trace` |
| `--log-file PATH` | `RASS_LOG_FILE` | none | Append-only file sink. CLI wins over env. |
| `--server-stderr M` | — | `log` | `log\|discard\|inherit` (§4) |
| `--quiet-server` | — | off | Alias for `--server-stderr=discard`, kept forever. |

The file sink records at `event`, or at `--log-level` when that is more verbose (`debug`, `trace`). There is no separate file level in V1.

### 2. `fatal()` and exit paths

- `fatal(msg)` (CONVENTIONS) writes `rass: fatal: <msg>` to stderr whatever the level, **including `silent`** (old OQ5, resolved per D10 and B §5), and to the file sink, flushed. The line has no timestamp prefix, so tests and users can match it exactly.
- Every non-zero exit decided by rass because something failed emits **exactly one** `fatal()` line per cause: config errors, each launch error, server death, a hung server (core-protocol calls `fatal()` itself; after crash-isolation a hung secondary is a death instead), other `MultiplexerError`, usage (`no servers given; usage: rass [OPTIONS] -- <server> …`), a closed fd 1. The texts belong to their owners (server-spec §6 for config, launch and crash; core-protocol for the hung server).
- **Silent on purpose** (R12, D-18): `exit` without a prior `shutdown` (rc 1, U1) and signals (143 for SIGTERM, 130 for SIGINT). These exits are what the client or the user asked for, so they print no `fatal()` line. They are logged at `info` like any other lifecycle event. Example shared with server-spec: `rass: fatal: cannot launch server 'eslint' (vscode-eslint-language-server --stdio): 'vscode-eslint-language-server' not found in PATH=/usr/bin:/bin`.
- **Every rass exit path goes through normal interpreter exit** (`return` from `main`, `sys.exit`, or `SystemExit` raised from a signal callback), never `os._exit` (A-m17). `atexit.register(flush_logs)` is installed when the sink opens.
- **Signals.** `flush_logs()` is safe to call from an event-loop signal callback. core-protocol's SIGTERM/SIGINT handler calls it as its last step before exiting `128+signum` (D2 step 4). Until core-protocol lands, logging installs a minimal POSIX handler via `loop.add_signal_handler(SIGTERM, ...)` that raises `SystemExit(143)` so `atexit` runs. core-protocol replaces it.

### 3. File sink

- Opened with `os.open(path, O_WRONLY|O_APPEND|O_CREAT, 0o600)` and wrapped in a buffered text file. The parent directory must exist; there is no auto naming.
- Lines carry the date: `{prefix}[YYYY-mm-dd HH:MM:SS.mmm] {msg}`. stderr format is unchanged.
- **warn+ records (`W`, `E`, `fatal`) are written and flushed synchronously** before `_log` returns, so they survive a SIGKILL from the editor (Kate KILLs about 200 ms after its TERM: `stop()`, `lspclientserver.cpp:1920-1931`, called from the destructor `:1439-1442`). Lower levels are buffered and flushed when the buffer fills, on any warn+ line, by `flush_logs()` and at exit. There is no `fsync`.
- An open or write error disables the sink and writes one `error()` line to stderr. It never raises into the message loop.
- Appending is the only operation: rass never rotates, truncates or deletes log files in V1.

### 4. Child stderr (`--server-stderr`)

Built on U6's always-drained reader, which this module moves to `srvstderr.drain_stderr`.

| Mode | Child `stderr=` | Drained | Ring buffer | Output |
|---|---|---|---|---|
| `log` | PIPE | yes | yes | INFO `[label] line` (today, `rassum.py:100`) |
| `discard` | PIPE | yes, dropped | yes | nothing |
| `inherit` | `None` | the editor drains | no | raw on rass's stderr |

The drain reads with `readuntil(b'\n')`, not `readline()` (C-7). `readline()` turns an over-limit line into `ValueError` after the bytes are gone, and at HEAD the generic `except` then ends the drain for good. On `LimitOverrunError` (a line over 64 KiB, the asyncio `StreamReader` limit) the drain reads `err.consumed` bytes with `read(n)`, keeps them as the head of the line, and continues discarding until the next `\n`; the line is recorded once, truncated (and cut again to the ring's `max_line`). The drain then continues with the next line. Lines are UTF-8 with `errors="replace"`. Any other read error is logged at debug and ends the drain; it never raises into `gather`.

### 5. Crash ring buffer and report (interface for `crash-isolation`)

```python
class StderrRing:                       # srvstderr.py
    def __init__(self, max_lines=200, max_bytes=65536, max_line=4096): ...
    def append(self, line: str) -> None # truncates to max_line; evicts oldest
    def tail(self, n: int | None = None) -> list[str]
    total_lines: int                    # ever appended, incl. evicted

async def drain_stderr(stream, label: str, mode: StderrMode, ring: StderrRing) -> None
async def exit_report(proc, *, n: int = 20, eof_timeout_s: float = 1.0) -> str
    # waits for stderr EOF (at most eof_timeout_s), then: "server 'ty' (ty server) exited with code 101
    # after 3.2s; last 20 of 347 stderr lines:\n  | …" (signal name on POSIX;
    # "(stderr inherited, not captured)" for inherit)
```

- `InferiorProcess` gains `ring`, `stderr_task` and `started_at` (monotonic).
- At the `rassum.py:588` site: `error(await exit_report(proc))`, then `ServerCrashed(label, returncode)` propagates and `main` emits the one `fatal()` line.
- `crash-isolation` later moves the `exit_report` call into its death handler and uses `exit_report(..., n=1)` for its `showMessage`.

### 6. stdout protection

Stdout rule: CONVENTIONS §Stdout rule. `protect_stdout() -> BinaryIO` runs in `main()` **after** `parse_args` (so `--help`/`--version` print to stdout) and **before** `load_preset`:

1. `sys.stdout.flush()`; `proto_fd = os.dup(1)`. The dup is non-inheritable (PEP 446), so children never get it.
2. If `os.fstat(2)` succeeds, `os.dup2(2, 1)`; otherwise `os.devnull` goes onto fd 1.
3. `sys.stdout = sys.stderr`.
4. `proto = open(proto_fd, "wb", buffering=0)`, after `msvcrt.setmode(proto_fd, os.O_BINARY)` on Windows.
5. Return `proto`. `stdio.create_stdout_writer(proto: BinaryIO | None = None)` uses it on Unix (`connect_write_pipe`) and in `_ThreadedStdoutWriter` (replacing `sys.stdout.buffer`). `None` keeps the `sys.stdout` path, because `test2.py` and `test/rass-workspace-config/server.py` call it with no argument (amended in LG-0).

`logsetup.protocol_out()` returns the same file for code that must write to the real stdout after protection, which is `rass check`'s report (check-command decides which path it uses). If `os.dup(1)` fails, rass calls `fatal("stdout is closed; no protocol channel")` and exits 1.

### 7. `[label]` attribution (P13)

`attribute_message(method, params, label)` prefixes `params["message"]` with `"[label] "` for `window/logMessage`, `$/logTrace`, `window/showMessage` (`frassum.py:514`) and `window/showMessageRequest` (in `on_server_request`; `actions` untouched, so the reply is unaffected).

- **Only when the session has two or more servers** (R12, logging OQ1; D §5): `len(logic.servers)` after optional servers that failed to launch are dropped (amended in LG-0). With one server the text is unchanged, which keeps output identical for single-server users. There is no flag.
- Idempotent: no prefix if the message already starts with `[label]`. `$/logTrace` `verbose` is untouched. `type` passes through unchanged (including 5, Debug).
- This is a visible output change for multi-server sessions, listed in Behaviour changes.

## Behaviour changes

For sign-off; `capability-map.md` §Behaviour changes is built from this section (R0).

**(a) User-visible changes**

1. Every rass-decided failure exit prints one `rass: fatal: <msg>` line, at every level including `silent`. `exit` without `shutdown` and signal exits print none.
2. With two or more servers, forwarded `window/logMessage`, `$/logTrace`, `window/showMessage` and `window/showMessageRequest` texts get a `[label] ` prefix. Single-server sessions are unchanged.
3. A preset's `print()` and its subprocesses' stdout go to rass's stderr, no longer into the protocol stream.
4. New `--log-file PATH` / `RASS_LOG_FILE` (append-only, mode `0600`).
5. New `--server-stderr=log|discard|inherit`. `--quiet-server` becomes a silent alias for `discard` (no deprecation notice).
6. A server death at `--log-level warn` shows an `E` line with exit code (or signal), uptime and the last stderr lines.
7. A minimal SIGTERM handler: rass exits 143 through normal interpreter exit and flushes the log file (core-protocol replaces it).
8. A child stderr line over 64 KiB is logged truncated; today it ends that server's stderr drain for good.

**(b) Existing scenarios whose expectations change at this step**

None. No existing scenario asserts forwarded log text, the `Fatal error` text or stdout from a preset. The scenarios this module adds are written against later steps: `crash-report-at-warn` uses the primary s1, so it is unchanged at crash-isolation (R5).

## Testing Strategy (delta)

Captured stderr is `python ../yoyo.py … 2> "$tmp/err"` (yoyo passes rass stderr through, `test/yoyo.py:63`). Toy-server options come from the upstream-fixes harness (`--record`, `--pid-file`, `--crash-on`, `--stall-stdin`). Each `server.py` gains only the flags its scenario needs.

| Scenario | Setup | Asserts |
|---|---|---|
| `test/fatal-line/` | `rass --log-level silent -- no-such-ls --stdio` and the same at `warn`, run directly, stdin `/dev/null` | exit 1; at `silent` stderr is **exactly** the line `rass: fatal: cannot launch server 'no-such-ls' (no-such-ls --stdio): 'no-such-ls' not found in PATH=$PATH` (the same line server-spec's `launch-error-missing-binary` asserts); at `warn` that line is present once |
| `test/server-stderr-modes/` | scenario-local `toys.py` preset, entry `{'name': 's1', 'cmd': [PY, 'server.py', …]}`; server prints `MARK-<mode>` after `initialize`; modes `log`, `discard`, `inherit`; the `discard` run also writes 300 000 bytes of stderr inside `initialize`; the `log` run first writes one 200 000-byte line `LONG…` (no newline inside) | `log`: stderr has one truncated `[s1] LONG…` line, then `[s1] MARK-log` (the drain survived the over-long line; C-7); `discard`: `initialize` answered, no `MARK`; `inherit`: a line exactly `MARK-inherit` |
| `test/crash-report-at-warn/` | scenario-local `toys.py` preset naming `s1` and `s2`; the **primary** s1 prints `thread 'main' panicked at FAKE-PANIC` then exits 101 after `initialized`; `--log-level warn`; `exit 77` on Windows | rass exit 1; stderr has an `E[` line with `s1`, `101`, `FAKE-PANIC`, then the line `rass: fatal: server 's1' exited with code 101`. Primary death stays fatal after crash-isolation (D5), so this expectation is unchanged at crash-isolation (R5) |
| `test/preset-print-stdout/` | `printy.py` preset prints at import, in `servers()`, and via `subprocess.run([sys.executable, "-c", "print('PRESET-CHILD')"])`; initialize → hover → shutdown | every client read parses as LSP framing; stderr has both markers; runs on Windows too |
| `test/log-file/` | run A `--log-level silent --log-file $tmp/a.log`; run B `RASS_LOG_FILE=$tmp/b.log --log-level silent`; run C both, CLI wins | stderr empty; each file has an `e[` line containing `initialize`; mode `0600` on POSIX; run C writes only the CLI file |
| `test/log-file-durable/` | POSIX only. Preset s1 + optional `no-such-ls` (server-spec D7 WARN); `--log-file $tmp/x.log`; after the `initialize` reply, `kill -KILL` rass | the file already contains the `optional server 'no-such-ls' not started` WARN line |
| `test/log-file-signal-flush/` | POSIX only. `--log-file $tmp/x.log --log-level silent`; after the `initialize` reply, `kill -TERM` rass | rass exit 143; the file contains the buffered `e[` line for `initialize` |
| `test/message-attribution/` | scenario-local `toys.py` preset naming `s1` and `s2`; two servers each send `logMessage` `hello`, `$/logTrace`, `showMessage` (type 5) and `showMessageRequest`; a single-server run | `[s1] hello` / `[s2] hello`, prefixed once, type 5 kept, the request reply reaches the right server; the single-server run is **not** prefixed (text exactly `hello`) |
| `test/log-helpers/` (pure) | plain asserts | `StderrRing` line/byte/line-length limits and `total_lines`; `fatal()` writes at `silent`; a file-sink write error disables the sink without raising |

`log-file`, `log-file-durable` and `log-file-signal-flush` run rass through `test/driver.py` (`--after-init exit|kill|term`, `--stderr FILE`), not yoyo, so rass's own stderr lands in a file and yoyo's lines never reach the asserted stream (amended in LG-0).

Tests assert order and outcome, not wall-clock time. The 33 existing scenarios stay green with no expectation edits (none asserts forwarded log text; checked with grep).

## Boundaries (delta)

- **Always:** drain every PIPE'd child stderr in every mode; flush warn+ file records before returning; route every rass-decided failure exit through one `fatal()` line (`exit` without `shutdown` and signal exits stay silent); leave through normal interpreter exit; create log files `0o600`; keep `--quiet-server` as an alias.
- **Ask first:** the default `--log-level` or `--server-stderr`; adding a background thread.
- **Never:** write to `proto` outside `stdio`'s writer (CONVENTIONS Stdout rule); let a logging or drain failure raise into the message loop; call `os._exit`; delete, rotate or truncate files.

## Success Criteria

1. At `silent`, a missing binary prints exactly the shared `rass: fatal: cannot launch server …` line and nothing else, and exits 1 (`fatal-line`).
2. All three `--server-stderr` modes behave as §4's table; `discard` survives 300 KB of stderr during `initialize` (`server-stderr-modes`).
3. At `--log-level warn`, a crashing primary produces an `E` line with label, exit code (or signal), uptime and the last stderr lines including one printed just before exit, followed by one `fatal()` line (`crash-report-at-warn`).
4. `print()` and subprocess output from a preset never reach the client's stdout on Linux, macOS and Windows CI; `rass --help` and `--version` still print to stdout (`preset-print-stdout`).
5. `--log-file PATH` and `RASS_LOG_FILE` append the session's event trace, CLI first, file mode `0600` (`log-file`).
6. Every rass-decided failure exit prints exactly one `fatal()` line; `exit` without `shutdown` and signal exits print none. A child stderr line over 64 KiB is recorded truncated and the drain continues (`server-stderr-modes`). A warn+ record is on disk before rass is SIGKILLed (`log-file-durable`). A SIGTERM flushes buffered records and exits 143 through normal interpreter exit (`log-file-signal-flush`). `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty (amended in LG-0).
7. With two or more servers (counted after optional servers are dropped), the four forwarded message kinds are prefixed `[label] ` exactly once, type 5 kept; with one server they are unchanged (`message-attribution`).
8. `StderrRing`, `drain_stderr`, `exit_report`, `fatal` and `flush_logs` exist with the shapes above; `crash-isolation` can use them without importing `logsetup` (`log-helpers`).
9. `test/run-all.sh`, ruff and basedpyright are green on all CI platforms, with no existing scenario edited.

## Out of Scope (Deferred)

- `--log-file auto` naming and the state directory: a fixed path via env covers the Kate story (D10).
- Rotation and pruning: append-only is enough until someone keeps a log file across many sessions (D10).
- `--log-retain`: only meaningful with `auto` (D10).
- `--log-file-level`: the file level is fixed at `event` or the stderr level if more verbose (D10).
- `--server-stderr=file`: `log` plus `--log-file` captures the same lines (D10).
- `--label-messages`: attribution is automatic with two or more servers (R12).
- The thread-plus-queue sink: synchronous append is simpler and survives SIGKILL for warn+ (D10, A-m17).
- `RASS_LOG_LEVEL`: not in D10's keep list; `--log-level` in the editor command covers it.
- Structural truncation of event lines and the "bytes" → "characters" help fix: cosmetic, no user story in V1.
- `--trace-file` JSONL (lsp-devtools/Inspector formats) and secret redaction: a different consumer.
- Changing the default `--log-level` to `info`: ask-first; revisit once `--log-file` is in use.
- Protecting stdin from preset subprocesses: no observed failure.
- `showMessage` on crash or optional-server launch failure: crash-isolation (D5).

## Open Questions

1. **Attribution in single-server sessions.** **Resolved (round 3, R12):** prefix only with two or more servers, the smaller change for single-server users (§7).
2. **`--quiet-server` deprecation notice.** *Recommended:* none; a silent alias, because changing Kate command lines needs re-approval.
3. **Document text in the log file.** `didOpen`/`didChange` bodies land in the file in full. *Recommended:* accept for V1 (the user chose the path, mode `0600`); elision comes with the deferred trace file.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-n2 | Fixed: 192 KiB, and the threshold fix is U6's | Assumption 1 |
| A-n1 | Fixed: 33 scenarios | Testing |
| A-m17 | Fixed: warn+ flushed synchronously, flush in signal path, normal interpreter exit only, no thread | §2, §3, `log-file-durable`, `log-file-signal-flush` |
| A-m2 | Fixed for this spec: crash report scenario uses the primary s1, so it is unchanged at crash-isolation (crash-isolation's row is removed, R5) | Testing |
| A-m14 | Rejected here: concerns response-aggregation's tests; this spec's tests assert behaviour and the `fatal()` line, which is a contract, not a debug format | — |
| B-m10 | Fixed: slim V1 per D10; deferrals listed. Attribution is automatic with two or more servers (R12; round 2 had always-on) | §1, §7, Out of Scope |
| B-M8 | Fixed: stdout rule cited from CONVENTIONS; `protocol_out()` for `rass check`; `--print-routes` is cut (D8) | §6 |
| B-M14 | Fixed: one launch-error line through `fatal()`, asserted verbatim in `fatal-line` and server-spec | §2, `fatal-line` |
| B §5 OQ5 | Fixed: `silent` still prints the one `fatal()` line | §2 |
| B-m8 | Fixed (round 3, after D-26): `## Behaviour changes` section; capability-map is built from it; the "ships with `never` if not approved" clause is removed | Behaviour changes |
| U6, U11 (D1) | Cited, not re-owned | Assumption 1 |
| C-7 | Fixed: `readuntil(b'\n')` + `LimitOverrunError.consumed` + `read(n)`; head recorded truncated, drain continues; 200 000-byte line in `server-stderr-modes` (R12) | §4, Testing |
| C-24 | Fixed: `:1920-1931` is `stop()`, called from the destructor `:1439-1442` | §3 |
| C-5, D-09, D-25 | Fixed: `crash-report-at-warn` described once, primary s1, unchanged at crash-isolation (R5) | Testing, Behaviour changes |
| D-18 | Fixed: hung server added to the `fatal()` causes; `exit` without `shutdown` and signals are silent on purpose (R12) | §2, Boundaries, SC 6 |
| D §5 (logging OQ1) | Fixed: `[label]` prefix only with two or more servers (R12) | §7, OQ1, `message-attribution` |
| D-05, D-26, D §3.4 | Fixed: SIGTERM handler, `--quiet-server` silent alias and preset `print()` listed (R0) | Behaviour changes |
