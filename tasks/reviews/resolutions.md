# Plan review E/F: resolutions (round 1)

Inputs: `tasks/reviews/review-E.md` (E-1…E-49) and `tasks/reviews/review-F.md` (F-1…F-26).
User answers (2026-12-05):

- Lint baseline: "fix it".
- U1 split: accepted.
- PR #67 cherry-pick: accepted.
- "revise & correct the slips".

## G. Global decisions (apply everywhere)

**G1 Lint baseline is fixed, not ratcheted forever.**

Tier-1 commits must stay upstream-shaped, so they land on the unformatted tree. The step-0 order is:

1. UF-1, UF-2, harness H (UF-3…5).
2. The tier-1 tasks UF-6…15.
3. The tier-2 tasks UF-16…19.
4. **New UF-21** "baseline clean-up, mechanical": `ruff format` plus `ruff check --fix` over `src test`. Behaviour-neutral, full loop green.
5. **New UF-22** "baseline clean-up, by hand": the remaining ruff findings and the 14 basedpyright errors. Same check.

From UF-22 on, the std lint check is the raw, clean form:
- `uv run ruff check src test`
- `uv run ruff format --check src test`
- `uv run basedpyright src`

All three report zero. The `test/lint-ratchet.sh` ratchet (UF-2) applies to step-0 tasks only. It is deleted (with `git rm`, which is a git operation, not `rm`) in UF-22. With this order the raw commands in parts 02–04 become correct, which resolves F-1. UF-2 keeps the count-based ratchet because it lives only for step 0, so F-22 needs nothing more.

**G2 Test environment.** UF-1 also adds `test/env.sh`. Every new `run.sh` sources it, and no scenario calls a bare `rass` or relies on the editable install. `env.sh`:
- exports `PYTHONPATH="$repo/src${PYTHONPATH:+:$PYTHONPATH}"`;
- exports `PYTHON="${PYTHON:-python3}"`;
- defines `rass() { "$PYTHON" -m rassumfrassum "$@"; }`;
- exports `TIMEOUT_SCALE="${TIMEOUT_SCALE:-1}"`;
- defines `scaled_ms() { echo $(( $1 * TIMEOUT_SCALE )); }`;
- defines `mk_tmp() { mktemp -d; }`. Scenarios clean up with `gio trash` or leave the directory under `$TMPDIR`.

yoyo runs rass with `$PYTHON` when that is set. Covers F-2, F-26, F-19 (hermetic), and part of F-11.

**G3 rass rc vs client rc.** Harness H (UF-5) adds `yoyo.py --expect-rass-rc N`. yoyo exits 0 only if the client rc is 0 and the rass rc is N; otherwise it exits 1 and prints both. Every scenario that expects a non-zero rass rc uses it. UF-5 converts `test/server-crash`; this is test plumbing only, with the same asserted outcome. Covers F-3.

**G4 Labels in scenarios.** Two cases:
- **Before server-spec lands (UF tasks):** a scenario that asserts a label uses an executable shebang wrapper named after the label (`./s1`), and exits 77 on Windows.
- **From SS-3 on:** a scenario that asserts a label launches its servers from a scenario-local preset `toys.py` with dict entries `{'name': 's1', 'cmd': [PY, server.py, ...]}`. `PY` is `sys.executable`.

Harness H gains nothing for this. SS-6 (preset dict entries) is the first point where presets with `name` work, so scenarios between SS-3 and SS-6 that assert labels assert `python`/`python#1` instead.

Assertions name `Server.label`. A test that only cares about `serverInfo.name` asserts `server_info.name`. Applies to CP-2, CP-15, CK-3, CK-6, CK-12, CK-19, CI-2, CI-7, CI-8, CI-12 and CI-21. CI-2 also changes `test/server-crash/run.sh`'s launch line, which is test plumbing; the asserted text is in the signed-off row. Covers F-4, E-6, F-25.

**G5 Live editable install.** New **UF-0** (first task, after your decision OQ-A in `plan.md`):
1. Commit `spec/` and `tasks/` on `kate-improvements` as one local docs commit (tier 2, never upstream).
2. Add `.agents/`, `.claude/`, `.hermes/` and `skills-lock.json` to `.git/info/exclude`.
3. `git worktree add ../rassumfrassum-impl -b kate-impl`.

