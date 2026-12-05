# Implementation Plan: rass improvements (kate-improvements)

Status: **draft rev 2, awaiting approval** (2026-12-05). Revised after plan reviews E and F; every finding's disposition is in `tasks/reviews/resolutions.md`.

**Sources**
- Specs:
  - `spec/capability-map.md`: approved in round 3; amended S1–S7 on 2026-12-05, which still needs your sign-off.
  - `spec/CONVENTIONS.md`.
  - `spec/revision-decisions.md`.
  - the 11 `spec/SPEC-*.md`.
- Task list: `tasks/todo.md`:
  - 222 tasks: 215 required and 7 optional. Optional means you must approve it, or it touches your config, or it is tagged [emacs] and can be dropped.
  - 3 stubs for merged tasks.
  - 40 checkpoints.
  - One task is one commit.

## Overview

We are building the six approved improvement items as 11 modules, in the capability-map build order:

- **Step 0** fixes upstream bugs, builds the test harness and cleans the lint baseline.
- **Steps 1 and 2** cover server specs, logging, the protocol core and `rass check`.
- **Steps 3 to 6** cover aggregation, crash isolation, routing, doc filters, TOML presets and editor docs.

Every task:

- writes its scenario or unit test first and sees it fail;
- fixes the code;
- runs the standard checks.

## Architecture decisions

1. **Isolated worktree (UF-0, G5).**
   - All work happens in `../rassumfrassum-impl` on branch `kate-impl`.
   - Your editable `~/.local/bin/rass` keeps running the main tree. The main tree only moves when you approve a **promote** gate at the end of a module, after any needed preset migration.
   - Module ends are tagged `step-N-end`.
   - Commits use `git add <listed files>`, never `-A`.
2. **Two tiers at step 0.**
   - Tier 1 (UF-6…15) is upstream-shaped: one fix per commit, no local ids in commit messages, and no dependency on the new harness.
   - Tier 2 is the harness H (UF-3…5), U1 (UF-16/17), U2 (UF-18/19) and the clean-up. It stays local.
3. **The lint baseline gets fixed (your choice, G1).**
   - Step 0 uses a temporary count ratchet (UF-2), so the tier-1 diffs stay small and upstream-shaped.
   - Then UF-21 (mechanical `ruff format` + `--fix`) and UF-22 (by hand: the remaining ruff findings and the 14 type errors) bring the baseline to zero.
   - From UF-22 on, every task requires `ruff check`, `ruff format --check` and `basedpyright` to report zero.
4. **Spec amendments are their own tasks (G6).**
   - Each module starts with `X-0`, which applies that module's planning decisions to the spec text and is signed off at the module's first checkpoint.
   - Code commits never edit `spec/`.
5. **Test plumbing (G2–G4, G8–G10).**
   - Every new `run.sh` sources `test/env.sh`, which provides `PYTHONPATH`, `$PYTHON`, a `rass()` shell function, `scaled_ms` and `mk_tmp`.
   - yoyo gains `--expect-rass-rc N`, so a failed client can no longer pass as "rass exited 1".
   - From server-spec on, scenarios that assert labels launch from a scenario-local `toys.py` preset with named entries.
   - Test sleeps keep a 3× gap from product timers and scale with `TIMEOUT_SCALE`.
   - The toy server advertises `hoverProvider` by default.
   - A single table in the UF notes lists every harness flag and the task that adds it.
6. **Behaviour changes.** Only the rows signed off in the capability map may change existing scenarios.
7. **Your config.** `~/.config/rassumfrassum` and `~/.config/kate` stay untouched. The migration tasks (UF-20, SS-12, RA-33, PR-16, DF-15, TP-9) propose a diff and apply it only with your approval, before the matching promote gate.
8. **User gates (G7).** Anything that needs Kate, the real servers, `lspprobe` on your presets, a push or a CI dispatch is marked `USER GATE`. The default is that work continues while a gate is pending; promote gates block.

## Phases

