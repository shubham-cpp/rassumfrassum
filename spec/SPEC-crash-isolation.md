# Spec: crash-isolation — V1

Status: approved 2026-12-04 (round 3: targeted amendments per `revision-decisions.md` R0–R14; round 2 scope unchanged, isolation only, per D5)

Module id: `crash-isolation`. Build step 4 (D14). Depends on `core-protocol`, `server-spec`, `logging`, `response-aggregation`.
Research: `spec/research/01-crash-isolation.md` (§1.3 state inventory, §5 editor behaviour, §8 signalling). Restart and replay from that research belong to the deferred `crash-restart` module.
Inherits `spec/CONVENTIONS.md`. Names, constants and exceptions are cited from CONVENTIONS §Interfaces and are not restated.

## Assumptions

1. `core-protocol` has landed. It provides the per-server outbound queue and writer task, hung detection at `HUNG_QUEUE_BYTES`, the reaper (`killpg`, `EXIT_GRACE_S`, `TERM_GRACE_S`, `SIGNAL_GRACE_S`), index namespacing (`protocol.ns`; the round trip is the owner's dict, R12), `LspLogic.registrations_of`, the progress-token map, the request deadline `REQUEST_TIMEOUT_S` (R1), and stream-diagnostic tokens built from `Server.label` (D-20). This spec owns none of them.
2. `server-spec` has landed: `Server.label`, `ServerSpec.optional`, launch with `new_process_group`, the launch-failure policy (D7), `ServerCrashed(label, returncode)`, and `run_multiplexer` that never calls `sys.exit`.
3. `logging` has landed: always-drained stderr, the crash ring buffer and crash report, `fatal()`, and `[label]` attribution.
4. `response-aggregation` has landed: the D8 pipeline, `LspLogic.admits`, `EMPTY`, the stash and its `drop_server` hook, the executeCommand map and its dead-command-owner tombstone (RA §9), `RouteTargetDead(label)` for LABEL routes (R6), and the filtering of class-made server lists through `admits()` (R6).
5. "Primary" means `servers[0]` in launch order (`logic.primary`). `Vue3Logic` needs it (`presets/vue.py`), so a dead primary cannot be degraded around.
6. Kate is the acceptance target. It shows `window/showMessage` in its output pane, and it stops restarting a server after two quick deaths (`lspclientservermanager.cpp:604-637`, 26.08.3).

## Objective

Today one child reaching EOF ends the whole session. The reader raises `RuntimeError` (`rassum.py:584-589`), and `gather` turns it into `sys.exit(1)` (`rassum.py:715-719`). Kate then restarts every server, and after two such deaths it gives up. One flaky secondary (ruff, eslint, tailwind) takes pyrefly or vtsls down with it.

After this module, a **secondary** death is a local event. rass marks the server dead, cleans up everything it owned, tells the user once, and keeps serving with the remaining servers. A dead server stays dead for the rest of the session. A **primary** death still ends the session, but cleanly: one message, a crash report, and the exit path through `ServerCrashed`, so the editor's own restart takes over.

User stories:
- *Kate, `kate-python` (pyrefly + ruff).* ruff segfaults mid-edit. Hover and pyrefly diagnostics keep working, ruff's diagnostics disappear at once, and Kate shows one warning. Reopening the session (or restarting the LSP server in Kate) brings ruff back.
- *Kate, `kate-vue` (vue-language-server primary, vtsls, tailwind).* vtsls dies while vue-language-server has a `tsserver/request` outstanding. The broker answers `tsserver/response` with a `null` body, so the primary does not hang.
- *Primary death.* pyrefly dies. Kate gets an Error message naming it, rass exits 1, and Kate restarts the session.
- *Optional server missing* (D7). `eslint` is `optional = True` and not installed. The session starts without it, and Kate shows one warning after it sends `initialize`.

## Tech Stack

No change. Standard library only.

## Commands

No new flags. `bash test/server-crash/run.sh` runs the rewritten scenario; the rest are in the table below.

## Project Structure

```
src/rassumfrassum/rassum.py      on_server_death(), death watchers, pre-initialize message queue,
                                 in-flight completion; ServerCrashed raised for a dead primary
src/rassumfrassum/frassum.py     Server.dead/.death, admits() liveness clause, on_server_died()
                                 (diagnostics, commands, stash, registrations, progress)
src/rassumfrassum/presets/vue.py Vue3Logic._broker: try/finally, always answers tsserver/response
test/test2.py                    toy-server --close-stdin-on / --exit-after / --bad-frame-on METHOD
                                 (extends the upstream-fixes harness)
test/crash-*/                    new scenarios; test/server-crash rewritten
```

## Code Style

`on_server_death` is synchronous up to and including `server.dead = True`. No `await` comes before that line, so no other task can enqueue to the server after it has been seen dead. The rest of the cleanup runs in one task it spawns.

```python
    def on_server_death(server: Server, cause: str) -> None:
        # SPEC-crash-isolation §2: mark first, clean up in a task
        if server.dead or shutting_down:
            return
        server.dead, server.death = True, cause
        if server is logic.primary:              # launch-order servers[0]
            fatal_death.set_result(server)          # primary: §4
        else:
            spawn(cleanup_dead_server(server))      # tracked task set
```

## Design

### 1. States and detection

A server has two states, `live` and `dead` (`Server.dead: bool`, `Server.death: str | None` for the cause). There is no `starting` or `restarting` state, so nothing is gated during start-up (this is why A-M2 disappears).

Death is any of these, while `shutting_down` is not set. The first signal to be acted on wins (see the exit/EOF rule below the table):

| Signal | Where | Cause text |
|---|---|---|
| stdout EOF, or a framing error on the server's stdout (no `Content-Length`, bad length, undecodable header) | server reader (`rassum.py:584-589`) | `exit code N` / `exited (rc 0)` / `signal SIGX` once the process has exited, else `stdout closed` or `framing error: <detail>` |
| process exit | a per-server `proc.wait()` watcher | `exit code N` / `exited (rc 0)` / `signal SIGX` |
| write error (`BrokenPipeError`, `ConnectionResetError`, `OSError` incl. WinError 232) | core-protocol's writer task | `write failed: <strerror>` |
| outbound queue above `HUNG_QUEUE_BYTES` | core-protocol's queue | `hung: not reading its input` |

- **Exit vs EOF (C-9).** When the watcher sees the process exit first, it does not call `on_server_death` at once: the reader keeps running to EOF for at most `EOF_GRACE_S`, so replies the server wrote before exiting are still delivered. `on_server_death` runs at EOF or when the grace ends, whichever is first.
- A server that exits with rc 0 mid-session (before `shutdown`) is still a death: same cleanup and messages, with cause text `exited (rc 0)`.
- A server stdout framing error is a death of that server only; rass cannot resynchronize the stream, so it does not try. (Client framing errors are core-protocol §8.3 and unrelated.)
- Exceptions raised while *handling* a server→rass message are not deaths (D4). They are logged at error level and the message is dropped.
- A death after `shutdown` was received (with or without an id, U1) is expected: no signalling, no cleanup messages, today's quiet path.
- **Initialize timeout (R12).** A **secondary** that has not answered `initialize` when `--initialize-timeout-ms` expires (`frassum.py:600-610`) is dead with cause `initialize timed out`, and is reaped like any other dead server. The timer counts from the first `initialize` reply arrival, as today (`frassum.py:600-610`) and RA §10 (amended 2026-12-05, CI-0 (a)). A late **primary** is not: rass logs a `warn` naming it and keeps waiting for its reply, and the `initialize` response is sent when the primary answers. The wait is bounded by core-protocol's `REQUEST_TIMEOUT_S` deadline (§1.7), which covers `initialize` like any forwarded request: `initialize` is non-idempotent, so at expiry the client gets `-32803` "[rass] no reply from <primary label>". Today rass instead answers `initialize` without the late primary and ignores it for the session (amended 2026-12-05, S1/S3). Secondaries still outstanding at the timeout are dead in both cases (Open Question 2).
- A server that keeps reading but never answers is not declared dead; each request to it ends at `REQUEST_TIMEOUT_S` (core-protocol, R1).
- Every dead process goes to core-protocol's reaper (`killpg`, then `TERM_GRACE_S`). This spec adds no kill logic.

### 2. Cleanup checklist (secondary death)

`cleanup_dead_server(server)` runs these in order. Each step tolerates a server that never finished `initialize`.

| # | State | Action |
|---|---|---|
| 1 | Outbound queue (core-protocol) | The queue's enqueue refuses every message for a dead server and returns "not delivered". Queued bytes are discarded and the writer task ends. This is the only chokepoint, and it refuses **only** for `dead`. |
| 2 | Process | Handed to core-protocol's reaper. Its reader, stderr drain and watcher tasks are awaited so no "Task exception was never retrieved" appears. |
| 3 | In-flight client requests and their aggregations (`Session.inflight`) | Remove the server from each responder set and from each aggregation's outstanding set. If others are still outstanding, wait for them as usual. If none are outstanding and some answered, dispatch now through `process_responses`. If none answered at all, reply `-32803` `[rass] <label> exited before answering '<method>'`. A refused enqueue (step 1) is handled exactly like this; it only happens when the server dies between target selection and enqueue. Server lists returned by a logic class's own `on_client_request` (`Vue3Logic`, an `intercepts` class) are filtered through `admits()` before dispatch (RA §1, R6), so a dead server is never in them; an empty result replies `EMPTY[method]`. |
| 4 | rass-originated requests to the server (`Session.rass_reqs`) | Resolve every pending future with `(True, {"code": -32803, "message": "[rass] <label> exited"})`. `request_server` to a dead server returns that at once without writing. `Vue3Logic._broker` wraps its call in `try/finally` and always sends `tsserver/response [[seq, body]]`, with `body = null` on failure. |
| 5 | Server→client requests from the server (`Session.server_reqs`) | Keep the entries. When the client replies, consume the reply, log it at debug, and skip `on_client_response`. |
| 6 | Stash | Call response-aggregation's `drop_server(server)`. A later resolve whose token was the dead server's follows response-aggregation's miss rule; the dead server is never a candidate. |
| 7 | `commands_map` (`frassum.py:106`) | Remove the server's entries and remember `command → label`. `workspace/executeCommand` for such a command replies `-32803` `[rass] command '<cmd>' belonged to <label>, which exited`. This is its own rule, **dead command owner → `-32803`**, kept in a tombstone map and listed in RA §9 (D-23); it is not the LABEL-route rule of §3. |
| 8 | Registrations | For each id in `registrations_of(server)` (already namespaced, `protocol.ns`): send `client/unregisterCapability` only if the client advertised `dynamicRegistration` for that registration's method (Eglot watchers; never Kate). Drop the server's `file_watchers` entries (`frassum.py:108`). |
| 9 | Progress | For each open token in core-protocol's progress map for the server, send `$/progress {token, value: {kind: "end", message: "[rass] <label> exited"}}` and drop the mapping. Tokens created but never begun are just dropped. |
| 10 | Diagnostics, aggregated | For each document, pop the server from `inflight_pushes`/`inflight_pulls`. If it had contributed non-empty diagnostics, republish with `_publish_pushdiags`: the remaining servers' union, or `[]` when the dead server was the only contributor. `_pushdiags_complete` (`frassum.py:871-879`) compares against **live** servers, so a dead one never stalls a publish. |
| 11 | Diagnostics, raw-forwarded URIs (no document state) | rass keeps, per server, the set of URIs whose last publish from that server was non-empty. For each URI where **only** the dead server has a non-empty last publish, send `publishDiagnostics {uri, diagnostics: []}`. URIs shared with a live server are left alone (Open Question 3). |
| 12 | Diagnostics, streaming (`--stream-diagnostics`) | rass keeps, per server, the URIs whose last streamed list from that server was non-empty, as #11 does (amended 2026-12-07, F-5: a URI it last streamed `[]` for is already clear and is not cleared again). For each such URI, send `$/streamDiagnostics {uri, version, token, diagnostics: []}` (the document's current version when it is open) with the server's existing token (`frassum.py:467`, `:510`, `:934`). core-protocol builds that token from `Server.label` (D-20), so it is the one the client saw. |
| 13 | Signal | §5. |

### 3. Routing: the `admits()` liveness clause

The liveness clause is the first clause of the base `LspLogic.admits` in `frassum.py`. doc-filters later adds its document clause to the **same base method**, after this one (R6, D-11). `super()` chaining is the rule for preset subclasses that override `admits`, so they cannot admit a dead server either.

```python
    def admits(self, server, method, params) -> bool:
        if server.dead:            # SPEC-crash-isolation §3: liveness first
            return False
        return True                # doc-filters adds its document clause here
```

The rest is D8's pipeline, unchanged. A dead server is not a candidate. `primary` is `cands[:1]` over live candidates, so it never yields `-32803`; `first`/`all` routes fail over to the remaining candidates. No candidates replies `EMPTY[method]`. Server lists made by a logic class are filtered through `admits()` too (R6). Three rules name a dead server explicitly:

- **Dead LABEL route.** `select_targets` raises `RouteTargetDead(label)` when a LABEL route names a dead server, and RA's pipeline turns it into `-32803` `[rass] <label> exited`. RA owns the definition, this spec the liveness that triggers it; scenario `dead-label-route` (preset-routing).
- **Dead sticky owner.** If `owners[owner_key]` (e.g. the semantic-tokens owner fixed at `initialize`) is dead, it is not in `cands` and there is **no target**: the reply is `EMPTY[method]`. rass never falls through to another server, because the client was given only the owner's legend (R6, D-02).
- **Dead command owner** → `-32803` (§2 #7, RA §9).

Notifications (`didOpen`, `didChange`, …) skip dead servers through the queue chokepoint. The client-facing capabilities from `initialize` stay as they were. `shutdown` fan-out (U1) does not wait for dead servers, and `exit` is not forwarded to them.

### 4. Primary death

1. `on_server_death` sets `fatal_death`. The multiplexer stops reading the client.
2. rass sends the Error `showMessage` (§5) and waits for the client writer to drain.
3. logging writes the crash report for the primary (label, cause, uptime, stderr tail).
4. The other servers go through core-protocol's stdin-EOF teardown (`exit`, `EXIT_GRACE_S`, reaper).
5. `run_multiplexer` raises `ServerCrashed(label, returncode)`. `main` maps it to exit 1 (server-spec), with one `fatal()` line.

In-flight requests are not answered. The client is about to see EOF. This applies to every preset; there is no flag.

### 5. Signalling (exact text)

- Every message starts with `[rass] ` and names servers by `Server.label`. `<cause>` is the cause text from §1.
- `<tail>` is the last non-empty line of the server's stderr ring buffer, cut to 200 characters. With no line, the `Last stderr: …` clause is left out.
- Each message is also logged once at `warn` (Error type at `error`).
- Messages respect `notify_client`'s `shutting_down` suppression (`rassum.py:217-227`).
- **Queueing (A-m4):** any message produced before rass has read the client's `initialize` request is queued. The queue is flushed right after that request is read, before its response, which LSP allows. If the client never sends `initialize`, the queue is dropped.
- Never `window/showMessageRequest` or `window/workDoneProgress/create`.

| Event | Channel | Type | Text |
|---|---|---|---|
| Secondary death | `window/showMessage` | Warning (2) | `[rass] ruff stopped (exit code 2); other servers are unaffected. Restart the language server to bring it back.` |
| Secondary death | `window/logMessage` | Warning (2) | `[rass] ruff stopped (exit code 2) after 41.2 s and stays stopped for this session. Last stderr: <tail>` |
| Primary death | `window/showMessage` | Error (1) | `[rass] pyrefly (primary) stopped (signal SIGSEGV); rass is exiting so the editor can restart it.` |
| Optional server skipped at launch (D7) | `window/showMessage` | Warning (2) | `[rass] eslint (optional) was not started: <ServerLaunchError text>` |

A server can die only once, so each server produces at most one `showMessage` per session. The skip message uses `str(ServerLaunchError)` from server-spec. It is not re-worded here.

### 6. Scenarios whose expectations change

Changing these is the ask-first behaviour change. It is listed for sign-off in `capability-map.md` §Behaviour changes (R0), built from this spec's "Behaviour changes" section, not approved by this spec. Re-derived in round 3 from the current scenario definitions (R5): a `grep` for `--crash-on`, `--stall-stdin` and `rc 1` over every spec and `test/`.

| Scenario (owner) | Today / before this module | After |
|---|---|---|
| `test/server-crash` (existing) | rc 1 when s2 crashes after init; Windows skip | Rewritten: s2's death gives the Warning `showMessage` naming `s2`, hover is answered by s1, `shutdown`/`exit` gives rc 0. The Windows skip goes, because rass no longer has to exit while the stdin thread is blocked. |
| `hung-server-fatal` (core-protocol) | s2 `--stall-stdin`: rc 1, stderr names s2 and "stopped reading", no pid alive | `hung-server-fatal` moves its stall to s1 (primary): rc 1 (`--expect-rass-rc 1`), stderr names `s1` and 'stopped reading', no pid alive. The hung-secondary case is `crash-hung-secondary` only (amended 2026-12-05, CI-0 (b), E-33; narrows the signed-off row, which made it a secondary with rc 0). If core-protocol renames the scenario, this row follows it. |
| Server stdout framing error = death (§1) | the reader fails as on EOF and the session exits 1 | Death of that server only (secondary: Warning, session continues; primary: §4). New scenario `crash-framing-error`. |
| `drop-tardy-response` (existing; added at planning) | s2 misses `--initialize-timeout-ms 2500`; its tardy reply is dropped; no further message | s2 is a late secondary, so it is dead: the client first reads one Warning `showMessage` and one Warning `logMessage` naming s2 (any order, §5), then `assert_no_message_pending` holds. A second client phase keeps a tardy **non-`initialize`** response from a live server so that `--drop-tardy` stays covered (amended 2026-12-05, S2). Timings: `--initialize-timeout-ms $(scaled_ms 500)` and s2 `--initialize-delay $(scaled_ms 2000)`, at least 3× apart (G8; amended 2026-12-05, CI-0 (d)). |
| Late **primary** at initialize (no existing scenario) | answered without it, then ignored for the session | WARN, wait up to `REQUEST_TIMEOUT_S`, then `-32803` "[rass] no reply from <label>"; answered when the primary does if within the deadline (`initialize-late-primary`) (amended 2026-12-05, S1/S3). |
| core-protocol §2 exit-code table, row "a child crashes before `shutdown` → 1" (spec text) | 1 | Primary: 1 (via `ServerCrashed`). Secondary: no exit. |

Checked and **unchanged** at this step: `errors-visible-at-warn` (b) (upstream-fixes; authored with the **primary** s1 crashing, R5), `crash-report-at-warn` (logging; primary s1), `multiplexer-in-process` (server-spec; single primary), `launch-error-missing-binary` (server-spec; launch policy is D7), `slow-initialize` (the late server is a secondary that answers inside `--initialize-timeout-ms`), `cancel-request` (no server dies), `check-crash` (written to pass before and after this module). `rass-originated-request` is core-protocol's (R3).

## Behaviour changes

(R0) `capability-map.md` §Behaviour changes is built from this section and is the single sign-off list.

**(a) User-visible changes**

- A **secondary** server's death no longer ends the session: rass keeps serving with the others, sends one Warning `showMessage` naming it, clears its diagnostics and ends its progress. This covers crash, exit (including rc 0), write failure, a hung secondary (`HUNG_QUEUE_BYTES`) and a framing error on its stdout. Today every one of these exits rass with 1.
- A **primary** death still exits 1, now with one Error `showMessage`, a crash report and no child left alive.
- **Initialize timeout:** a secondary that misses `--initialize-timeout-ms` is now dead (Warning, process reaped); today it keeps running, excluded. A late primary also changes: today rass answers `initialize` without it and ignores it for the session; now rass warns on stderr and waits for it, up to `REQUEST_TIMEOUT_S`, then answers `-32803` (amended 2026-12-05, S3).
- A request in flight to a server that dies with no other answer gets `-32803` `[rass] <label> exited before answering '<method>'`; `workspace/executeCommand` for a dead server's command gets `-32803`. Today the session ends instead.
- A missing `optional` server produces one Warning `showMessage` after `initialize`.

**(b) Existing scenarios whose expectations change at this step** (detail in §6)

- `server-crash`: s2's death → Warning naming `s2`, hover answered by s1, rc 0 after `shutdown`/`exit`; no Windows skip.
- `hung-server-fatal` (core-protocol): moves its stall to s1 (primary): rc 1, stderr names `s1` and 'stopped reading', no pid alive; the hung secondary is `crash-hung-secondary` only (amended 2026-12-05, CI-0 (b)).
- Unchanged, checked: `errors-visible-at-warn` (b), `crash-report-at-warn`, `multiplexer-in-process`, `launch-error-missing-binary`, `slow-initialize`, `cancel-request`, `check-crash`.

## Testing Strategy

Fake servers use the upstream-fixes harness (`--crash-on`, `--pid-file`, `--record`, `--stall-stdin`, inbox, `send_raw`). This module adds three options: `--close-stdin-on METHOD` (the server closes its stdin and keeps running), `--exit-after METHOD` (answers it, then exits 0 at once) and `--bad-frame-on METHOD` (writes a header block without `Content-Length` instead of the reply). An initialize delay uses the same option as `test/slow-initialize/server.py`, moved into the harness. Tests assert order and outcome. At most one `TIMEOUT_SCALE`'d bound per test.

| Scenario | Setup | Asserts |
|---|---|---|
| `server-crash` (rewritten) | s1; s2 crashes after `initialized` | §6 row. |
| `crash-notify` | s2 writes one 300-character stderr line, then exits 3 on `didSave`; run 2: s2 writes no stderr | Exact §5 texts for `showMessage` and `logMessage` (type 2), uptime masked; the `Last stderr:` tail cut to 200 characters; run 2 omits the clause; stderr has each text once at `warn` (amended 2026-12-05, CI-0 (c), E-32). |
| `crash-secondary-keeps-session` | s2 `--crash-on textDocument/didChange --record F` | Then `didChange`, hover and codeAction are answered from s1. F ends at the fatal `didChange`. rc 0. |
| `crash-inflight-aggregation` | s1 answers codeAction after a short delay; s2 `--crash-on textDocument/codeAction`; codeAction timeout set long | The reply holds only s1's actions and arrives before the codeAction timeout (the one scaled bound). |
| `crash-inflight-single` | s2 alone has `definitionProvider`; s2 `--crash-on textDocument/definition` | That reply is `-32803` naming `s2`. The next definition gets `EMPTY` (`null`). Hover still works. |
| `crash-primary-exits` | s1 `--crash-on textDocument/hover`; s2 `--pid-file P` | The client gets the Error `showMessage` naming `s1 (primary)`, then EOF. rc 1. stderr has the crash report for `s1`. After a scaled wait, `kill -0` fails for s2's pid. |
| `crash-during-initialize` | s2 `--crash-on initialize` | The `initialize` result comes from s1 alone. The Warning arrives after the client sent `initialize`. The session works. |
| `crash-diagnostics-cleared` | Both publish for doc A; only s2 has non-empty diagnostics for doc B; s2 `--crash-on textDocument/didSave` | After `didSave`: A republished with s1's items only, and B with `[]`. |
| `crash-diagnostics-cleared-streaming` | Same, with `--stream-diagnostics` | `$/streamDiagnostics` with s2's earlier token and `diagnostics: []`. |
| `crash-progress-ended` | s2 creates and begins a token, then crashes on `didSave` | `$/progress` `end` with the same namespaced token the client saw in `begin`. |
| `crash-unregister` | s2 registers a file watcher. Run 1: client advertises watcher `dynamicRegistration`. Run 2: it does not (Kate shape). | Run 1: `client/unregisterCapability` with the id the client saw. Run 2: none. |
| `crash-server-request-orphaned` | s2 sends `workspace/configuration`, then crashes before the client replies | The client's late reply causes no error. Hover still works. rc 0. |
| `crash-command-owner-dead` | s2 owns `x.fix`; s2 crashes on `didSave` | `workspace/executeCommand x.fix` gets `-32803` naming `s2`. s1 never receives it. |
| `crash-stash-dropped` | s2 returns completion items with `data`, then crashes | `completionItem/resolve` of an s2 item follows response-aggregation's miss rule. s1's record has no resolve carrying s2's `data`. |
| `crash-hung-secondary` | s2 `--stall-stdin --pid-file P`; the client sends large `didChange`s until more than `HUNG_QUEUE_BYTES` is queued | Warning with `hung`. Hover is answered by s1. After a scaled wait, `kill -0` fails for s2's pid. |
| `crash-write-error` | s2 `--close-stdin-on textDocument/didSave` | Warning with `write failed`. Hover still works. |
| `crash-quiet-after-shutdown` | Both servers exit right after answering `shutdown` (with id); run 2 uses id-less `shutdown` via `send_raw` | No `showMessage` in either run. rc 0. |
| `optional-skip-message` | Preset: s1, plus an `optional` server whose binary is missing; the client waits a scaled delay before sending `initialize` | Nothing is received during the delay. Then the Warning naming the label and `not found`. Hover works. rc 0. |
| `crash-framing-error` | s2 `--bad-frame-on textDocument/hover`; s1 answers hover | Warning with `framing error` naming `s2`; the hover reply holds s1's answer; a later hover still works; rc 0. |
| `crash-exit-after-reply` | s1 and s2 both answer codeAction; s2 `--exit-after textDocument/codeAction` | The codeAction reply contains s2's actions (written before it exited, C-9). Then the Warning with `exited (rc 0)`. Hover still works. rc 0. |
| `crash-class-list-filtered` | A logic class whose `on_client_request` returns every server for hover (the `hover_to_all` shape); s2 `--crash-on textDocument/didSave` | After the death, hover is answered with s1's result alone, not `-32803`; s2 receives nothing after `didSave`. |
| `crash-sticky-owner-dies` | s1 without semantic tokens; s2 and s3 with `semanticTokensProvider` (s2 is the owner); s2 `--crash-on textDocument/didSave` | After the death, `semanticTokens/full` replies `EMPTY` (`null`); s3's record has no semantic-tokens request. |
| `crash-initialize-timeout` | `--initialize-timeout-ms` short; s2 delays `initialize` beyond it, `--pid-file P` | The `initialize` result comes from s1 alone; Warning with `initialize timed out` naming `s2`; after a scaled wait, `kill -0` fails for s2's pid; hover works; rc 0. |
| `initialize-late-primary` | `--initialize-timeout-ms` short; s1 (primary) delays `initialize` beyond it | stderr has a `warn` naming `s1`; the `initialize` result arrives after s1 answers and carries s1's capabilities; no Warning `showMessage`; hover works; rc 0. Bound case (amended 2026-12-05, S1): with `--request-timeout-ms` short and s1 never answering, the client gets `-32803` naming `s1`. |
| `crash-vue-broker-answers` | `Vue3Logic`; s1 sends `tsserver/request [[7,"quickinfo",{}]]`; s2 `--crash-on workspace/executeCommand` | s1 receives `tsserver/response [[7, null]]`. `exit 77` if the logic cannot be built in CI. |

**Manual (Kate 26.08.3):**
- `kate-python`: `pkill -9 -f 'ruff server'`. pyrefly hover keeps working, ruff's diagnostics vanish, and one warning appears.
- `kate-vue`: `pkill -9 -f vtsls`. Template features keep working, and nothing hangs.
- Kill pyrefly: one Error appears and Kate restarts the session.
- Headless: the same checks with `spec/research/lspprobe.py`.

## Boundaries

- **Always:** mark dead before the first `await`; send every child write through core-protocol's queue; keep client-facing capabilities frozen; answer every client request exactly once.
- **Ask first:** any `showMessage` beyond §5; making a secondary's death fatal for a particular preset; the §6 expectation changes (via the capability-map sign-off).
- **Never:** restart a server (deferred); send `client/unregisterCapability` for a method the client did not advertise `dynamicRegistration` for; forward a client reply to a dead server; exit because a secondary died; add kill or reaper logic here.

## Success Criteria

1. With a secondary dead, rass keeps running, and every client request gets exactly one response (`crash-secondary-keeps-session`, `crash-inflight-*`).
2. A request in flight at death completes from the remaining responders, or gets `-32803` naming the server if none answered (`crash-inflight-aggregation`, `crash-inflight-single`).
3. New requests never target a dead server, including lists made by a logic class (`crash-class-list-filtered`). With no candidates the reply is `EMPTY[method]` (`crash-inflight-single`); a dead sticky owner gives `EMPTY` with no fall-through (`crash-sticky-owner-dies`). A dead LABEL route target replies `-32803` (`dead-label-route`, preset-routing). A dead command owner replies `-32803` (`crash-command-owner-dead`).
4. All four detection signals mark the server dead (`server-crash`, `crash-hung-secondary`, `crash-write-error`, `crash-framing-error`); replies written before a process exit are still delivered and an rc 0 exit is a death (`crash-exit-after-reply`); a death after `shutdown` is quiet (`crash-quiet-after-shutdown`).
5. After a death the client sees the dead server's diagnostics cleared, its progress ended and its watcher registrations removed where the client supports that (`crash-diagnostics-cleared*`, `crash-progress-ended`, `crash-unregister`).
6. A primary death sends one Error `showMessage`, writes the crash report, raises `ServerCrashed(label, returncode)`, exits 1, and leaves no child alive (`crash-primary-exits`).
7. Message texts and types match §5. No message reaches the client before its `initialize` request (`optional-skip-message`, `crash-during-initialize`).
8. `Vue3Logic._broker` always answers `tsserver/response` (`crash-vue-broker-answers`).
9. No `BrokenPipeError`, `ConnectionResetError` or "Task exception was never retrieved" appears in the log of any `crash-*` scenario.
10. Only the §6 scenarios change expectations (the list in "Behaviour changes"). `test/run-all.sh`, ruff and basedpyright are green.
11. A secondary that misses `--initialize-timeout-ms` is dead and reaped (`crash-initialize-timeout`); a late primary gets a `warn` and is waited for up to `REQUEST_TIMEOUT_S`, then `-32803` (`initialize-late-primary`, `slow-initialize` unchanged) (amended 2026-12-05, S1/S3).

## Out of Scope (Deferred)

- **Module `crash-restart`** (no spec this round): restart, backoff, replay, generations, `--max-restarts`/`--restart-window-s`, the reconcile loop. Notes that must carry over:
  - A-M2: gate writes by message class, not only by state. A restarting incarnation's `initialize`/`initialized` and the replies to its own requests (`workspace/configuration`, `client/registerCapability`) must be deliverable.
  - A-M4: track `synced[server][uri] = version` so normal and replay document sync never apply one change twice. Use `didClose`+`didOpen`, not a full-text `didChange`, for `_RANGED_ONLY_SERVERS` (#55).
  - A-Q4: unregister the dead incarnation's `registrations_of` ids before the new incarnation re-registers (Eglot duplicates otherwise).
  - B-M11: replay must reapply the server-spec/U7 per-server `rass` overlay to a stored `didChangeConfiguration`. A late `initialize` reply is not promoted, because core-protocol drops replies that are not in flight. Replay honours doc-filters' per-document admission. Maps keyed by `id(Server)` (doc-filters' `servers.set`) survive only if the `Server` object is reused.
  - B-Q7: decide first whether restart matters to Kate at all, since Kate restarts rass itself and this module keeps rass alive.
  - D §4: sticky owners (`owners[owner_key]`, e.g. the semantic-tokens owner and its legend) and the resolve stash are per-server state that a restart must rebuild; a restarted owner may advertise a different legend than the client was given.
- Alive-but-silent servers: a server that keeps reading but never answers is not declared dead; each request to it ends at `REQUEST_TIMEOUT_S` (core-protocol, R1).
- `workspace/*/refresh` after a death: no client in the matrix needs it for a server that stays dead.
- A `rass/serverStatus` notification: no editor would render it.
- Per-preset "this secondary is required" (death is fatal): no user story yet.
- Windows process-tree kill: owned by core-protocol/server-spec if ever needed.

## Open Questions

1. **In-flight request with no answer at all: `-32803` or `EMPTY`?** Recommend `-32803`. The server accepted the request and lost it. `EMPTY` would tell the client "no rename edits" or "command did nothing" when nothing was decided.
2. **Initialize timeout = death?** **Resolved (round 3, R12):** a late **secondary** is dead (today it stays running but is excluded); a late **primary** gets a `warn` and rass keeps waiting, up to `REQUEST_TIMEOUT_S`, then `-32803` (amended 2026-12-05, S1) (today rass answers `initialize` without it and ignores it for the session, `frassum.py:600-610`, which leaves every primary-routed request unanswered), because exiting would turn a slow start into a crash that counts toward Kate's restart limit (D §5). The secondary rule is listed under Behaviour changes.
3. **Raw-forwarded URIs shared with a live server.** rass does not keep those lists, so it cannot republish them without the dead server's items. Recommend leaving them until the live server publishes again, and documenting it.
4. **Kate restart counter.** A primary death still counts toward Kate's two-quick-deaths limit. Recommend accepting this: it is the same as today, and secondaries no longer count at all.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-M2 (chokepoint blocks `initialize`/replay replies) | Fixed by scope: no `starting`/`restarting` state, chokepoint refuses only `dead`. Gate-by-class note carried to `crash-restart`. | §1, §2 #1, Deferred |
| A-M4 (reconcile double-applies `didChange`) | Deferred with restart; note carried | Deferred |
| A-m2 (misquoted constants; earlier-module scenarios) | Fixed: constants cited by name. The changed-scenario list was wrong in round 2 (C-25, D-25) and is re-derived in round 3 (R5) | Assumptions 1, §6, Behaviour changes |
| A-m3, B-M3, B-M4 (sessions/process groups) | Moved to server-spec/core-protocol (D3); nothing left here | Assumptions 1–2 |
| A-m4 (`showMessage` before `initialize`) | Fixed: queued until the `initialize` request is read | §5, `optional-skip-message` |
| A-Q4 (duplicate registrations after restart) | Deferred note | Deferred |
| A cross-spec 1 (death after id-less `shutdown`) | Fixed: expected, quiet | §1, `crash-quiet-after-shutdown` |
| A cross-spec 3, B-m1 (stash arrangement) | Fixed: only `drop_server` | §2 #6 |
| A cross-spec 4, B-M5 (launch-failure policy) | Fixed: D7; only the skip message is here | §5, §6 |
| A cross-spec 5 (identity across restarts) | Deferred note | Deferred |
| A missing-scope (server→rass handler exceptions) | Not a death (D4) | §1 |
| A cut (OQ-6 late-`initialize` promotion), B §5 OQ-6 | Taken for secondaries: treated as dead. A late primary is waited for (R12) | §1, OQ2 |
| B-M1 (reaper timings) | Fixed: core-protocol's reaper, cited by name | §1, §2 #2 |
| B-M2 (namespacing format) | Fixed: index-based `protocol.ns`; stream token built from `label` by core-protocol (D-20) | §2 #8, #12 |
| B-M9 (hung server) | Fixed: `HUNG_QUEUE_BYTES` overflow is a death; a silent-but-reading server is not dead and each request to it ends at `REQUEST_TIMEOUT_S` (C-27, R1) | §1, Deferred |
| B-M11 (restart under-specified) | Split per D5 | whole spec, Deferred |
| B-M12 (dead-target reply) | Fixed: D8 pipeline, `admits()` clause; dead LABEL via `RouteTargetDead` (C-13) | §3 |
| B-m8 (approval folded into spec) | Removed; sign-off via capability-map, built from this spec's Behaviour changes section, which now includes the initialize-timeout rule (D-26) | §6, Behaviour changes |
| B §5 OQ-1 (primary death) | Taken: exit via `ServerCrashed` | §4 |
| B-Q2 (streaming unexercised) | Kept to one cleanup row and one scenario | §2 #12 |
| B-Q7 (does restart matter to Kate) | Open question carried to `crash-restart` | Deferred |
| C-1, C-27a (silent server "bounded by timeouts") | Fixed: sentence replaced by the `REQUEST_TIMEOUT_S` rule (R1) | §1, Deferred |
| C-5, D-06, D-09 (§6 rows wrong or missing) | Fixed: §6 re-derived (R5); `errors-visible-at-warn` (b) uses primary s1 upstream, so unchanged; `crash-report-at-warn` and `multiplexer-in-process` rows removed; framing row is now the server-stdout rule with `crash-framing-error`; `hung-server-fatal` named | §6, Behaviour changes |
| C-9 (exit watcher beats the reader) | Fixed: reader runs to EOF for at most `EOF_GRACE_S`; rc 0 mid-session is a death, "exited (rc 0)" | §1, `crash-exit-after-reply` |
| C-13, D-10 (dead-LABEL mechanism; `primary` wording) | Fixed: `RouteTargetDead(label)` (RA owns it); "`primary`/" removed; SC 3 points at `dead-label-route` | §3, SC 3 |
| C-14, C cross-spec 2 (later rewrite drops liveness) | Moved: doc-filters keeps the liveness clause in `_pushdiags_complete` (R6) | doc-filters §5 |
| C-18 (`logic.servers[0]`) | Fixed: `logic.primary` | Code Style |
| C-25, D-25 (A-m2 row overstated) | Fixed: row corrected | Review disposition |
| C-30 (stale OQ4) | Fixed: OQ4 deleted | Open Questions |
| D-02 (sticky owner dies) | Fixed: no target → `EMPTY`, no fall-through | §3, `crash-sticky-owner-dies` |
| D-05, D-26 (sign-off list incomplete) | Fixed: Behaviour changes section (R0), incl. initialize timeout for secondaries | Behaviour changes |
| D-07 (class-made lists bypass `admits`) | Fixed: filtered through `admits()` (RA §1, R6); replaces the row-3 special case | §2 #3, `crash-class-list-filtered` |
| D-11 (`admits` layering) | Fixed: both clauses in the base method; `super()` for preset subclasses only | §3 |
| D-20 (stream token from mutable name) | Fixed in core-protocol (token from `label`); cited | §2 #12, Assumption 1 |
| D-23 (dead command owner unnamed) | Fixed: named as its own rule, listed in RA §9 | §2 #7, §3 |
| D §4 deferrals (restart state) | Added: sticky owners and resolve stash must be rebuilt by a restart | Deferred |
| D §5 on OQ2 (primary initialize timeout) | Taken: secondaries dead, late primary warned and waited for (R12) | §1, OQ2 |