All implementation happens in the worktree. The main tree, which the editable `~/.local/bin/rass` points at, stays at the last promoted commit. A "promote" user gate at the end of each module fast-forwards `kate-improvements` to `kate-impl` after any needed preset migration has been applied. Std checks say `git add <listed files>`, never `git add -A`. Module-end checkpoints tag `step-N-end`. Covers F-9 and F-12; also PR-END's tag.

**G6 Spec amendments are their own tasks.** Each module gets a first task `<ID>-0 spec amendments`. That task:
- applies every planning default for the module that changes spec text, with the exact lines;
- needs sign-off at the module's first checkpoint, before any code that depends on it.

Code commits never edit `spec/`. Exception: the slips corrected now, before plan approval (see S below). Covers E-5, E-14 (partly), E-21 and E-37.

**G7 User gates.** Any step that needs Kate, the real servers, `lspprobe` against the user's presets, a push or a CI dispatch is written `USER GATE:` with exact steps. It says whether work may continue while the gate is pending; the default is yes, except for the promote gate. Covers F-20 and part of F-11.

**G8 Timing.** Wherever a test compares a sleep with a product timer, the gap is at least 3× in both directions, and test sleeps scale with `TIMEOUT_SCALE`. Product timers that tests depend on can be overridden through an existing CLI flag (for example `--request-timeout-ms $(scaled_ms 2000)`). No new env overrides go into the product.

Red-phase commands for scenarios that hang are written `timeout 30 bash test/<x>/run.sh`, with an expected rc of 124 or non-zero. Covers F-13 and F-15.

**G9 Toy `hoverProvider`.** UF-4 (harness H part 2) makes the toy server's default capabilities advertise `hoverProvider: true`. The default handler already answers hover. That is harness H, tier 2, and no existing assertion reads capabilities, except `initialize-minimal-capabilities`/`serverinfo-merge`: UF-4 must check them, and if they assert the exact caps, those two scenarios pass `--caps '{}'` explicitly.

RA-14's audit then shrinks to verifying that nothing needs editing. Covers F-18, E-28 and CI ambiguity 5.

**G10 Harness flags table.** The UF module notes get one table of every toy flag and helper with the task that adds it. Later tasks that add flags list `src/rassumfrassum/test2.py` in Files and add a row to the table. Drop the `grep -c add_argument` check.

There is one way to learn rass's pid: CP-11's `processId` read from a `--record`. Until CP-11, SS-11 and the LG drivers spawn rass themselves through `driver.py`, so they know the pid. `--initialize-delay MS` moves into harness H (UF-4). TP-8's PATH check uses a toy flag `--report-env PATH`, which writes `{"env": {...}}` to the record. Covers F-17 and E-31.

**G11 Exit-code and 3.10 lanes.** The 3.10 lane is `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`. It is documented in UF-1's `env.sh` header, and run at module-end checkpoints for SS, CP and TP. CI matrix checks are a USER GATE (push and dispatch); if you decline, they are skipped and noted.

## S. Slips corrected now (spec edits, before plan approval)

| Id | Fix | Files |
|---|---|---|
| S1 (E-1) | `initialize` stays under `REQUEST_TIMEOUT_S`, as approved. It is a non-idempotent request, so at the deadline the client gets `-32803 "[rass] no reply from <primary label>"`. The late-primary wait is therefore bounded at 30 s. Remove the exemption default. CK-10 `INIT_TIMEOUT` comes from check's own `--timeout-ms` timer. New CP scenario `initialize-never-answered`. | SPEC-crash-isolation §1/§6/OQ2, revision-decisions R-late-primary, plan.md |
| S2 (E-4) | `drop-tardy-response` row: the client reads one Warning `showMessage` and one Warning `logMessage` naming s2 (any order), then silence. A second client phase keeps a tardy **non-initialize** response so that `--drop-tardy` stays covered. | capability-map, SPEC-crash-isolation §6 |
| S3 (E-5) | Late primary: finish the correction everywhere ("today: answered without it; new: warned, waited for up to `REQUEST_TIMEOUT_S`"). | SPEC-crash-isolation:181, revision-decisions:468 |
| S4 (E-41) | capability-map `cancel-request` row says "in any order". | capability-map |
| S5 (E-45) | `processId` is not [emacs] (CP-12 and CP-13 need it). | SPEC-core-protocol:294 |
| S6 (E-14) | CONVENTIONS `ready()` row uses RA §10's signature: called after every arrival, `(method, items, outstanding) -> bool \| float`. | CONVENTIONS:149 |
| S7 | capability-map status line notes "amended 2026-12-05 (S1–S6), pending sign-off". | capability-map |

