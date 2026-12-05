# Revision decisions (round 2)

Status: **binding for the round-2 revision** (2026-12-04). Inputs: `spec/reviews/review-A.md` (A-*), `spec/reviews/review-B.md` (B-*).

Every spec is revised against this file. Where a spec disagrees with this file, this file wins. Normative names, signatures and constants live in `CONVENTIONS.md` §Interfaces; specs cite them and do not restate them.

## D0. Process

- Each finding in both reviews is either fixed, or rejected with a one-line reason in the owning spec's "Review disposition" section. That section is a table of finding id, action and where it was handled, placed at the end of the spec.
- Scope cuts move to the spec's **Out of Scope (Deferred)** with a reason. They are not silently dropped.
- "Approving this spec is the behaviour-change approval" is removed everywhere (B-m8). All user-visible behaviour changes are listed once in `capability-map.md` §Behaviour changes, for explicit sign-off.
- The scenario count is **33** today (A-n1, B-n1).

## D1. New module `upstream-fixes` (B-M15)

A small slice of confirmed bugs. It lands first, as independent commits in upstream style. Each commit is a minimal change to the existing files with one scenario, and uses no new modules or abstractions. Later modules build on it and do not re-own these fixes.

| # | Fix | Evidence |
|---|---|---|
| U1 | **Lifecycle.** `shutdown` sent as a request is forwarded to each server as a request, and the client gets `null` once all servers have replied (capped at `SHUTDOWN_REPLY_TIMEOUT_S`). **Id-less `shutdown` (Kate)** triggers the same fan-out with no reply (A-B1). `exit` is forwarded to each server, rass exits 0 after a shutdown and 1 otherwise, and children get a simple bounded wait then `terminate()`. | A-B1, 07 P2 |
| U2 | A client `$/cancelRequest` always ends in exactly one reply for that id (policy in D6). | 07 P3 |
| U3 | `textDocument/diagnostics` typo at `frassum.py:552`. | 07 |
| U4 | `previousResultId` handling (#66). This is the same fix as the open upstream PR #67: reuse its approach and do not compete with it. | #66, #67 |
| U5 | A capability set to `false` no longer counts as supported (`frassum.py:207` and siblings), using a one-line `supported()` helper. server-spec later replaces it with `Server.supports`. | 03 |
| U6 | `--quiet-server` deadlock: stderr is always drained, and discarded when quiet. The threshold is about **192 KiB**, not 64 KiB (A-n2). | 06 F1, E3 |
| U7 | didChangeConfiguration strips the `rass` key and applies the per-server overlay (F4). This moves here from server-spec, which now cites it. | 06 F4 |
| U8 | The generic list merge no longer crashes (`dmerge([1],[2])`, A-E6). The minimal fix is to concatenate lists. response-aggregation later replaces it with the `generic` merge. | A-E6 |
| U9 | Completion-resolve `data` crash/hang (the probable Kate hang). Minimal fix only; response-aggregation later generalises the tokens. | 02 |
| U10 | `--stream-diagnostics` help text says "default: enabled" when the default is off (`main.py:100-109`). | A |
| U11 | Messages at error level are visible at `--log-level warn`. | 06 F3 |
| U12 | `--logic-class=X` is re-imported by its dotted name and breaks for file presets. This is the minimal fix; server-spec later passes the class as an object. | 06 F5 |
| H | **Harness, defined once here (A cross-spec 8):**<br>• `LspTestEndpoint` gets an inbox (messages read while waiting for another are kept, not discarded).<br>• `send_raw(obj)` writes arbitrary JSON, including an id-less `shutdown`.<br>• A toy-server option set: `--record FILE`, `--pid-file FILE`, `--crash-on METHOD`, `--stall-stdin`.<br>Later specs extend this harness and do not redefine it. | A, B |

**Not in this module:**
- Ordered dispatch and writer queues: core-protocol. They are not needed for Kate's lifecycle, because id-less `shutdown` and `exit` are both notifications, and notifications are already handled inline.
- Process groups and the SIGTERM handler: core-protocol.
- Namespacing: core-protocol.

## D2. Lifecycle constants are client-agnostic (A-B1, A-m1, B-M10)

- Defaults (named in CONVENTIONS):
  - `SHUTDOWN_REPLY_TIMEOUT_S = 2.0`
  - `EXIT_GRACE_S = 1.0` (wait for children after forwarding `exit`)
  - `TERM_GRACE_S = 0.5` (after SIGTERM to the process group, before SIGKILL)
- On **SIGTERM/SIGINT to rass**, the grace collapses:
  1. Forward `exit` to live servers.
  2. Wait `SIGNAL_GRACE_S = 0.05`.
  3. `killpg(SIGTERM)`, wait 0.05 s, then `killpg(SIGKILL)`.
  4. Flush logs and exit `128+signum` through normal interpreter exit.
- This keeps Kate's flow inside its own deadline: SIGTERM at 200 ms (`lspclientserver.h:51`), SIGKILL about 200 ms later. Clients that wait, such as Eglot, are no longer cut off mid-cleanup.
- `exit` is forwarded to a server as soon as that server has answered `shutdown`, or at `SHUTDOWN_REPLY_TIMEOUT_S`.
- **An id-less `shutdown` with no following `exit`** (A-Q1): rass stays in `shutting_down` until `exit`, stdin EOF or a signal. There is no timer. Kate's sequence ends with rc 0 (A-Q2).
- Tests assert order and outcome (records, return codes, pid liveness after a scaled wait), with at most one scaled upper bound per test. There are no unscaled millisecond asserts.
- The "never above Kate's 200 ms" boundary is deleted.

## D3. Process groups move to step 1 (A-m3, B-M3, B-M4)

- server-spec's launch function takes `new_process_group: bool`. The default is **True on POSIX** and it is a no-op on Windows. It uses `process_group=0` on Python ≥ 3.11 and `preexec_fn=os.setpgrp` on 3.10. It creates a new process **group, not a new session**, so the controlling terminal is kept.
- On Linux, children also get `PR_SET_PDEATHSIG(SIGTERM)` via `prctl`, applied with ctypes in the pre-exec hook (best effort). This covers rass itself being SIGKILLed. On macOS, a child that never reads EOF on stdin survives; this is documented.
- core-protocol's reaper uses `killpg`. A terminal Ctrl-C reaches rass, whose SIGINT handler reaps the groups.
- crash-isolation no longer owns any of this.
- check-command OQ7 is deleted.

## D4. Non-blocking dispatch (A-M3, B-M9)

- Each server has its own outbound FIFO queue and one writer task. The client reader does not await pipes.
- Client messages are dispatched **in order**, from one dispatcher task that is separate from the reader:
  - The dispatcher only enqueues. It never awaits a server pipe or a server reply.
  - Waiting for responses happens in per-request tasks, as today.
  - Client **responses** (to server→client requests) are routed by the reader directly, never through the dispatcher.
- Hooks must not await `request_client` inline in the dispatcher path (documented rule). Hooks that need to wait spawn a task.
- **Hung server:** a queue above `HUNG_QUEUE_BYTES = 16 MiB` means the server is hung.
  - Before crash-isolation, this is fatal, with a clear error.
  - After crash-isolation, it is treated as death.
- A server that is alive and keeps reading but never answers is **out of scope**. Per-method timeouts already bound aggregations.
- Exceptions raised while handling **server→rass** messages are logged at error level and that message is dropped. The reader keeps running, so it never looks like a server death (A missing-scope).

## D5. crash-isolation splits (A-M2, A-M4, B-M11)

- **`crash-isolation` (V1, this round)** is isolation only. A dead server stays dead for the rest of the session.
  - **Death detection:**
    - stdout EOF
    - process exit
    - write error
    - `HUNG_QUEUE_BYTES` overflow
  - **Death cleanup checklist:**
    - in-flight requests: answer from the remaining servers, or fall back to the error table
    - aggregations
    - stash
    - `commands_map`
    - registrations and progress
    - diagnostics: publish empty lists for the documents the dead server owned
  - **Signalling:** `showMessage` once, plus a `logMessage`.
  - **Chokepoint:** the server's queue refuses writes only when the server is `dead`. There is no `starting` or `restarting` state to gate, so A-M2 disappears.
  - **Primary death → rass exits** (B §5, `Vue3Logic` needs `servers[0]`), with a non-zero code and a crash report. The editor's own restart then takes over. Secondary death → continue.
  - **Optional secondary that fails to launch** (D7): skipped with a WARN. A `showMessage` is queued and sent **after** the `initialize` request has been read (A-m4).
  - `test/server-crash` changes, and so do the earlier-module scenarios that assert fatal exit on a secondary crash. Each one is listed by name (A-m2).
- **`crash-restart` (deferred module, no spec this round).** Restart, backoff, replay, generations, `--max-restarts`, and the reconcile loop. It carries notes on A-M2 (gate by message class), A-M4 (per-server `synced[uri]` version, `didClose`+`didOpen` for ranged-only servers), A-Q4 (unregister the dead incarnation's ids before re-registration) and B-M11. The open question is whether it matters to Kate at all (B-Q7).

## D6. Cancellation policy (A-Q5)

- Read-only requests: rass replies `-32800` to the client immediately, forwards the cancel, and drops the late server reply.
- **Non-idempotent requests**: `workspace/executeCommand`, `textDocument/rename`, `workspace/willRenameFiles`/`willCreateFiles`/`willDeleteFiles`, `textDocument/willSaveWaitUntil`, `codeAction/resolve`.
  - rass forwards the cancel and relays the **server's** reply, whatever it is.
  - A per-method timeout is the fallback.

## D7. Launch-failure policy (A-m7, B-M5)

- server-spec owns `ServerSpec.optional: bool = False`.
- A launch failure (pre-resolve or spawn) of a server that is not optional is **fatal** (`LaunchFailed`).
- An optional server that fails is skipped. It gets a WARN line, plus the queued `showMessage` once crash-isolation exists. Before that, the WARN alone.
- crash-isolation does not change the launch policy.
- toml-presets only serialises the key.

## D8. One routing model (B-B1, B-M7, B-M12, A-m10/m11/m12, A cross-spec 2–3)

**Owner: response-aggregation.** It owns the strategy table, the default for every method, the pipeline, reply construction, the empty-result table and the payload stash/wrap.

**Pipeline** (one place, `LspLogic.select_targets`; nobody else branches in `on_client_request`):

1. `cands = self.candidates(method, spec, params)`: servers that are
   - live (crash-isolation predicate),
   - admitted for this document (doc-filters predicate),
   - `supports(spec.cap[/sub])`.

   Order: launch order.
2. `targets = route override` if `self.routes` (preset-routing) has an entry for the method's family, else the method's default strategy, applied to `cands`.
3. Dispatch:
   - **No targets:** reply `EMPTY[method]`. This is the single empty table (below). There is one exception: a `primary`/LABEL route whose target is dead replies `-32803 RequestFailed`.
   - **One target:** pass through `process_responses`.
   - **Several targets:** aggregate.

**Hook signatures:**
- `candidates(self, method, spec, params)` (changed: it now takes `method`/`params`).
- `select_targets(self, method, spec, cands, params)`
- `method_spec(self, method)`
- `choose_server(self, method)`
- Predicate hook: `admits(self, server, method, params) -> bool`. doc-filters and crash-isolation override it, chaining through `super()`.

The names `language_ok`, `doc_candidates` and `candidates(method, params, servers)` are gone.

**Route words** (preset-routing) map onto strategies:

| Word | Targets |
|---|---|
| `primary` | `[servers[0]]` if it is a candidate, else the first candidate |
| `first` | FIRST over the candidates |
| `all` | the method's MERGE if it has one. For a FIRST/ONE family: "all candidates, first non-empty by rank wins", defined once in response-aggregation (A-m12). |
| `none` | `[]` |
| `LABEL` / `[LABELs]` | the named servers among the candidates. A label route still requires the capability. With `dynamicRegistration` stripped (core-protocol, decided: strip), a server with no static capability is not a candidate. |

The forced-LABEL / dynamically registered formatting rationale is deleted. Whether vscode-eslint answers formatting without registration is an open question for preset-routing.

**Defaults that differ from today** are listed for sign-off:
- hover → MERGE, with a grace period: once the top-ranked candidate has answered non-empty, wait at most `HOVER_GRACE_MS = 150` for the rest (A-m13).
- signatureHelp, documentHighlight → FIRST.
- selectionRange → PER_POS.
- the rest as in the response-aggregation §2 table.

**Logic classes that intercept** (A-m10):
- A class that overrides `on_client_request` for some families declares `intercepts: frozenset[str]` (family names).
- The route table rejects keys that name an intercepted family. This is a validation error.
- Advertisement for intercepted families is the union of server caps. This is documented as "code wins".
- `Vue3Logic` declares `{'hover', 'signature-help'}`.
- Migrating Vue3Logic onto routes is deferred.

**Empty-result table `EMPTY`** (B-M12; doc-filters' version wins):

| Method | Empty result |
|---|---|
| `textDocument/codeAction` | `[]` |
| `textDocument/completion` | `{"isIncomplete": false, "items": []}` |
| `textDocument/diagnostic` | `{"kind": "full", "items": []}` |
| references, inlayHint, workspace/symbol | `[]` |
| everything else | `null` |

The same table serves "no targets" and "all successes empty". `MethodSpec.empty` becomes a JSON value, not a `'null' | 'list'` literal.

**Stash and wrap**:
- Wrapping happens once, in `process_responses`. Single responders go through `process_responses`.
- preset-routing's code-action `kinds` filter also runs in `process_responses`, before wrapping. It does not run in `on_server_response`.
- crash-isolation only purges the dead server's stash entries.

**Diagnostic `data` restoration (A-M1), moved here from doc-filters:**
- Rule:
  1. On `textDocument/codeAction`, for each `context.diagnostics[i]` without `data`, look up the target server's last published diagnostics for that URI by fingerprint (`range`, `code` as a string, `message`, and `source` with rass's attribution stripped).
  2. Restore that diagnostic's original `data`.
  3. For an empty context, nothing is injected (dedup is deferred).
- Default **on**, because it is the only way Ruff per-diagnostic quick fixes work in Kate. Open question: opt-out flag?
- The lean-id `data` path is Eglot/lsp-mode-only, and the spec says so.

**Owner per duplicated fix** (B-m1):

| Fix | Owner |
|---|---|
| `response_aggregations` leak, dead codeAction branch, prepareRename, willSaveWaitUntil, semantic-tokens owner | response-aggregation |
| `processId = os.getpid()`, the LSP glob compiler (A-m5: `util.lsp_glob`, used for watchers too, correct on every Python) | core-protocol |
| `supports()` call sites | server-spec |

**Cut from preset-routing V1:**
- `color` / `colorProvider` merging (B-B2). Only the advertisement fix stays.
- Helix synonyms.
- `@label` CLI syntax.
- `default_routes`.
- `--print-routes` (A-m11, B-M8). `rass check` shows the static route table once preset-routing exists.

`--route FAMILY=TARGET` is kept.

## D9. server-spec settles names and keys (B-M3/M5/M6, B-m6, B-n3, A-m7, A cross-spec 7)

**Keys:**
- `cmd` only. The `command` alias is gone.
- **Unknown keys are an error.** The message names the module that will own the key if it is known, for example "`languages` is provided by doc-filters, not available yet".
- The `RESERVED_KEYS`/`register_spec_key` registry is removed. Each module adds its keys to the validator when it lands.

**`ServerSpec` gains:**
- `optional`
- `new_process_group` (as a launch option)
- `env`, `cwd` (already present)

**Preset level:** `Preset` gets `path_prepend: list[str]`, so `_mason.setup_path` can be replaced in step 1. It is a no-op for an entry already present (A-m16).

**Ownership:**
- server-spec owns `Preset` (A-n7).
- The exception set is pinned in CONVENTIONS: `SpecError`, `ServerLaunchError`, `MultiplexerError`, `LaunchFailed(errors)`, and `ServerCrashed(label, returncode)`, which gains `returncode`.
- server-spec owns `run_multiplexer(..., client_reader, client_writer)` and "no `sys.exit` in `rassum.py`".
- check-command deletes R1, R2 and R4. It keeps R3 (`on_launch`).

**`Server.name`:**
- It is the label before `initialize` and `display_name` afterwards. This is stated explicitly (B-Q6).
- `presets/tslint.py:67` is migrated to `server.matches('eslint')`, with a test (B-m12).

**`_RANGED_ONLY_SERVERS`** matches via `server.matches()`, so the Ruby LSP #55 workaround survives (A cross-spec 7).

**Launch-error line** (B-M14): exactly one format, emitted through logging's `fatal()`. It always goes to stderr whatever the level: `rass: fatal: cannot launch server 'eslint' (…): '…' not found in PATH=…`. logging's scenario and server-spec's scenario assert this same line.

## D10. logging slims down (B-m10, A-m17, A-n2, B §5 OQ5)

**V1 keeps:**
- errors visible at warn (via U11)
- `--log-file PATH` + `RASS_LOG_FILE`, with synchronous append
- **warn+ records flushed immediately**
- flush from the signal handler; every rass exit path goes through normal interpreter exit (no `os._exit`)
- `--server-stderr=log|discard|inherit`, always drained
- crash ring buffer and crash report
- stdout protection (saved protocol fd)
- `[label]` attribution of forwarded messages, always on with no flag
- `silent` still prints the one `fatal()` line

**Deferred:**
- `auto` naming
- rotation and pruning
- `--log-retain`
- `--log-file-level`
- `--server-stderr=file`
- `--label-messages`
- the thread sink

**Corrections:**
- 192 KiB, not 64 KiB.
- Any CLI output (check's report) is written through the saved protocol fd or before `protect_stdout()`. Interaction rules are in CONVENTIONS.

## D11. check-command slims down (B-m2/m3/m4, A-m7/m8/m9)

**V1, one file `check.py`:**
- **Pre-flight:** binary and shebang interpreter under the effective PATH (`--path`, `--env-from-systemd`).
- **Live `initialize` per server:**
  - status, timing, `serverInfo`
  - stderr tail
  - `workspace/configuration` sections asked, plus the null-configuration hint
  - a short capability summary
- One hover sample when files are given.
- Static route table when preset-routing exists (soft).
- `--json`.
- Profiles `generic` and `kate`. The kate profile:
  - sends the **id-less** `shutdown`
  - void-acks only `workspace/semanticTokens/refresh` (A-m9)
  - answers other refreshes with MethodNotFound
  - notes `MAX_REQUESTS=5`
- Exit codes 0–3.
- On a crash: report it and stop. There is no re-run loop.

**Deferred:**
- routing probe (`vars()` diff)
- capability-conflict report
- `--env-from-pid`
- `minimal` profile
- sample requests beyond hover
- multi-file split

**Fixes and placement:**
- The test uses `env -i PATH=/rass-check-marker /bin/sleep 30 &` (A-m8).
- Scheduled right after step 1 (B-m4).

## D12. doc-filters slims down (B-m5, A-M1, A-m5, A-m6)

**V1:**
- Part A selectors (`languages`, `documents`, `exclude`) and per-document server sets.
- The languageId alias table.
- Per-server `diagnostics.ignore`.
- The `diagnostic_filter` hook.
- The `admits()` predicate (D8).
- **No synthetic `didClose`** on a languageId change. Routing uses the languageId at open (B §5).
- Matching uses core-protocol's `util.lsp_glob`.

**Deferred:**
- cross-server dedup
- streaming re-send
- code-action re-injection (only fingerprint restoration survives, moved to response-aggregation)
- notebooks (§A.7)
- `diagnostics.severity`
- version-less staleness rules (A-m6, recorded with the dedup deferral)

**Notes:**
- `servers.set` keyed by `id(Server)` is fine because there is no restart in V1. Recorded for crash-restart.
- The label format is cited from server-spec (B-m7).

## D13. toml-presets is a strict transliteration (A-M5, B-B3, B-M13, A-m15/m16)

**The schema is mechanically the union of the owner specs' Python dict keys, nothing else:**

| Owner | Keys |
|---|---|
| top level | `version` |
| server-spec | `[[servers]]` with `name`, `cmd`, `env`, `cwd`, `optional`; preset `path_prepend` as `[env] PATH.prepend` (no-op if present) |
| preset-routing | `[routes]`: route words, labels, label lists; for `code-action` also `to` + `kinds` (amended after round 2: it is in preset-routing's dict form). No `merge`. |
| doc-filters | per-server `languages`/`documents`/`exclude`, `diagnostics.ignore`, `[language_aliases]` |
| server-spec | `logic_class` (dotted name, escape hatch) |

**Expansion:** `~` and `${env:NAME}` only.

**Errors:** key-path messages with suggestions. Line numbers only for TOML syntax errors (the `tomllib` position).

**Python 3.10:** a clear error.

**Cut:**
- `extends` (all forms; Python layers stay opaque)
- `[vars]`, `call`
- `servers_mode`, `replaces`
- PATH `strip`, `strip_rass_python`, `append`
- `initialization_options`, `settings` (Kate already sends settings; the `rass` overlay covers per-server overrides)
- `[options]`, unless they map 1:1 onto existing CLI flags. Decided: cut in V1.
- semantic-error line locator
- mixin and self-extension rules

**`kate-vue` stays Python** (A-Q8).

**`rass _mason`** usage behaviour is unchanged.

## D14. Build order (B C6, B-M14)

0. `upstream-fixes`
1. `server-spec` → `logging` → `core-protocol` (sequential)
2. `check-command` (slim)
3. `response-aggregation`
4. `crash-isolation` (isolation only)
5. `preset-routing` (override layer)
6. `doc-filters` (Part A), `toml-presets` (slim), `editor-docs`

Deferred modules: `crash-restart`, `doc-dedup`.

## D15. editor-docs

- Update the lifecycle story to id-less `shutdown` (A-B1) and the new budgets (D2).
- Cite Kate line numbers with their branch: 26.08.3 `:1010`, not master `:1123` (A-n6).
- Delete OQ3 (B-n2).
- Add the Ruff-quick-fix-in-Kate note (D8 restoration).
- Mark sections that can ship now (S0).

---

# Round 3 decisions

Status: **binding for the round-3 revision** (2026-12-04). Inputs: `spec/reviews/review-C.md` (C-*), `spec/reviews/review-D.md` (D-*). Where a round-3 decision contradicts a round-2 decision, round 3 wins. The edits are targeted: specs are amended, not rewritten.

## R0. Process

- Every C-/D- finding gets a row in the owning spec's "Review disposition" table (fixed / rejected with reason / moved). C-25..C-31 and D-25..D-28 are fixed by correcting the stale row and the text it points at.
- **Each spec gets a `## Behaviour changes` section** with two lists: (a) user-visible changes, (b) existing scenarios (by name, including scenarios added by earlier modules) whose expectations change at this step, with the new expectation. `capability-map.md` §Behaviour changes is built from these sections and is **the single sign-off list**. CONVENTIONS §Testing points to it instead of naming scenarios (D-05).
- A spec that rewrites a function an earlier module touched keeps that module's clauses and says so (C cross-spec 2).

## R1. Every forwarded request is bounded (C-1, C-27a)

- **Owner: core-protocol.** When a request is dispatched to its targets, a request deadline is armed **at dispatch**, for one target as well as for many: `REQUEST_TIMEOUT_S = 30.0` (new CONVENTIONS constant; option `--request-timeout-ms`, so tests can make it short).
- At the deadline: forwarded read-only requests reply with what has arrived (merged), or `null` if nothing (`EMPTY[method]` once RA lands); non-idempotent requests (D6 list) reply `-32803` "no reply from <label>". Stragglers get `$/cancelRequest`. The server is **not** declared dead.
- The per-method aggregation timer (RA §10) is unchanged in kind: it starts at the first arrival and bounds stragglers after that. R1 only covers the case where nothing arrives.
- D4's sentence "Per-method timeouts already bound aggregations" is replaced by: "A server that keeps reading but never answers is not declared dead; each request to it ends at `REQUEST_TIMEOUT_S`."
- New scenario `silent-targets` (core-protocol): s1 and s2 `--silent`; single-target hover and fan-out definition are both answered after the short deadline; `shutdown`/`exit` still complete with rc 0.

## R2. Exit path never waits on a stalled pipe (C-2, C-20, D-21, D-27 / B-Q4)

- Never `await stdin.wait_closed()` (nor `drain()`) on the exit path. Close with `close()`/`transport.abort()` and go straight to the timed reap. The reap clock starts when the last `exit` is enqueued, or at client EOF / signal, whether queues drained or not. A server whose queue never drained gets no `exit`; its group is killed after `EXIT_GRACE_S + TERM_GRACE_S`. Applies to U1 (tier 2) and core-protocol §2.
- An EOF or signal while `exit` is held for a slow server: the signal schedule (D2) wins.
- D2's "Kate's sequence ends with rc 0" becomes: "rc 0 when every server answers `shutdown` and exits within Kate's 200 ms; otherwise Kate's SIGTERM gives 143. Kate ignores the exit code; what matters is that no child survives."
- New success criterion (core-protocol, Kate profile): after id-less `shutdown` + `exit`, then SIGTERM to rass at 200 ms, no server process or grandchild is alive after one scaled bound (`pid_alive`).
- `hung-server-does-not-block` is extended through `exit`: asserts rc and that the stalled server's pid is gone.
- B-Q4 (measured exit times of vtsls/pyrefly): not measured yet. `rass check` reports per-server `shutdown_ms` (time from `shutdown` sent to reply) so the user can measure it; editor-docs tells the user to run it once.

## R3. Hooks never await server replies in the dispatcher (C-3, C-27b)

- Rule: a hook running in the dispatcher path does not await `request_server` or `request_client`; a hook that needs a reply spawns a task (as `vue.py:216` does). "Cannot deadlock" claims are scoped to this rule.
- Backstop: `request_server` gets the R1 deadline and raises `asyncio.TimeoutError`, so a hook that breaks the rule blocks the dispatcher for at most `REQUEST_TIMEOUT_S`.
- `test/rass-originated-request/custom_logic.py` is changed to spawn a task (listed as a changed scenario at core-protocol).

## R4. One glob semantics (C-4, C-26)

- core-protocol owns both `util.lsp_glob(pattern) -> re.Pattern` (pure LSP glob, fullmatch) and the one matcher every caller uses: `util.glob_matches(pattern, path, base=None) -> bool`.
  - `RelativePattern` / `base` given: match the path relative to `base`; outside `base` → False.
  - Pattern starting with `/`: anchored at the filesystem root.
  - Pattern starting with `**`: used as is against the absolute path.
  - Any other pattern (`*.py`, `src/**/*.py`): implicit `**/` prefix. This keeps today's right-anchored behaviour (`'/w/x/y/a.py'` matches `*.py`).
- doc-filters calls `glob_matches` and no longer states its own prefix rule.
- `protocol-helpers` gains absolute-path cases: `*.py` vs `/w/a/b.py` (True), `src/**/*.py` vs `/w/src/a/c.py` (True), `**/*.py` vs `/a.py` (True), `/w/*.py` vs `/w/a/b.py` (False).

## R5. Behaviour-change lists are re-derived (C-5, D-05, D-06, D-09, D-25, D-26)

- crash-isolation §6 is rebuilt from the current scenario definitions. Corrections:
  - U11 `errors-visible-at-warn` (b) is authored with the **primary** s1 crashing from the start, so it survives step 4 (no listed change needed).
  - `crash-report-at-warn` uses primary s1 (logging): unchanged at step 4. Row removed.
  - `multiplexer-in-process`: unchanged. Row removed.
  - The "framing error" row is replaced by the real rule (server stdout framing error = death) and its scenario name.
  - core-protocol `hung-server-fatal` changes (fatal → death of a secondary) and is named.
- U8's `generic-list-merge` uses a method whose RA merge concatenates (e.g. `workspace/symbol`), so it survives step 3. If RA has no such method, it is listed as changed.
- The visible changes in review D §3.4 each land in the owning spec's Behaviour changes section, including: initialize timeout = death **for secondaries only** (R12), 3000 ms hover policy (R8), `partialResultToken`/`workDoneToken` handling, executeCommand collision rule, `rass check` shadowing a preset named `check`, unknown-languageId warning, `.toml`/`.py` ambiguity error.

## R6. Admission covers every path (C-8, C-13, C-14, D-02, D-07, D-10, D-11, D-19, D-23)

- **Class-made lists** (D-07): any server list returned by an `on_client_request` override is filtered through `admits(server, method, params)` before dispatch; an empty result → `EMPTY`. This replaces crash-isolation's row-3 special case and gives `Vue3Logic` (kate-vue) document filtering.
- **PAIR** (C-8): `choose_server(method, params=None)`; PAIR targets use `select_targets(pair_method, spec, cands, params)[:1]` with the request's params.
- **Sticky owners** (D-02, C-8): if `owners[owner_key]` is not in `cands` for this request (dead or filtered out), there is **no target** → `EMPTY`. Never fall through to another server: its legend was never sent to the client. One scenario each in crash-isolation (owner dies) and doc-filters (owner filtered out).
- **`admits` layering** (D-11): the liveness clause (crash-isolation) and the document clause (doc-filters) both live in the base `LspLogic.admits` in `frassum.py`. `super()` chaining is the rule for preset subclasses only.
- **Dead LABEL** (C-13, D-10): `select_targets` raises `RouteTargetDead(label)` when a LABEL route names a dead server; RA's pipeline turns it into `-32803`. Owner: RA (definition), crash-isolation (liveness). `primary` never yields `-32803` (it is `cands[:1]` over live candidates); "`primary`/" is removed from crash-isolation and D8. crash-isolation SC 3 points at `dead-label-route`.
- **Dead command owner** (D-23): named as its own rule ("dead command owner → `-32803`", tombstone map) and listed in RA §9.
- **Pull diagnostics** (D-19): get a `MethodSpec` row like every other method; if that is not possible, RA §1 names the exception explicitly. A grep-style success criterion checks there is no other branch.
- **`_pushdiags_complete`** (C-14): doc-filters keeps crash-isolation's liveness clause (`{s in state.servers if alive} <= pushes | pulls`) and adds a crashed-server case.

## R7. One merge rule for class-made fan-outs (D-01)

Stated once, in RA §1: "A fan-out made by a logic class is merged with the method's `merge`; if the method has none, with `generic`." For ONE/FIRST methods the method's merge is "first non-empty by rank". `list-fanout-no-crash` asserts what that rule gives for its method.

## R8. Hover timeout policy (D-03)

The 1000 ms aggregation timeout for hover, signatureHelp, documentHighlight and selectionRange is removed. While the top-ranked target is outstanding the timer is **3000 ms** (today's `hover_to_all` value). Once the top-ranked target has answered **non-empty**, the others get `HOVER_GRACE_MS` (an empty top-ranked answer does not start the grace, so Tailwind is not cut off when vtsls has nothing). Listed for sign-off.

## R9. Hover-merge opt-out from step 3 (D §4 missing 2)

RA adds `LspLogic.merge_hover: bool = True`. When False, hover and signatureHelp use `primary`. Preset-routing (step 5) later expresses the same thing as `hover = "primary"`; both are documented. Bundled presets keep the default.

## R10. `intercepts` is defined by RA (D-08)

RA defines `LspLogic.intercepts: frozenset[str] = frozenset()` and uses it at step 3. preset-routing keeps the validation and the `Vue3Logic` declaration. CONVENTIONS owner cell changes to response-aggregation.

## R11. upstream-fixes in two tiers (D-04, D-15, D-16, D-17)

- **Tier 1, upstream-shaped:** U3, U4 (via PR #67), U5, U6, U7, U8, U9, U10, U11, U12. Commit subjects in upstream's style (`Fix #N: …` when an issue exists, otherwise a plain imperative subject) with a GNU-ChangeLog-style body. **No U-ids, review ids or research refs in commit messages.** A scenario only where behaviour changes (U10: none). Each one can be offered upstream separately, issue first, and only with the user's approval.
- **Tier 2, local:** U1 (lifecycle), U2 (cancel reply), H (harness). Local commits on `kate-improvements`; ids allowed. Upstream is told by an issue that describes Kate's id-less `shutdown` and the cancel hang (user approves before anything is posted).
- **U2 respects upstream 0fecdf8 upstream:** the fork keeps the D6 policy, but U2 is never proposed as a bug fix. Upstream's `test/cancel-request` is not rewritten; it is listed as a changed scenario on the fork.
- The U-id commit rule in Boundaries is removed.
- U8 is described as a latent bug with a synthetic reproducer (no bundled or user preset fans out a list-valued method).
- `logic-class-object`: defined once in U12; server-spec **extends** it with more assertions.
- U9 `resolve-garbage-data` asserts "both answered", not "by the primary".
- H's real size (`wait_eof`, `--lsp-exit`, `--ignore-exit`, `read_record`, `pid_alive`, `--silent`, `--spawn-grandchild`) is listed in full.

## R12. Smaller decisions

| Topic | Decision | Owner |
|---|---|---|
| Initialize timeout (crash-isolation OQ2, D §5) | A **secondary** that misses `--initialize-timeout-ms` is dead. A late **primary**: WARN, wait up to `REQUEST_TIMEOUT_S`, then `-32803` "[rass] no reply from <label>". Today rass answers `initialize` without it and ignores it for the session, so this is a behaviour change (`slow-initialize` is a late *secondary*). `initialize` is not exempt from the deadline (amended 2026-12-05, S1/S3). | crash-isolation |
| check promotion (check OQ3, D-13) | No promotion. If `servers[0]` fails pre-flight, skip the live session; the error finding says what to fix. | check-command |
| check Routes gate (D-12) | The Routes section appears only when the preset declares `routes` or `--route` is given. | check-command |
| check hover sample (C-6, C-29) | Hover reported per **targeted** server; non-targets are `not-routed`. `check-hover-sample` passes at step 2 (s1 errors, s2 `not-routed`); the two-server case is added at step 3. | check-command |
| check grandchild (C-10) | Use the harness's `--spawn-grandchild --pid-file` and `pid_alive`, not `sleep 60 marker`. | check-command |
| check kate profile (C-11) | Assert the profile wrote id-less `shutdown` then `exit`, and the server saw an id'd `shutdown` then `exit`. | check-command |
| Signals (C-12) | `main` installs the SIGTERM/SIGINT handlers and sets a `stop` event; `run_multiplexer(..., stop=...)` runs the D2 signal schedule when it is set; `main` returns `128+signum`. In `rass check`, Ctrl-C cleans up, prints no partial report and exits 130 (SIGTERM: 143). | core-protocol, check-command |
| `run_multiplexer` signature (D-14, C-21, D-28) | `(specs, logic_class, *, opts, client_reader, client_writer, on_launch=None, stop=None) -> int`. `opts` is keyword-only. Stale OQ text deleted. | server-spec |
| `fatal()` causes (D-18) | Add hung-server (core-protocol calls `fatal()`). `exit` without `shutdown` (rc 1) and signals (143/130) are **silent on purpose**; say so. | logging |
| `[label]` prefix (logging OQ1) | Only when the session has two or more servers (smaller change for single-server users). | logging |
| Over-long stderr line (C-7) | `readuntil(b'\n')`; on `LimitOverrunError` read `consumed` bytes, record the head truncated, continue. Tested with a 200 000-byte line. | logging |
| Exit vs EOF race (C-9) | On process exit, the reader keeps running to EOF for at most `EOF_GRACE_S = 0.5` (new constant) before `on_server_death`. A server that exits 0 mid-session is still a death (same cleanup; the message says "exited (rc 0)"). | crash-isolation |
| Response rule (C-15) | "One function writes responses. Forwarded ids are checked against `inflight`; rass-originated replies (`shutdown` → `null`, `-32600`, `-32700`, `-32603`, `DirectResponse`) bypass the check." | core-protocol |
| TOML LINE:COL (C-16) | When the message has no position (3.11–3.13 "at end of document"), report the file's last line, column 1. The test sample is a duplicate key (has a position on every version). | toml-presets |
| `Routes.keeps` (C-17) | Add `keeps_kind(server, kind) -> bool` for the advertisement path. | response-aggregation, preset-routing |
| `logic.servers[0]` (C-18) | Use `logic.primary`. | crash-isolation |
| `un_ns` (C-19) | Removed. Round trip is the owner's dict. `protocol-helpers` tests `ns` only. | core-protocol |
| `EMPTY` sharing (C-23) | `EMPTY` values are returned through `copy.deepcopy`. | response-aggregation |
| Cites (C-24, C-22, C-31) | Corrected; check-command lists its real dependencies (server-spec, logging, core-protocol, harness H). | each |
| Stream-diagnostic token (D-20) | Built from `label`. One line in core-protocol. | core-protocol |
| `ready()` (D-24) | CONVENTIONS row. | response-aggregation |
| Map attribution (D-22) | "-32800 on cancel" moves to the upstream-fixes row. | capability-map |
| PDEATHSIG thread (C Q8) | Boundaries: "Never move `launch` off the event-loop thread (PDEATHSIG is tied to the forking thread)"; comment in code. | server-spec |
| Stale OQs (C-30) | core-protocol OQ2 and crash-isolation OQ4 deleted; "not in CONVENTIONS yet" removed. | each |

## R13. Scope: Eglot/lsp-mode stays in V1, tagged (D §4, D Q1)

The original request names "Kate or emacs-lsp", so Eglot/lsp-mode items stay in V1. Each item that serves only Eglot/lsp-mode is tagged **[emacs]** in its spec, so it can be dropped or landed last without touching the rest. Examples: watched-files filtering, the `dynamicRegistration` strip and unregister-on-death, `-32700` handling, nonce request ids, token stripping, `linkSupport` up-conversion, `itemDefaults`/`applyKind` materialisation. Tests: merges, selectors and validators use pure-function unit scripts where CONVENTIONS allows, instead of a `run.sh` scenario each.

## R14. Migration of the user's presets (D §4 missing 1)

`capability-map.md` gets a "Preset migration" section: for each build step, what changes in `~/.config/rassumfrassum/{_mason.py, kate-*.py}` (globals() hack gone at step 0/U12, `setup_path` → `path_prepend` at step 1, `hover_to_all` removed at step 3, routes at step 5, filters and optional TOML at step 6).
