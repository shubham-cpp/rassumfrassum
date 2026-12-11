# Spec: core-protocol — V1

Status: approved 2026-12-04 (round 3: R1–R4, R12, R13 of `revision-decisions.md` applied).

Module id: `core-protocol` (see `spec/capability-map.md`). Build step 1, after `server-spec` and `logging` (sequential, D14, B-M14).
Depends on: `upstream-fixes` (U1–U4, U11, harness H), `server-spec` (`launch(..., new_process_group)`, `Server.label`, `run_multiplexer -> int`), `logging` (`fatal()`).
Depended on by: `check-command`, `response-aggregation`, `crash-isolation`, `preset-routing` (§6 strip), `doc-filters` (`util.glob_matches`).
Research: `spec/research/07-lsp-spec-audit.md` (P1–P3, P5 step 1, P6, P8, P14), with secondary input from 01 §1–2, 02 §5.3–5.4, 04 §2.6.
Shared conventions: `spec/CONVENTIONS.md`. Names, signatures and constants are cited from its "Interfaces (normative)" and "Constants" tables, never restated. Binding decisions: `spec/revision-decisions.md` D2, D3, D4, D6, D8, and round 3 R1–R4, R12, R13 (round 3 wins where they differ).

**[emacs] tag (R13).** Items that serve only Eglot/lsp-mode (Kate sends no `didChangeWatchedFiles`, no client tokens, no `linkSupport`, and only acknowledges `client/registerCapability`) are tagged **[emacs]**. They stay in V1 but can be dropped or landed last without touching the rest.

`file:line` references are at `e503f74` (`rassum.py` 723, `frassum.py` 1068, `json.py` 91 lines). Once upstream-fixes, server-spec and logging have landed, they are re-anchored before implementation. The required behaviour does not change.

## Assumptions

1. **upstream-fixes has landed.** This spec extends, and does not repeat, U1 (both `shutdown` shapes, `exit`, bounded reap, rc), U2 (one reply per cancel, D6 split), U3 (diagnostic typo), U4 (`previousResultId: null`) and U11 (errors at warn).
2. **Crashes unchanged.** rass still exits 1 when a server dies before `shutdown` (`rassum.py:586-589`, `715-719`; `ServerCrashed`). crash-isolation changes that.
3. **Namespacing uses the launch index**, never `Server.label`: it survives restarts and cannot contain `:` (B-M2; format in CONVENTIONS `protocol.ns`).
4. **Ids are opaque** to clients per the LSP, so rewriting registration ids, progress tokens and request ids is spec-legal. `ProgressToken` is `integer | string`.
5. **Client lifecycle.** Kate 26.08.3 sends an id-less `shutdown` then `exit` back to back, SIGTERMs rass at 200 ms and SIGKILLs about 200 ms later (`lspclientserver.cpp:1723-1737`, `lspclientserver.h:51` `TIMEOUT_SHUTDOWN = 200`, `stop()` at `:1921-1931`; the destructor is `:1439-1442`). Eglot waits up to 1.5 s for the reply, lsp-mode 0.5 s. Constants are client-agnostic (D2); Kate stays inside its deadline because SIGTERM collapses the graces (§2.5). Kate ignores rass's exit code (§2.6).
6. **Test servers** built on `test2.py` with harness H reproduce every behaviour here. No real language server is needed.
7. **Hooks stay `async`** and run in client order in the dispatcher (§1), under the hook rule (§1.5).

## Objective

Make rass a protocol-correct JSON-RPC/LSP peer in both directions, so the modules built on it start from a sound base. What users see, today → after:

- **Typing while hover is pending:** servers get `didChange` before the earlier `hover` and answer against the wrong text → each server receives client messages in client order.
- **One stuck server:** it blocks every client message behind `drain()`, `shutdown` and cancels included (A-M3) → it stalls only its own writer queue, and past `HUNG_QUEUE_BYTES` rass exits with a clear error.
- **A server that reads but never answers:** a hover to it, or a fan-out where nobody answers, waits forever (C-1) → every forwarded request is answered by `REQUEST_TIMEOUT_S` at the latest (§1.7).
- **Closing a project or the editor:** (after U1) `exit` follows `shutdown` at once → each server gets `exit` once it has answered `shutdown`; requests after `shutdown` are refused; SIGTERM, SIGINT or a terminal Ctrl-C removes every child **process group**, grandchildren included, inside Kate's SIGKILL window.
- **Aggregation timeouts:** servers that have not answered keep working → they get `$/cancelRequest` (`cancel_stragglers`); fan-out errors follow `pick_error`, so `ContentModified`/`ServerCancelled` reach clients that retry on them.
- **Two servers watching files or reporting progress:** ids and tokens collide, and `**` watchers match one level only on every Python (A-m5) → per-server ids and tokens, each server gets exactly its own file events via a correct LSP glob.
- **lsp-mode/Neovim with tailwind, eslint, html:** features registered dynamically are never routed → servers advertise statically and existing routing works.
- **`ServerCancelled` pulls:** unbounded re-pulls → bounded.
- **A bad frame or a buggy handler:** one bad body ends the session, and a server-message exception silently stops that reader → `-32700`, an error log, and the session continues.

## Tech Stack

Inherits. New stdlib imports only: `secrets`, `signal`, `re`.

## Commands

Inherits.

## Project Structure

- New flat module **`src/rassumfrassum/protocol.py`**: pure helpers with no IO, testable with plain asserts (error-code constants, `pick_error` §3, `ns` §4, `watch_mask` §5), plus `cancel_stragglers`, whose only side effect is enqueueing (§3). There is no `un_ns`: the round trip is the owner's dict (§4; C-19).
- `util.lsp_glob` and `util.glob_matches` go in `util.py` (§5). `rassum.py`, `frassum.py`, `json.py` and `test2.py` are edited in place.

## Code Style

Inherits. Error codes are named constants with the LSP names, never bare literals:

```python
# protocol.py — see SPEC-core-protocol §3
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
INTERNAL_ERROR = -32603
REQUEST_CANCELLED = -32800
CONTENT_MODIFIED = -32801
SERVER_CANCELLED = -32802
REQUEST_FAILED = -32803
```

Lifecycle, queue and deadline constants use the CONVENTIONS names and values: `SHUTDOWN_REPLY_TIMEOUT_S`, `EXIT_GRACE_S`, `TERM_GRACE_S`, `SIGNAL_GRACE_S`, `HUNG_QUEUE_BYTES`, `REQUEST_TIMEOUT_S` (option `--request-timeout-ms`). Other specs cite these names, not numbers (A-m2, B-M1).

## Design

LSP 3.18 base URL: `https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/` (written as `…/` below).

### 1. Ordered dispatch and per-server writer queues (D4; A-M3, B-M9)

Spec: `…/#messageOrdering`, `…/#textDocument_didChange`.