## Per-finding dispositions (owner part in brackets)

**Plan-level, done in plan.md:**
- E-17, F-8: rewrite Parallelism from the Dependencies lines.
- F-24: correct the counts.
- E-22: list all splits and deviations in OQ.
- E-11/E-12/E-19/E-26/E-37: change the defaults (below).

**Part 01 (UF, SS, LG):**
- F-1: UF uses the ratchet; SS and LG come after UF-22, so the raw clean form applies. Fix std checks text.
- G1: UF-21, UF-22. G2: UF-1. G3: UF-5. G5: UF-0. G9: UF-4. G10: table, plus `--initialize-delay` and `--report-env`.
- E-2: UF-11 uses `s2`; fix the "as rass-workspace-config does" sentence.
- E-3: move the `wait_closed` removal into UF-16; UF-17 keeps the bounded reap and the held-exit timing.
- E-7: fold the `vue.py:202` change into UF-9 if the UF-9 spec scope allows, otherwise into SS-3 with a unit assert on the vue logic path; drop SS-5 or turn it into that unit assert.
- E-8: LG-2 asserts on rass's own stderr, redirected to a file by a driver that does not go through yoyo, or "no line with rass's prefix".
- E-9: SS-10 adds a `launch-failure` case: s1 launches, s2 is missing → s1's pid is gone, `LaunchFailed`, rc 1. Add a non-executable case with reason `not-executable`.
- E-10: SS-8 states:
  - `ServerCrashed(label, returncode: int | None)`, after waiting up to 0.2 s for the process;
  - `main` alone prints the fatal line;
  - the catch-all stays as "unexpected exception → fatal + rc 1".
- E-34:
  - SS-4: the claim is correct for tslint only, so reword it.
  - SS-2: the label lands in SS-3.
  - SS-1: no re-export.
  - Rule 6's side effects (the diagnostic `source` fallback and stream tokens) are listed in SS-0 amendments as behaviour changes for sign-off.
- E-35: add acceptance bullets to LG-1 and LG-7.
- E-48: fix the SS-7, SS-9, LG-3 and `stdio` line claims. LG-3's rc assert also requires the log-flush line to be present.
- E-21: `SS-0` and `LG-0` amendment tasks (the LG `s1` dict-entry note and `create_stdout_writer(proto=None)`).
- F-14:
  - UF-6 gets a `--help`-grep test.
  - TP-2's subprocess case is moved to the 3.10 lane (G11), in part 04.
- F-15: timeouts on red phases (UF-3, UF-10, UF-12, UF-13, UF-17).
- F-16: UF-3 adds `drain_inbox()` and keeps `assert_no_message_pending` as "nothing on the wire *and* inbox empty". It audits `test/tsbiome/client.py` and `test/vue/client.py` and says what changed.
- F-17: the flags table; the UF-5 checkpoint reads "H core complete; later rows in the table".
- F-21: split the oversized tasks SS-8 and ED-1 (ED-1 is in part 04); merge UF-6 only if it has no test.
- E-29: UF-12 advertises `workspaceSymbolProvider`, asserts on names, and names the hook that `ListLogic` overrides.
- F-23: UF-8 notes that `test/tsc` exits 77 locally and adds a toy-level red/green if feasible.

**Part 02 (CP, CK):**
- F-1:
  - Checkpoint C's `_exit` grep becomes `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` must be empty.
  - Raw lint is now valid (G1). Make sure the std text says "zero findings" and references G1.
