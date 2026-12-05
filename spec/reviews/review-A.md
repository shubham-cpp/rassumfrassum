# Review A — technical correctness

Scope: `spec/capability-map.md`, `spec/CONVENTIONS.md`, the ten `spec/SPEC-*.md`, checked against
`src/rassumfrassum/*.py` @ `e503f74`, the bundled presets, `test/`, the user presets in
`~/.config/rassumfrassum/` (read only), and these primary sources:

- Kate `release/26.08` (= 26.08.3) and `master`: `addons/lspclient/lspclientserver.{cpp,h}`,
  `lspclientservermanager.{cpp,h}`, `lspclientplugin.cpp`, `apps/lib/diagnostics/diagnostic_types.h`
- Emacs master `lisp/progmodes/eglot.el`
- Ruff `crates/ruff_server/src/lint.rs`, and the installed `ruff 0.17.6` binary
- LSP 3.18 specification, JSON-RPC 2.0

lsp-mode and Neovim sources were **not** fetched; claims about them are unverified by this review.

Line numbers for Kate are `release/26.08` unless marked master.

## Experiments run (all under `/tmp/rass-review-A/exp/`)

| id | What | Result |
|---|---|---|
| E1 | Current rass, two recording servers, client writes Kate's real wire shape: `{"method":"shutdown"}` **with no `id`**, then `exit` | Both servers receive an id-less `shutdown` *notification*, then `exit`; both exit 1; rass logs `Fatal error: Server b crashed`, rc 1, 20 ms. |
| E1b | Same, but `shutdown` **with** an id, `exit` written straight after | Servers see `exit` *before* `shutdown` (reordering confirmed), exit 1. rass does not exit; still alive after 5 s with client stdin open. |
| E2 | `ruff server` 0.17.6, `import os`, `textDocument/codeAction` with the published F401 diagnostic in `context.diagnostics` | With `data`: 4 actions incl. `Ruff (F401): Remove unused import` and `Disable for this line`. Same diagnostic **without `data`** (or with only the 5 fields Kate keeps): only `Fix all` and `Organize imports`. Empty context: same two. |
| E3 | `rass --quiet-server`, server writes N bytes to stderr inside `initialize` | 190 000 bytes: answered. 200 000 bytes: hangs. Threshold is about 192 KiB, not 64 KiB. |
| E4 | `PurePosixPath.match` on Python 3.15.2 | `'a/b/x/c.py'.match('a/**/c.py')` is `False`; `'a/c.py'.match('a/**/c.py')` is `False`; `'a/b/c.py'.match('a/**/c.py')` is `True`. `**` is still one segment in `match()`. |
| E5 | `env -i PATH=/rass-check-marker sleep 0.1` | `env: 'sleep': No such file or directory`, rc 127. |
| E6 | `util.dmerge([1],[2])` | `AttributeError: 'list' object has no attribute 'items'` (confirms the list-merge crash the specs cite). |
| E7 | `rass _mason` today | Usage message, rc 1 (the toml-presets claim is true). |

## Summary verdict per spec

| Spec | Verdict | Why |
|---|---|---|
| SPEC-core-protocol | **rework §2**, rest approve-with-changes | The lifecycle design is built on a wrong picture of Kate's wire traffic: Kate's `shutdown` has no `id` (B1). As written the headline Kate story stays broken. §1 needs a non-blocking write path (M3). §3–§8 are sound. |
| SPEC-server-spec | approve-with-changes | Facts check out. Needs to settle exception/in-process ownership with check-command and launch-failure policy with crash-isolation. |
| SPEC-logging | approve-with-changes | Sound. One wrong number (F1 threshold), one unspecified flush-on-exit interaction. |
| SPEC-crash-isolation | **rework** | The write chokepoint as coded cannot deliver the first `initialize` nor the client's replies to a restarting server (M2); the reconcile loop can double-apply an incremental `didChange` (M4); Assumption 1 misquotes core-protocol. |
| SPEC-response-aggregation | approve-with-changes | Design holds against Kate and Eglot behaviour. Fix the names shared with core-protocol and preset-routing, and the `applyKind` wire values. |
| SPEC-preset-routing | approve-with-changes | Default table matches the code. Stash/filter placement and the empty-result policy contradict sibling specs; `--print-routes` duplicates `rass check`. |
| SPEC-doc-filters | Part A approve-with-changes; **Part B.4 rework** | Kate never sends diagnostic `data` back, so US3 and the §B.4 flow do not work in Kate (M1). |
| SPEC-check-command | approve-with-changes | R1/R2 are already owned by server-spec with different signatures; one test cannot run as written (E5); one Kate-profile fact is wrong. |
| SPEC-toml-presets | **rework** | Written before its owner specs existed (its own Assumption 1) and never re-based: several keys are rejected, deferred or absent in the specs that own them (M5). |
| SPEC-editor-docs | approve-with-changes | Mostly accurate and labelled. Must be updated once B1 changes the shutdown story; one Kate line cite is from master. |

