# Spec: upstream-fixes — V1

Status: approved 2026-12-04 (round 3, revised against `spec/revision-decisions.md` R0, R2, R5, R11). Module id `upstream-fixes` (D1, B-M15). Build step 0: it lands before every other module.
Depends on: nothing. Extended by: every later module (harness H), and the specs named per fix below.
Shared conventions: `spec/CONVENTIONS.md`. Binding decisions: `spec/revision-decisions.md` D1, D2, D6, R2, R11.
Line references are at `e503f74` (`rassum.py` 723, `frassum.py` 1068, `main.py` 176, `util.py` 125, `test2.py` 415 lines), re-checked for this revision.

## Assumptions

1. Each fix is one **independent commit**: edits to existing files only, no new module, no new abstraction. H lands first because the other scenarios use it. Any order after that works. The fixes come in two tiers (R11, below).
2. Kate (26.08.3) sends `shutdown` and `exit` as **notifications with no `id`**, back to back, with no reply handler (`lspclientserver.cpp:1723-1737`; `write()` adds an `id` only when a handler is passed, `:1509-1543`). It SIGTERMs rass 200 ms later and SIGKILLs it 200 ms after that (`TIMEOUT_SHUTDOWN = 200`, `lspclientserver.h:51`; `stop()` `:1920-1931`, called from the destructor `:1439-1442`). Review A reproduced the current failure (E1): servers get an id-less `shutdown`, then `exit`, exit 1, and rass exits 1 with "Server … crashed".
3. Upstream PR #67 (open) fixes #66 by omitting `previousResultId` when it is `None`. U4 adopts that change and does not compete with it.
4. Ordered dispatch, writer queues, process groups and signals are **not** here (D1). Kate's lifecycle works without them: both of its messages are notifications, and the client loop already handles notifications inline (`rassum.py:482-504`).

## Objective

Fix twelve confirmed bugs with the smallest change each, so that later modules start from a correct base and the tier-1 fixes can be offered upstream one by one. The headline is U1: after it, closing a project in Kate shuts every server down cleanly (each server gets `shutdown` and then `exit`, and exits 0), where today every close looks like a crash. rass exits 0 when every server answers `shutdown` and exits within Kate's 200 ms; otherwise Kate's SIGTERM ends rass (143). Kate ignores the exit code; what matters is that no child survives (R2, D-21).

### Tiers (R11)