**Current.**
- Client requests run in a spawned task (`rassum.py:519-522`). Notifications are handled inline (`:482-504`). So a later notification overtakes an earlier request (07 experiment 1).
- The "were we cancelled meanwhile?" checks at `rassum.py:422` and `:451` exist only because of this race.
- Every server write awaits `drain()` in the caller. One server that stops reading stdin (pipe and asyncio buffers about 192 KiB, A-n2) blocks the caller and every message behind it.
- An exception while handling a server message ends that server's reader (`rassum.py:699-701`). From then on its replies are silently lost.

**Required.**
1. **Three roles.**
   - **Client reader.** Reads frames. It routes client **responses** (to server→client requests) directly, as today at `:523-569`, never through the dispatcher. Every other message goes into an unbounded `asyncio.Queue` for the dispatcher.
   - **Dispatcher.** One task. It takes one message at a time and finishes it before taking the next:
     - Intercepts the lifecycle (§2) and `$/cancelRequest` (§3).
     - Otherwise runs the hook (`on_client_request` / `on_client_notification`) and `process_request`.
     - **Enqueues** the result on each target's writer queue, registers the request in `Session.inflight` and arms the request deadline (§1.7).
     - The request's state (every target outstanding) is registered **before** the first write. `process_request` may await between two targets' writes, and an earlier target can reply meanwhile: that reply is recorded in the state, never relayed on its own. Completion (all answered, `ready()`, the aggregation timer, a dead target) is decided only once every target has been written (§3.4).
     - It never awaits a server pipe or a server reply, and neither do the hooks it runs (§1.5). Response collection stays in the per-server readers and per-request aggregation tasks, as today.
   - **Writer, one per server.** Each `Server` owns a FIFO `outq` and one writer task that writes and `drain()`s. **Every** write to a server goes through `enqueue(server, msg)`: client-originated messages, rass-originated requests, `$/cancelRequest`, `exit`, and replies to server requests. Pipe order is therefore enqueue order.
2. **Invariant.** For every server S, the client-originated messages S receives are a subsequence of the client's send order. A `$/cancelRequest` always follows the request it cancels.
3. **Remove the race guards** at `rassum.py:422` and `:451-457`. A `DirectResponse` is always answered, and the responder set is always recorded.
4. **Hung server.**
   - `enqueue` serializes the message at once and adds its size to `server.queued_bytes`. The writer subtracts the size after `drain()`.
   - When `queued_bytes > HUNG_QUEUE_BYTES`, the server is hung. Until crash-isolation lands, this is fatal:
     - `fatal(f"server {label} stopped reading its input ({n} bytes queued)")` from logging.
     - Reap (§2.4), and `run_multiplexer` returns 1.
   - crash-isolation later treats it as death.
   - A server that keeps reading but never answers is not declared dead; each request to it ends at `REQUEST_TIMEOUT_S` (§1.7; replaces D4's "per-method timeouts already bound aggregations", R1).
5. **Hook rule** (R3; written into the `LspLogic` docstring).
   - Hooks run in client order, in the dispatcher. Anything they await delays every later client message, `shutdown` and `$/cancelRequest` included.
   - A hook in the dispatcher path may await `notify_client` or another cheap client write. It does **not** await `request_server` or `request_client`. A hook that needs a reply spawns a task, as `Vue3Logic` does with `_broker` (`presets/vue.py:216`).
   - "The dispatcher cannot deadlock" holds under this rule only.
   - **Backstop:** `request_server` carries the §1.7 deadline and raises `asyncio.TimeoutError` when it expires (the pending `Session.rass_reqs` entry is dropped and the server gets `$/cancelRequest`). A hook that breaks the rule blocks the dispatcher for at most `REQUEST_TIMEOUT_S`.
   - `test/rass-originated-request/custom_logic.py:16` awaits `request_server` inline today; it changes to spawn a task (Behaviour changes).
6. **Server→rass handler exceptions** (A missing scope).
   - `handle_server_messages` wraps the handling of each message. An exception is logged at error level (`util.error` from U11, with the traceback at debug) together with the server label and the method or id. The message is dropped and the reader continues.
   - If the message was a response to an inflight client request, that request is answered `-32603 InternalError` through `_respond_to_client`, so it does not hang until the timer fires.
   - This is never treated as a server death.
7. **Request deadline** (R1, C-1). Today the aggregation timer is created only when the first reply of a multi-target request arrives (`rassum.py:348-374`, called from `:683-687`), and a single-target request has none (`:678-681`). A silent target therefore never gets the request answered.
   - When a client request is dispatched to its targets, one target or many, the dispatcher arms a deadline of `REQUEST_TIMEOUT_S` (`--request-timeout-ms` overrides it, so tests can make it short).
   - At the deadline, if the request is still inflight:
     - read-only methods: reply with what has arrived, merged as the aggregation would merge it, or `null` if nothing arrived (`EMPTY[method]` once response-aggregation lands);
     - D6 non-idempotent methods: reply `-32803` with message `"[rass] no reply from <label>"` (the first silent target in launch order).
   - `initialize` is included and counts as non-idempotent (amended 2026-12-05, S1).
   - Then `cancel_stragglers` (§3.2) sends `$/cancelRequest` to every target that has not answered. The server is **not** declared dead.
   - The per-method aggregation timer (response-aggregation §10) is unchanged in kind: it starts at the first arrival and bounds stragglers after that. The deadline covers the case where nothing arrives. Whichever fires first answers; the other finds the id gone (§3.4).
   - rass-originated `request_server` calls get the same deadline (§1.5 backstop). The lifecycle `shutdown` keeps `SHUTDOWN_REPLY_TIMEOUT_S`.

### 2. Lifecycle: extends U1 (D2, D3)

Spec: `…/#shutdown`, `…/#exit`.

**After U1.** Both `shutdown` shapes are intercepted inline in the client loop: rass writes its own id'd `shutdown` to each server, replies `{"result": null}` (id'd shape only) after all answer or `SHUTDOWN_REPLY_TIMEOUT_S`, and writes `exit` as soon as it arrives. The exit path closes stdins without awaiting `wait_closed()`/`drain()`, and the reap waits `EXIT_GRACE_S`, then `terminate()`/`kill()`. rc is 0 after `shutdown`, 1 for `exit` without it.