## Findings

Sorted by severity. "Fix" is a suggestion, not a patch.

| id | Sev | Spec + section | Finding | Evidence | Suggested fix |
|---|---|---|---|---|---|
| B1 | blocker | core-protocol Assumption 5, Objective (line 26), §2, test `kate-shutdown-exit`, SC 3–4; editor-docs wherever it repeats this | "Kate sends `shutdown` and `exit` back to back. Today both servers get `exit` and never `shutdown`" is wrong about the wire. Kate's `shutdown` is sent **without an `id`**: it is a notification. §2 only handles `shutdown` as a request, so under the spec Kate's message is still classified as a notification, `forward_all`ed id-less (servers ignore it), `shutting_down` is never set, `exit` then takes the "exit without shutdown, rc 1" branch and servers still exit uncleanly. `kate-shutdown-exit` sends a request with an id, so it passes while real Kate stays broken. | Kate `lspclientserver.cpp:1509-1543` (`write()` adds `id` only when a reply handler is passed), `:1723-1737` (`shutdown()`: `m_handlers.clear(); send(init_request("shutdown")); send(init_request("exit"));`, no handler), master `:1747-1759` identical. E1. The reordering the spec describes exists only for the with-id shape (E1b). | In §2, treat an id-less `shutdown` as the shutdown trigger: set `shutting_down`, send rass's own id'd `shutdown` request to every server, send no reply, then handle `exit` on the normal path with rc 0. Add a scenario that writes the raw id-less `shutdown` + `exit` (not `LspTestEndpoint.request`) and asserts every server record ends `shutdown` (with id), `exit`, server rc 0, rass rc 0. Correct Assumption 5 and the Objective text. Budgets that actually apply: SIGTERM to rass at 200 ms (`TIMEOUT_SHUTDOWN`, `lspclientserver.h:51`, destructor `stop(200,200)`, `:1920-1931`), 400 ms on the manager's restart path, about 500 ms on plugin teardown (`lspclientservermanager.cpp:296-355`, `:515-570`). |
| M1 | major | doc-filters US3, §B.4 flow, "Prefer Ruff" note, test `diag-dedup-codeaction`, manual check (line 380), SC 12; research 04 §2.3 | The design assumes the client echoes diagnostic `data` (`context.diagnostics=[… (data=lean#7)]`). Kate does not: its `Diagnostic` struct has no `data`, `tags` or `codeDescription`, the parser drops them and the serializer cannot emit them. Ruff returns per-diagnostic fixes only when `data` is present. So in Kate, with `prefer: ruff`, the visible Ruff diagnostic comes back data-less and "Ruff (F401): Remove unused import" / "Disable for this line" are **not** offered; the "manual check" line cannot pass. The injection rule ("only dedup-shadowed, only for the owner") does not help because the winner is not shadowed. This is also true today without dedup; research 04 §2.3 ("fixes show when invoked from ruff's own diagnostic item") is false. | Kate `apps/lib/diagnostics/diagnostic_types.h:31-38`; `lspclientserver.cpp:1044-1087` (`parseDiagnosticsArray`), `:213-237` (`to_json(LSPDiagnostic)`), `:339-354`; client caps at `:1780-1850` declare no `dataSupport`. Ruff `lint.rs:305-331` (`let Some(data) = diagnostic.data.take() else { return Ok(None) }`). E2. `frassum.py:735-750` restores only when `data` is an int lean id. | In `process_request`, for each context diagnostic **without** `data`, look up the stash for that URI by `(range, code, source, message)` and restore the owner's original `data` (strip the `source` attribution rass added before comparing). For an empty context, inject the target server's own stashed diagnostics overlapping the range (not only shadowed ones). Add a scenario whose client echoes only `range/severity/code/source/message`. State in the spec that the lean-id path is Eglot/lsp-mode only. This is a net Kate improvement independent of dedup; consider moving it to response-aggregation's stash work. |
| M2 | major | crash-isolation Code Style `send_to_server`, §1 state table, §4 steps 3–7 | The chokepoint admits a write only when `state is LIVE` or `(replay and RESTARTING)`. (a) A first-incarnation server is `starting` until its `initialize` response arrives, so the client's `initialize` request itself is refused: nothing ever becomes live. (b) During replay the new incarnation sends its own requests (`workspace/configuration`, `client/registerCapability`, `window/workDoneProgress/create`). Their replies, from the client or as `DirectResponse`, travel the normal non-replay path and are refused. Servers that wait for configuration before finishing start-up (vtsls, eslint, tailwind all pull it) stall; replay hits `initialize_timeout_ms` or stays half-configured, and the death counts against the restart budget. | Spec lines 94-110 (code), 131-140 (table), 198-216 (replay). `rassum.py:620-632` (server request remap), `frassum.py:398-413` (`workspace/configuration` overlay). | Decide by message class, not only state: responses to requests issued by the *current* incarnation are always deliverable; `starting` accepts `initialize`/`initialized`; `degraded` accepts what the table says it runs. Add a scenario where the restarted toy server sends `workspace/configuration` before answering anything else and only goes on when it gets the reply. |
| M3 | major | core-protocol §1 (ordered dispatch) | Handling client messages inline (awaiting the handler in the read loop) makes every write to a server a potential stall of the whole client loop. A server that stops reading stdin (hung, or a slow starter with a full 64 KiB pipe) blocks the loop inside `drain()`, so `$/cancelRequest`, `shutdown` and `exit` queue behind it. The §2 timing guarantees (`SHUTDOWN_REPLY_MS`, exit within 200/300 ms) then do not hold in exactly the failure case they target. Second hazard: a logic hook that awaits `request_client` inline now deadlocks, because the reply is read by the same loop. (`test/rass-originated-request/custom_logic.py:16` awaits `request_server` inline, which is fine since the server reader delivers it.) | `rassum.py:482-504` (notifications already inline), `:519-522` (requests as tasks today), `:571-577`. Spec §1 text. | Keep ordering but never await a pipe in the reader: one FIFO queue plus writer task per server; the reader only enqueues. Lifecycle messages and cancels then cannot be blocked by another server. Document that hooks must not await `request_client` inline, or run handlers in a per-client ordered task separate from the reader. Add a scenario with a server that stops reading stdin and assert `shutdown` still gets its reply in budget. |
| M4 | major | crash-isolation §4 step 7 (reconcile) | "Recompute the diff with no `await`, flip to `live`" does not close the race with the normal forward path. `_forward_did_change` updates `state.text`/`docver` **first**, then loops over servers with an `await` per write. If the reconcile task runs between two of those awaits it sees the new version, sends a full-text `didChange`, and flips the server to `live`; the suspended loop then reaches that server, the chokepoint now passes, and the same incremental change is applied a second time on top of the already-current text. Same shape for `didOpen` (double open). Also: the full-text `didChange` reconcile is exactly the range-less change that `_RANGED_ONLY_SERVERS` must not receive (#55). | `frassum.py:340-385` (mutation at `:351`, per-server awaits `:362-385`), `:76` and `:365`; spec lines 210-216. The window opens only when a write actually suspends (back-pressure), i.e. with large documents. | Track `synced[server][uri] = version` and have every document-sync write (normal and replay) skip when `synced >= version`; or serialize document sync per server through the M3 queue with the state flip posted on the same queue. For `_RANGED_ONLY_SERVERS` reconcile with `didClose`+`didOpen`. Add a deterministic test: block the restarted server's stdin read, send a `didChange`, release, assert the server's final text. |
| M5 | major | toml-presets Assumption 1, schema table (lines 105-128), §env, examples | The schema was written "before SPEC-server-spec/preset-routing/doc-filters existed" and still disagrees with them: `routes.<key> = {to, merge}` (preset-routing reserves `merge` for V2 and rejects it); `servers[].only/.except` (deferred there); `servers[].diagnostics.severity` (deferred in doc-filters); no `[language_aliases]` although doc-filters OQ4 expects TOML to carry it; `optional`, `initialization_options`, `settings` have no owner (its own OQ2) and server-spec OQ6 recommends *fatal* for a missing secondary. Examples use `signature-help = "all"`, which preset-routing rejects unless `MERGES` has an entry, and response-aggregation makes signatureHelp FIRST with none. | toml-presets lines 112-123, 444; preset-routing lines 147-181 ("`all` valid iff MERGES has an entry"), 188-193; response-aggregation line 175; server-spec lines 330-347; doc-filters OQ4. | Re-derive the TOML table mechanically from the three owner specs' dict schemas (TOML should be a transliteration of the Python dict form, nothing more), delete keys the owners do not ship in V1, and resolve OQ2 before approval. |
| m1 | minor | core-protocol §2 budgets, SC 3–4, tests `kate-shutdown-exit`, `shutdown-null-and-exit`, `exit-reaps-stubborn-server` | Timing assertions are tight and partly unscaled ("within 150 ms (unscaled)", "EOF within 300 ms of `exit`"). The matrix includes macOS and Windows runners and Python start-up of toy servers; these will flake. Also rass's own "gone within 200 ms" equals Kate's SIGTERM time, so in the stubborn-server case (300 ms) Kate TERMs rass mid-reap and KILLs it at 400 ms. | Spec lines 102, 117, 267-281, 332-333; Kate `:1920-1931`. | Assert order and outcome (records, rc, pid liveness after a generous scaled wait) rather than wall-clock bounds; keep one scaled upper bound per test. Make the SIGTERM handler finish the reap already in progress. Lower the compliant-path budget to leave margin under 200 ms, or state that the 300 ms path exceeds Kate's first deadline. |
| m2 | minor | crash-isolation Assumption 1, rule 15, SC 13 | Misquotes core-protocol: namespacing is `f"{index}:{orig}"` by launch index, not `<label>:<token>`; reaping is `EXIT_GRACE_MS=100`/`TERM_GRACE_MS=50`, not "200 ms, then TERM, then KILL"; rule 15 then uses 200/300 ms, a third set. SC 13 ("all existing scenarios pass unchanged except `test/server-crash`") ignores scenarios added by earlier modules that assert the old fatal behaviour (`launch-error-missing-binary`, `multiplexer-in-process`, logging's crash-report scenario). | crash-isolation lines 14-16, 170; core-protocol §2 constants and §4 "Shared rules"; server-spec lines 267-268. | Quote the constants by name from core-protocol; list every earlier-module scenario whose expectation changes. |
| m3 | minor | crash-isolation §2 (`start_new_session=True`) | A new session per child detaches children from rass's process group and controlling terminal. If rass is SIGKILLed (Kate does this 200 ms after its SIGTERM), nothing signals the children; they survive unless they exit on stdin EOF. Terminal Ctrl-C and SIGHUP no longer reach them either. | Spec line 194; Kate `:1920-1931`. | Use a new process **group** (`process_group=0` on 3.11+, `preexec_fn=os.setpgrp` on 3.10), not a new session, and on Linux set `PR_SET_PDEATHSIG`. Say what happens on rass SIGKILL. |
| m4 | minor | crash-isolation §5 "Secondary startup failure" | The failure is detected at launch, before the client's `initialize` has been read, and the spec does not say when the `showMessage` is sent. LSP allows `showMessage` *during* the initialize request, not before it. | LSP 3.18 "Initialize Request" (server must not send notifications before responding, except `showMessage`/`logMessage`/`telemetry`/`showMessageRequest` during the request). | Queue the message and send it after the `initialize` request has been read (or after the response). Assert the order in `crash-startup-failure`. |
| m5 | minor | doc-filters §A.2 (line 95); core-protocol §5 | "`PurePosixPath.match` treats `**` as one segment before Python 3.13" is false: it still does on 3.15 (E4); only `full_match` (3.13+) is recursive. The conclusion (compile to regex) is right, but it means `_uri_matches_pattern` is wrong on **every** Python, and core-protocol §5 builds per-server watched-file filtering on that matcher, so `src/**/*.ts`-style watchers keep silently missing files at depth other than one. | E4; `frassum.py:1055-1068`. | Put the LSP glob compiler in `util` under core-protocol and use it for watchers too; doc-filters reuses it. |
| m6 | minor | doc-filters §B (dedup "same `docver`") | Winner/loser are compared "for the current docver", but the existing staleness check skips diagnostics with a missing or falsy `version` (`if (version := params.get('version')) and …`), so for servers that omit `version` rass cannot tell which document version a list belongs to. A stale winner list then shadows a fresh loser diagnostic. Dedup also depends on the tardy re-send, which `--drop-tardy` turns off (acknowledged in OQ6 but not in the user stories). | `frassum.py:461`, `:478-486`. | Define: a list without `version` is attributed to the docver current at arrival, and is invalidated on the next `didChange`. Test with a toy server that omits `version`. |
| m7 | minor | check-command line 13, §8 R1/R2 | "Refactors … that no other spec owns" is false: server-spec already owns `run_multiplexer(client_reader=…)`, `MultiplexerError`, `LaunchFailed`, `ServerCrashed(label)` and "`rassum.py` has no `sys.exit`". check-command's R2 raises `MultiplexerError(label, returncode)`, a different shape. | server-spec lines 122-126, 228, 236-237, 268; check-command lines 309-310. | Delete R1/R2; depend on server-spec and, if `returncode` is needed, ask server-spec to add it to `ServerCrashed`. |
| m8 | minor | check-command test `check-env-from-pid` | Setup `env -i PATH=/rass-check-marker sleep 30 &` fails: `env` resolves `sleep` through the new PATH. `$!` is then a dead pid and the test asserts on nothing. | E5 (rc 127). | `env -i PATH=/rass-check-marker /bin/sleep 30 &` (resolve with `command -v sleep` first). |
| m9 | minor | check-command §5 Kate profile (line 201) | "null for `window/workDoneProgress/create`, `client/registerCapability`, `*/refresh`" overstates Kate. Kate void-acks only `workspace/semanticTokens/refresh`; other refresh requests (`workspace/diagnostic/refresh`, `inlayHint/refresh`, `codeLens/refresh`) get MethodNotFound. The profile should also model Kate's cap of 5 outstanding server requests if it wants to predict behaviour. | Kate `lspclientserver.cpp:2249-2313`, `MAX_REQUESTS = 5`. | List the exact methods. |
| m10 | minor | preset-routing §8 "Code beats data", Objective | The spec's stated invariant is "what is advertised is what is routed", then accepts that any logic class intercepting `on_client_request` breaks it, flagged only by a `(logic may override)` note. Every bundled and user logic class that matters (Vue3Logic, tslint, `hover_to_all`) is such a class. | preset-routing line 248; `presets/vue.py:194-202`; `presets/tslint.py:67`. | Either make advertisement call the logic (run `on_client_request` with probe params per family at initialize) or require intercepting classes to declare `default_routes`, and fail validation when a class overrides `on_client_request` without it. |
| m11 | minor | preset-routing §10 `--print-routes` | It launches servers, runs a fake-client `initialize`, prints, shuts down. That is `rass check` with one table. Two implementations of a fake client session will drift (client caps, shutdown path, error handling). | preset-routing line 283; check-command §3–§6. | Cut from preset-routing; make it a view of `rass check` (`rass check --routes`), or ship it only when check-command lands. |
| m12 | minor | preset-routing §8 / OQ6 Vue3Logic migration | Replacing the hover/signatureHelp interception with `default_routes = {'hover': 'all', 'signature-help': 'all'}` (a) needs `all` to be valid for signature-help, which response-aggregation does not provide (FIRST, no `MERGES` entry), and (b) changes behaviour: the interception today selects servers by `caps.get(cap) is not None`. | preset-routing lines 153, 242; response-aggregation line 175; `presets/vue.py:194-202`. | Define `all` on a FIRST-strategy family as "all candidates, first non-empty wins" in one place and reference it from both specs. |
| m13 | minor | response-aggregation §2 hover (MERGE, 1000 ms), Assumption 5 | With hover defaulting to all servers, every hover waits for the slowest capable server, up to 1 s. In the user's kate-ts set-up that puts Tailwind's latency on every TypeScript hover. The spec's test only bounds the total (< 1.2 s). | response-aggregation lines 28, 174, 313. | Once the primary has answered non-empty, cap the wait for the rest at a short grace (for example 150 ms); keep 1000 ms only while nothing useful has arrived. |
| m14 | minor | response-aggregation tests `aggregation-hygiene` and others asserting debug-log text | Asserting on `aggregations open=` / `stash +` debug lines couples these tests to the logging spec's formats, which that spec changes. | response-aggregation line 327; SPEC-logging format section. | Expose counters through a test-only hook or assert through behaviour (no late response, bounded memory in a unit test). |
| m15 | minor | toml-presets §env (`strip_rass_python`) | Removes PATH entries that resolve to `dirname(sys.executable)` or `sys.prefix/bin`. When rass runs under the system interpreter that is `/usr/bin`: the option deletes the system PATH and no server can be found. | toml-presets line 200. | Apply only when `sys.prefix != sys.base_prefix` (venv) or the directory contains `pyvenv.cfg`; otherwise no-op with a warning. Add that case to `toml-env-path`. |
| m16 | minor | toml-presets layer order (steps 4–5) | All TOML `[env]` ops run before any Python base is imported, but Python bases mutate PATH at import or in `servers()` (`_mason.setup_path()`), so "ops run in layer order" is false for mixed chains. The claimed equivalence with `_mason.py` is also inexact: `setup_path` prepends only if absent; TOML `prepend` moves the entry to the front. | `~/.config/rassumfrassum/_mason.py:14-18`; toml-presets lines 198, 421. | State that Python layers are opaque and run after all TOML env ops, and drop the equivalence claim or make `prepend` no-op when present. |
| m17 | minor | logging §file sink / exit paths | The file sink is a queue drained by a daemon thread and flushed by `atexit` with a 2 s limit. `atexit` does not run on `os._exit` or SIGKILL (Kate sends KILL 200 ms after its TERM), and neither spec says whether core-protocol's signal and forced-exit paths leave through normal interpreter exit. The last lines of exactly the sessions being debugged can be lost. | SPEC-logging line 112; core-protocol §2.7 exit table; Kate `lspclientserver.cpp:1920-1931`. | Write warn-and-above records synchronously, flush from the signal handler, and state that every rass exit path goes through normal interpreter exit. |
| m18 | minor | core-protocol §6 (strip `dynamicRegistration`), doc-filters, preset-routing | core-protocol lists the strip as on-by-default but leaves it an open question; doc-filters assumes it; preset-routing says a forced label route "covers dynamically registered formatting such as ESLint", which is the opposite assumption (the server registered dynamically). | core-protocol §6 and OQ2; preset-routing lines 24, 190. | Decide once in core-protocol and make the other two cite the decision. Verify with vscode-eslint that formatting still answers when it was never registered (not verified here). |
| n1 | nit | capability-map decision 3; SPEC-logging | "existing 40+ scenarios": `test/` has 33 scenario directories. | `ls test/`. | Fix the count. |
| n2 | nit | SPEC-logging F1 | "more than about 64 KiB blocks forever": threshold is about 192 KiB (asyncio buffers 2 × 64 KiB above the pipe). The 300 KB test still triggers. | E3. | Fix the number. |
| n3 | nit | response-aggregation lines 188, 319 | `applyKind` values are numeric in 3.18 (`Replace = 1`, `Merge = 2`) and per field (`CompletionItemApplyKinds`); the text and the test row use `replace`/`merge`. Servers may only send it when the client sets `completionList.applyKindSupport`; rass should also drop `applyKind` from the reply once defaults are materialised. | LSP 3.18 `CompletionList.applyKind`, `ApplyKind`. | Use the numeric values in the test server. |
| n4 | nit | response-aggregation Assumption 2 | Refers to core-protocol's `select_error(...)`; core-protocol defines `protocol.pick_error(items, order)`. | core-protocol §3.4. | Align the name. |
| n5 | nit | response-aggregation line 47 | Kate stores completion `data` with `rapidJsonStringify` and re-parses with `QJsonDocument::fromJson`; non-object, non-array data becomes `[]`. The spec names the wrong function; its conclusion (wrap as an object) is right. | Kate `lspclientserver.cpp:881-885`, `:1997-2013`. | Fix the cite. |
| n6 | nit | editor-docs A4 | Cites `lspclientservermanager.cpp:1123` for the user-config parse in a 26.08.3 context; that is master's line. In 26.08.3 it is `:1010`. | Kate sources. | Say which branch each line number is from. |
| n7 | nit | preset-routing line 16 vs toml-presets / doc-filters | Who introduces the `Preset` dataclass: preset-routing says server-spec provides it; toml-presets and doc-filters say preset-routing does. | Spec texts. | Name one owner in capability-map. |

## Claims spot-checked and found true

About 60 file:line and behaviour claims were checked. These held, so they are not listed above:
`rassum.py` 105-124, 211-227, 243/285, 355-361, 406-468, 482-504, 519-522, 571-590, 655-681, 711-723;
`frassum.py` 126-139, 141-160, 163-234, 255-283, 330-385, 398-442, 451-514, 544-552, 576-610,
629-635, 717-725, 729-769, 771-856, 858-879, 900-953, 1017-1068; `main.py` 100-109 (help text says
"default: enabled" while the default is `False`), 129, 148, 152, 158-172; `preset.py` 49, 75, 80;
`presets/vue.py` 45, 92-131, 160-164, 194-202, 216, 258-261; `presets/tslint.py:67`;
`_mason.py:14-18, 21-42`; `kate-python.py:6-9`; `kate-vue.py:22`; `test/cancel-request/client.py:56-65`;
`test/server-crash/run.sh`; `test/rass-originated-request/custom_logic.py:16`;
`eglot.el` 209-210, 257, 273 (the `("rass ts")` bug), 1120, 1392-1393; Kate approval string
(`lspclientplugin.cpp:206`), command resolution (`lspclientservermanager.cpp:880-898`), restart policy
(two quick failures within 60 s, never reset, `:604-637`); Ruff needing `data` (`lint.rs:305-331`);
preset-routing's "DEFAULT_ROUTES reproduces `frassum.py:166-234`"; the pull-diagnostics typo at
`frassum.py:552`; `rass _mason` printing usage (E7).

## Cross-spec issues

1. **Kate shutdown shape (B1)** flows into core-protocol §2, crash-isolation (is a death after an
   id-less `shutdown` "expected"?), check-command's Kate profile (it must send the id-less form to be
   a faithful profile) and editor-docs.
2. **Empty-result policy defined three times.** preset-routing §7: `null`, except `[]` for colours,
   with "doc-filters candidates" named as a cause. doc-filters §A.6: `[]` for codeAction, a
   `CompletionList` for completion, `{"kind":"full","items":[]}` for `textDocument/diagnostic`, and
   "this table must agree" with preset-routing. response-aggregation line 290: per-method
   `spec.empty`. They disagree for codeAction and completion, and `textDocument/diagnostic` is not a
   preset-routing family at all, so it falls to the raw-method row (`-32601`). `null` is not a legal
   `DocumentDiagnosticReport`. Put one table in response-aggregation's method registry and have the
   other two reference it.
3. **Where diagnostics/code-action `data` is stashed.** response-aggregation: wrapping happens once,
   at merge time in `process_responses`, and single responders now go through `process_responses`
   (lines 258, 294). preset-routing §6: kind filtering "must mutate the payload in
   `on_server_response`, because single-target replies bypass `process_responses`", with stashing
   and `commands_map` recording there. crash-isolation describes a third stash arrangement. Pick the
   response-aggregation model and rewrite the other two against it.
4. **Launch-failure policy.** server-spec: resolve all executables, any failure is fatal before
   spawning (OQ6 recommends fatal in V1). crash-isolation `crash-startup-failure` (a): missing
   secondary continues with a `showMessage`. toml-presets: `optional = true` skips with a warning.
   Three behaviours, and server-spec's `launch-error-missing-binary` test asserts the first.
5. **Identity of a server across restarts.** core-protocol namespaces by launch index and keeps
   `index[id(server)]`; doc-filters keeps `LspDocument.servers: set[int]` of `id(Server)`;
   crash-isolation adds generations and replays `didOpen` from `logic.documents`. The replay must
   honour doc-filters' per-document admission (do not reopen a `.css` document on vtsls), and maps
   keyed by `id(Server)` must survive a respawn (they do only if the `Server` object is reused; say so).
6. **Exception names and in-process entry** (m7), **`pick_error` vs `select_error`** (n4),
   **`Preset` ownership** (n7), **reap constants** (m2): four places where two specs name the same
   thing differently.
7. **`_RANGED_ONLY_SERVERS` matches `server.name`** (`frassum.py:365`), which server-spec turns into
   an immutable label. After server-spec this must match `display_name`/`matches()`, or the Ruby LSP
   workaround (#55) silently stops applying. Not mentioned in server-spec's backward-compat list.
8. **Harness.** Most new scenarios need things the harness lacks: an inbox on `LspTestEndpoint`
   (messages read while waiting for another are discarded today), raw writes (B1), toy-server options
   (`--crash-on`, `--pid-file`, record files, stdin stall). Five specs each add their own. Define the
   harness extension once, in the first module that lands (core-protocol).

## Missing scope, and things to cut

Missing:

- Id-less `shutdown` handling and a raw-wire Kate lifecycle test (B1).
- Restoring diagnostic `data` for clients that do not echo it (M1). This is the one change that
  makes Ruff quick fixes work in Kate at all.
- A non-blocking, ordered per-server write path (M3); crash-isolation's chokepoint and reconcile
  (M2, M4) become much simpler on top of it.
- Handler exceptions on the **server→rass** path. core-protocol §8 isolates client-message handling
  only; an exception while processing a server message (`rassum.py:696-701`) still ends that reader,
  and after crash-isolation it would be treated as that server's death and trigger a restart for
  what is a rass bug.
- What rass does when it is itself SIGKILLed (m3).

Cut or defer:

- `--print-routes` (m11).
- toml-presets keys with no shipped owner feature: `{to, merge}`, `only`/`except`,
  `diagnostics.severity` (M5). `call = "module:func"` should also be reconsidered: it runs user code
  during load, before the "validate the whole chain first" guarantee can hold.
- crash-isolation's `degraded → restarting` replay on a late `initialize` response (OQ-6): it is a
  second replay entry point with its own races, for a case the initialize timeout already covers.
- check-command's automatic re-run of the live session without crashed servers (up to two extra
  launches): report the crash and stop; the user can re-run.

## Questions for the author

1. B1: for an id-less `shutdown` not followed by `exit` (client bug), does rass stay up in
   `shutting_down` until stdin EOF, or apply a timeout?
2. After B1, is rc 0 the intended result for Kate's sequence? Kate does not read the code, but its
   restart counter (`lspclientservermanager.cpp:604-637`) only looks at unexpected exits.
3. M1: is fingerprint-based `data` restoration acceptable upstream, or should it be a preset opt-in?
   Matching must tolerate Kate normalising `code` to a string and dropping `tags`.
4. crash-isolation: which server→client requests from a restarting incarnation should reach the
   client at all? Re-sent `client/registerCapability` will duplicate registrations in Eglot unless
   rass first unregisters the dead incarnation's ids (core-protocol provides `registrations_of`).
5. core-protocol §3.1 replies `-32800` immediately on client cancel while the server may still be
   applying a non-idempotent request (`workspace/executeCommand`, rename). Is "client believes it
   was cancelled, server did it anyway" acceptable for those methods, or should they wait for the
   server's own reply?
6. preset-routing: families that default to `primary` now get their capability **deleted** when the
   primary lacks it ("a key the server lacks is deleted"). Today the capability is advertised from a
   secondary and the request fails at the primary. Why not default those families to `first`, which
   turns a broken feature into a working one instead of a hidden one?
7. response-aggregation: materialising `itemDefaults` into every item can multiply completion payload
   size for clients that support `itemDefaults` (Eglot, lsp-mode). Was pass-through considered for
   the single-responder case?
8. toml-presets: is TOML V1 meant to be able to express the user's `kate-vue` preset without any
   Python? If yes, `find_tsdk` (cwd-based, `@cache`d in `presets/vue.py:92-131`) needs a declarative
   replacement; if no, say that `kate-vue` stays Python.
9. Not verified here and worth a primary-source check before approval: lsp-mode's shutdown timeout
   and `dynamicRegistration` behaviour; Neovim `_transport.lua:34-36`; Kate's default `settings.json`
   `use` aliases and the Vue `initializationOptions` cited in editor-docs; vscode-eslint answering
   `textDocument/formatting` without a dynamic registration.