| Step | Module | Tasks | Checkpoints | Notes |
|---|---|---|---|---|
| 0 | upstream-fixes | UF-0…UF-22 | UF-5 (H core), UF-9, UF-13, UF-17, end | UF-0 needs OQ-A. UF-8 cherry-picks PR #67 (approved). UF-16/17 is the U1 split (approved). UF-21/22 are the lint clean-up. UF-20 is optional. |
| 1a | server-spec | SS-0…SS-11 (+SS-8b) | SS-1, SS-5, end | SS-12 is optional |
| 1b | logging | LG-0…LG-8 | LG-3, LG-6, end | |
| 1c | core-protocol | CP-0…CP-24 (+5a, 16a/b, 23a/b) | A (CP-4), B (CP-7), C (CP-13), D (CP-18), CP-final | CP-21…24 are [emacs] (CP-11 is not) |
| 2 | check-command | CK-0…CK-18 (+3a/b, 11a/b) | CK-5, CK-10, CK-15, CK-final | CK-19 is merged into PR-14. CK-20 lands after RA-14. |
| 3 | response-aggregation | RA-0…RA-32 (+20a/b, 28a/b) | RA-A…RA-E, RA-END | RA-17 is merged into CK-20. RA-29…32 are [emacs]. RA-33 is optional. |
| 4 | crash-isolation | CI-0…CI-23 | CI-A, CI-B, CI-C, CI-END | CI-7 lands after CI-8 |
| 5 | preset-routing | PR-0…PR-18 (+10b) | PR-A, PR-B, PR-END | PR-12 is merged into PR-5. PR-14 owns the `routes` section of `rass check`. PR-16 is optional. |
| 6 | doc-filters | DF-0…DF-14 (+3a, 3b) | DF-A, DF-B, DF-END | DF-7 is merged into DF-6. DF-15 is optional. |
| 6 | toml-presets | TP-0…TP-10 | TP-A, TP-END | TP-9 is optional |
| S0→6 | editor-docs | ED-0…ED-18 (+1b) | ED-A (S0), ED-END | ED-1…7 need only UF-1 |

**Standard checks per task.** The full text is in `todo.md`:

- the focused scenario, with `timeout 30` when the red phase hangs;
- `test/run-all.sh` (once UF-1 has landed);
- lint: the ratchet during step 0, zero findings after UF-22;
- `uv run basedpyright src`;
- for tier-1 tasks, the commit-message grep.

**At checkpoints:**

- the full loop is green;
- you review the work;
- the module's `X-0` amendments are signed off at its first checkpoint;
- the Python 3.10 lane (G11) runs at the SS, CP and TP ends and at the end of the plan;
- at module ends: the tag, the promote gate, and optionally a USER GATE to push and dispatch CI for macOS and Windows.

## Parallelism

This section is derived from each task's Dependencies line. Work that runs in parallel goes in separate worktrees branched from `kate-impl`.

- **Step 0:**
  - UF-1 and UF-2 run alongside UF-3.
  - The tier-1 tasks UF-6…15 do not depend on the harness and are independent of each other. They can start after UF-1. They touch separate parts of the code, except that UF-9 and UF-14 both append to `util.py`, so expect a small merge.
  - UF-16 → 19 run in order after tier 1. UF-21 and UF-22 come last.
- **Step 1:**
  - SS runs in order (SS-1 → … → SS-11).
  - LG after SS-8b.
  - CP-1…13 strictly in order. CP-11 can move earlier.
  - After checkpoint C, CP-14…20 can run in parallel.
- **TOML presets:** TP-0…TP-5 and TP-8 need only server-spec, so they can run alongside steps 1–4. TP-7 needs CK-3b. TP-6 needs PR-8/9 and DF-2/11.
- **Strictly sequential:**
  - the RA pipeline RA-1…6;
  - the CI death core CI-1…3;
  - PR-1 → PR-2 → PR-9 (same file);
  - DF-1 → DF-2 → DF-11;
  - DF-3 → DF-3b → DF-4 → DF-5;
  - DF-12 → 13 → 14.
- **Docs:** ED-0…7 can run any time after UF-1.

## Decisions taken in revision (beyond the specs)

These resolve the spec ambiguities. Any that change spec text are applied in that module's `X-0` task and need your sign-off there.

- **UF:**
  - `--crash-on` writes `{"exit":3}` before exiting.
  - U11(b) uses a `./s1` wrapper.
  - UF-11 uses the `s2` overlay key.
  - UF-16 already drops `wait_closed`.
- **SS/LG:**
  - `ServerCrashed(label, returncode: int | None)`; `main` alone prints the fatal line.
  - The launch-failure and not-executable cases are tested.
  - `create_stdout_writer(proto=None)`.
  - Attribution counts the servers that remain after optional ones are dropped.
  - The SIGTERM handler lives in a wrapper in `main`.
  - Label rule 6 also changes the diagnostic `source` fallback and stream tokens. This is listed in SS-0 for sign-off.
- **CP:**
  - Per-request state is created at dispatch, in a new task CP-5a.
  - **`initialize` stays under the 30 s deadline, as approved.** At expiry it gets `-32803`. This is tested by the new scenario `initialize-never-answered`. (My earlier "exempt" default was wrong.)
  - The backstop is armed on both `request_server` and `request_client`.
  - Cancels for requests still in flight after `shutdown` are still handled.
  - A response with `id:null` is logged and dropped.
  - CP-13 is split into two deterministic runs.
- **CK:**
  - `INIT_TIMEOUT` comes from check's own `--timeout-ms` timer.
  - The internal-error test uses a test logic class, not an env hook in product code.
  - CK-18 emits `routes: null` until PR-14 fills it.