- S1/E-1:
  - CP-6 implements the deadline for `initialize` too: `-32803` at expiry.
  - New scenario `initialize-never-answered`: a single silent server, a silent primary with a healthy secondary, and all servers silent. Each gets `-32803` within one scaled bound.
  - `silent-targets` and `request-server-deadline` use `--request-timeout-ms $(scaled_ms 2000)`, and their toy servers answer `initialize` immediately.
  - CK-10 states that check's own timer yields `INIT_TIMEOUT`.
- F-5: new CP-5a "per-request state at dispatch" before CP-5 (moved out of CP-6). CP-5 then uses it.
- F-6: CP-2's client writes from a background task and waits for EOF. In addition, harness H's yoyo (UF-5, part 01) keeps draining the client after a write error: add that to UF-5.
- G4: labels in CP-2, CP-15, CK-3, CK-6, CK-12 and CK-19.
- E-13/F-7: fold CK-19 into PR-14 (part 04). CK-18 emits `routes: null` and owns the JSON shape. **Delete CK-19** and leave a stub line "CK-19: merged into PR-14". **Keep CK-20** and delete RA-17 (part 03).
- E-23: the `shutdown_ms` assert goes into a new CP scenario `shutdown-ms-reported`, not into `multiplexer-in-process`. CP-final's allow-list names the additive `lifecycle-shutdown-exit` modes.
- E-24: one acceptance bullet each:
  - CP-6: D6 non-idempotent `-32803`.
  - CP-14: a response for an inflight request the server does not own → `-32603`.
  - CP-19: neither `method` nor `id`, and a non-str/int `id`.
  - New: a framing error stays fatal.
  - CP-16 / §4: an error reply drops the registration mapping; unregister answers `null` when none remain.
  - §3.3 non-idempotent fallback: note that it is covered at RA-12.
- E-25: the backstop is armed on `request_client` too (spec §1.5 forbids blocking either way). This is not a spec change: §1.7 is read as covering both. Add a test case.
- E-42: CP-23's verification names `tsbiome` and `file-watcher-filtering`, plus a USER GATE run with the real servers.
- E-44: split CP-23 into CP-23a (nonce ids) and CP-23b (`dynamicRegistration` strip).
- E-45: CP-11 is not droppable; fix the tags.
- E-46/F-23:
  - CP-1 uses a literal bound.
  - CP-3's manual check becomes a concrete command, or is removed.
  - CP-4's 20 iterations are clarified.
  - CP-12's `logsetup.py` becomes `main.py`.
- F-14: CP-13 splits into two deterministic runs: Kate sends `exit` → rc 0, and SIGTERM during the held exit → rc 143.
- E-36: CK acceptance for `--root`, `--verbose`, `--position`, `--files`, `--settings` (exit 2) and the findings `FILE_SKIPPED`, `NO_SERVER_INFO`, `REQUEST_TIMEOUT`, `SERVER_NOT_EXECUTABLE` and `LAUNCH_ERROR`, plus SC 9. Extend the existing `check-*` scenarios; split a task if it exceeds M.
- E-49:
  - CK-17 uses a test logic class instead of an env hook in product code.
  - CK-4's bound includes `EXIT_GRACE_S`.
  - CK-3's `shutdown_ms` is a number or null.
- F-10: TP-7's dependency is in part 04.
- F-21: split CP-6 (the deadline plus exactly-once vs the per-request state now in CP-5a), CP-16, CK-3 and CK-11 if each stays above M; merge CK-2 into CK-3 if it is test-only.
- G6: `CP-0`, `CK-0`.

**Part 03 (RA, CI):**
- RA-17: deleted; it is now CK-20, and RA's Dependencies point at it.
- E-26: the multi-responder `itemDefaults` half moves into RA-21; RA-31 keeps only the single-responder half.
- E-27: RA-4 adds a single-server error passthrough case.
- E-28/F-18: RA-14's audit becomes a verification under G9.
- E-47: the RA small items.
- RA ambiguity 1 (`ready()`): fixed now by S6; RA-12 no longer edits CONVENTIONS.
- RA ambiguities 2, 3, 5: go into `RA-0` amendments.
- S2/E-4: CI-21 is definite:
  - the Warning `showMessage` plus `logMessage` and the second `--drop-tardy` phase;
  - Files adds `test/drop-tardy-response/client.py` and `server.py`;
  - `--initialize-delay` comes from the harness.
