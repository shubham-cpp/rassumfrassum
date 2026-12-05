# Review D — design quality, coherence, scope

## Header

- **Reviewed:** `spec/SPEC-*.md` (11 module specs), `spec/CONVENTIONS.md`, `spec/capability-map.md`, `spec/revision-decisions.md` (D0–D15). `spec/research/` was treated as background only.
- **Revision:** branch `kate-improvements`, HEAD `e503f74514a2dd6c949d1cb698360e831eb2c438`; `spec/` is untracked. Upstream `master` is at the same commit.
- **Checked against:**
  - Code: `src/rassumfrassum/{rassum,frassum,main,preset,util,test2}.py`, bundled presets, `test/run-all.sh`, and the scenarios `server-crash`, `slow-initialize`, `definition-aggregation`, `cancel-request`.
  - User config (read-only): `~/.config/rassumfrassum/kate-*.py`, `_mason.py`, `~/.config/kate/lspclient/settings.json`.
  - Kate master source: `lspclientserver.cpp`, `lspclientserver.h`, `lspclientprotocol.h`.
  - Upstream (read-only): commit log and message style, issues #30, #31, #35, #45, #46, #48, #66, PRs #19, #56, #67.
- **Not done:** `test/run-all.sh` was not run. No experiment was run against real servers; D-03 and D-21 are reasoned from code and Kate's source, not measured.
- **Order of work:** sections 1–7 were written before I opened `review-A.md` / `review-B.md`. Section 8 (disposition audit) was added afterwards.

## 1. Verdicts

| Spec | Verdict | Why |
|---|---|---|
| upstream-fixes | approve-with-changes | U3–U12 are real, small and verified. U1, U2 and the harness H are not "small upstreamable fixes" as packaged, and the commit-message rule contradicts upstream's convention. |
| server-spec | approve-with-changes | Sound. Stale open question on `opts`, a scenario defined twice, and unlisted visible changes. |
| logging | approve-with-changes | Sound. The "one `fatal()` per cause" list has holes, and one scenario is described differently in crash-isolation. |
| core-protocol | approve-with-changes | Correct, but about a third of it only helps Eglot/lsp-mode. Its behaviour-change list is incomplete. |
| check-command | approve-with-changes | Good value. The soft "routes" gate keys on an attribute that appears two steps earlier than intended; primary promotion breaks positional logic classes. |
| response-aggregation | approve-with-changes | The right design and the real owner of routing. Four holes: legacy fan-out merge rule contradicts itself, sticky owners sit outside `admits()`, a forward reference to `intercepts`, and a hover timeout that can drop the primary's answer. |
| crash-isolation | approve-with-changes | Design holds. The "changed scenarios" table is stale and misses one scenario that it breaks. |
| preset-routing | approve-with-changes | Only plugs into RA (good). It owns `LspLogic.intercepts`, which RA needs two steps earlier. |
| doc-filters | approve-with-changes | Only adds an `admits()` clause (good). Intercepting logic classes bypass it, which defeats US1 for `kate-vue`. |
| toml-presets | approve | Pure transliteration with one owner per key. Nice-to-have; correctly last. |
| editor-docs | approve | Checklist-style and testable. No design issue found. |

No spec needs a rework. No blocker: every finding below is fixable by editing spec text.

## 2. Findings

Sorted by severity. "Evidence" names what I checked.