- **RA:**
  - The `ready()` signature is fixed in CONVENTIONS (S6).
  - Prefilters are `MethodSpec` data.
  - `process_request` becomes async (RA-0).
  - The hover 3000 ms bound counts from the first arrival.
  - `Server.dead=False` is added in RA-2.
  - Multi-responder `itemDefaults` is core (RA-21); only the single-responder pass-through is [emacs].
- **CI:**
  - A late primary gets a WARN, and rass waits up to `REQUEST_TIMEOUT_S`, then sends `-32803` (S1/S3).
  - `drop-tardy-response` reads a Warning `showMessage` plus a `logMessage`, and gains a second `--drop-tardy` phase (S2).
  - `hung-server-fatal` stays on the primary.
  - New scenario `crash-notify` with exact texts.
- **PR:**
  - A route to a server that never launched gives EMPTY plus a debug log, not -32803.
  - The `codeActionKinds` filter applies only inside a `kinds` route.
  - `kinds` values are restricted to labels, `none` and `all`. The unknown-method warning scope is reconciled with the spec's `foo/bar` example. The `vue.routes()` example is removed. These three are in PR-0 for sign-off.
  - SC 10 is proven by a required toy scenario (PR-18).
- **DF:**
  - The per-document server set is computed lazily, which covers `didChange` without `didOpen`.
  - No wildcard-code rejection; the loophole is documented instead.
  - `ServerSpec.doc: DocConfig | None`.
  - The `stats()` row is extended in DF-0.
- **TP:**
  - `Preset.path` and `ServerSpec.origin` use `compare=False`.
  - `--logic-class` takes precedence over TOML, as it does over `.py`.
  - SC 9 is proven by a required toy scenario (TP-10).
- **ED:**
  - `preset=user` marker (ED-0).
  - The checker also verifies anchors and reference links.
  - The eglot bug draft is saved under `tasks/drafts/`; nothing is posted.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Intermediate commits breaking your live Kate setup | High | Worktree, plus promote gates after migrations (G5) |
| U1 exit path (UF-16/17) and CP exit chain (CP-8…13) | High | Small commits; `lifecycle-shutdown-exit` (4 modes) and `log-file-signal-flush` stay green at each step |
| CP-4 ordered dispatch; CP-5a/CP-6 deadline vs aggregation | High | Per-request state is a separate earlier commit; checkpoints A and B |
| RA-8 pipeline swap; RA-20a/b completion | High | Transitional rows; `merge-unit` pure tables |
| CI-2 death core races | High | Mark dead before the first `await`; no "Task exception was never retrieved" |
| UF-21/22 clean-up changing behaviour | Med | Mechanical fixes first; full loop green; type fixes by hand in a separate commit |
| DF-3/3b per-method `did*` and DF-12 choke point | Med | Re-run `textdocumentsync-*` and RA restoration scenarios at each step |
| Flaky timing | Med | 3× gap, scaled sleeps, one bound per test (G8) |
| macOS/Windows/3.10 unverified until CI runs | Med | 3.10 lane locally (G11); CI dispatch is a USER GATE at module ends |
| PR #67 fetch, real-server scenarios | Low | Exit 77 when unavailable; real-server runs are USER GATEs |

## Open questions (need your input)

- **OQ-A. Committing the planning docs (UF-0).** May I commit `spec/` and `tasks/` to `kate-improvements` as one local docs commit (never pushed upstream), and add `.agents/`, `.claude/`, `.hermes/` and `skills-lock.json` to `.git/info/exclude`? The worktree needs this so tasks can see the specs. The alternative is to keep them untracked and reference them by absolute path, but then spec amendments are never versioned.
- **OQ-B. Sign off spec amendments S1–S7.** These are already applied in `spec/`, each marked "(amended 2026-12-05, Sn)":
  - **S1:** `initialize` keeps the deadline and gets `-32803`.
  - **S2:** the `drop-tardy-response` row is corrected to a Warning `showMessage` plus a `logMessage`, with a second `--drop-tardy` phase.
  - **S3:** the late-primary text is consistent everywhere.
  - **S4:** the `cancel-request` row says "in any order".
  - **S5:** `processId` is not [emacs].
  - **S6:** the CONVENTIONS `ready()` row uses RA §10's signature.
  - **S7:** the capability-map status line notes these amendments and that they await sign-off.
- **OQ-C. CI-0(b): `hung-server-fatal` stays a primary case.** This narrows a row you signed off: the scenario still changes, with the stall moving from s2 to s1 and rc staying 1. The hung-secondary case gets its own new scenario.
- **OQ-D. Step-0 deviations from the UF spec:**
  - harness H is split into three commits;
  - U1 and U2 are each split into two (U1 approved);
  - UF-9 uses `os._exit` handlers instead of `--record`, to stay independent of H;
  - UF-14 uses a scenario-local `--crash-after-init` and a `./s1` wrapper.

  These are recorded in UF-0's §H amendment. Is that OK?