| Tier | Fixes | Commits | Upstream |
|---|---|---|---|
| 1, upstream-shaped | U3, U4 (via PR #67), U5, U6, U7, U8, U9, U10, U11, U12 | Subject in upstream's style: `Fix #N: …` when an issue exists, otherwise a plain imperative subject. GNU-ChangeLog-style body. **No U-ids, review ids or research refs in the message.** A scenario only where behaviour changes (U10 has none). | Each can be offered separately, issue first, only with the user's approval. |
| 2, local | U1 (lifecycle), U2 (cancel reply), H (harness) | Local commits on `kate-improvements`; ids allowed in messages. | Not sent as PRs. One issue describes Kate's id-less `shutdown` and the cancel hang; the user approves it before anything is posted. |

## Tech Stack / Commands / Code Style

Inherits. No new imports beyond the stdlib modules the edited files already use. Constants are module-level names from CONVENTIONS §Constants (`SHUTDOWN_REPLY_TIMEOUT_S`; U1 also uses `EXIT_GRACE_S`, see Open Question 1).

## Project Structure

Edits only: `rassum.py`, `frassum.py`, `main.py`, `util.py`, `test2.py`. New scenario directories under `test/`. Scenario record files go to `$(mktemp -d)` and are not deleted by the scenario (no `rm`, per CONVENTIONS).

## Design

### H — Harness (defined once; A cross-spec 8; tier 2)

H is larger than a small fix: it changes much of the shipped `test2.py`. Its core is listed here; later specs cite these names. (Amended 2026-12-05, G6/G10: later modules may add toy-server flags and helpers, each recorded with its adding task in the harness flags table in `tasks/todo.md`, upstream-fixes module notes. This replaces "no later module adds a toy-server flag of its own".)

- **Inbox.** `LspTestEndpoint` keeps `_inbox: list[JSON]`. `read_response`, `read_notification` and `read_request` first scan the inbox, and append any message they skip to it instead of discarding it (today `test2.py:91-149` drops them). `read_message` pops the inbox first. `assert_no_message_pending` fails if the inbox is not empty.
- **`send_raw(obj)`** writes `obj` framed but otherwise verbatim (no `jsonrpc`/`id` added), e.g. `{"jsonrpc":"2.0","method":"shutdown"}`.
- **`wait_eof(timeout_sec)`** returns when rass closes the client's stdin. It raises if a message or the timeout arrives first.
- **Toy-server options.** `test2.toy_options(parser)` adds these flags, and `run_toy_server(..., opts=args)` honours them. Without the flags, behaviour is unchanged.

  | Flag | Behaviour |
  |---|---|
  | `--record FILE` | Appends one JSON line per message: `{"dir":"in"\|"out","method","id","params"\|"result"\|"error"}`, and `{"exit": rc}` as the last line before the process exits. |
  | `--pid-file FILE` | Writes `os.getpid()` at start. |
  | `--crash-on METHOD` | When METHOD arrives (request or notification), appends `{"exit":3}` to the `--record` file (if any), then `os._exit(3)` (amended 2026-12-05). |
  | `--stall-stdin` | After answering `initialize`, stops reading stdin for good. The process stays alive. |
  | `--lsp-exit` (addition) | After `shutdown`, keeps reading. On `exit`, exits 0 if `shutdown` came first, else 1 (LSP §exit). Today's default stops reading at `shutdown` (`test2.py:313-315`). |
  | `--ignore-exit` (addition) | Ignores `exit`, and sets SIGTERM to `SIG_IGN`. |
  | `--silent` (addition) | After answering `initialize`, keeps reading but answers no request except `shutdown`. Handles `exit` as `--lsp-exit` does. First user: core-protocol `silent-targets` (R1). |
  | `--spawn-grandchild` (addition) | At start, spawns `sleep 600` and appends its pid to the `--pid-file` file. First users: core-protocol, check-command (R12, C-10). |
  | `--initialize-delay MS` (amended 2026-12-05) | Delays the `initialize` reply by MS milliseconds. |
  | `--report-env VAR` (amended 2026-12-05; repeatable) | At `initialize`, writes `{"env": {VAR: value-or-null}}` to the `--record` file. |

- Helpers `test2.read_record(path) -> list[JSON]` and `test2.pid_alive(pid) -> bool`, so `run.sh` checks are one `python -c` line.
- Full list of what H adds: inbox, `send_raw`, `wait_eof`, `read_record`, `pid_alive`, and the toy-server flags `--record`, `--pid-file`, `--crash-on`, `--stall-stdin`, `--lsp-exit`, `--ignore-exit`, `--silent`, `--spawn-grandchild`.
- **Additions (amended 2026-12-05, G2, G3, G9, F-6, F-16; sign-off at the UF-5 checkpoint).**
  - `drain_inbox() -> list[JSON]` returns and empties the inbox. `assert_no_message_pending` means nothing on the wire **and** an empty inbox.
  - `run_toy_server` advertises `hoverProvider: true` by default; scenario `capabilities` override it.
  - `test/env.sh` (`PYTHONPATH`, `PYTHON`, `rass()`, `TIMEOUT_SCALE`, `scaled_ms`, `mk_tmp`); `test/yoyo.py` runs rass with `$PYTHON` when set.
  - `yoyo.py --expect-rass-rc N`: exit 0 only if the client rc is 0 and rass rc is N. yoyo keeps draining the client after a relay write error.
  - Toy servers exit with their rc via `sys.exit`.
- **Commit splits and test deviations (amended 2026-12-05).** H lands as three commits (inbox; record/pid/crash/stall/delay/env flags; exit-related flags and yoyo). U1 lands as two (intercept and rc; bounded reap), U2 as two. U10 gains a `--help` grep scenario. U9's test uses s1 handlers that `os._exit(3)` instead of `--record`. U11(b) uses a scenario-local `--crash-after-init` and a `./s1` shebang wrapper instead of `--crash-on initialized`, so tier 1 does not depend on H.
- **Scenario `harness-inbox`.** The server sends a notification just before replying to hover. The client calls `read_response(hover)` and then `read_notification(...)`, and both succeed. Today the second call hangs.

### U1 — Lifecycle: `shutdown` (with or without id), `exit`, bounded reap (A-B1, 07 P2; tier 2)

**Today.**
- A `shutdown` request is handled in a spawned task (`rassum.py:519-522`), which sets `shutting_down` (`:412-413`). It is routed to all servers (`frassum.py:163-164`), aggregated with a 3000 ms timeout (`:610`) and answered `{}` (`:717-718`). `exit` read straight afterwards is handled inline before that task runs, so servers see `exit` before `shutdown` (A-E1b).
- An **id-less** `shutdown` (Kate) takes the notification path (`rassum.py:482-504`) and `forward_all` (`frassum.py:327-328`). Servers ignore it, then exit 1 on `exit`. Their stdout EOF arrives while `shutting_down` is false, which gives `RuntimeError` and rass rc 1 (`rassum.py:586-589`, `715-719`; A-E1).
- After `shutting_down`, `notify_server` drops everything, `exit` included (`rassum.py:312-314`). rass ignores `exit` and stops only on stdin EOF (`:474-477`). It then waits for children with no bound (`:721-723`).

**Change** (`rassum.py`, `main.py`):
1. In `handle_client_messages`, intercept `method == "shutdown"` **before** the request/notification split, whether it has an `id` or not:
   - Set `shutting_down`.
   - For each server, write a rass-originated `shutdown` request **inline**. This is the body of `request_server` minus its `shutting_down` guard, returning the future instead of awaiting it. The frame goes to `stdin.write()` with no `drain()`, so a server that stopped reading cannot block the loop (R2). Because the write happens inline, a following `exit` is written after it on every pipe.
   - Spawn a task that waits for all the futures, for at most `SHUTDOWN_REPLY_TIMEOUT_S` in total. If the client's message had an `id`, the task then replies `{"result": null}`; if not, it sends nothing. Server errors and timeouts are logged at warn and never reach the client. No logic hook sees `shutdown` (B-m11; see Behaviour changes).
2. Intercept `method == "exit"`:
   - `rc = 0 if shutting_down else 1`. Set `shutting_down`, so that server EOF is now expected.
   - Write `exit` to every server with `stdin.write()` and no `drain()`, ignoring `BrokenPipeError`/`ConnectionResetError`.
   - Leave the read loop.
3. The read loop's `finally` (stdin EOF or `exit`) calls `stdin.close()` on every server, ignoring errors, and goes straight to the timed reap. It **never awaits `stdin.wait_closed()` or `drain()`** on this path: today's `await p.stdin.wait_closed()` (`rassum.py:573-577`) hangs while bytes are buffered for a child that is not reading (R2, C-2). The reap clock starts when `exit` is written, or at client EOF, whether the pipes drained or not. It waits for all children for `EXIT_GRACE_S`, calls `terminate()` on survivors, waits `EXIT_GRACE_S` again, then calls `kill()`. This replaces the unbounded wait at `:721-723`.
4. `run_multiplexer` returns `rc` (0 on EOF, as today), and `main.py:167` does `sys.exit(rc)`.
5. An id-less `shutdown` that is never followed by `exit` keeps rass in `shutting_down` until `exit` or EOF. There is no timer (D2, A-Q1).
6. U1 installs no signal handler. With Kate, rass exits 0 only if every server answers `shutdown` and exits within 200 ms; otherwise Kate's SIGTERM ends rass with the default disposition (143 as seen by a shell), and the children get stdin EOF (and, from server-spec on, PDEATHSIG on Linux). logging adds a minimal SIGTERM handler, and core-protocol the full signal schedule (D-21).

**Scenario `lifecycle-shutdown-exit`.** s1 and s2 use `--lsp-exit --record --pid-file`. `run.sh` runs four modes:
- `kate`: `send_raw` of the id-less `shutdown` and `exit`, back to back. Then `wait_eof`, the only scaled bound.
- `eglot`: `shutdown` request. Its reply has the key `result` with value `null`. Then `exit`.
- `no-shutdown`: `exit` only.
- `stubborn`: the kate sequence, with s2 also given `--ignore-exit`.

Asserts:
- In each record, an `in shutdown` carrying an `id` comes before `in exit` (kate, eglot, stubborn).
- Last record line: `{"exit":0}` for kate and eglot, `{"exit":1}` for no-shutdown.
- rass rc: 0, 0, 1, 0.
- After `wait_eof`, no recorded pid is alive (stubborn included).

`exit 77` on Windows, as `test/server-crash` does (stdio FIXME, `test2.py:221-228`).

**Taken over by** core-protocol §2. It moves the handling into the ordered dispatcher, holds `exit` per server until that server answers, switches the reaper to `killpg`, and adds signals. It keeps U1's rule that the exit path never awaits a stalled pipe (R2), and extends `hung-server-does-not-block` through `exit`.

### U2 — A client cancel ends in exactly one reply (D6, 07 §5.4 and experiment 4; tier 2)

Upstream chose today's behaviour on purpose (commit 0fecdf8: "prevent any responses to the cancelled request from making it to the client"). The fork keeps the D6 policy for Kate, but U2 is **never proposed upstream as a bug fix** (R11, D-04b).

**Today.** `$/cancelRequest` pops the request from `Session.inflight` and forwards the cancel (`rassum.py:487-500`). Later replies are dropped (`:655-658`), so a single-target request is never answered. A fan-out whose aggregation has started is answered at 3 s by the still-armed timer (`:355-361`).

**Change** (`rassum.py`). Add `_NON_IDEMPOTENT = frozenset({...})` with exactly the D6 list. When the cancelled id is inflight, forward the cancel as today, then:
- **Read-only method:** cancel the timers of its `Req` record (`Session.inflight[id]`), and reply `{"code": -32800, "message": "[rass] request cancelled"}` through `Session.answer`, which pops it from `Session.inflight`. A late server reply is dropped as today.
- **Non-idempotent method:** keep the id inflight, so the server's reply, whatever it is, is relayed. As the fallback, a task sleeps `logic.get_aggregation_timeout_ms(method)`; if the id is still inflight then, it replies `-32800`.

**Scenario `cancel-replies-once`.**
- Fan-out definition, where s1 answers at once and s2 after a delay. Cancel after s1's answer. Exactly one reply (`-32800`), and nothing more until the old timer's deadline plus margin (scaled window). s2 received the cancel.
- `workspace/executeCommand` to s1, whose handler finishes after it receives the cancel. The client gets s1's `result`, not `-32800`.

Upstream's `test/cancel-request` is not rewritten as a new test. On the fork its expectation changes (ask first; listed in Behaviour changes): exactly one `-32800` reply plus the two `$/yeahGotIt`, in any order, then silence.

**Taken over by** core-protocol §3 (exactly-once guard, `cancel_stragglers`, `pick_error`) and response-aggregation (per-method timeouts replace the fallback value).

### U3 — `textDocument/diagnostics` typo (07 P8)

**Today.** `frassum.py:552` compares against `'textDocument/diagnostics'`, so client-pulled items are never stashed and `resultId` is never recorded (`:551-561`). **Change:** `'textDocument/diagnostic'`.
**Scenario `pull-diagnostics-data-stash`.** s1 and s2 have `diagnosticProvider`, and s1's item has `data: {"x":1}`. The client's pull returns that item with `data` ≠ `{"x":1}` (stashed). A `codeAction` carrying that diagnostic reaches s1 with `{"x":1}`.
**Taken over by** response-aggregation (stash and wrap). The dead duplicate codeAction branch at `:544-550` is response-aggregation's (D8).

### U4 — `previousResultId: null` (#66; same fix as PR #67)

**Today.** `frassum.py:906-913` always sends `previousResultId`, which is `None` on the first pull; tsgo rejects it. **Change:** PR #67's hunk verbatim: build `req`, and add `previousResultId` only when the stored value `is not None`. Cherry-pick PR #67's commit (with its real-`tsc` scenario `test/tsc`, which exits 77 without tsc). If #67 merges upstream first, U4 reduces to rebasing onto it.
**Scenario `streaming-pull-no-null-resultid`** (fake server, so CI covers it without tsc). The server returns `-32602` if the key `previousResultId` is present with value `null`, and returns `resultId: "r1"`. First pull: key absent. After `didChange`: `"r1"`. The client gets `$/streamDiagnostics` both times.
**Extended by** core-protocol §7: the int sentinel `-1` (`frassum.py:222`) is also omitted, and retrigger is bounded.

### U5 — A capability set to `false` is not support (02 §3.1)

**Today.** `s.caps.get(cap) is not None` counts `false` as supported (`frassum.py:178`, `:207`; `presets/vue.py:202`). Truthiness counts `{}` as unsupported (`:168`, `:186`, `:218`, `:942`). **Change:** add `util.supported(value)` (signature in CONVENTIONS), and use it at those six `frassum.py` sites. `:942` guards `.get` with `isinstance(provider, dict)`. `vue.py` is left to server-spec.
**Scenario `capability-false`.** s1 (primary) has `renameProvider: false` and `definitionProvider: false`; s2 has both `true` and `codeActionProvider: {}`. rename and definition are answered by s2 only, and s1's record has neither. codeAction reaches s2.
**Taken over by** server-spec (`Server.supports`, remaining call sites).

### U6 — `--quiet-server` deadlock (06 F1, A-E3)

**Today.** The stderr reader is created only `if not opts.quiet_server` (`rassum.py:712-713`). A child that writes more than about **192 KiB** (pipe plus asyncio buffers; A-n2) blocks forever. **Change:** always start `forward_server_stderr(p, quiet)`; when quiet it reads and discards.
**Scenario `quiet-server-drains-stderr`.** The server writes 300 KB of a marker to stderr inside `initialize`. With `--quiet-server`, `initialize` is answered (one scaled bound), and rass's stderr contains no marker.
**Taken over by** logging (`--server-stderr=log|discard|inherit`).

### U7 — `didChangeConfiguration` leaks the `rass` key (06 F4)

**Today.** The overlay is applied to `initializationOptions` (`frassum.py:752-767`) and to `workspace/configuration` answers (`:398-413`), but `workspace/didChangeConfiguration` goes through `forward_all` verbatim (`:327-328`). Every child receives the whole `rass` tree; Kate sends this on every start. **Change:** factor the existing overlay loop into `_rass_overlay(obj, server)` and use it at all three sites. For `didChangeConfiguration`, notify each server with `settings` overlaid.
**Scenario `rass-didchangeconfig`** (modelled on `test/rass-workspace-config`). `settings = {"x": 1, "rass": {"s2": {"x": 2}}}`. s1 echoes `{"x":1}`, s2 echoes `{"x":2}`, and neither has `rass`.
**Taken over by** server-spec (match by label/`matches()`).

### U8 — Generic merge crashes on lists (A-E6)

**Today.** The fallback merge reduces with `dmerge` from `{}` (`frassum.py:720-725`), and `dmerge({}, [..])` raises `AttributeError` (A-E6). The exception kills that server's reader (`rassum.py:699-701`) or the timer task, and the client is never answered. This is a **latent bug**: no bundled or user preset fans out a list-valued method today (`hover_to_all` fans out hover and signatureHelp, whose results are dicts that `dmerge` handles; D-17). It is reproduced with a synthetic logic class. **Change:** in that branch, if every remaining payload is a list, concatenate them; otherwise `dmerge` only the dict payloads.
**Scenario `generic-list-merge`.** A test logic class routes `workspace/symbol` to both servers, which return one symbol each with different names. The client gets both symbols, checked by name, order-insensitive. `workspace/symbol` takes the generic branch today and is concatenated by response-aggregation's merge, so this expectation survives step 3 (R5, D-01).
**Taken over by** response-aggregation (`generic` merge).

### U9 — Resolve with non-int `data` never gets a reply (02 §1.5)

**Today.** `self.stash.get(cast(int, params.get('data')))` (`frassum.py:126-127`) raises `TypeError: unhashable` for list or dict `data`. Kate re-parses the int lean id and sends `data: []` (`lspclientserver.cpp:1997-2013`). The task dies and the resolve hangs. **Change:** look up the stash only when `isinstance(data, int)`; otherwise fall through to the default route.
**Scenario `resolve-garbage-data`.** `completionItem/resolve` with `data: []` and with `data: {"a":1}`. Both are answered (one scaled bound). The scenario does not assert which server answers: response-aggregation's miss rule may echo the item (R11, D-16).
**Taken over by** response-aggregation (object resolve tokens).

### U10 — `--stream-diagnostics` help text

**Today.** `main.py:104-109`: `default=False`, but the help says "(default: enabled)". **Change:** "(default: disabled)".
**No scenario** (tier 1: help text is not behaviour; R11, D-04e). Manual check: `rass --help` contains "(default: disabled)".

### U11 — Errors visible at `--log-level warn` (06 F2)

**Today.** `log = info` (`util.py:70`), so "died unexpectedly" (`rassum.py:588`), "Error handling …" (`:572`, `:700`), "Fatal error" (`:718`, `main.py:171`) and the usage line (`main.py:158-161`) are silent at `warn`. `rass --log-level warn -- does-not-exist-lsp` exits 1 with empty stderr. **Change:** add `util.error(s)` at `LOG_WARN` with prefix `E`/`ERROR: `, and use it at those sites.
**Scenario `errors-visible-at-warn`.** (a) The missing-binary command above gives rc 1 and stderr containing `does-not-exist-lsp`. (b) `--log-level warn`, the **primary** s1 `--crash-on initialized` (s2 healthy): rc 1 and stderr names `s1`. The crashing server is the primary from the start, so (b) survives crash-isolation unchanged (R5, C-5, D-06).
**Taken over by** logging (`fatal()`, crash report).

### U12 — Logic class by dotted name; `--logic-class=X` ignored (06 F5, F6)

**Today.**
- `main.py:152-155` converts the preset's class to `module.Name`, and `rassum.py:141-152` re-imports it. A class created inside `logic_class()` cannot be found that way, which is why the user's `_mason.py` publishes into `globals()`.
- `'--logic-class' not in rass_args` misses the `=` form, so the preset silently wins.

**Change:**
- `--logic-class` gets `default=None`.
- `main.py`: `if opts.logic_class is None: opts.logic_class = preset_logic_class or 'LspLogic'`.
- `rassum.py`: `if isinstance(opts.logic_class, type)` use it directly; otherwise keep today's lookup.

**Scenario `logic-class-object`.** `./dyn_preset.py`'s `logic_class()` returns `type('Dyn', (LspLogic,), …)`, whose hover is a `DirectResponse` "dyn". Hover returns "dyn". With `--logic-class=LspLogic`, hover returns the toy server's text.
**Taken over by** server-spec (`Preset.logic_class` object, unique module names). This scenario is defined once, here; server-spec **extends** it with more assertions and does not redefine it (R11, D-15).

## Behaviour changes

For sign-off; `capability-map.md` §Behaviour changes is built from this section (R0).

**(a) User-visible changes**

- U1: the `shutdown` reply is `null` (was `{}`) and bypasses `on_client_request`/`process_responses` (B-m11; no bundled preset or test hooks `shutdown`, checked with grep).
- U1: rass exits on `exit`: rc 0 after `shutdown`, else 1. Kate's id-less `shutdown` now reaches every server as an id'd request, followed by `exit`.
- U1: servers that do not exit after `exit` are terminated, then killed, after the bounded reap (`EXIT_GRACE_S` twice). Today rass waits for them forever.
- U2: a cancelled request gets exactly one reply: read-only methods `-32800` right away; the D6 non-idempotent list gets the server's own reply (fallback `-32800`). Today a cancelled single-target request is never answered. Fork only, not offered upstream.
- U5: servers with `false` capabilities no longer receive those requests.
- U7: children stop receiving the `rass` key in `didChangeConfiguration`, and get their own overlay.
- U8: a logic-class fan-out of a list-valued method is answered (concatenated) instead of hanging.
- U9: `completionItem/resolve` with list or dict `data` is answered instead of hanging.
- U10: `--help` says "(default: disabled)" for `--stream-diagnostics`.
- U11: error lines appear at `warn`.
- U12: `--logic-class=X` now overrides a preset's class.

**(b) Existing scenarios whose expectations change at this step**

- `test/cancel-request` (upstream's; fork only, U2): exactly one `-32800` reply plus the two `$/yeahGotIt`, in any order, then silence. Today: no reply to the cancelled request.

No other existing scenario changes. The scenarios added here are written against later steps where they could break: `errors-visible-at-warn` (b) crashes the primary (survives crash-isolation), `generic-list-merge` uses `workspace/symbol` (survives response-aggregation), `resolve-garbage-data` asserts only "answered".

## Testing Strategy

| Fix | Scenario | Asserts (order/outcome; at most one scaled bound) |
|---|---|---|
| H | `harness-inbox` | the skipped notification is still readable |
| U1 | `lifecycle-shutdown-exit` | per-mode record order, server rc, rass rc 0/0/1/0, pids dead |
| U2 | `cancel-replies-once` (+ `cancel-request` expectation changed on the fork) | one `-32800` for read-only; the server's own reply for executeCommand |
| U3 | `pull-diagnostics-data-stash` | `data` is stashed and restored |
| U4 | `streaming-pull-no-null-resultid` | no `null` key; `"r1"` second |
| U5 | `capability-false` | `false` excluded, `{}` included |
| U6 | `quiet-server-drains-stderr` | initialize answered, marker absent |
| U7 | `rass-didchangeconfig` | per-server settings, no `rass` key |
| U8 | `generic-list-merge` | both `workspace/symbol` items |
| U9 | `resolve-garbage-data` | both resolves answered |
| U10 | none (help text only; tier 1 rule) | — |
| U11 | `errors-visible-at-warn` | non-empty stderr naming the culprit (primary s1 in (b)) |
| U12 | `logic-class-object` (extended by server-spec) | object class used; `=` form overrides |

Every scenario fails before its commit and passes after it (U10 has none). `test/run-all.sh` stays green on every commit.

## Boundaries

- **Always:** one fix per commit, with its scenario where behaviour changes. Keep upstream's style (walrus chains, inline helpers). Tier-1 commit messages follow the Tiers table (upstream subject style, GNU-ChangeLog body, no U-ids or review ids).
- **Ask first:** the `test/cancel-request` change (U2), opening any upstream issue or PR, and touching PR #67.
- **Never:** add a module, queue or abstraction here (those belong to core-protocol). Bundle two fixes in one commit. Post upstream without approval. Propose U2 upstream as a bug fix. Await `wait_closed()` or `drain()` on the exit path.

## Success Criteria

1. Each of the thirteen commits (H, U1–U12) applies on `e503f74` after H, and passes `test/run-all.sh`, ruff and basedpyright. No tier-1 commit message contains a U-id, review id or research ref.
2. Kate's raw sequence (id-less `shutdown`, `exit`): every server receives an id'd `shutdown` and then `exit`, and exits 0; rass exits 0 when the servers exit within the grace (rc 143 if Kate's SIGTERM comes first); no child survives. A server that never reads its stdin does not delay the reap.
3. Eglot's sequence gets `{"result": null}`. `exit` without `shutdown` gives rass rc 1.
4. Every cancelled request gets exactly one reply: `-32800` for read-only methods, the server's reply for the D6 list.
5. Each scenario in the table passes, and fails with its fix reverted.
6. `grep -n wait_closed src/rassumfrassum/rassum.py` finds no await on the exit path.

## Out of Scope (Deferred)

- Ordered dispatch, writer queues, hung servers: core-protocol (D4).
- Process groups, `killpg`, SIGTERM/SIGINT handlers: core-protocol and server-spec (D3).
- `-32600` for requests after `shutdown`: core-protocol §2 (not needed by any client flow).
- `Req` records leaking from `Session.inflight` (the old `response_aggregations` leak): response-aggregation (D8).
- Restart after a crash: crash-restart (D5).

## Open Questions

1. **`EXIT_GRACE_S` ownership.** CONVENTIONS lists it as core-protocol's, but U1 needs a bounded wait first. *Recommended:* U1 introduces the name with the CONVENTIONS value, and core-protocol owns it from then on. CONVENTIONS needs a one-word owner note. **Resolved (round 2): CONVENTIONS §Interfaces updated accordingly.**
2. **U4 if PR #67 stalls.** Carry its hunk unchanged on `kate-improvements`, or wait for it? *Recommended:* carry it unchanged, with authorship credited, so a later rebase is a no-op.
3. **U2 fallback value.** It reuses `get_aggregation_timeout_ms` (3 s). *Recommended:* keep it; response-aggregation's per-method timeouts replace it.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| B-M15 | fixed: this module | whole spec |
| A-B1, A-E1, A-E1b | fixed: id-less `shutdown`, raw-wire scenario | U1 |
| A-Q1 | fixed: no timer | U1 item 5 |
| A-Q2 | fixed: rc 0 | U1, SC 2 |
| A-Q5 | fixed: D6 split | U2 |
| A-m1 | fixed: order/outcome asserts, one scaled bound | Testing Strategy |
| A-n2, A-E3 | fixed: 192 KiB | U6 |
| A-E6 | fixed | U8 |
| A cross-spec 8 | fixed: harness defined once | H |
| B-m1 (`supported()`) | fixed: U5 helper, server-spec owns call sites after | U5 |
| B-m11 | fixed: listed as behaviour change | Behaviour changes |
| B-M10, A-m3, A-M3, B-M9 | rejected here: belong to core-protocol (D2–D4) | Out of Scope |
| C-2, C §4.9, C Q5 | fixed: `close()` without `wait_closed()`/`drain()`, reap clock starts at `exit`/EOF drained or not; stalled-pipe scenario is core-protocol's `hung-server-does-not-block` (R2) | U1 steps 1–3, Boundaries, SC 6 |
| C-5, D-06 | fixed: `errors-visible-at-warn` (b) crashes the primary s1 from the start, so it survives crash-isolation (R5) | U11 |
| C-11 | no change here: U1's "server sees an id'd `shutdown`" is the correct expectation; check-command adjusts its scenario (R12) | U1 scenario |
| C-20, D-21, D-27 | fixed: rc 0 only when servers exit within Kate's 200 ms, else 143; U1 has no signal handler and says what covers the gap. B-Q4 measurement is check-command's `shutdown_ms` (R2) | Objective, U1 item 6, SC 2 |
| C-24 | fixed: `:1920-1931` is `stop()`, the destructor is `:1439-1442`; `main.py:104-109` already correct in U10 | Assumption 2 |
| D-01 | fixed: `generic-list-merge` uses `workspace/symbol`, which response-aggregation concatenates (R5) | U8 |
| D-04 | fixed: two tiers, upstream commit style for tier 1, no U-ids in tier-1 messages, U-id boundary removed, U10 without scenario, H listed in full (R11) | Tiers, H, Boundaries |
| D-04b | fixed: U2 respects upstream 0fecdf8; fork-only, never proposed as a bug fix; `cancel-request` listed as changed on the fork | U2, Behaviour changes |
| D-15 | fixed: `logic-class-object` defined once here; server-spec extends it | U12 |
| D-16 | fixed: asserts "both answered", not "by the primary" | U9 |
| D-17 | fixed: described as a latent bug with a synthetic reproducer | U8 |
| D-22 | moved: "-32800 on cancel" belongs to this module's map row (capability-map, R12); listed here under U2 | Behaviour changes |
| D-05, D §3.4 | fixed: `## Behaviour changes` with (a) visible changes, incl. bounded reap and U8/U9 answers, and (b) changed scenarios (R0) | Behaviour changes |