**Required (deltas).**
1. **In the dispatcher.** `shutdown` and `exit` are handled by the dispatcher (§1), in client order; `shutdown` enqueues each server's `shutdown` request. Hooks never see either (B-m11; Behaviour changes).
2. **After `shutdown`.** Client requests get `-32600 InvalidRequest` (`"[rass] request after shutdown"`) and are not forwarded. `$/cancelRequest` for an id that is still inflight is handled as before (§3.1); other notifications except `exit` are dropped (debug log). An id-less `shutdown` with no `exit` gets **no timer**: rass stays in `shutting_down` until `exit`, stdin EOF or a signal (D2, A-Q1).
3. **`exit` is held per server** (D2). Server S gets `exit` once S has answered `shutdown`, or `SHUTDOWN_REPLY_TIMEOUT_S` after S's `shutdown` was enqueued, whichever is first, independently of other servers. `exit` without `shutdown` is forwarded at once. Each server's reply time is kept as `Server.shutdown_ms` (from its `shutdown` enqueued to its reply; `None` if it did not answer), which `rass check` reports (R2).
   - **Closing never waits on a pipe** (R2, C-2). After the last `exit` is enqueued, rass stops reading the client. Each server's stdin is closed with `close()` (or `transport.abort()` when its queue still holds bytes); the exit path never awaits `stdin.wait_closed()` or `drain()`. `wait_for(wait_closed())` is not a substitute: it cancels the shared close future.
   - **The reap clock** starts when the last `exit` is enqueued, or at client EOF, or at a signal, whether the queues drained or not.
   - A server whose queue never drained (stopped reading below `HUNG_QUEUE_BYTES`) never receives its `exit`. Its group is killed after `EXIT_GRACE_S + TERM_GRACE_S` (§2.4).
   - **Signal while `exit` is held** for a slow server: the signal schedule (§2.5, D2) wins. The held `exit`s are enqueued at once and the collapsed graces apply; rc is `128 + signum` (§2.6).
   - **EOF while `exit` is held:** the held `exit`s are enqueued at once and the normal reap clock starts (`EXIT_GRACE_S`, then `TERM_GRACE_S`); rc 0. *Amended 2026-12-05 during CP-13 (pending sign-off):* collapsing on EOF killed servers 50 ms after a scripted client's EOF, before they could answer `initialize` (`stdio-not-a-pipe` (b)), and gains nothing, since Kate's real ending is a signal.
   - Closed-pipe errors (`BrokenPipeError`, `ConnectionResetError`, closing transport) are ignored.
4. **Reaper with `killpg`** (D3, B-M4), replacing U1's `terminate()`/`kill()`. server-spec launches each server in its own process group (`new_process_group`), so pgid = pid.
   - From the start of the reap clock (§2.3), wait for all children concurrently for up to `EXIT_GRACE_S`.
   - Then for every group that still has members (`os.killpg(pgid, 0)` succeeds, even if the leader has exited): `killpg(SIGTERM)`, wait `TERM_GRACE_S`, `killpg(SIGKILL)`. `ProcessLookupError` means the group is gone. This removes grandchildren such as tsserver's node workers.
   - Cancel the remaining reader, writer and stderr tasks so `gather` returns. Windows: `terminate()`/`kill()` the child only.
   - **rass itself SIGKILLed:** on Linux, server-spec's best-effort `PR_SET_PDEATHSIG(SIGTERM)` covers the children; on macOS a child that never reads stdin EOF survives, documented in editor-docs (D3).
5. **Signals** (POSIX; no handler on Windows; R12, C-12).
   - **Ownership.** `main` (its coroutine, before calling `run_multiplexer`) installs `loop.add_signal_handler` for SIGTERM and SIGINT. The handler records the signum and sets a `stop` event, passed as `run_multiplexer(..., stop=...)` (CONVENTIONS signature). `run_multiplexer` installs no handler. `rass check` installs its own and passes its own `stop` (check-command §6).
   - When `stop` is set, `run_multiplexer` runs the collapsed schedule (D2): enqueue `exit` to live servers (held ones included); wait `SIGNAL_GRACE_S`; `killpg(SIGTERM)` every group; wait `SIGNAL_GRACE_S`; `killpg(SIGKILL)`; flush logs; return. `main` then ignores that return value and exits with `128 + signum` (`sys.exit`).
   - A signal during a normal reap or a held `exit` switches to this schedule; a second signal is ignored.
   - These exits print no `fatal()` line, on purpose (logging, D-18).
   - Every exit path leaves through normal interpreter exit, never `os._exit`, so logging's `atexit` flush runs (A-m17).
   - Children are in their own groups, so a terminal Ctrl-C reaches only rass, whose SIGINT handler reaps the groups (D3).
