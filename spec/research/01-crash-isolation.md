# Research 01: Per-server crash isolation and recovery

Status: research only. Nothing under `src/` or `test/` was modified.
Branch inspected: `kate-improvements`. All `file:line` refs are against that tree.
Experiments were run in `/tmp/rass-crash-exp` (a patched copy of `src/`, never the repo).

---

## 1. Current behavior

### 1.1 The one-line answer

In any multiplexed session, one server reaching EOF kills rass completely:

```python
# src/rassumfrassum/rassum.py:585-590
if msg is None:
    # Server died - check if this was expected
    if not shutting_down:
        log(f"Error: Server {proc.name} died unexpectedly")
        raise RuntimeError(f"Server {proc.name} crashed")
    break
```

`asyncio.gather` propagates the error to `run_multiplexer`. That function catches `RuntimeError`, logs "Fatal error" and calls `sys.exit(1)` (`rassum.py:715-719`). The editor then sees its "server" (rass) exit with code 1. Kate and Eglot both respond by restarting everything (see section 5). That restart is cheap for ruff and very costly for vtsls or vue-language-server. Upstream #24 (nixd+nil, "Reconnecting after unexpected server exit" on every save) and #22 ("Fatal error: Server ruff crashed") show this in the wild. #3 (a missing binary is fatal) is the same failure at startup.

`test/server-crash` pins this behavior down: its server calls `sys.exit(42)` on `initialized`, and `run.sh` expects rass rc=1 while the client expects EOF.

### 1.2 What else breaks once the RuntimeError is removed

I made one experiment: line 589 changed to `break`, run through a copied `test/yoyo.py`. It showed that removing the raise alone is **not** enough. Results:

| Scenario (patched) | Observed result |
|---|---|
| Secondary crashes, client then sends `didChange` | `forward_all` writes to the dead stdin, which raises `ConnectionResetError: Connection lost`. `handle_client_messages` catches it at `rassum.py:571` and logs "Error handling client messages: Connection lost". The `finally` at 573-577 closes **all** servers' stdin, so the healthy server exits. rass then exits **rc=0** (silent). A pending hover request was never answered. |
| Primary crashes, client sends hover | The write at `rassum.py:446` raises inside the per-request task ("Task exception was never retrieved"). The client never gets a response and times out. |
| Unpatched | Client sees EOF and rass rc=1 (the current behavior). |

A standalone check (`w.py`) confirmed the transport behavior: once the child is dead, every `stdin.write`/`drain` raises `ConnectionResetError`, `close()` is safe, and `wait()` returns the exit code.

### 1.3 Inventory of state that refers to a server

The table below lists every piece of state that would be left dangling after a server death, with its location.

**rassum.py (lexical state in `run_multiplexer`)**

| State | Location | Problem on death |
|---|---|---|
| `InferiorProcess` / `server.cookie = proc` | 32-60, 105-124 (cookie at 123) | No liveness flag. The name is the basename, or `basename#i` for i>0. |
| `forward_server_stderr` | 88-102, only started if not `--quiet-server` (711-713) | With `--quiet-server` stderr is **never drained**. A chatty server can block on a full pipe and look hung. This is a pre-existing hazard. |
| `response_aggregations` / `AggregationState.outstanding` | 63-72, 156-180, 349-404 | An aggregation only starts on the **first** response (`_start_aggregation`, 349). If the dead server was the only responder, or none of the responders has answered yet, no timer exists and the request hangs forever. If others have answered, the request waits out the full timeout (3s, or 20s for `initialize`). Entries are never popped: a pre-existing leak. |
| `inflight_requests: id -> (method, params, set[proc])` | 156-180, responders set 451-457 | Still contains the dead proc. |
| Single-responder fast path | 676-681 | No timeout at all. A dead server means the client request is never answered. |
| `server_request_mapping: remapped_id -> (orig_id, proc, method, params)` | 156-180, 598-633 | The editor's reply to a server→client request is written to `target_proc.stdin` (563) with no liveness guard, so it raises in the client loop and the whole session goes down. |
| `rass_request_mapping: rassN -> (proc, method, params, Future)` | 266-306, 638-652 | `request_server` awaits a Future that is **never resolved** when the server dies. Hangs `Vue3Logic._broker`, which means vue-language-server waits forever for `tsserver/response`. Also hangs `_pull_and_stream_diags`. |
| `notify_server` | 308-326 | Writes with no guard. |
| Writes in `handle_client_request` | 446 | Writes with no guard. |
| `$/cancelRequest` forwarding | 487-500 | Writes with no guard (499). |
| Server reader exception path | 696-701 | Any non-RuntimeError (for example a JSON decode error in `json.py`) is logged and the reader task **returns silently**. The process stays alive but is never read again. This is a "zombie that looks alive". |
| `read_message` returns `None` on a missing Content-Length | `json.py` | Treated as EOF even though the process may still be running. The process must be killed explicitly. |
| Final `await p.process.wait()` | 721-723 | No timeout. A server that ignores `exit` hangs rass on shutdown. |

**frassum.py (`LspLogic`)**