| id | sev | spec + section | finding | evidence | suggested fix |
|---|---|---|---|---|---|
| D-01 | major | response-aggregation §1, §3, testing; upstream-fixes U8 | The merge rule for fan-outs made by a logic class is stated three ways. §1: intercepted responses are "merged with `method_spec(method).merge` (FIRST rule if `None`)". §3/§5: `generic` is the fallback for legacy fan-outs and concatenates lists. Scenario `list-fanout-no-crash` fans out `foldingRange` (ONE, no merge) and expects a "deduped union". Separately, documentHighlight becomes FIRST "never union", but U8's scenario `generic-list-merge` fans out documentHighlight and expects both items. That scenario changes at step 3 and RA's "Existing scenarios" paragraph does not list it. | RA lines 95, 158, 296, 312; upstream-fixes line 133. | Pick one rule ("a class-made fan-out uses the method's `merge`, else `generic`") and state it once in §1. Move U8's scenario to a method with no RA merge (e.g. `foldingRange`), or list it as changed. |
| D-02 | major | response-aggregation §3 (ONE, `owner_key`); crash-isolation §2–§3; doc-filters §4 | Sticky owners are routing state outside `admits()`. `ONE` is "`cands[:1]`; sticky in `self.owners[owner_key]`", fixed at `initialize` with `params=None`. Nothing says what happens when the owner later is not a candidate (dead, or filtered out for this document). The two readings are both bad: fall through to the next candidate (semantic tokens encoded with a legend the client was not given), or reply `EMPTY`. doc-filters §4 states the fall-through rule for `primary` in general; neither later spec mentions `owners` or semantic tokens. | `grep -i "semantic\|owners"` in crash-isolation and doc-filters: no hits. RA lines 128, 171; doc-filters line 127. | RA §3: "if `owners[owner_key]` is not in `cands`, there is no target" (→ `EMPTY`), and add one scenario each to crash-isolation and doc-filters. |
| D-03 | major | response-aggregation §10, method table; capability-map | Hover, signatureHelp, documentHighlight and selectionRange get a 1000 ms aggregation timeout. Today hover goes to the primary only, with no timer; with the user's `hover_to_all` the timer is 3000 ms. The timer starts at the first arrival (`rassum.py:351-359`), so Tailwind answering `null` in 10 ms gives vtsls about one second; after that the reply is `EMPTY`, vtsls gets `$/cancelRequest` and its late answer is dropped. On a cold or large TS project this loses hovers that work today. The change is not in RA's own behaviour-change list or in capability-map. | RA lines 149, 156–159, 265–267; `rassum.py:351-361`; `frassum.py:600-610`; `_mason.py:21-42`. | Keep 3000 ms while the top-ranked target is still outstanding (the 150 ms grace already bounds the common case), or apply the 1000 ms only to lower-ranked stragglers. List the timeout change for sign-off either way. |
| D-04 | major | upstream-fixes (whole spec, Boundaries) | The spec is not "small and upstreamable in upstream's style" as packaged. (a) "Cite the U-id in the commit message" conflicts with upstream's "Fix #N: …" subjects and GNU-ChangeLog bodies; U-ids, A-/B- ids and research refs mean nothing upstream, and only U4 has an issue (#66). (b) U2 reverses a deliberate upstream choice (commit 0fecdf8: "prevent any responses to the cancelled request from making it to the client"), rewrites upstream's own `test/cancel-request`, and adds a `_NON_IDEMPOTENT` policy list. (c) U1 is a lifecycle rewrite (rass-originated `shutdown`, bounded reap, exit-code change, `{}` → `null`). (d) H rewrites much of the shipped `test2.py` and is larger than D1 describes (`wait_eof`, `--lsp-exit`, `--ignore-exit`, `read_record`, `pid_alive`). (e) One scenario per fix is heavy for U10 (help text). (f) The maintainer normally re-implements PRs himself and asks about LLM use and about the use case (PR #56, issue #66). | Upstream log and PR/issue threads; upstream-fixes lines 96, 150–199; `rassum.py:487-500, 655-658`. | Split into two tiers. Tier 1 (U3, U5–U12, U4 via PR #67): no U-ids in messages, upstream message format, tests only where behaviour changes. Tier 2 (U1, U2, H): local commits; upstream gets an issue describing the Kate lifecycle and the cancel hang first. Drop "cite the U-id" or limit it to the local branch. |
| D-05 | major | capability-map §Behaviour changes; CONVENTIONS §Testing | The sign-off list is incomplete, and the three places that say which existing scenarios may change disagree. CONVENTIONS: "The known case is `test/server-crash`". capability-map decision 3: `server-crash`, `cancel-request`, "and the crash-isolation list". RA also edits `definition-aggregation` and says so itself; neither list names it. check-command, preset-routing, doc-filters and toml-presets have no row. Unlisted visible changes are in §3.4 below. The most important one: crash-isolation OQ2 (initialize timeout = death, including the primary → rass exits 1) says "so it is listed for sign-off", but it is not in the map row. | capability-map lines 70–85; CONVENTIONS line 71; RA lines 270–283, 312; crash-isolation OQ2. | Make capability-map the single list, generated from each spec's own "Behaviour changes" section (check-command, preset-routing, doc-filters and toml-presets have no such section; server-spec and logging keep theirs under other headings). CONVENTIONS should point to the map instead of naming one scenario. |
| D-06 | major | crash-isolation §6 | "upstream-fixes (D1) has no scenario that asserts a fatal secondary death, so none of its scenarios is listed." U11's `errors-visible-at-warn` (b) is "s2 `--crash-on initialized`: rc 1 and stderr names `s2`": a fatal secondary death. It silently breaks at step 4. | upstream-fixes line 150; crash-isolation §6. | List it. Either make the crashing server s1 from the start (as logging did for `crash-report-at-warn`) or change the expectation at step 4. |
| D-07 | major | doc-filters §4; response-aggregation §1; crash-isolation §2 row 3 | Logic classes that override `on_client_request` return their own server list and skip `candidates()`/`admits()`. crash-isolation handles the dead-server case by a refused enqueue. doc-filters says nothing, so `Vue3Logic` (hover/signatureHelp to every server with the cap, `vue.py:198-202`) still sends hover to a server that was never given the document. That is the "`-32603` hover popup" US1 is meant to remove, in the user's `kate-vue` preset. | `grep -i intercept SPEC-doc-filters.md`: no hits. RA line 95; `vue.py:198-202`; `kate-vue.py` uses `vue.Vue3Logic`. | In RA §1: rass filters any list returned by `on_client_request` through `admits()` before dispatch. That is one line, gives a single rule, and replaces the special case in crash-isolation row 3. |
| D-08 | minor | response-aggregation §1 vs preset-routing | Forward reference in the build order. RA (step 3) reads `self.intercepts` for advertisement; `LspLogic.intercepts = frozenset()` is added by preset-routing (step 5). RA cannot land as written. | RA lines 14, 95, 194; preset-routing lines 47–50; CONVENTIONS row "`LspLogic.intercepts` … preset-routing". | RA defines the attribute and its default; preset-routing keeps validation and the `Vue3Logic` declaration. Change the CONVENTIONS owner cell to match. |
| D-09 | minor | crash-isolation §6 | Stale rows. `crash-report-at-warn`: the row says "the crashing server is s2 … expects rc 0"; logging defines it with primary s1, rc 1, so it does not change. `multiplexer-in-process`: "must pin" the primary, but server-spec already uses a single primary and asserts `returncode`. The core-protocol hung-server row names no scenario (it is `hung-server-fatal`). | logging line 160; crash-isolation lines 153–156. | Re-derive the table from the current scenario definitions and name every scenario. |
| D-10 | minor | crash-isolation §3 vs response-aggregation §1 | "A `primary`/LABEL route whose target is dead replies `-32803`" (crash-isolation, also SC3) contradicts RA: "`primary` cannot hit it" and `primary` = `cands[:1]` over live candidates. | crash-isolation lines 117, 205; RA lines 91, 114. | Drop "`primary`/" from crash-isolation. |
| D-11 | minor | crash-isolation §3; doc-filters §4; CONVENTIONS | `admits()` layering is unclear. crash-isolation: "the liveness clause is the first clause of the base `LspLogic.admits`", yet its sample calls `super().admits(...)` "or True in the base". doc-filters "overrides `LspLogic.admits`" and chains through `super()`, but both clauses live in `frassum.py`'s `LspLogic`; no mixin or subclass is defined. | crash-isolation lines 105–115; doc-filters line 117; doc-filters project structure. | Say plainly: both clauses are in the base method; `super()` chaining is a rule for preset subclasses only. |
| D-12 | minor | check-command §5.3 | The soft Routes section "appears only when the logic instance has preset-routing's `routes` attribute". RA (step 3) already gives every `LspLogic` a `routes` attribute (`NO_ROUTES`). So the section appears at step 3, and `check-routes` ("`exit 77` until preset-routing exists") needs another gate. | check-command lines 157, 236; RA line 101. | Gate on `preset.routes` being present/parsed, or show the section from RA onward with every row `default`. |
| D-13 | minor | check-command §3, OQ3 | Promoting the next server to primary after a pre-flight failure shifts positions. `Vue3Logic` binds `self.vue = servers[0]`, `self.ts = servers[1]` (`vue.py:163-164`); server-spec forbids an optional primary for exactly this reason (rule 5). The live run would then report nonsense for `kate-vue`. | check-command line 115; server-spec line 64; `vue.py:163-164`. | Skip the live session when `servers[0]` failed pre-flight (the error finding already tells the user what to fix). |
| D-14 | minor | server-spec OQ1; check-command OQ1; CONVENTIONS | Both open questions say CONVENTIONS "has no options parameter" and recommend a **keyword-only** `opts`, then say "Resolved … updated accordingly". CONVENTIONS has `opts` **positional** (`(specs, logic_class, opts, *, …)`). | CONVENTIONS line 129; server-spec line 246; check-command line 279. | Pick one (keyword-only is safer for check's call site) and delete the stale question text. |
| D-15 | minor | upstream-fixes U12; server-spec testing | `test/logic-class-object/` is defined twice with different assertions: U12 (hover "dyn", `--logic-class=LspLogic` override) and server-spec ("from-preset"). | upstream-fixes line 164; server-spec line 196. | server-spec should say "extends U12's scenario" or use a new name. |
| D-16 | minor | upstream-fixes U9 vs response-aggregation §7 | U9's `resolve-garbage-data`: "Both are answered by the primary". RA §7's miss rule can echo the item instead. The testing table already says only "both resolves answered". | upstream-fixes lines 139, 189; RA line 240 ("if exactly one candidate has `R`, send there …; else echo"). | Make the scenario assert "answered", not "by the primary". |
| D-17 | minor | upstream-fixes U8 | The justification is misleading: it says the user's `hover_to_all` classes hit the list crash. Hover and signatureHelp results are dicts, and `dmerge` handles dicts. The crash needs a list-valued fan-out, which no bundled or user preset does today. | upstream-fixes line 132; `util.py` `dmerge`; `_mason.py:21-42`. | State it as a latent bug with a synthetic reproducer. This also weakens its upstream case. |
| D-18 | minor | logging §3 | "Exactly one `fatal()` line per cause" lists config, launch, server death, `MultiplexerError`, usage, closed fd 1. It omits `exit` without `shutdown` (rc 1, U1) and signals (143/130); the hung-server path in core-protocol calls `fatal()` itself. | logging line 88; core-protocol §2. | Add the missing rows, or state that those exits are silent on purpose. |
| D-19 | minor | response-aggregation SC2 | "No other branch in `on_client_request`" is checked by code review only, and the pull-diagnostic row is described as an "existing branch". The claim "for every method" is therefore not literally true and not tested. | RA lines 180, 325. | Give pull diagnostics a `MethodSpec` row like the others, or name the exception in §1. Add a grep-style criterion as other specs do. |
| D-20 | minor | core-protocol / response-aggregation: stream-diagnostic token | The token is built from the mutable `server.name` (`frassum.py:467, 510, 934`). crash-isolation row 12 relies on "the server's existing token". server-spec hands "progress/stream token namespacing" to core-protocol, but core-protocol never mentions the stream token; crash-isolation's disposition says "stream token unchanged". | `frassum.py:467, 510, 934, 577-578`; server-spec line 239; `grep "streamDiagnostics\|:467\|:934" SPEC-core-protocol.md`: no hits; crash-isolation lines 103, 253. | One line in core-protocol (or server-spec's call-site table): the stream token uses `label`. |
| D-21 | minor | upstream-fixes U1; core-protocol §2; editor-docs §10 | Kate SIGTERMs rass 200 ms after `shutdown`/`exit` (`TIMEOUT_SHUTDOWN = 200`). U1 has no signal handler, so "no child survives" holds only if the servers exit within about 200 ms, or via PDEATHSIG from step 1 on. core-protocol holds `exit` per server for up to 2 s, which Kate will always cut short. The specs mention the 200 ms but no success criterion is written against it. | Kate `lspclientserver.cpp` (`TIMEOUT_SHUTDOWN`, `stop()`); `SHUTDOWN_REPLY_TIMEOUT_S` 2.0. | Add a criterion for the Kate profile: after id-less `shutdown` + `exit` + SIGTERM at 200 ms, no child is alive. State that with Kate the normal exit code is 143, not 0. |
| D-22 | nit | capability-map core-protocol row | "read-only requests answered `-32800` right away on cancel" is introduced by U2 at step 0, not by core-protocol. | upstream-fixes line 182. | Move it to the upstream-fixes row. |
| D-23 | nit | crash-isolation row 7 | The dead command-owner reply is called "the D8 dead-target rule", but D8's rule is about LABEL routes. It is a second, separate rule (a tombstone map). | crash-isolation line 98; RA §9. | Name it as its own rule and list it in RA §9. |
| D-24 | nit | CONVENTIONS §Interfaces | `Strategy`, `MethodSpec` fields, `DiagIndex` and `logic.ready()` are RA-internal and absent from the table. That is fine, but `ready()` is called from `rassum.py`, so it is an interface. | RA §10. | Add a `ready()` row. |

## 3. Cross-spec issues

### 3.1 Shared-name table

Counts are `grep -c` per spec. The owner column is from CONVENTIONS. Columns: up = upstream-fixes, ss = server-spec, lg = logging, cp = core-protocol, ck = check-command, ra = response-aggregation, ci = crash-isolation, pr = preset-routing, df = doc-filters, tp = toml-presets, ed = editor-docs.

| Name | Owner | Used in | Consistent? |
|---|---|---|---|
| `supported(value)` | up (U5) | up, ss, ra | yes (`util.supported`) |
| `Server.supports(cap)` | ss | ss, ra | yes; `vue.py:202` handed from U5 to ss |
| `display_name`, label format | ss | ss only | yes |
| `ServerSpec` / `Preset` / `path_prepend` | ss | ss, pr, tp | yes |
| `run_multiplexer(...)` / `on_launch` | ss / ck | ss, ck | **no**: positional vs keyword-only `opts` (D-14) |
| `fatal()` → `rass: fatal: <msg>` | lg | ss, lg | text consistent; cause list incomplete (D-18) |
| `protect_stdout()` | lg | lg, ck | yes |
| `admits()` | ra hook, ci + df clauses | ra, ci, pr, df | layering unclear (D-11); bypassed by intercepting classes (D-07) |
| `candidates()` / `select_targets()` | ra | ck, ra, pr, df | yes |
| `EMPTY[method]` | ra | cp, ra, ci, pr, df | yes; no spec keeps its own table |
| `-32601` | none (removed) | ra, pr, df (as "never"), ck (Kate profile reply) | yes |
| `-32803` | ci (death), ra (dead LABEL) | cp, ra, ci, pr | `primary` wording differs (D-10); command-owner rule unnamed (D-23) |
| `-32800` | up (U2), cp | up, cp | attribution in the map (D-22) |
| `-32600` after `shutdown` | cp | up, cp | yes |
| `intercepts` | pr | cp, ck, ra, ci, pr, tp | **no**: needed at step 3, defined at step 5 (D-08) |
| `routes` / `NO_ROUTES` | ra protocol, pr content | ra, pr, ck, tp | check's gate is wrong (D-12) |
| `drop_server`, `registrations_of`, `progress_tokens_of` | ra / cp | ra, cp, ci | yes |
| `protocol.ns`, `pick_error`, `cancel_stragglers` | cp | up, cp, ra, ci | yes |
| `util.lsp_glob` | cp | cp, df | yes |
| `diagnostic_filter` | df | df | yes |
| `ServerCrashed`, `LaunchFailed`, `ServerLaunchError`, `SpecError` | ss | ss, lg, cp, ck, ci, pr, tp | yes |
| `SHUTDOWN_REPLY_TIMEOUT_S`, `EXIT_GRACE_S`, `TERM_GRACE_S`, `SIGNAL_GRACE_S`, `HUNG_QUEUE_BYTES` | up → cp | up, cp, ck, ci, ed | yes |
| `HOVER_GRACE_MS` | ra | ra | yes |
| Exit 2 for config errors | ss | ss, ck, pr, tp | yes |
| Exit 143 / 130 | cp | lg, cp | yes |
| Scenario `logic-class-object` | up | up, ss | **no** (D-15) |

Overall the naming discipline is good. The deviations are the six marked rows.

### 3.2 One owner, one pipeline?

Mostly yes. RA owns `candidates → select_targets → dispatch` and `process_responses`. preset-routing only fills `self.routes` (`word`, `keeps`); doc-filters and crash-isolation only add `admits()` clauses; no spec keeps its own empty table or `-32601` policy. Four things still sit outside the pipeline:

1. Lists returned by overriding `on_client_request` (D-07).
2. Sticky owners (D-02).
3. The dead command-owner tombstone in crash-isolation row 7 (D-23).
4. Pull diagnostics as an "existing branch" (D-19).

Fixing 1 and 2 in RA makes the "one pipeline" claim true.

### 3.3 Build order

Each step can land on the earlier ones, except:

- RA needs `intercepts` from step 5 (D-08).
- U8's `generic-list-merge` changes at step 3 without being listed (D-01).
- U11's `errors-visible-at-warn` (b) changes at step 4 without being listed (D-06).
- check's `check-routes` gate fires at step 3, not step 5 (D-12).

Between server-spec (own process groups) and core-protocol (`killpg` reaper) a terminal Ctrl-C reaches only rass. server-spec says so, and stdin EOF plus PDEATHSIG cover Linux. That is acceptable.

### 3.4 Visible changes missing from the sign-off list

| Module | Change not in capability-map |
|---|---|
| upstream-fixes | U1: slow servers are killed after the bounded reap. U8/U9: requests that hung now get answers. |
| server-spec | Nothing is spawned if any non-optional binary is missing (today earlier servers start first). Bare-string server entries become errors. Linux `PDEATHSIG`. Ctrl-C in a terminal reaches only rass. |
| logging | Minimal SIGTERM handler (exit 143). `--quiet-server` becomes a silent alias. Preset `print()` no longer reaches stdout. |
| core-protocol | `exit` held per server until its `shutdown` reply. Error precedence and `[label]` prefix on error messages. `$/cancelRequest` to stragglers. `didChangeWatchedFiles` filtered per server. `-32700`/`-32603` replies where the session ended before. Rass request ids become `rass-<nonce>-N`. |
| response-aggregation | 1000 ms timeouts (D-03). `partialResultToken` dropped and `workDoneToken` kept for one target on fan-out. executeCommand collisions: first by rank wins instead of last arrival. |
| crash-isolation | Initialize timeout counts as death, including the primary (OQ2). |
| check-command | `rass check` shadows a preset named `check`. |
| preset-routing, doc-filters, toml-presets | No rows. New keys are opt-in, but the unknown-languageId warning and `.toml`/`.py` ambiguity error are new visible output. |

## 4. Scope: cuts and additions

**What delivers value to this user (Kate; pyrefly+ruff, vtsls+eslint+tailwind, vue, css/html).**

- U1 (clean close with Kate's id-less `shutdown`), U9 (Kate re-sends `data` only as object/array, so resolve can hang today), U11 (the Kate config runs `--log-level warn`, so errors are invisible today), U12 (removes the `globals()` hack in `_mason.py:37-41`).
- RA hover merge (replaces `hover_to_all` in three presets), resolve tokens, `DiagIndex` (Kate drops diagnostic `data`, so Ruff quick fixes need it).
- Secondary crash isolation (tailwind or eslint dying no longer kills vtsls).
- `path_prepend` (replaces `_mason.setup_path`), `rass check`.

**Low value for Kate; candidates to cut or defer.** I confirmed in Kate's source that it sends no `didChangeWatchedFiles`, no `partialResultToken`/`workDoneToken`, no `definition.linkSupport`, and only acknowledges `client/registerCapability`.

- core-protocol: watched-files filtering, the `dynamicRegistration` strip and unregister-on-death, `-32700` handling, nonce request ids. These serve Eglot/lsp-mode. Keep them only if Eglot is a real target for V1; otherwise defer with the same quality of note as `doc-dedup`.
- RA: token stripping, `linkSupport` up-conversion, `itemDefaults`/`applyKind` materialisation. Same remark.
- Test load: about 140 new scenarios on top of 33, each a `run.sh` + client + server. With `TIMEOUT` 30 s per scenario the suite gets slow, and upstream will not take that volume. Prefer pure-function tests (allowed by CONVENTIONS) for merges, selectors and validators.
- toml-presets: four of the five user presets become data, `kate-vue` stays Python. Fine as the last step; it could be dropped from V1 without loss.

**Keep.** inlayHint merge has upstream demand (#30) and Kate advertises `inlayHint`. Capability-driven "first capable server" routing matches the maintainer's view in #35.

**Missing.**

1. A migration plan for the user's five `kate-*.py` files and `_mason.py`: which step removes `hover_to_all`, `setup_path` and the `globals()` hack, and what each file looks like after. The pieces are spread over RA, preset-routing, server-spec and toml-presets.
2. An opt-out for hover MERGE between step 3 (RA) and step 5 (routes). In that window the bundled `python`/`tyruff`/`basedruff` presets start merging Ruff's hover (rule docs on `noqa` only) with the type checker's, and nothing can turn it off.
3. A Kate-timing criterion (D-21).
4. A statement of what upstream is told and when (D-04).

**Deferrals.** `crash-restart` and `doc-dedup` are justified: restart needs state replay and Kate already restarts the whole rass; dedup has one user story with a no-rass fix. The `doc-dedup` notes in doc-filters are enough to resume (rules, staleness, re-injection). The `crash-restart` notes in crash-isolation (write gating by message class, per-server synced versions, unregister before re-register, overlay replay, `id(Server)` keying, and "decide first whether restart matters to Kate") are also enough. One addition: sticky owners (D-02) and the resolve stash are per-server state that a restart must rebuild.

## 5. Disagreements with recommended defaults

| Open question | Recommended | My view |
|---|---|---|
| crash-isolation OQ2: initialize timeout = death, including the primary | yes | Disagree for the primary. Today a slow primary still works (`test/slow-initialize` exists for this; `--initialize-timeout-ms` default is 20 s). Exiting 1 turns a slow start into a crash, and Kate stops restarting after two quick deaths. Treat a late **secondary** as dead; keep waiting for the primary, or at least warn before exiting. |
| check-command OQ3: promote the next server to primary | promote | Disagree (D-13). Skip the live run. |
| upstream-fixes OQ3: keep the 3 s U2 fallback | keep | Agree for the local branch. For upstream, U2 should not be sent as a bug fix at all (D-04). |
| upstream-fixes (Boundaries): cite U-ids in commit messages | always | Disagree (D-04). |
| response-aggregation OQ6: hover MERGE by default | yes | Agree in principle (#35), but only with D-03 fixed and an opt-out available from step 3. |
| logging OQ1: `[label]` prefix in single-server sessions | always on | Mild disagreement. It changes output for every single-server upstream user for no gain there. "Two or more servers" is the smaller change. |
| core-protocol OQ3: `processId` = rass pid | ship | Agree; with PDEATHSIG and stdin EOF it is the right parent to watch. |
| preset-routing OQ1: eslint formatting without dynamic registration | verify first | Agree, and it shows the cost of stripping `dynamicRegistration` for a Kate user who gains nothing else from the strip. |
| toml-presets OQ3: stop at the first error | yes | Agree. |

## 6. Questions for the author

1. Is Eglot a V1 acceptance target or documentation-only? The answer decides about a third of core-protocol and several RA rows (§4).
2. For `upstream-fixes`: is the aim a PR series, or a clean local base that the maintainer may cherry-pick from? The commit-message and test rules differ (D-04).
3. Sticky owner not a candidate: `EMPTY` or next candidate (D-02)?
4. Should rass filter lists returned by `on_client_request` overrides through `admits()` (D-07)? If not, how does `kate-vue` get document filtering?
5. Where does the 1000 ms hover timeout come from? Is there a measurement of vtsls hover latency on a cold project behind it (D-03)?
6. With Kate killing rass 200 ms after `exit`, what is the intended outcome for a server that needs longer to flush (D-21)?
7. Who signs off the behaviour changes of the four modules with no row in the map (D-05)?

## 7. Spec quality notes

- Success criteria are mostly specific and tied to named scenarios. Exceptions: RA SC2 ("code review"), and criteria phrased "passes" without the asserted outcome in doc-filters SC 4 and 6.
- Open questions are real decisions with recommendations. Three are stale and marked "Resolved" while their text still describes the old state (server-spec OQ1, check-command OQ1; see D-14).
- Boundaries sections are meaningful in RA, doc-filters and toml-presets (concrete "never" rules). The upstream-fixes boundary on commit messages is the one I would remove.

## 8. Disposition audit (written after reading review-A and review-B)

Method: I listed every finding id in `review-A.md` (B1, M1–M5, m1–m18, n1–n7, cross-spec 1–8, Q1–Q9) and `review-B.md` (B1–B3, M1–M15, m1–m13, n1–n4, C1–C6, Q1–Q7) and searched the specs' "Review disposition" tables and `revision-decisions.md` for each. Every numbered finding appears in at least one of them. I then spot-checked the "fixed" claims that touch my own findings. I did not re-verify every "fixed" row.

**Spot-checked and true:** A-B1 (id-less `shutdown` is the trigger in U1), A-M1 (diagnostic `data` restoration in RA §8), A-M3 / B-M9 (per-server writer queues), A-M2 / A-M4 / B-M11 (restart deferred, notes carried), B-M12 (one `EMPTY` table; no other spec keeps one), B-M14 / B-m4 (build order), B-m9 (RA OQ6 text corrected), B-m12 (`tslint.py:67` → `matches()` with a test), B-n1 (33 scenarios), B-n4 (the CONVENTIONS sample is gone), A-m8 / E5 (`check-env` uses absolute paths), A cross-spec 7 (`_RANGED_ONLY_SERVERS` via `matches()`), A-Q7 (RA §6.1).

**Dispositions that overstate what was done:**

| id | sev | where | finding | evidence |
|---|---|---|---|---|
| D-25 | minor | crash-isolation disposition, row A-m2 | "Fixed: … every changed scenario listed" is not true. U11's `errors-visible-at-warn` (b) is missing (D-06). The `crash-report-at-warn` row contradicts logging's own disposition of the same finding ("uses the primary, so it survives crash-isolation") (D-09). | crash-isolation §6 and disposition; logging disposition row A-m2; upstream-fixes line 150. |
| D-26 | minor | crash-isolation, logging, server-spec, response-aggregation dispositions, row B-m8 | "Fixed: sign-off via capability-map" is a partial fix. The single table exists, but it omits changes those same specs make (D-05, §3.4), including one that crash-isolation OQ2 says is "listed for sign-off". | capability-map lines 70–79. |
| D-27 | minor | none (dropped) | B-Q4 asked whether Kate's 200 ms shutdown timeout was measured against how long vtsls and pyrefly take to exit. No spec and no decision answers it. `revision-decisions.md` (D2) only asserts that the new constants keep "Kate's flow inside its own deadline". This is the same gap as D-21. | `grep B-Q4` over `spec/*.md`: no hits; revision-decisions line 50. |
| D-28 | nit | server-spec OQ1, check-command OQ1 | Both are marked "Resolved (round 2): CONVENTIONS §Interfaces updated accordingly", but CONVENTIONS did not adopt the recommended keyword-only form (D-14). | CONVENTIONS line 129. |

**No row, but the substance was handled:** B-Q1 (capability-map cross-cutting decision 1 answers it), B-C2 and B-C3 (lifecycle ownership moved to server-spec/core-protocol; the CONVENTIONS interface table exists). These need no action beyond a one-line row for traceability.

**Relation to my findings.** Review B's C1 ("one routing pipeline") is marked fixed in RA, preset-routing and doc-filters. The fix is real for routes, document admission and the empty reply. It is incomplete for the four cases in §3.2 (D-02, D-07, D-19, D-23), which neither earlier review raised.