6. **Exit codes** (`run_multiplexer` return value; it never calls `sys.exit`):

   | Situation | rc |
   |---|---|
   | `exit` after `shutdown` (Kate's id-less sequence included) | 0 |
   | `exit` without `shutdown` | 1 (LSP §exit) |
   | stdin EOF, with or without `shutdown` | 0, unchanged (old OQ3 resolved: the editor is gone and nobody reads the code) |
   | a child crashes before `shutdown`, or a server is hung | 1; crash-isolation changes this |
   | SIGTERM / SIGINT | 143 / 130 (returned by `main`, §2.5) |

   **With Kate** (R2, C-20, D-21): rc 0 when every server answers `shutdown` and exits within Kate's 200 ms; otherwise Kate's SIGTERM gives 143. Kate ignores the exit code; what matters is that no child survives (Success Criterion 15).

7. **`processId`** (D8, owned here). In the `initialize` params sent to servers, set `processId` to `os.getpid()`. rass is the process that started them, so servers that watch their parent exit on their own if rass is SIGKILLed. This complements PDEATHSIG on macOS.

8. **Root spelled under `$HOME`** (added 2026-12-07; opt-in, `--home-spelled-root`). With the flag, when `$HOME` is reached through a symlink (Fedora Atomic: `/home` -> `/var/home`), a `file:` `rootUri`, `rootPath` or `workspaceFolders[].uri` under `realpath($HOME)` is respelled under `$HOME` in the `initialize` params sent to servers. Kate canonicalizes the root (`QFileInfo::canonicalFilePath`) but not document URIs, so servers that compare paths as strings (svelte-language-server: tsconfig `include`, package.json `imports`) put every document outside the project. Other paths, other schemes and a non-symlinked `$HOME` are untouched. Logged at info. Opt-in because a client that builds every path from `getcwd()` (`rass check`, scripts) uses the resolved spelling for documents too, and respelling only its root would split them the other way. Scenario: `initialize-home-spelling`.

### 3. Cancellation, stragglers, error precedence: extends U2 (D6)

Spec: `…/#cancelRequest`, `…/#errorCodes`, `…/#implementationConsiderations`.

**After U2.** Read-only methods: a client cancel gets `-32800` at once and the aggregation timer is popped. D6 non-idempotent list: the cancel is forwarded and the server's reply relayed, with `get_aggregation_timeout_ms` as fallback. The cancel is handled in the reader, so it can overtake a request still being dispatched. Still open: on aggregation timeout, unanswered servers keep working; when every target errors, the first to arrive wins (`frassum.py:629-632`); errors mixed with successes are dropped silently (`:635`).

**Required.**
1. **Cancels are ordered.** The dispatcher handles `$/cancelRequest` (§1.2), so it always follows its request on every pipe. A cancel for an id that is not inflight is ignored and not forwarded, as today.
2. **`protocol.cancel_stragglers(agg)`** (CONVENTIONS) enqueues `$/cancelRequest {id}` to every server in `agg.outstanding`. The single-target path keeps a one-server `outstanding`, so this is the only way rass cancels downstream. It is called:
   - on a client cancel, for both D6 classes;
   - when `send_whatever_is_there` fires (`rassum.py:355-361`);
   - at the request deadline (§1.7).
   The per-method timeout values belong to response-aggregation; `REQUEST_TIMEOUT_S` belongs here.
3. **Non-idempotent fallback.** Once response-aggregation lands, the fallback uses `method_spec(method)`'s timeout instead of `get_aggregation_timeout_ms`. The fallback reply is `-32800`.
4. **Exactly once** (R12, C-15). One function writes responses: `Session.answer`. Forwarded ids are checked against `inflight`: if the `id` is no longer inflight, it sends nothing and logs at debug. Rass-originated replies (`shutdown` → `null`, `-32600`, `-32700`, `-32603`, `DirectResponse`) bypass the check, since their ids were never inflight. Server replies for ids that are not inflight are dropped before `logic.on_server_response`, as today (`rassum.py:655-667`), so their stash side effects never run. Popping the `Req` from `Session.inflight` on every reply (the old `response_aggregations` leak, `:375`) belongs to response-aggregation (D8).
5. **Error precedence: `protocol.pick_error(items, order)`.** It is called from `process_responses` in place of `frassum.py:629-635`. `order` is launch order. (response-aggregation's old name `select_error` is wrong; A-n4, B-M6.)
   - (a) All targets errored: `ContentModified -32801` wins, then `ServerCancelled -32802` (with `data` kept verbatim), then the first error in launch order with its message prefixed `[<label>] `.
   - (b) Some targets succeeded: return the merged success. **Exception:** if every success is `null`, `[]` or `{}` and some error is `ContentModified`, return `ContentModified`, so clients listed in `retryOnContentModified` retry.
   - (c) Every dropped error is logged at debug with its server.
   - The single-target path (`rassum.py:678-681`) still forwards the server's response verbatim. A client cancel takes precedence over everything.

### 4. Namespacing server-scoped identifiers

Spec: `…/#client_registerCapability`, `…/#client_unregisterCapability`, `…/#serverInitiatedProgress`, `…/#window_workDoneProgress_cancel`, `…/#requestMessage`.

**Shared rules.**
- `LspLogic` keeps `index[id(server)] = launch index`.
- A value is namespaced with `protocol.ns(index, orig)` (format as in CONVENTIONS). It is restored only through the owner's dict (`registrations[ns]`, `progress[ns]`), which keeps the original value and its int/str type. Nothing parses the string, and there is no `un_ns` helper (R12, C-19).

1. **Registration ids** [emacs]. Today they are forwarded verbatim, and only watchers are tracked, keyed by the raw id (`frassum.py:425-442`). Ids collide across servers (07 experiment 5), and `unregisterCapability` is not handled.
   - **`client/registerCapability` from S:** rewrite each `registrations[].id` in place with `ns`. Record `registrations[ns] = (S, orig_id, method, registerOptions)`. `file_watchers` is keyed by `ns`.
   - **`client/unregisterCapability` from S** (the param really is named `unregisterations`): map each `(S, id)` to its `ns`, and remove it from `registrations` and `file_watchers`. Drop unknown ids. If none remain, answer S `null` directly (`DirectResponse`).
   - **Client error reply to a `registerCapability`:** drop those registrations (`on_client_response`, `frassum.py:387-413`).
2. **Progress tokens.** Today `window/workDoneProgress/create` and `$/progress` are forwarded verbatim, and `window/workDoneProgress/cancel` goes to every server (`frassum.py:327-328`).
   - **`create` from S:** rewrite `token` with `ns` and record `progress[ns] = (S, orig)`.
   - **`$/progress` from S:** if `(S, token)` is mapped, rewrite the token, and drop the mapping on `value.kind == "end"`. Otherwise forward it verbatim. Client-supplied `workDoneToken`/`partialResultToken` are never rewritten.
   - **`window/workDoneProgress/cancel` from the client:** if the token is mapped, notify only its owner, with the original token. Otherwise keep `forward_all`.
   - **Client error reply to `create`:** drop the mapping.
3. **Server `$/cancelRequest`.** Today it reaches the client verbatim (`frassum.py:513-514`) with the server's own id, not the remapped id (`rassum.py:620-632`).
   - Required: `handle_server_messages` intercepts it and looks the id up in its pending entry in `Session.server_reqs` by `(proc, orig_id)`, the latest first.
   - It forwards the cancel with the remapped id, or drops it if there is no entry (already answered).
4. **Internal id hardening** [emacs]. Today rass-originated ids are `f"rass{N}"` (`rassum.py:243`, `:285`). A client string id `"rass0"` is routed through `rass_reqs` (formerly `rass_request_mapping`), which is checked first (`:638`, before `:655`).
   - Required: use `f"rass-{nonce}-{N}"`, with `nonce = secrets.token_hex(4)` picked once per process.
5. **Interface for crash-isolation.**
   - `LspLogic.registrations_of(server)` (CONVENTIONS).
   - `LspLogic.progress_tokens_of(server)` (CONVENTIONS).
   - This module never calls either.
6. **Stream-diagnostic token** (R12, D-20). The streaming-diagnostics token is built from `server.label`, not the mutable `server.name` (`frassum.py:467, 510, 934`), so it does not change when `serverInfo` arrives. crash-isolation's "the server's existing token" means this one.

### 5. Per-server `workspace/didChangeWatchedFiles` filtering [emacs], with `util.lsp_glob` and `util.glob_matches` (A-m5, R4)

The filtering (5.2, 5.3) is [emacs]: Kate sends no `didChangeWatchedFiles`. The two glob helpers (5.1) are not: doc-filters uses them for document selectors.

Spec: `…/#workspace_didChangeWatchedFiles`, `…/#pattern`.

**Current.**
- Every server with at least one matching change gets the **whole** `params` (FIXME at `frassum.py:315-326`). Because the loop runs per registration, a server with two matching registrations gets the notification **twice**.
- `_process_watcher` (`frassum.py:1017-1052`) discards `watcher.kind`.
- `_uri_matches_pattern` uses `PurePosixPath.match` (`:1055-1068`), which treats `**` as a single segment on **every** Python version (A-E4). As a result, `src/**/*.ts` misses files at any depth other than one.

**Required.**
1. **`util.lsp_glob(pattern) -> re.Pattern`** (CONVENTIONS; owned here, reused by doc-filters) compiles the LSP `Pattern` grammar to an anchored regex over `/`-separated paths: `*` → `[^/]*`; `?` → `[^/]`; `**` as a whole segment → zero or more segments; `{a,b}` → alternatives (nesting allowed); `[...]` → character class, `[!...]` negated; everything else escaped. Cached with `functools.lru_cache`. It is the pure grammar: it adds no prefix and is matched with `fullmatch`.
   **`util.glob_matches(pattern, path, base=None) -> bool`** (CONVENTIONS; R4, C-4) is the one matcher every caller uses (watchers here, doc-filters' selectors). `path` is an absolute `/`-separated path. Rules, in order:
   - `base` given (a `RelativePattern`'s `baseUri` path): match `path` relative to `base`; a path outside `base` → `False`.
   - Pattern starting with `/`: anchored at the filesystem root (`fullmatch` against the absolute path).
   - Pattern starting with `**`: used as is against the absolute path.
   - Any other pattern (`*.py`, `src/**/*.py`): an implicit `**/` prefix. This keeps today's right-anchored behaviour (`'/w/x/y/a.py'` matches `*.py`).
   `_uri_matches_pattern` becomes `glob_matches(p, path, base)`. No caller states its own prefix rule.
2. Watchers are stored as `(pattern, base, kind_mask)`, with `kind` defaulting to 7. `protocol.watch_mask` maps Created(1)→1, Changed(2)→2, Deleted(3)→4.
3. **One notification per server, with only its changes.** For each **server**, the changes kept are those whose path matches at least one of its watchers *and* whose type bit is in that watcher's mask. Each server with a non-empty list gets exactly one notification containing only its changes. Servers with no watcher registrations get nothing, as today.

### 6. Strip `dynamicRegistration` [emacs] (decided: strip; resolves old OQ2, A-m18, B-M7)

[emacs]: Kate and Eglot are unaffected; this serves lsp-mode and Neovim. Unregister-on-death (crash-isolation) is [emacs] for the same reason.

Spec: `…/#client_registerCapability`. This is P5 step 1 in 07.

**Current.**
- The client's `capabilities` go to every server verbatim (`frassum.py:141-160`), except `textDocument.diagnostic` in streaming mode (`:159`).
- lsp-mode's `dynamicRegistration: true` makes tailwind, eslint and html register features dynamically, and rass never routes to them (04 §2.6).

**Required (always on, no flag in V1).**
- In the `initialize` branch, walk `capabilities` and set every `dynamicRegistration: true` to `false`.
- Exceptions: `workspace.didChangeWatchedFiles` and `workspace.didChangeConfiguration`. These are notification features that rass forwards or filters itself (§5, U7).
- The client-facing merged capabilities are untouched.
- Effect by editor: none on Kate or Eglot, which void-ack or ignore registrations. lsp-mode and Neovim get statically advertised features that rass already routes.
- **Cross-spec.** preset-routing's label routes require a static capability, so it cites this decision (decisions line 150). doc-filters assumes it too. The old preset-routing claim that a forced route "covers dynamically registered formatting such as ESLint" is withdrawn there.
- Whether vscode-eslint still serves formatting once it is told dynamic registration is off is a manual acceptance item.

### 7. Pull diagnostics beyond U3/U4

Spec: `…/#textDocument_pullDiagnostics`.

1. **Int sentinel.**
   - U4 omits `previousResultId` when it is `None`. `inflight_pulls` can also hold the int sentinel `-1` (`frassum.py:222`), which U4 still sends.
   - Required: send `previousResultId` only when the stored value is a `str`.
2. **Bounded retrigger.**
   - Today rass retriggers on *any* error when `data.retriggerRequest` is truthy, immediately and without limit (`frassum.py:915-917`). It raises `AttributeError` when `data` is `null`.
   - Required:
     - Retrigger only when `code == -32802` and `data` is not `{"retriggerRequest": false}`. A missing or `null` `data` means retrigger (07 §2).
     - At most 3 retries, after the delays in `RETRIGGER_DELAYS_S = (0.1, 0.2, 0.4)`, a module constant in `frassum.py`.
     - Abort if the document was closed, or its `docver` changed since the pull, because a newer pull covers it.
     - Giving up is logged at debug and sends nothing to the client.
3. **Client-pulled `ServerCancelled`.** A client-originated pull that ends in `ServerCancelled` reaches the client with `data` intact through §3.5(a), and the client re-pulls.
4. The dead duplicate codeAction branch (`frassum.py:544-550`) belongs to response-aggregation (D8).

### 8. Malformed client input

Spec: `…/#errorCodes`, JSON-RPC 2.0 §5.1.

**Current.** A missing `Content-Length` returns `None`, treated as EOF (`json.py:34-36`); `json.loads` errors propagate (`:38-39`); any exception in the client loop is caught at `rassum.py:571-572` and the `finally` (`:573-577`) ends the session.

**Required.**
1. **Bad body** [emacs]. After consuming exactly `Content-Length` bytes, a body that fails with `UnicodeDecodeError`/`JSONDecodeError` raises `json.ParseError`. The reader replies `{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"[rass] parse error: …"}}` and keeps reading.
2. **Invalid message** gets `-32600 InvalidRequest` (`id` echoed if valid, else `null`): a non-object value, batch arrays included (disallowed since 3.18); an object with neither `method` nor `id`; an `id` that is not `str`/`int`. A client message with `id: null` that carries `result` or `error` is a response to nothing. It is logged at warn and dropped; it is not answered `-32600`.
3. **Framing errors stay fatal** (no `Content-Length`, non-integer length, undecodable headers): rass logs at error and proceeds as on stdin EOF, since it cannot resynchronize.
4. **Per-message isolation in the dispatcher.** If one client message raises (a hook bug, or `didOpen` without `textDocument`, `KeyError` at `frassum.py:290`), rass logs it at error with the traceback; a request gets `-32603 InternalError`, a notification is dropped, and the dispatcher continues.
5. `read_message_sync` (`json.py:55-77`), used by test servers, is unchanged.

## Behaviour changes

Source for `capability-map.md` §Behaviour changes, the single sign-off list (R0).

**(a) User-visible changes at this step.**
- `shutdown` bypasses `on_client_request`/`process_responses` (introduced by U1 and kept; B-m11). No bundled preset or test hooks it.
- `exit` is held per server until that server answers `shutdown` (or `SHUTDOWN_REPLY_TIMEOUT_S`). A server stalled on its input never gets `exit`; its group is killed after `EXIT_GRACE_S + TERM_GRACE_S`.
- Requests after `shutdown` get `-32600`.
- Every forwarded request is answered by `REQUEST_TIMEOUT_S` (30 s): read-only with what arrived or `null`, non-idempotent with `-32803` "no reply from <label>". `initialize` is included and counts as non-idempotent (amended 2026-12-05, S1). New option `--request-timeout-ms`.
- Servers that have not answered get `$/cancelRequest` (aggregation timeout, client cancel, request deadline).
- Fan-out errors follow `pick_error`: `ContentModified`/`ServerCancelled` win; other errors carry a `[label]` prefix in their message.
- `didChangeWatchedFiles` is filtered per server (each gets only its own changes, once) [emacs].
- Malformed client input gets `-32700`/`-32600`, and a hook exception `-32603`, where the session used to end [emacs for `-32700`].
- rass request ids become `rass-<nonce>-N` [emacs].
- Servers see `processId` = rass's pid (not [emacs]: the signal scenarios read it; amended 2026-12-05, S5), and `dynamicRegistration: false` [emacs].
- With `--home-spelled-root`, servers see an `initialize` root under `realpath($HOME)` respelled under `$HOME` when `$HOME` is a symlink (§2.8).
- Registration ids [emacs] and server progress tokens seen by the client are namespaced (`0:w`).
- Hung server → rc 1 with a `fatal()` line; SIGTERM/SIGINT → 143/130 (§2.6). With Kate the normal rc is 0 if servers finish within 200 ms, else 143.
- Terminal Ctrl-C reaps every server's process group, grandchildren included.
- Hooks in the dispatcher path may no longer await `request_server`; one that does is cut off after `REQUEST_TIMEOUT_S` with `asyncio.TimeoutError` (preset authors).

**(b) Existing scenarios whose expectations change at this step.**
- `test/rass-originated-request` (existing): `custom_logic.py` spawns a task for `request_server` instead of awaiting it inline in `on_client_notification` (R3). The client-side expectation (`dummy_server_notif` with `value: 42`) is unchanged.
- No other existing or earlier-module scenario changes, except the additive `lifecycle-shutdown-exit` modes `slow-reply`, `never-replies` and `eof-while-held`. Checked: `lifecycle-shutdown-exit` (U1; record order, rc 0/0/1/0, pids dead all hold with held `exit` and `killpg`), `cancel-request` (U2; unchanged here), `file-watcher-filtering` (ty `**/*`, ruff `*.toml`: same result under `glob_matches`), `neighbour-diagnostics`, `log-file-signal-flush` (logging; rc 143 holds).
- Later: at crash-isolation `hung-server-fatal` moves its stall to s1 (primary) and keeps rc 1; the hung secondary becomes a death, covered by `crash-hung-secondary` (amended 2026-12-05, CI-0 (b)).

## Testing Strategy

Harness H (upstream-fixes) supplies the inbox, `send_raw`, `wait_eof`, `read_record`, `pid_alive` and the toy-server flags `--record`, `--pid-file`, `--stall-stdin`, `--lsp-exit`, `--ignore-exit`, `--silent` and `--spawn-grandchild`. This module adds only `LspTestEndpoint.send_frame(bytes)`, which writes bytes verbatim, for parse errors.

**Assertion rule (A-m1, D2).** Tests assert order and outcome: record order, replies, rc, and `pid_alive` after one wait. Each test has at most one upper bound, scaled by `TIMEOUT_SCALE`. There are no unscaled millisecond asserts.

**Pure helpers first (R13).** `pick_error`, `watch_mask`, `ns`, `lsp_glob` and `glob_matches` are tested case by case in `protocol-helpers`, a plain-assert script (CONVENTIONS allows it). Scenarios check only the wiring, with one or two cases each.

| Scenario | Setup | Asserts |
|---|---|---|
| `pipelined-hover-didchange` | s1, s2 `--record`; hover replies with the number of didChanges seen | hover, didChange v2 and a fan-out definition written back to back, 20 iterations: hover always reports 0; each record reads hover < didChange < definition |
| `hung-server-does-not-block` | s2 `--stall-stdin --pid-file`, hover routed to s1 | after 1 MiB of didChanges, s1 still answers hover; the id'd `shutdown` gets `null`; then `exit`: rass rc 0 and s2's pid is not alive (one bound: `SHUTDOWN_REPLY_TIMEOUT_S + EXIT_GRACE_S + TERM_GRACE_S`, scaled) (R2, C-2) |
| `silent-targets` (R1) | s1 and s2 `--silent`; `--request-timeout-ms $(scaled_ms 2000)` | single-target hover and fan-out definition both get `null` after the deadline (`EMPTY[method]` once response-aggregation lands, also `null` for both); each server's record has `$/cancelRequest` after the request; then `shutdown`/`exit` complete with rc 0 (one scaled bound for the whole run) |
| `request-server-deadline` (R3 backstop) | s1 `--silent`; test logic awaits `request_server(s1, …)` inline in a notification hook (breaking the rule on purpose); `--request-timeout-ms $(scaled_ms 2000)` | the hook sees `asyncio.TimeoutError`; a hover sent after the notification is answered (`null` from the deadline), so the dispatcher resumed |
| `hung-server-fatal` | s2 `--stall-stdin` | after `HUNG_QUEUE_BYTES` + 1 MiB of didChanges: rass rc 1, stderr names s2 and "stopped reading", no pid alive |
| `server-handler-exception` | test logic raises in `on_server_notification` for `boom` | s1 sends `boom`, then hover is answered by s1; stderr has the error and label; `byebye` gives rc 0 |
| `lifecycle-shutdown-exit` (extends U1) | adds modes `slow-reply` (s2 answers `shutdown` 1 s late) and `never-replies` | slow-reply: s2's record has `out shutdown` before `in exit`. never-replies: the client gets `null`, s2 still receives `exit`, and rass rc 0 |
| `request-after-shutdown` | `--record` | hover after the `shutdown` reply gets `-32600`; no record contains it |
| `sigterm-reaps-groups` | s1 `--spawn-grandchild --pid-file`, s2 `--ignore-exit` | `run.sh` sends SIGTERM to rass: rc 143, then all three pids are dead (one scaled wait). Same with SIGINT: rc 130. `exit 77` on Windows |
| `exit-reaps-grandchildren` | s1 `--spawn-grandchild --lsp-exit` | Kate sequence: rc 0, grandchild dead |
| `kate-profile-sigterm` run 1 (R2, D-21, F-14) | s1 `--spawn-grandchild --pid-file --lsp-exit`, s2 `--pid-file`; POSIX only | client `send_raw`s id-less `shutdown` + `exit` and no signal is sent: rc 0; after one scaled bound no recorded pid (servers and grandchild) is alive |
| `kate-profile-sigterm` run 2 (R2, D-21, F-14) | s1 `--spawn-grandchild --pid-file --lsp-exit`, s2 `--pid-file --ignore-exit`; POSIX only | client `send_raw`s id-less `shutdown` + `exit`, and `run.sh` sends SIGTERM to rass during the reap, as Kate does at 200 ms: rc 143; after one scaled bound no recorded pid (servers and grandchild) is alive |
| `cancel-ordered` | s1 `--record` | definition and its cancel written back to back: record shows the request then the cancel; one `-32800` |
| `aggregation-timeout-cancels-stragglers` | s2 never answers definition | the client gets s1's result; s2's record has `$/cancelRequest` with that id after the request |
| `error-precedence` | `raw_request_handlers` scripted errors | wiring only (all cases are in `protocol-helpers`): fan-out definition: (b) `-32802 {data}`+`-32803` → `-32802` with data; (d) both `-32803` → s1's, prefixed `[s1]` |
| `registration-id-namespacing` [emacs] | s1, s2 register watcher id `"w"` (`*.py`, `*.toml`; base-less, so implicit `**/`) | the client sees `"0:w"`, `"1:w"`; a change to an absolute `…/pkg/a.py` reaches only s1; after s1 unregisters, `.py` reaches no one and `.toml` still reaches s2 |
| `watched-files-per-server` [emacs] | s1 `src/**/*.py` kind=Create; s2 `**/*.toml` via **two** registrations; file URIs absolute under the workspace | `[src/a/b.py changed, x.toml changed, src/a/c.py created]`: s1 gets exactly `[c.py created]`; s2 gets exactly `[x.toml changed]`, once |
| `progress-token-namespacing` | s1, s2 both `create` token `1`, begin/end | two distinct tokens, consistent between `create` and `$/progress`; workDoneProgress/cancel reaches only s2, with int `1`; a client `workDoneToken` passes unchanged |
| `server-cancel-request-remap` | s1 sends `workspace/configuration`, then cancels it | the client's cancel carries the remapped id it saw |
| `client-string-id-rass0` [emacs] | default | id `"rass0"` is answered while a streaming pull is in flight |
| `dynamic-registration-stripped` [emacs] | records `initialize` params | `textDocument.*` all `false`; `didChangeWatchedFiles` still `true` |
| `initialize-never-answered` | servers from `toys.py`, silent ones with `--initialize-delay 600000`; `--request-timeout-ms $(scaled_ms 2000)`; three cases: a single silent `s1`; a silent primary `s1` with a healthy `s2`; both silent | in each case the client's `initialize` gets `-32803` naming `s1` within one bound of `$(scaled_ms 8000)`; the client then closes stdin: rc 0 and no recorded pid alive within one scaled bound |
| `shutdown-ms-reported` | in-process `driver.py` runs `run_multiplexer` with in-memory client streams; s1 answers `shutdown`, s2 never does | after `run_multiplexer` returns, s1's `Server.shutdown_ms` is a `float` ≥ 0 and s2's is `None` |
| `initialize-processid` | server checks `processId == os.getppid()` | true |
| `streaming-pull-retrigger-bounded` | modes: `-32802` without data, `-32802` with `data: null`, `{retriggerRequest:false}`, `-32803 {retriggerRequest:true}` | pulls per didOpen 4, 4, 1, 1; hover still answered |
| `client-parse-error` [emacs for `-32700`] | `send_frame` | body `{bad` gets `-32700` with `id: null`; `[1]` gets `-32600`; then hover succeeds and `byebye` gives rc 0 |
| `client-malformed-params` | default | `didOpen` without `textDocument`, then hover: hover answered, error logged |
| `protocol-helpers` | plain-assert script (pure functions, R13) | `pick_error` (a)–(d); `watch_mask`; `ns` format for int and str originals; `lsp_glob`: `**/*.py` matches `a.py` and `x/y/a.py`; `src/**/*.ts` matches `src/a/b/c.ts`; `*.{js,ts}`; `[!a]b`; `*` does not cross `/`. `glob_matches` on absolute paths (R4): `*.py` vs `/w/a/b.py` True; `src/**/*.py` vs `/w/src/a/c.py` True; `**/*.py` vs `/a.py` True; `/w/*.py` vs `/w/a/b.py` False; with `base="/w"`: `*.py` vs `/w/a.py` True and vs `/x/a.py` False |

**Existing scenarios** (see Behaviour changes (b)):
- `test/cancel-request` changes in U2. Nothing here changes it further.
- `test/file-watcher-filtering` keeps `didChangeWatchedFiles.dynamicRegistration: true`, which §6 preserves, and its patterns give the same result under `glob_matches`.
- `test/neighbour-diagnostics` compares `previousResultId` against strings only.
- `test/rass-originated-request`: `custom_logic.py` changes to spawn a task (R3); the client side is unchanged.

**Manual acceptance:**
- `spec/research/lspprobe.py` against the `kate-*` presets, plus namespaced progress tokens in Kate's progress UI (07 OQ5).
- In Kate: close a project and `pgrep` shows no rass, server or grandchild processes.
- vscode-eslint still formats under lsp-mode with the strip on (A-m18).

## Boundaries

Inherits. Deltas:

- **Always:** at most one response per client request id, via `_respond_to_client`; every server write goes through its queue; CONVENTIONS constant names; `exit` and `$/cancelRequest` writes tolerate a closed pipe; every exit path is normal interpreter exit.
- **Ask first:** any exit-code change beyond §2.6; changing a CONVENTIONS constant's value; an opt-out for the §6 strip.
- **Never:** await a server pipe or reply in the reader or dispatcher, hooks included (§1.5); await `wait_closed()` or `drain()` on the exit path; leave a forwarded request without a deadline; install signal handlers inside `run_multiplexer`; rewrite client-supplied tokens or ids; use `os._exit`; spec or implement restart/replay (crash-restart), death cleanup (crash-isolation), merge tables, per-method timeouts or the `response_aggregations` leak (response-aggregation), the no-target policy (preset-routing), or stderr handling (logging).

## Success Criteria

1. Every Testing Strategy scenario passes, and `test/run-all.sh` is green on Linux and macOS. Windows-skipped scenarios exit 77 there.
2. Each server receives client messages in client order in all 20 iterations of `pipelined-hover-didchange`. A cancel never precedes its request.
3. With one server not reading stdin, other servers keep answering, `shutdown` is still answered, and `exit` ends rass with rc 0 and that server's pid gone. Past `HUNG_QUEUE_BYTES`, rass exits 1 with an error naming the server.
4. An exception while handling a server message never stops that server's reader.
5. Each server receives `exit` only after it has answered `shutdown`, or after `SHUTDOWN_REPLY_TIMEOUT_S`. Requests after `shutdown` get `-32600`.
6. After `exit`, EOF, SIGTERM or SIGINT, no server pid or grandchild pid is alive once the one scaled wait has passed. rc follows the §2.6 table.
7. On aggregation timeout and on client cancel, each server that has not answered receives `$/cancelRequest` for that id.
8. Fan-out error results follow §3.5 for all four `error-precedence` cases.
9. No two servers' registration ids or server-created progress tokens are equal as seen by the client. Unregister and progress-cancel reach only the owner, with the original value and type.
10. Each server receives only its own watched-file changes, filtered by kind and matched with `glob_matches`, at most once per client notification. `protocol-helpers` passes every R4 absolute-path case.
11. Servers never see `dynamicRegistration: true` except under `workspace.didChangeWatchedFiles` and `workspace.didChangeConfiguration`. They see `processId` equal to rass's pid.
12. No rass-originated pull carries a non-string `previousResultId`. A server that always answers `ServerCancelled` gets at most 4 pulls per triggering event.
13. A malformed body gets `-32700`, an invalid message gets `-32600`, and the session continues. A hook exception on one client message gives `-32603` or a drop, and the session continues.
14. `uv run ruff check src test`, `ruff format --check` and `basedpyright src` are clean.
15. **Kate profile** (R2, D-21): after an id-less `shutdown` + `exit`, then SIGTERM to rass at 200 ms, no server process or grandchild is alive after one scaled bound (`pid_alive`; `kate-profile-sigterm`).
16. Every forwarded client request gets exactly one reply within `REQUEST_TIMEOUT_S` even when no target answers, and no server is declared dead for it (`silent-targets`). A hook that awaits `request_server` on a silent server blocks the dispatcher for at most `REQUEST_TIMEOUT_S` (`request-server-deadline`).
17. `rassum.py` contains no `wait_closed(` and no `add_signal_handler` (grep); signal handlers live in `main.py` and `check.py`.

## Out of Scope (Deferred)

- **The basic `shutdown`/`exit` path, the cancel reply, the pull-diagnostics typo and #66:** upstream-fixes U1–U4 (D1).
- **Death detection and cleanup, and hung server as death:** crash-isolation (D5).
- **Restart and replay:** crash-restart (D5).
- **Full dynamic-registration tracking (P5 step 2):** needs doc-filters' selector matcher. The §6 strip covers V1.
- **`RequestFailed` vs `MethodNotFound` for "no capable server":** preset-routing / response-aggregation `EMPTY` (D8).
- **Per-method timeouts, the `response_aggregations` leak, the dead codeAction branch:** response-aggregation (D8).
- **Stripping `partialResultToken`/`workDoneToken` on fan-out (P9):** response-aggregation (merge semantics).
- **`*/refresh` coalescing (P11):** not needed for correctness; V2.
- **Local `workspace/diagnostic/refresh` and cancelling superseded streaming pulls:** M effort; the §7.2 bound prevents loops.
- **`publishDiagnostics` stale drop at `version == 0` (`frassum.py:461`):** doc-filters owns the diagnostics choke point.
- **Declaring a server that reads but never answers dead:** not in V1. It is not declared dead; each request to it ends at `REQUEST_TIMEOUT_S` (§1.7, R1).
- **Windows process-tree kill and signal handling:** no POSIX groups there.
- **Recovering from framing errors:** impossible without a known length.

## Open Questions

1. **Hung threshold measured in bytes only.** A server that reads very slowly but steadily never trips `HUNG_QUEUE_BYTES`. *Recommended:* bytes only in V1 (D4). Revisit if a real server shows it.
2. *(Deleted in round 3, C-30: `progress_tokens_of` is in CONVENTIONS.)*
3. **`processId` risk.** A server that uses `processId` for anything other than parent liveness would see rass's pid. *Recommended:* ship (D8). No known server does this. Revisit on a report.
4. **Retrigger delays.** Should `RETRIGGER_DELAYS_S` become a CONVENTIONS constant? *Recommended:* no. It is local to `frassum.py`, and no other spec cites it.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-B1, A-Q1, A-Q2 | fixed: U1 base; per-server `exit`, no timer, rc 0 | §2.2, §2.3, §2.6 |
| A-M3, B-M9 | fixed: dispatcher, writer queues, `HUNG_QUEUE_BYTES`. Round 3 (C-27): the three holes are closed by the request deadline (C-1), the hook rule (C-3) and the exit path (C-2) | §1, §2.3 |
| A missing scope (server→rass exceptions) | fixed | §1.6 |
| A-m1 | fixed: order/outcome asserts, one scaled bound | Testing Strategy |
| A-m2, B-M1, B-M10 | fixed: CONVENTIONS constants (D2), 200 ms boundary deleted | Code Style, §2 |
| A-m3, B-M4 | fixed: group via server-spec, `killpg` reaper, PDEATHSIG note | §2.4 |
| A-m5 (E4) | fixed: `util.lsp_glob` grammar plus `util.glob_matches` (one prefix rule, round 3, C-26) for watchers | §5 |
| A-m17 | fixed: normal interpreter exit, flush in handler | §2.5 |
| A-m18, B-M7 | fixed: strip decided, cross-spec note | §6 |
| A-n4, B-M6 | fixed: `pick_error`, `cancel_stragglers`, `ns` cited; `un_ns` removed in round 3 (C-19, C-30) | §3, §4 |
| A-Q5 | fixed: D6 split kept, fallback via per-method timeout | §3.2, §3.3 |
| B-M2 | fixed: launch index | Assumption 3, §4 |
| B-M14 | fixed: depends on server-spec and logging | header |
| B-M15 | fixed: U-covered parts moved to upstream-fixes | Assumption 1, Out of Scope |
| B-m1 | fixed: leak and dead branch moved to response-aggregation; `processId`, glob kept here | §3.4, §7.4, §2.7 |
| B-m11 | fixed: listed | Behaviour changes |
| A-n2, A-E3, A-E6 | rejected here: fixed in upstream-fixes U6/U8 | — |
| Old OQ1 (cancel reply), OQ3 (EOF rc), OQ4 (`processId`) | resolved: D6, rc 0, D8 | §3, §2.6, §2.7 |
| C-1 | fixed: request deadline `REQUEST_TIMEOUT_S` armed at dispatch for one target or many; D4 sentence replaced; `silent-targets` | §1.4, §1.7, Out of Scope |
| C-2 | fixed: no `wait_closed()`/`drain()` on the exit path; reap clock starts regardless of drain; stalled server gets no `exit`; `hung-server-does-not-block` extended through `exit` | §2.3, §2.4, Testing |
| C-3 | fixed (option a): hooks in the dispatcher path await neither `request_server` nor `request_client`; `request_server` gets the deadline as a backstop; `rass-originated-request` changed | §1.5, §1.7, Behaviour changes |
| C-4, C-26 | fixed: `util.glob_matches(pattern, path, base=None)` owns the base / `/` / `**` / implicit-`**/` rules; absolute-path cases in `protocol-helpers` | §5.1, Testing |
| C-5 (core-protocol rows of crash-isolation §6) | moved: crash-isolation re-derives its table; `hung-server-fatal` is named there. The "server framing error" text never existed here; §8.3 is client framing | — |
| C-12 | fixed: `main` installs handlers and sets `stop`; `run_multiplexer(..., stop=...)` runs the schedule; `main` returns `128+signum` | §2.5 |
| C-15 | fixed: one function writes responses; only forwarded ids are checked against `inflight` | §3.4 |
| C-19 | fixed: `un_ns` removed; round trip through the owner's dict; `protocol-helpers` tests `ns` only | §4, Testing |
| C-20 | fixed: "rc 0 within Kate's 200 ms, else 143"; EOF/signal during a held `exit` → signal schedule | §2.3, §2.6 |
| C-24 | fixed: `:1920-1931` is `stop()` (`:1921-1931`), destructor `:1439-1442` | Assumption 5 |
| C-27 | fixed: stale row corrected (see A-M3, B-M9) | — |
| C-30 | fixed: OQ2 deleted, "not in CONVENTIONS yet" removed | §4.5, Open Questions |
| C cross-spec 1, 5, 8, 9 | fixed here: one glob owner; D4 premise replaced; signal ownership; stdin close and reap stated once (U1 cites it) | §1.7, §2.3, §2.5, §5.1 |
| D-05, D §3.4 (core-protocol row) | fixed: Behaviour changes split into (a) visible changes and (b) changed scenarios, feeding capability-map | Behaviour changes |
| D-09 (hung-server row names no scenario) | moved: crash-isolation names `hung-server-fatal` | — |
| D-18 (core-protocol calls `fatal()` for a hung server) | taken: hung server keeps its `fatal()` line; signal exits are silent on purpose (logging owns the list) | §1.4, §2.5 |
| D-20 | fixed: stream-diagnostic token built from `label` | §4.6 |
| D-21, D-27 (B-Q4) | fixed: Kate-profile success criterion and `kate-profile-sigterm`; rc 0 vs 143 stated; `Server.shutdown_ms` recorded so `rass check` can report measured times (B-Q4 not measured yet) | §2.3, §2.6, SC 15 |
| D-22 | moved: capability-map row (`-32800` on cancel is U2) | — |
| D §4 (Eglot-only third of the spec), D Q1 | kept in V1, tagged [emacs] (R13): watched-files filtering, registration-id namespacing, `dynamicRegistration` strip, `-32700`, nonce ids; helper tests are pure-function scripts | header, §4–§6, §8, Testing |