| State | Location | Problem on death / restart |
|---|---|---|
| `self.primary = servers[0]`, `self.servers = {id(s): s}` | 94-108 | Routing and diagnostics completeness use `self.servers`. A dead server stays in it. |
| Default route `return [servers[0]] if servers else []` | 234 | `servers` is the list passed in from rassum. If dead servers are filtered out of it, `servers[0]` silently becomes **a different server**. Hover, definition and so on would go to the secondary. Overrides like `hover_to_all` would break too. |
| `forward_all` over `self.servers.values()` | 241-243 | Notifications to a dead server. |
| `self.stash: lean_id -> (payload, original_data, server)` | 106, 126-139, 858-869 | A `*resolve` for a completion or codeAction from the dead incarnation is routed to the dead server, or to the new incarnation, which doesn't know that `data`. |
| `self.commands_map: str -> Server` | 107, 180-182, 543, 577+ | `executeCommand` routes to the dead server. |
| `self.file_watchers: reg_id -> (server, patterns)` | 108, 315-326, 415-442 | Stale registrations. `client/unregisterCapability` is never handled at all (pre-existing). |
| `LspDocument.inflight_pushes` keyed by `id(server)` | 36-54, 444-514 | `_pushdiags_complete` (871-879) requires `inflight_pushes.keys() \| inflight_pulls.keys() == self.servers.keys()`. The dead server's last diagnostics stay in `inflight_pushes` forever and stay visible to the user. If the dead server never pushed, aggregation only flushes on the 1s timer. |
| `LspDocument.inflight_pulls` (resultId) | 212-231, 900-953 | The resultId belongs to the old incarnation and must be reset. `previousResultId: null` is rejected by some servers (#66), so omit the key rather than sending null. |
| Streaming token `f"{source.name}-{id(source)}"` | 467, 510 | `server.name` is **mutated** on initialize (`577-578`, it becomes `serverInfo.name`). If the new incarnation reports a different name, the token changes and the old diagnostics are orphaned in Eglot. |
| `server.name` overlay keys | 387-413 (workspace/configuration), 729-769 (initializationOptions, matched at 762), `presets/tslint.py` | After the first initialize, `name` is `serverInfo.name`, not the launch basename. Replay of initialize must use the **original** key that was used the first time (see section 7). |
| `server.caps`, `server.sync_kind`, merged caps | 575-598, 701-715, 771-824 | The merged caps are already sent to the client and are frozen. A restarted server may advertise different caps. |
| `didChangeConfiguration` / `didChangeWorkspaceFolders` | 236-328 (default `forward_all`) | **Not stored**, so they cannot be replayed today. |
| `$/progress` tokens | passthrough in `on_server_notification` | Open tokens of the dead server never get `end`, so spinners are stuck (Kate status bar, Eglot mode line). |

**presets**

- `presets/vue.py`: `Vue3Logic` holds `self.vue = servers[0]` and `self.ts = servers[1]`. `_broker` relays `tsserver/request` to vtsls via `request_server(self.ts, 'workspace/executeCommand', ...)` and then **always** answers `tsserver/response` ("Always answer, else vue-language-server hangs forever"). That promise only holds if `request_server` resolves on death. It also mutates the initialize params **before** calling super, so the stored params for replay must be captured after the logic has run.
- `presets/tslint.py`: `TypeScriptLogic` enriches `workspace/configuration` for eslint, matched by `server.name`.
- User presets (`~/.config/rassumfrassum/_mason.py`, `hover_to_all`) override `on_client_request` and use the `servers` parameter. This is why the parameter's meaning (ordered, live only) matters.

---

## 2. Proposed design options

### Option A: Isolate only (dead servers stay dead)

On EOF, mark the server dead, clean up every piece of state in 1.3, tell the user, and keep serving with the remaining servers. Exit only when the **primary** dies (or exit when all are dead).

- Pros: smallest change. No replay. Avoids the cost of restarting vtsls. It already fixes #22 and #24 (the editor stops killing healthy servers).
- Cons: a crashed ruff or eslint stays gone until the editor is restarted or the LSP is restarted manually. Kate's "Restart LSP server" does restart rass, which is acceptable. The user loses features silently unless notified.

### Option B: Isolate + restart with replay (recommended)

Option A, plus automatic restart of the dead server with backoff and a crash-loop budget. Replay `initialize`, `initialized`, the last configuration and all open documents to the new incarnation.

- Pros: a crash is invisible to the editor, which is the whole point of a multiplexer. It matches the spec's guidance ("it should try to restart the server", "careful not to restart a crashing server endlessly").
- Cons: replay correctness is the hard part: caps drift, config, stash and resultId generations, and racing didChanges. More code and more tests.

### Option C: Let the editor handle everything (die like today, but cleanly)

Keep exiting, but exit cleanly with a good message: `showMessage` before exit, kill the remaining process groups, and use a non-zero rc.

- Pros: trivial.
- Cons: does not solve the problem. Kate gives up after 2 crashes within 60s of start, and Eglot refuses to reconnect if the connection lasted under 3s. A crash loop in ruff therefore permanently disables pyrefly as well.

### Option D: Restart the primary by exiting, restart secondaries in-process

A hybrid of B and C. The primary's identity (serverInfo, most caps) is what the editor sees, so a primary crash is handed to the editor by exiting. Secondaries are restarted in-process.

- Pros: avoids the hardest caps-drift case (the primary's caps changing).
- Cons: the primary is usually the expensive server (vtsls, pyrefly). Exiting also kills every healthy secondary. Eglot's 3s rule still applies.

### Recommendation

**Option B, delivered in two stages:**

1. **Stage 1 (isolation):** everything in Option A. This is useful on its own and makes Option B testable.
2. **Stage 2 (restart):** in-process restart for **all** servers, including the primary.

Make the primary's terminal failure (budget exhausted) configurable: `--on-primary-failure=degrade|exit`. Default to `degrade`, with an error `showMessage`. The `exit` setting gives the old behavior and lets the editor's own restart policy take over.

Key design decisions:

- **Stable `Server` identity.** Do not create a new `Server` on restart. Swap `server.cookie` to a fresh `InferiorProcess` and add `server.state` (`STARTING | RUNNING | RESTARTING | FAILED | STOPPED`) and `server.generation: int`. Everything in logic already holds `Server` references: `primary`, `Vue3Logic.vue`/`ts`, the stash, `commands_map`, the diagnostics keys `id(server)`, and `file_watchers`. A stable identity keeps all of them valid and lets the cleanup be done by generation.
- **A single write chokepoint.** Add `send_to_server(server, msg)`. It checks `state == RUNNING` (or `STARTING` for the initialize sequence), compares the generation, and catches `ConnectionResetError`/`BrokenPipeError`, which triggers `on_server_death(server, reason)`. All 6 raw write sites go through it (`rassum.py:301, 325, 446, 499, 563` and the replay).
- **An idempotent, synchronous mark-dead.** `on_server_death` is called from the reader's EOF branch, the write chokepoint, and the reader exception path. On the first call for a given generation it sets `state = RESTARTING/FAILED` **before any `await`**, so concurrent tasks see the server as dead immediately. Later calls are no-ops.
- **Route only to live servers, without changing what `servers[0]` means.** `rassum` passes only live servers to `on_client_request`. Change the base default route from `servers[0]` to "`self.primary` if it is in `servers`, else error `-32803`". This keeps the primary's semantics for hover and similar requests, so they are never silently sent to a secondary. Subclass overrides that filter `servers` by capability (`hover_to_all`) keep working.
- **Logic hooks.** Add `LspLogic.on_server_died(server, info)` and `on_server_restarted(server)` with default implementations that do the logic-side cleanup (diagnostics, stash, commands, watchers). Presets can extend them. For example, Vue3Logic may want to do something when vtsls restarts while vue stays up.

---

## 3. Required changes by file

### `src/rassumfrassum/rassum.py`

1. `InferiorProcess`: add `generation`, an `exited` future/event, `returncode`, and a ring buffer of the last N stderr lines (for the user message).
2. `launch_server` (105-124):
   - Factor out a `spawn(server)` that can be called again for restarts.
   - On POSIX use `start_new_session=True`, so the whole process group can be killed. node shims spawn children (vtsls → tsserver, vue → tsserver via vtsls).
   - Keep a launch-time `server.launch_name` (the basename or `basename#i`) that never changes.
   - Turn `FileNotFoundError` into a startup failure of that server, not of rass (fixes #3 for secondaries; the primary still fails fast unless degraded mode is chosen).
3. `forward_server_stderr`: **always** drain stderr. With `--quiet-server` the lines are dropped but still kept in the ring buffer. This fixes the pre-existing pipe-full hang.
4. `send_to_server(server, msg)` write chokepoint (see section 2). Replace the direct writes at 301, 325, 446, 499 and 563.
5. `handle_server_messages`, one per incarnation:
   - EOF with `shutting_down` false → `await on_server_death(server, "eof")`, then return (no raise).
   - JSON/header parse error (696-701) → kill the process (it may be alive), then `on_server_death(server, "protocol-error")`.
6. `on_server_death(server, reason)`. In order, with no `await` before step a:
   - a. Mark the server state and bump the logical generation so stale callbacks are ignored.
   - b. **Inflight client requests:** for every `inflight_requests` entry whose responder set contains the proc, remove the proc. If no responders remain, send error `-32803 RequestFailed` with the message `"[rass] server <name> exited unexpectedly"`. Otherwise, if all remaining responders have already answered, finish the aggregation now. If an aggregation is pending, remove the proc from `outstanding` and complete it if it is now empty.
   - c. **rass_request futures:** fail every future whose proc is the dead one with an exception, or resolve it with an error object. `request_server` callers must handle this. `Vue3Logic._broker` already answers in all cases, as long as the await returns.
   - d. **server→client requests in flight** (`server_request_mapping` entries with this proc): drop them. When the editor's reply arrives, the remapped id is not found or the generation mismatches, so the reply is discarded with a log line.
   - e. `logic.on_server_died(server, info)`, which handles diagnostics, progress, stash, commands and watchers (see frassum below).
   - f. Notify the user (section 2, user signaling).
   - g. Reap: `await proc.process.wait()` with a timeout, then `killpg`/`kill`. Close the transports to avoid fd and ResourceWarning leaks.
   - h. Decide whether to restart (section 3.1) and schedule it.
7. `restart_server(server)`, a task:
   - Wait out the backoff.
   - Spawn, then start the reader and stderr tasks.
   - Run the replay sequence (section 7) with `state = STARTING`, then set `RUNNING`.
   - If `shutting_down` is set meanwhile, abort and kill the new process.
8. Task management: replace the fixed `asyncio.gather(*tasks)` (705-719) with a supervisor. The client loop is the session's lifetime. Server tasks come and go. Python 3.10 must keep working, so `TaskGroup` and `asyncio.timeout` are not available. Use `asyncio.wait`/`wait_for` and keep task references in a set.
9. `handle_client_messages` `finally` (573-577): unchanged in spirit (client EOF means shut down everything). Only reached on client EOF or a genuine client-side protocol error, never because of a dead server.
10. Shutdown/exit:
    - During `shutting_down`, do not restart.
    - A server that is `RESTARTING` at shutdown is killed.
    - The final `wait()` (721-723) gets a timeout, then `terminate`, then `kill`. Kate gives rass 2x200ms before TERM and 4x before KILL, so this needs to be fast.
11. Prune `response_aggregations` on completion. This is pre-existing, but the death path touches it, so fix it there.
12. New CLI options in `main.py`:
    - `--no-restart`
    - `--max-restarts N` (default 3), within `--restart-window-s` (default 180)
    - `--on-primary-failure=degrade|exit`

#### 3.1 Restart policy (in rassum.py)

- **Never restart:**
  - When `shutting_down` is set, whether from `shutdown` or `exit` sent by the editor.
  - On exit code 0 without a shutdown: the server deliberately left. An example is a server that exits because the `processId` parent check failed. Log it, and show a warning once.
  - On death before the initialize response of the **first** incarnation: a startup failure (bad binary, bad args, missing runtime). Restarting will almost surely fail the same way. Primary: fail fast like today (exit 1), so the editor shows its own error. Secondary: mark FAILED and continue.
- **Backoff:** 0.5s, 1s, 2s, 4s, capped at 10s. Reset after a stable run of 60s or more. This mirrors Kate's 60s window.
- **Budget:** at most `max_restarts` restarts within the last `restart_window_s` seconds. Beyond that, mark FAILED with an Error `showMessage` that includes the last stderr lines. The spec's own example is VS Code's 5 crashes in 180s.
- **Crash during replay** (before RUNNING) counts against the budget like any other crash.
- **Signal deaths** (negative returncode on POSIX, such as SIGKILL from the OOM killer) restart normally. Report the signal name in the message.

### `src/rassumfrassum/frassum.py`

1. `Server`: add `launch_name`, `state`, `generation`, `initialize_params` (the per-server params after overlay, for replay) and `progress_tokens: set`. Add a helper property `alive`.
2. `__init__` (94-108): add `self.last_did_change_configuration` and `self.workspace_folders` (seeded from the initialize params, updated from `didChangeWorkspaceFolders`).
3. `on_client_request`:
   - Default route (234): `[self.primary] if self.primary in servers else []`. An empty list makes rassum send an error (today it sends -32601; for a dead primary prefer -32803 with a human message).
   - `executeCommand` (180-182): if the target in `commands_map` is not live, return an error (RequestFailed: "server restarting").
   - `*resolve` with a stash entry from an older generation: return `DirectResponse(payload)`, i.e. the unresolved item as is. That is valid LSP (the client already has a usable item). Never send stale `data` to the new incarnation.
   - Capture `initialize` params **after** subclass mutation (Vue3Logic) and after `process_request` overlay. The cleanest place is in rassum right after `process_request`, stored per server.
4. `on_client_notification`:
   - Store the last `workspace/didChangeConfiguration` and fold `didChangeWorkspaceFolders` into `self.workspace_folders`.
   - `forward_all` skips non-live servers.
5. `on_server_notification`:
   - Track `$/progress` begin/end tokens per server (`kind == 'begin'` adds, `kind == 'end'` removes).
   - Track `window/workDoneProgress/create` tokens in `on_server_request`.
   - Track the URIs each server published diagnostics for **without** document state (the raw-forward path), so they can be cleared.
6. New `on_server_died(server, info)`:
   - **Diagnostics, aggregated mode:** for every document, pop `id(server)` from `inflight_pushes` and `inflight_pulls`, then republish via `_publish_pushdiags`. For raw-forwarded URIs, send an empty `publishDiagnostics`. Caveat: the raw path cannot know which other server last published for that URI, so it overwrites (pre-existing behavior for stateless URIs).
   - **Diagnostics, streaming mode:** send `$/streamDiagnostics` with the **same token** and empty diagnostics for each document. This requires the token to be stable: change it to `f"{server.launch_name}-{id(server)}"` (stable across restarts and the name mutation).
   - **Progress:** for each open token, send `$/progress {token, value: {kind: 'end', message: 'server exited'}}`.
   - **Stash:** leave the entries in place (they are generation-checked at resolve time), or purge the dead server's entries.
   - **commands_map:** leave in place (generation-checked at execute time), then rebuild from the new incarnation's `executeCommandProvider` on restart.
   - **file_watchers:** drop the server's registrations. If the client advertised `workspace.didChangeWatchedFiles.dynamicRegistration`, send `client/unregisterCapability` for those ids (Eglot does; Kate doesn't advertise the cap at all, so nothing was ever registered there).
7. `_pushdiags_complete` (871-879): compare against the set of **live** servers, not `self.servers.keys()`, so a dead server doesn't block completion.
8. `on_server_response('initialize')` (575-598):
   - Keep `launch_name` separate from `name`.
   - On a re-initialize, diff the old and new caps and log it (`warn` if a cap was lost).
   - Update `server.caps`, `sync_kind` and `commands_map`, but **do not** re-merge into the client-facing caps (the client never sees a second initialize).
9. Overlay matching (`on_client_response` 387-413 and `process_request` 762, also `presets/tslint.py`): the regex is matched against `server.name`. After the first initialize, that is `serverInfo.name`. Today `workspace/configuration` is therefore matched against the serverInfo name while `initializationOptions` is matched against the basename. Replay must reproduce the first-time behavior: either reuse the stored post-overlay params (simplest and recommended) or match against `launch_name`. Document this asymmetry. It is a gotcha even without crashes.
10. New `on_server_restarted(server)`: reset `inflight_pulls[id(server)]` for all documents (drop the resultIds) and clear the server's progress tokens.

### `src/rassumfrassum/presets/vue.py`

- `_broker`: wrap `request_server` in try/except so the `tsserver/response` with a null body is always sent, even when vtsls died mid-request.
- Optionally override `on_server_restarted`. When vtsls restarts, vue-language-server's tsserver bridge state is stale. Vue already re-issues requests, so sending nothing may be fine. Verify against real servers before adding logic.
- The initialize mutation is already handled by capturing the params after logic runs.

### `src/rassumfrassum/presets/tslint.py`

- No functional change. Confirm the overlay key still matches after a restart (see frassum item 9).

### `src/rassumfrassum/json.py`

- Distinguish "EOF" from "garbage header" (today both return `None`), so the caller knows it must kill the process. Optionally raise a dedicated `ProtocolError`.

### `src/rassumfrassum/main.py`

- The new options from rassum.py item 12. Keep the defaults conservative (restart on).

### `src/rassumfrassum/test2.py`

- Add an `expect_notification(method, predicate, timeout)` helper and a way to read `window/showMessage`. Add a toy-server option to crash on a method (see section 8).

### `test/`

- Rewrite `test/server-crash` (it currently asserts rc=1). Add new test directories (section 8).

---

## 4. LSP spec constraints

All quotes are from the LSP 3.17 specification (also unchanged in 3.18).

**Restarting crashed servers** (Implementation considerations, `specification.md` ~line 702):

> "if a client notices that a server exits unexpectedly, it should try to restart the server. However clients should be careful not to restart a crashing server endlessly. VS Code, for example, doesn't restart a server which has crashed 5 times in the last 180 seconds."

rass is the client for its children, so this applies to it directly. It justifies both restarting and having a budget.

**initialize ordering:**

> "Until the server has responded to the initialize request with an InitializeResult, the client must not send any additional requests or notifications to the server."

The spec allows the server to send `window/showMessage`, `window/logMessage`, `telemetry/event` and `window/showMessageRequest` during initialize. Replay must therefore queue (or drop) client traffic to the restarting server until the initialize response arrives. Replay is strictly sequential: `initialize` → response → `initialized` → config → `didOpen`s → RUNNING.

**processId:**

> "If the parent process is not alive then the server should exit"

Servers watch rass's pid, which is a good argument for rass staying alive. It is also a reason to expect exit code 0 when the server decides to leave by itself.

**shutdown/exit:**

> "Clients must not send any notifications other than exit or requests to a server to which they have sent a shutdown request."

> "The server should exit with success code 0 if the shutdown request has been received before; otherwise with error code 1."

So an exit with code 0 without a shutdown is unusual and is treated as intentional. Code 1 is treated as a crash.

**Errors for requests whose server died:**

> RequestFailed (-32803): "A request failed but it was syntactically correct, e.g the method name was known and the parameters were valid. The error message should contain human readable information about why the request failed."

This is the right code for "your request was routed to a server that died".

> ServerCancelled (-32802): "should only be used for requests that explicitly support being server cancellable"

Not appropriate here.

> ContentModified (-32801): "If clients receive a ContentModified error, it generally should not show it in the UI"

Tempting for silence, but semantically wrong. RequestFailed is the better fit. Kate and Eglot both mostly surface errors quietly (section 5).

**Dynamic registration:**

> "Not all clients need to support dynamic capability registration. A client opts in via the dynamicRegistration property on the specific client capabilities."

> "Server must not register the same capability both statically through the initialize result and dynamically for the same document selector."

rass may only send `client/registerCapability`/`unregisterCapability` for methods where the client set `dynamicRegistration: true`. Kate sets it nowhere relevant. Eglot sets it only for `workspace/didChangeWatchedFiles`. Capabilities that rass advertised statically in the merged `initialize` result cannot later be unregistered dynamically. So **merged capabilities are frozen for the session** (see risks).

**Diagnostics:**

> "Diagnostics are 'owned' by the server so it is the server's responsibility to clear them if necessary."

> "If the computed set is empty it has to push the empty array to clear former diagnostics. Newly pushed diagnostics always replace previously pushed diagnostics."

rass is the "server" from the editor's point of view, so it owns the dead child's diagnostics and must clear them.

**didOpen:**

> "An open notification must not be sent more than once without a corresponding close notification send before."

This applies per incarnation. Sending `didOpen` to a **new** process is correct. Sending it twice to the same incarnation (for example a replay racing a real `didOpen`) is a bug, so the replay must be atomic with respect to document notifications.

**Work done progress:** a token "should only be used once (e.g. only one begin, many report and one end notification)". Synthesizing one `end` per open token is compliant. Server-initiated `window/workDoneProgress/create` requires the client capability `window.workDoneProgress` (Kate: true, Eglot: per `eglot-report-progress`).

**Refresh requests:** `workspace/diagnostic/refresh`, `workspace/semanticTokens/refresh`, `workspace/inlayHint/refresh` and `workspace/codeLens/refresh` are only allowed if the client advertised the matching `refreshSupport`. Use them after a restart only when advertised.

**`$/` notifications:** "If a server or client receives notifications starting with '$/' it is free to ignore the notification." So the synthetic `$/progress` end and `$/streamDiagnostics` are safe to send.

---

## 5. Editor-specific behavior

### 5.1 Kate (KDE/kate master, `addons/lspclient`)

**When rass itself dies** (`lspclientservermanager.cpp` `onStateChanged`, ~597-664):

- If the server died within **60s** of being started (`si.started.secsTo(QTime::currentTime()) < 60`), Kate increments `failcount`.
- It restarts while `failcount < 2`. Otherwise it logs "NOT Restarting" and the server is gone until the user restarts it manually.
- The message is "Server terminated unexpectedly ... %1 [cmdline]".
- A server that crashes **after** 60s of uptime is restarted with no limit.
- The restart delay is `6 * TIMEOUT_SHUTDOWN` with `TIMEOUT_SHUTDOWN = 200ms` (`lspclientserver.h:51`), so 1.2s.
- On stop, Kate sends shutdown/exit, then TERM at 2x (400ms), then KILL at 4x (800ms). rass's shutdown path must finish quickly. The final `wait()` without a timeout is a real risk here.

So under today's behavior, two rapid crashes of **any** child disable all the servers for that language in Kate. That is the main motivation for this item.

**Client capabilities** (`lspclientserver.cpp` ~1815-1905):

- All `dynamicRegistration` flags are false.
- It supports pull diagnostics.
- `window.workDoneProgress: true`, plus `showMessage`.
- Workspace: `configuration`, optional `workspaceFolders`.
- **No** `didChangeWatchedFiles`.
- No `refreshSupport` for semanticTokens, inlayHint, codeLens or diagnostics.
- `processId` is sent unless sandboxed.
- No `$streamingDiagnostics`, so rass runs in **aggregated** diagnostics mode with Kate.

**Server→client requests** (`processRequest`, ~2295-2356):

- `window/workDoneProgress/create` and `client/registerCapability` get a null reply but are otherwise ignored.
- `workspace/semanticTokens/refresh` is accepted and ignored.
- Other requests, **including `client/unregisterCapability`**, get MethodNotFound. rass must never send unregister to Kate.

**Errors and messages:**

- Error responses go to the caller's error handler or resolve as empty. Most features fail silently (no popup), so `-32803` on hover or definition during a restart is harmless.
- `window/showMessage` appears in Kate's output pane and can pop a notification depending on the level and settings.
- Server stderr that rass forwards shows up as Log-level `logMessage`.

**Replaying config:**

- When rass reaches Running, Kate sends `workspace/didChangeConfiguration` with the server's `settings` block (vtsls settings, including `tsserver.globalPlugins` for the user's kate-vue preset).
- Kate also sends `didChangeWorkspaceFolders` if the server advertises `workspace.workspaceFolders.changeNotifications`.
- Kate **does not resend** these when a child of rass restarts. rass must store and replay them. Otherwise a restarted vtsls in kate-vue loses `globalPlugins`, and Vue support breaks silently.

### 5.2 Eglot (Emacs master, `eglot.el`, version 1.26)

**When rass dies:**

- `eglot-autoreconnect` defaults to `3`, which means: reconnect automatically only if the previous connection lasted more than 3 seconds.
- `eglot--on-shutdown` (~1422-1452) shows "Reconnecting after unexpected server exit." or "Not auto-reconnecting, last one didn't last long."
- A crash loop shorter than 3s is therefore terminal. A crash after a longer run reconnects **everything** (all servers re-index). That is exactly #24.

**Client capabilities** (~1015-1120):

- `dynamicRegistration` only for `workspace/didChangeWatchedFiles` (not over TRAMP).
- `semanticTokens.refreshSupport t`.
- `$streamingDiagnostics`, so rass uses **streaming** diagnostics mode with Eglot.
- `workDoneProgress` per `eglot-report-progress`.
- `positionEncodings` utf-32/utf-8/utf-16 (rass forces utf-16).

**Registration:**

- `register-capability` for didChangeWatchedFiles first unregisters the same id (~4651-4687).
- `unregister-capability` is supported (~4689).
- Unknown server requests produce a warning.

**Messages and progress:**

- `window/showMessage` goes to the echo area (visible, not modal).
- `window/logMessage` is only recorded in the events buffer.
- `$/progress` drives a mode-line progress reporter. A missing `end` leaves it spinning, so synthesized ends matter.

**Diagnostics:**

- The `$/streamDiagnostics` handler (~3341-3395) keys diagnostics by token.
- Resending the same token for the current version with an empty list clears that token's diagnostics.
- This only works if the token is stable. Today the token includes the mutable `server.name` (see frassum item 6).

### 5.3 lsp-mode (for completeness)

**When rass dies:**

- `lsp-restart` defaults to `'interactive` (`lsp-mode.el` ~266). It asks "Server %s exited ... Do you want to restart it?" with y-or-n.
- The other values are `auto-restart` and `ignore`.
- Today every child crash produces a prompt.

**Client capabilities** (~3894+):

- `dynamicRegistration t` for declaration, definition, references, implementation, typeDefinition, formatting, rangeFormatting, onTypeFormatting, rename, codeAction, documentLink, foldingRange, selectionRange, typeHierarchy, linkedEditingRange, hover, signatureHelp and completion. It is also set for didChangeWatchedFiles when file watchers are enabled.
- `codeLens.refreshSupport` when `lsp-lens-enable` is on.
- inlayHint and diagnostics refresh are false.
- lsp-mode stores registered capabilities per workspace (~4046-4112).

lsp-mode is the only one of the three where dynamically registering or unregistering a capability after a restart is meaningful. That is deferred (see section 9).

### 5.4 Practical summary

| | Kate | Eglot | lsp-mode |
|---|---|---|---|
| rass death | auto-restart; gives up after 2 deaths within 60s of start | auto-reconnect only if the connection lasted >3s | prompts y/n |
| Diagnostics mode in rass | aggregated | streaming | aggregated |
| Can receive unregisterCapability | **no** (MethodNotFound) | watchers only | yes (many) |
| Refresh support | none | semanticTokens | codeLens (optional) |
| Visible channel for rass messages | showMessage (output pane / notification) | showMessage (echo area) | showMessage |
| Resends config to a restarted child | n/a: rass must replay | n/a: rass must replay | n/a: rass must replay |

---

## 6. Edge cases

1. **Primary dies while secondaries are healthy.** Under the default route change, hover, definition and similar requests return `-32803` until the restart completes. Requests routed by capability (`codeAction`, location methods, `hover_to_all`) still get answers from the live servers.
2. **Death during the first `initialize`** (before rass answered the editor). The aggregation includes this server. Remove it from the responders and answer with the remaining servers' merged caps. Mark it FAILED (startup failure, no restart). If it is the primary: exit 1 (today's behavior).
3. **Death between `initialize` and `initialized`.** Treat it as a normal crash once the initialize response has been received.
4. **Death while the editor's `shutdown` is in flight.** `shutting_down` is set, so no restart. Remove the server from the shutdown responders so the editor still gets a `shutdown` reply.
5. **Death during replay** (crash loop on a specific file, for example a server that crashes parsing one document). This is the classic replay-induced crash loop: every restart re-sends `didOpen` for the poison file. The budget catches it. Log the last document sent before death to help users.
6. **didChange arrives during replay.** The mirror already has the new text. If the didOpen replay snapshot was taken before the change and the change is then also forwarded, the server gets a didChange for a version it already has, or misses one. Fix: hold the server in STARTING (not RUNNING) so that `forward_all` skips it, and take the didOpen snapshot from the mirror at the **last** moment, right before marking RUNNING, with no `await` in between. Any change that arrived during the init handshake is then already included in the didOpen text and version.
7. **didOpen/didClose during replay.** Same mechanism: the replay iterates over the documents as they exist when the server flips to RUNNING.
8. **sync_kind changes after restart** (the new incarnation reports Incremental where it used to report Full). `_forward_did_change` already translates per server (#55), so updating `server.sync_kind` is sufficient.
9. **Server→client request pending when the server dies** (for example `workspace/configuration` or `workspace/applyEdit`). The editor will still reply. The reply must be dropped, not written to the new incarnation (the generation check in `server_request_mapping`).
10. **The editor cancels a request to a dead server.** `$/cancelRequest` is forwarded to the target procs (487-500): skip dead ones. The request was already answered with -32803, so there is nothing left to cancel.
11. **Stash resolve across generations.** A completion item from incarnation 1 is resolved after a restart. Return the stashed payload unresolved, or an error. Never forward stale `data`.
12. **`executeCommand` for a command that the new incarnation no longer provides.** `commands_map` is rebuilt from the new caps, so the command is not found. The current fallback goes to the primary. Return an error instead when the original owner is known but the command has gone.
13. **Two servers with the same basename** (`basename#1`). `launch_name` must be unique and stable, and so must the streaming token.
14. **Exit code 0 without shutdown.** No restart (intentional exit). Some servers exit 0 on internal fatal errors, which is a judgment call. Make this configurable via `--restart-on-clean-exit`, or treat it as an open question.
15. **The process is alive but its stdout is closed or it sends garbage.** Kill the process group, then follow the normal death path.
16. **A server hangs (no EOF, no responses).** Out of scope for v1. This is a liveness problem, not a crash. Note that the single-responder fast path has no timeout, so a hung primary hangs requests forever (pre-existing).
17. **Windows.**
    - On Windows, `npm` shims (`vtsls.cmd`, `vscode-eslint-language-server.cmd`) run node as a child of `cmd.exe`. Killing the shim leaves node running.
    - Correct cleanup needs `taskkill /T /F /PID` or Job Objects.
    - `start_new_session`/`killpg` don't exist there.
    - Pipe errors may surface as `BrokenPipeError` or `OSError` (`WinError 232`) instead of `ConnectionResetError`, so catch the whole `ConnectionError | OSError` family at the chokepoint.
    - stdin is read through executor threads (`stdio.py`), so the client loop remains unchanged.
18. **A zombie or orphan after a restart.** The old process must be reaped (`wait()`) and its transports closed before or soon after the new spawn. Otherwise asyncio's child watcher warns and fds leak.
19. **Exit-code semantics of rass itself.** With isolation, rass now exits 0 at the end of a normal session even if a child crashed along the way. Tests and users that relied on rc=1 change (`test/server-crash`).
20. **`$/progress` token collisions across servers** (two servers use the same token string). This is pre-existing. Synthesized ends could end the other server's progress. Track tokens per server and only end tokens that no other live server has open. Ideally, namespace tokens (deferred, because that requires rewriting `workDoneToken` in client requests too).
21. **Registration-id collisions across servers** in `file_watchers` (two servers both use id `"1"`). This is pre-existing. Unregistering one would unregister the other in Eglot. Namespace the ids (`<launch_name>:<id>`) when forwarding `registerCapability` to the client.

---

## 7. Replay correctness

Sequence for incarnation `g+1` of server S:

1. `spawn()`. `state = STARTING`. Start the reader and the stderr drain for the new proc.
2. Build the `initialize` params:
   - Start from the **stored post-logic, post-overlay** per-server params of the first initialize. This preserves the Vue3Logic mutations and the `rass` initializationOptions overlay matched by the launch name.
   - Patch `workspaceFolders` (and `rootUri` if needed) with the current `self.workspace_folders`.
   - Keep `processId` = rass's pid.
   - Keep the forced `positionEncodings: ['utf-16']`.
3. Send `initialize` directly (not through the client aggregation path), with a timeout (`--initialize-timeout-ms`). On timeout, kill the process and count it as a crash.
4. On the response:
   - Update `S.caps`, `S.sync_kind` and `commands_map` entries for S. Do **not** touch the client-facing merged caps.
   - Diff against the old caps and log the differences. Lost caps mean that routing by capability now skips S. Gained caps are logged only.
   - Keep `S.name` as is, or update it from serverInfo. Routing must not depend on it, which is why the streaming token uses `launch_name`.
5. Send `initialized {}`.
6. If it was stored, send the last `workspace/didChangeConfiguration`. Servers that pull via `workspace/configuration` will ask, and `on_client_response` overlays apply as usual.
7. If the workspace folders changed since the first initialize: they are already in the params, so no extra notification is needed.
8. Synchronously (no `await` between snapshot and flag):
   - Snapshot all `LspDocument`s.
   - Send `didOpen{uri, languageId, version: docver, text}` for each, in order, through the chokepoint. The writes are awaited, but the state is not RUNNING yet, so `forward_all` keeps skipping S.
   - Then re-check the docver of every document. If any changed during the writes, send the corresponding full-text `didChange` (S's sync kind permitting, otherwise a full replace is always valid) before flipping.
   - Set `state = RUNNING`.
   - A simpler alternative: an `asyncio.Lock` per server held by both the replay and `forward_all`. The re-check approach avoids blocking other servers.
9. `logic.on_server_restarted(S)`: reset `inflight_pulls` resultIds for S, clear S's progress tokens and bump the stash generation.
10. Optional refresh requests, sent only when the client advertised them: `workspace/diagnostic/refresh` (no editor in our matrix advertises it), `workspace/semanticTokens/refresh` (Eglot) and `workspace/codeLens/refresh` (lsp-mode). Kate gets nothing. Diagnostics will arrive anyway: push servers push on `didOpen`, and pull diagnostics happen on the next edit or request.
11. Send `window/showMessage` (Info): "rass: <name> restarted". Rate-limit it, or send only `logMessage` for restarts and `showMessage` for failures (see user signaling).

**What is deliberately not replayed:**

- In-flight requests. They were answered with errors, and editors re-request on the next interaction.
- Server-initiated registrations. The new incarnation will re-register as it likes. Kate ignores them, and Eglot replaces them by id.
- Pending `workspace/applyEdit`.
- Pull-diagnostic resultIds.

**Version semantics:** `didOpen` uses the editor's current `docver`. The server sees a fresh document at version N, and that is legal (versions only need to increase for that incarnation). Diagnostics from the new incarnation carry version N, which passes the stale-version drop in `on_server_notification`.

---

## 8. User signaling

| Event | Channel | Level | Content |
|---|---|---|---|
| Child crashed, restart scheduled | `window/logMessage` + rass stderr log | Warning | `rass: <launch_name> exited (code N / signal SIGX); restarting in Xs (attempt k/max)` + last stderr line |
| Restart succeeded | `window/logMessage` | Info | `rass: <launch_name> restarted (pid P)` |
| First crash in a session | `window/showMessage` | Warning | `rass: <launch_name> crashed and is being restarted` (once per server per session, so it is not noisy in Kate's notifications or Eglot's echo area) |
| Budget exhausted / startup failure | `window/showMessage` | Error | `rass: <launch_name> keeps crashing (k times in Ns); disabled for this session. Last stderr: …` |
| Clean exit 0 without shutdown | `window/showMessage` | Warning | `rass: <launch_name> exited; not restarting` |
| Lost capability after restart | `window/logMessage` | Warning | `rass: <launch_name> no longer provides <cap>` |

Avoid `window/showMessageRequest`. The editor may block on it (lsp-mode), and Kate's support for it is limited. Avoid `window/workDoneProgress/create` for restart progress, because it adds round-trips and token-collision risk. Plain `$/progress` without a created token is not allowed. Respect `notify_client`'s `shutting_down` suppression (`rassum.py:217-227`).

---

## 9. Risks and gotchas (ranked)

1. **Replay fidelity (configuration).** If rass does not store and replay `didChangeConfiguration`, restarted servers run with default settings. For the user's kate-vue preset, vtsls then loses `tsserver.globalPlugins` and Vue breaks silently. Kate will not resend it. This is the number one correctness risk.
2. **Overlay key drift (`server.name` mutation).** `server.name` becomes `serverInfo.name` after initialize (`frassum.py:577-578`). Re-initializing with name-based overlay matching then applies different `initializationOptions` than the first time. Mitigation: replay the stored post-overlay params and use `launch_name` for anything identity-like (streaming token, logs).
3. **Concurrency.** There are many independent tasks (per request, per server reader, background pulls, the `_broker`). Without a synchronous mark-dead and a generation check on every callback, races remain: a write sneaks into a dead pipe, a response from incarnation g is attributed to g+1, or a didOpen is sent twice. Every await is a potential interleaving point.
4. **Frozen client-facing caps.** The merged caps cannot be changed for Kate (no dynamic registration) or Eglot (watchers only). A restarted server that loses a cap means rass keeps advertising something it can no longer fully provide. Requests for that cap return empty or an error, which is benign in all three editors.
5. **Crash loops amplified by replay.** A poison document crashes the server on every replay. The budget bounds it. The cost is k restarts of an expensive server (vtsls) in a short time, with CPU spikes the user can notice. Backoff mitigates this.
6. **Process cleanup.** node-based servers spawn children (tsserver). Killing only the direct child leaks tsserver processes, especially on Windows `.cmd` shims. A process group (POSIX) is needed in v1. Job Objects (Windows) are deferred.
7. **Changing default routing.** Switching the default from `servers[0]` to `self.primary` matters for third-party presets that reorder `servers`. Grep shows that only the user's `_mason.hover_to_all` and the bundled presets override `on_client_request`, and all of them already treat the parameter as a filterable list.
8. **Exit-code behavior changes.** CI tests and wrappers that relied on rc=1 on a child crash change. `test/server-crash` must be rewritten. `--on-primary-failure=exit` preserves the old behavior for those who want it.
9. **Pre-existing issues surfaced, not caused:**
   - the `response_aggregations` leak
   - stderr not drained with `--quiet-server`
   - no timeout on the single-responder path or on the final `wait()`
   - progress-token and registration-id collisions across servers
   - stateless-URI diagnostics overwriting each other

   Fix the first three as part of this work. They directly affect crash and hang handling. Note the last two.
10. **The Vue pair dependency.** When vtsls dies, vue-language-server blocks on `tsserver/response` until rass answers. It is safe if the `request_server` futures are failed promptly. If they are not, vue hangs and looks like a second failure.

---

## 10. Test plan

### 10.1 Test server additions (a test-local `server.py` in each new test dir, following the existing pattern)

- `--crash-on <method>` exits with `--exit-code N` (default 1) when the method is received. This covers initialize, initialized, a request, or a notification.
- `--crash-once <marker-file>`: crashes only if the marker file does not exist, and creates it first. The restarted incarnation then survives, which allows testing restart plus replay.
- `--crash-after-ms N` for crashes not tied to a message.
- `--exit-code 0` for the intentional-exit path.
- `--garbage-on <method>` writes an invalid header (the protocol-error path).
- `--spam-stderr` writes many KB to stderr (the drain test under `--quiet-server`).
- On `didOpen`, publish diagnostics containing `version` and a hash of the text, so replay correctness can be asserted.
- Respond to a custom request `test/state` with the docs it knows, its config and its incarnation pid.
- `--progress-on <method>` sends `$/progress begin` and never ends it.

### 10.2 Scenarios (each a `test/<name>/{client.py,server.py,run.sh}` dir driven by `yoyo.py`)

| # | Scenario | Asserts |
|---|---|---|
| 1 | `secondary-crash-isolated` | s2 crashes on `initialized`. Hover still answered by s1. rass rc=0 at the end. `showMessage` Warning received. |
| 2 | `secondary-crash-inflight-multi` | s2 crashes on receiving `textDocument/codeAction` while s1 answers. The client gets s1's result in well under 3s (no full timeout). |
| 3 | `crash-inflight-single` | The primary crashes on receiving `textDocument/hover`. The client gets `-32803` (no hang). |
| 4 | `restart-replay` | `--crash-once` on `textDocument/didChange` v3. After the restart, `test/state` shows the docs at version 3 with the correct text, the replayed config, and a new pid. Diagnostics carry version 3. |
| 5 | `crash-loop-budget` | Always crashes on `initialized`. After `max-restarts`, a `showMessage` Error, no more spawns (count the pids via a side file), and the session continues with s1. |
| 6 | `startup-failure` | A secondary with a nonexistent binary: rass continues, with an Error message. A primary with a nonexistent binary: rc=1 (preserves today's behavior). |
| 7 | `clean-exit-no-restart` | s2 exits 0 on `initialized`: no restart, Warning. |
| 8 | `diags-cleared-aggregated` | s2 publishes diagnostics, then crashes. The client receives a `publishDiagnostics` without s2's items. |
| 9 | `diags-cleared-streaming` | Same with `$streamingDiagnostics`. The client receives an empty `$/streamDiagnostics` with s2's original token. |
| 10 | `progress-ended` | s2 begins progress, then crashes. The client receives the `end` for that token. |
| 11 | `server-request-dropped` | s2 sends `workspace/configuration`, then crashes before the client replies. The client reply does not crash rass, and the new incarnation does not receive it. |
| 12 | `rass-request-future` | Vue-style logic with a `request_server` to s2, which crashes. The broker still answers (unit test via a custom logic class). |
| 13 | `stash-resolve-after-restart` | Completion from incarnation 1, restart, `completionItem/resolve`: returns the unresolved item. The new server never sees the stale `data`. |
| 14 | `didchange-during-replay` | The client sends didChange while s2 is in STARTING (slow initialize via `--delay-ms` in the toy). Final `test/state` text equals the client text, and the version matches. No double didOpen. |
| 15 | `shutdown-during-restart` | The client sends shutdown/exit while s2 is in backoff. rass exits promptly (<1s), with no orphan processes (check the pids). |
| 16 | `quiet-server-stderr-drain` | `--quiet-server` + `--spam-stderr`: requests still answered (fixes the latent hang). |
| 17 | `protocol-garbage` | s2 sends a bad header. s2 is killed (pid gone) and handled as a crash. |
| 18 | `server-crash` (rewrite) | The existing test: now expects the session to continue, or rc=1 only with `--on-primary-failure=exit`. |

Windows: most of these become runnable on Windows (today `server-crash` is skipped because the test depends on rass exiting). Process-group tests are skipped on Windows.

Manual verification matrix: Kate kate-python (kill ruff with `kill -9` mid-edit), Kate kate-vue (kill vtsls; check that Vue features recover and globalPlugins are present), Eglot kate-ts (kill eslint; check that diagnostics clear and return), lsp-mode smoke test.

---

## 11. V1 scope vs deferred

**V1 (must have):**

- No `RuntimeError` exit on a child's death. Synchronous mark-dead and generation counter.
- A write chokepoint covering all 6 write sites, catching connection and OS errors.
- Cleanup of inflight requests, aggregations, rass futures, server-request mapping, the single-responder path, and the empty-responders error `-32803`.
- Logic cleanup: live-only routing, primary-aware default route, `_pushdiags_complete` over live servers, diagnostics clearing (aggregated and streaming with a stable token), progress end synthesis, and generation checks on stash and `commands_map`.
- Restart: backoff, budget, exit-0/startup-failure rules, and process group kill (POSIX). Replay of initialize (stored params), initialized, the stored `didChangeConfiguration`, and the didOpens with the race guard.
- User signaling via `showMessage`/`logMessage`.
- Always drain stderr. Kill on protocol garbage. Timeouts on shutdown waits.
- CLI flags: `--no-restart`, `--max-restarts`, `--restart-window-s`, `--on-primary-failure`.
- `Vue3Logic._broker` robustness. Rewrite `test/server-crash`, plus scenarios 1-11, 14 and 15.

**Deferred:**

- Queueing requests to a restarting server and replaying them after the restart (v1 returns errors).
- Dynamic registration and unregistration of client-facing caps after caps drift (only useful for lsp-mode).
- Namespacing of progress tokens and registration ids across servers.
- Windows Job Objects / `taskkill /T` process-tree cleanup.
- Hang detection (liveness pings or request deadlines) for live but stuck servers.
- Refresh requests after restart beyond semanticTokens/codeLens.
- A `rass/serverStatus` custom notification or command for editors that want to display per-server status.
- A per-server restart policy in presets (for example "never restart X").

---

## 12. Open questions

1. When the **primary** exhausts its budget, should rass default to staying degraded (secondaries only, hover etc. erroring), or to exiting so the editor's restart policy takes over? This report recommends `degrade` with an Error message, but `exit` matches user expectations from before this change.
2. Should exit code 0 without a shutdown really mean "don't restart"? Some servers exit 0 on fatal errors. A possible alternative: restart, but count the exit double against the budget.
3. Is replaying `didChangeConfiguration` sufficient, or do some servers also need the client's `workspace/configuration` answers cached and replayed proactively? Pull-based servers will ask again, so probably sufficient.
4. Should restart notifications use `showMessage` at all for Kate (which can pop notifications), or `logMessage` only, with `showMessage` reserved for terminal failures?
5. On a primary restart, should rass resend semantic tokens or other refresh requests to Eglot? The capability check allows it. Is the UX gain worth the request?
6. How should a restarted server's **lost** capabilities be surfaced: only in the log, or with a one-time `showMessage`?
7. Should the restart budget be per server or global across all servers (protecting against a machine-level problem such as OOM)?
8. Is the Vue pair (vue-language-server + vtsls) safe to restart independently, or should a vtsls restart also restart vue-language-server (via an `on_server_restarted` hook in Vue3Logic)? This needs a real-world experiment.