- S1/S3: CI-21 for the late primary: warned, waited for up to `REQUEST_TIMEOUT_S`, then `-32803`.
- E-32: `crash-notify` asserts exact texts with the uptime masked.
- E-33: `hung-server-fatal` stays on the primary (rc 1); the secondary case lives only in `crash-hung-secondary`.
- E-43: CI-7 after CI-8, in the checkpoint and the notes.
- G4: labels in CI-2, CI-7, CI-8, CI-12 and CI-21.
- F-21: split CI-2 (death core vs the `server-crash` rewrite only if the tree stays green between them; otherwise keep it and say why), RA-20 and RA-28. Merge CI-1 into CI-2 if it is trivial.
- F-14: RA-5 and CI-22 are labelled "regression pin, no code"; keep them.
- G6: `RA-0`, `CI-0`.

**Part 04 (PR, DF, TP, ED):**
- E-11: drop the "never-launched optional → -32803" default. Follow RA: a label route to a server not in the server list gives EMPTY plus one debug log. PR-13 asserts that.
- E-12: the `codeActionKinds` overlap filter lives inside the route override in `select_targets` (applied only when a `kinds` route is active). No RA prefilter.
- E-37 / PR ambiguities: go into `PR-0` amendments for sign-off:
  - the restriction on `kinds` values;
  - the unknown-method warning scope, reconciled with the §9 `foo/bar` example: warn for an unknown method in a standard namespace or with no `/`; do not warn for other namespaces. Amend the example;
  - remove the `vue.routes()` example.

  SC 10 is proven by a required toy scenario, not only by optional PR-16; PR-16 uses the label `vscode-eslint-language-server`. Add an end-to-end `--route` raw-extension scenario.
- E-13/F-7: PR-14 absorbs CK-19. It depends on PR-8 and CK-18, un-skips `check-routes`, and verifies with `bash test/check-routes/run.sh`.
- E-15: DF-3 computes the per-document server set lazily on first sight of a URI, including `didChange` without `didOpen`. Add that case.
- E-19: drop the wildcard-rejection default. The loophole is documented in ED (doc-filters docs) as a caution.
- E-38: DF cases for `languages: ["*"]`, the scheme filter, `language_aliases` end to end, `willSave`, hierarchy `item.uri`, `--no-diagnostic-filters`, and exit 2 for a bad `DiagRule`. The `stats()` row is extended in `DF-0` amendments (CONVENTIONS). Iterate in server order. Fix the `forward_all` claim.
- E-18: `Preset.path` and `ServerSpec.origin` are both `compare=False`, recorded in `TP-0` amendments (CONVENTIONS).
- E-39:
  - TP-6's dependencies are aligned.
  - TP-7 adds the "`rass _mason` unchanged" criterion.
  - SC 9 gets a required toy scenario.
  - `python-preset` sets `XDG_CONFIG_HOME` and `HOME` to temp dirs.
- F-10: TP-7 depends on CK-3. Plan parallelism is adjusted accordingly.
- F-14: TP-2's CLI case runs in the 3.10 lane only; TP-1 asserts rass's prefix and the file name, not `tomllib` text.
- E-16: ED-1 forbids `enabled \(the default\)` and edits `README.md:330`.
- E-40: `check_snippets.py` checks anchors and reference links. ED-15/ED-16 order is swapped. ED-5 does not put the eglot bug draft in a PR description; it saves it as a file for you.
- E-20: ED-17 depends on TP-END.
- F-19: ED-6 is hermetic (G2), adds `rass` to the skip conditions, and states the exact run command.
- F-8: ED-1 depends on UF-1. Lint for ED-1 to ED-7 uses the std check of whatever step it lands in.
- F-21: split ED-1 (checker vs README fixes), DF-3 and PR as needed. Merge PR-12/DF-7 into their neighbours or label them "regression pin".
- G6: `PR-0`, `DF-0`, `TP-0`, `ED-0` (ED may need none; say so).
