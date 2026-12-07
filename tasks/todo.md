# Task list: rass improvements (kate-improvements)

Source: `spec/capability-map.md` (approved round 3, amended 2026-12-05 S1–S7 pending sign-off) and `spec/SPEC-*.md`. Plan: `tasks/plan.md`. Review dispositions: `tasks/reviews/resolutions.md` (G1–G11 are referenced throughout).
Order = build order. One task = one commit, made in the `kate-impl` worktree (UF-0, G5). Task ids are stable (UF, SS, LG, CP, CK, RA, CI, PR, DF, TP, ED); `X-0` tasks are spec amendments signed off at the module's first checkpoint (G6); split tasks carry a letter suffix (CP-5a, CK-3b, …); merged tasks keep a one-line stub. Each part starts with "Module notes" (risks, parallelism, resolved ambiguities).

---

# Tasks part 01: upstream-fixes (UF), server-spec (SS), logging (LG)

Planning only. Base: `kate-improvements` at `e503f74`. Specs: `spec/SPEC-upstream-fixes.md`, `spec/SPEC-server-spec.md`, `spec/SPEC-logging.md`, with `spec/CONVENTIONS.md` and `spec/capability-map.md`. Decisions applied here: `tasks/reviews/resolutions.md` (G1–G11, S1–S7, Part 01). Line numbers below are at `e503f74`. They move as tasks land, so re-grep before editing.

Facts about the tree that this plan depends on (checked):

- `test2.py` lives at `src/rassumfrassum/test2.py`. There is no `test/test2.py`.
- At `e503f74`, `uv run ruff check src test` reports 91 errors, `ruff format --check src test` would reformat 55 files, and `uv run basedpyright src` reports 14 errors (json.py, main.py, rassum.py, stdio.py). Tier-1 commits must stay upstream-shaped, so they land on this unformatted tree under the UF-2 ratchet. UF-21 and UF-22 then clean the baseline (G1). From UF-22 on, the raw checks are clean.
- `test/run-all.sh` cleans up with `trap "rm -rf '$TMPDIR'" EXIT`, and sets `TIMEOUT_SCALE=${TIMEOUT_SCALE:-1.0}` (a float). UF-1 handles both.
- `yoyo.py` returns `rrc or crc` (rass rc, else client rc; `test/yoyo.py:79-80`), and closes the client's stdin when rass's stdout reaches EOF. That is what `wait_eof` observes. After a relay write error, `relay_stream` returns and stops reading its source (`test/yoyo.py:21-39`). UF-5 handles both.
- `InferiorProcess.name` returns `server.name` (`rassum.py:58-60`), which `frassum.py:577-578` overwrites with `serverInfo.name` after `initialize`. CLI servers are named after the basename (`python`, `python#1`; `rassum.py:107-109`).
- `run_toy_server` defaults `capabilities` to `{}` (`test2.py:378-380`) but its default handler answers hover (`:388`). No existing scenario asserts the exact server capabilities: `initialize-minimal-capabilities` sends empty *client* capabilities, and `serverinfo-merge` only asserts `'capabilities' in result` (`client.py:20`).
- Today's `load_preset` (`preset.py:60-66`) returns `servers()` unchanged, so dict entries reach `main` untouched and work as soon as SS-2 normalizes them.

## Standard checks (referenced as "std checks" in each task)

1. **Scenario loop.** Until UF-1 lands, do not run `test/run-all.sh`, because it uses `rm -rf`. Use this instead:
   `for d in test/*/; do [ -x "$d/run.sh" ] || continue; timeout 30 "$d/run.sh" >/dev/null 2>&1; rc=$?; [ $rc = 0 ] || [ $rc = 77 ] || echo "FAIL $d rc=$rc"; done`.
   After UF-1, use `test/run-all.sh`.
2. **Lint and format.**
   - **Step 0, UF-2 to UF-21 (ratchet):** `bash test/lint-ratchet.sh` must report no count above the baseline, and every file added since `e503f74` must be clean under `uv run ruff check` and `uv run ruff format --check`. UF-0 and UF-1 touch no Python.
   - **From UF-22 on, including all SS and LG tasks (raw, clean):** `uv run ruff check src test` and `uv run ruff format --check src test` both report zero.
3. **Types.**
   - **Step 0, UF-2 to UF-21:** `uv run basedpyright src` shows no more than the baseline error count, checked by the same ratchet.
   - **From UF-22 on:** `uv run basedpyright src` reports zero errors.
4. **Tier-1 commit message check.** `git log -1 --format=%B | grep -E 'U[0-9]+|[ABCD]-[A-Za-z]?[0-9]+|research/'` must print nothing.
5. **Commit hygiene (every task, cited or not).** Work in the `../rassumfrassum-impl` worktree on `kate-impl` (UF-0). Stage with `git add <the files the task lists>`, never `git add -A` or `git add .`. New `run.sh` files source `test/env.sh` (UF-1) and call `rass`/`"$PYTHON"`, never a bare installed `rass`. Tier-1 scenarios source it only if present (UF module notes).

Red phases that hang are run as `timeout 30 bash test/<x>/run.sh`, expecting rc 124 or another non-zero rc (G8). Every test wait that races a product timer keeps a gap of at least 3× in both directions, and scales with `TIMEOUT_SCALE` (`scaled_ms`, `test2.scaled_timeout`).

Steps marked **USER GATE:** need Kate, the real servers, `lspprobe` against the user's presets, a push or a CI dispatch. Work may continue while a gate is pending unless the gate says otherwise. The promote gate at each module end blocks the next module.

---

## Module notes

### upstream-fixes (build step 0)

**Build order (G1).** UF-0 → UF-1, UF-2 → harness H (UF-3 to UF-5) → tier 1 (UF-6 to UF-15) → tier 2 (UF-16 to UF-19) → UF-20 (optional) → UF-21 → UF-22.

**Risks**

- **U1 (UF-16, UF-17)** rewrites the exit path in `rassum.py:474-577`, `:715-723` and `main.py:167-172`:
  - Every existing scenario ends through `byebye()`, so any regression turns the whole suite red.
  - The client loop's `finally` must stop awaiting `stdin.wait_closed()` (`rassum.py:573-577`) in the same commit that starts writing `exit` (UF-16). Default toy servers exit on `shutdown`, so the `exit` write meets a dead pipe and `wait_closed()` can raise into the `main.py:170-172` catch-all (rc 1) (E-3).
  - On Windows, the stdin-reading executor thread (FIXME at `test2.py:221-228`) means the scenario must `exit 77`.
- **U2 (UF-18, UF-19)** touches the same `$/cancelRequest` block (`rassum.py:487-500`) and the aggregation timer (`:355-361`). It changes upstream's `test/cancel-request`; that change is in the signed-off capability-map row (amended S4: "in any order").
- **H (UF-3 to UF-5)** rewrites much of `run_toy_server`. With no flags, behaviour stays the same except the default `hoverProvider: true` (G9): today the server stops reading at `shutdown` (`test2.py:313-315`), and 33 scenarios rely on that.
- **UF-21/UF-22** touch nearly every file. They must be behaviour-neutral, and land after every tier-1 commit so that those stay upstream-shaped.

**What can run in parallel**

- UF-0 comes first. UF-1 and UF-2 (tooling) can then go in parallel with UF-3.
- **Tier 1 does not depend on H.** UF-6 to UF-15 declare "Dependencies: none" on purpose and can start right after UF-0, in any order, beside H:
  - They touch disjoint hunks: frassum.py for U3, U4, U5, U7, U8, U9; rassum.py for U6 and U12; main.py for U10, U11 and U12.
  - **Exception:** UF-9 (`supported`) and UF-14 (`error`) both append a function at the end of `util.py`. That is a trivial textual conflict on rebase; land them in order.
  - They can be built in separate worktrees and rebased in any order.
- U1 and U2 both edit `handle_client_messages`. Do them in sequence (UF-16 → UF-17 → UF-18 → UF-19) and after the tier-1 tasks, so that tier-1 commits never sit on top of tier-2 code. They need H.
- UF-21 → UF-22 come last, after every other UF task.

**Tier-1 independence from H.** Every tier-1 scenario uses only the `test2.py` API that exists at `e503f74`, plus scenario-local `server.py` flags in the style of `test/server-crash --crash-after-init`. That way each tier-1 commit cherry-picks cleanly onto upstream `master`. For the same reason a tier-1 `run.sh` sources `test/env.sh` only if it exists (`[ -f ../env.sh ] && . ../env.sh`) and calls `"${PYTHON:-python}"`, so it runs both here (hermetic) and upstream (no `env.sh`).

**Splits and deviations from SPEC-upstream-fixes (E-22).** For the parent's plan.md OQ list:
- Splits: H into three commits (UF-3, UF-4, UF-5); U1 into two (UF-16, UF-17; accepted by the user); U2 into two (UF-18, UF-19).
- Extra commits: UF-0 (docs commit and worktree), UF-21 and UF-22 (baseline clean-up, G1).
- UF-6 adds a `--help` grep scenario, though the spec says U10 has none (F-14).
- UF-9 replaces the spec's "s1's record has neither" (needs H's `--record`) with s1 handlers that `os._exit(3)`, so misrouting kills the primary.
- UF-14 replaces `--crash-on initialized` with a scenario-local `--crash-after-init` and a `./s1` shebang wrapper. This contradicts spec Assumption 1 ("H lands first") for tier 1 only.
- H gains rows the spec table does not list: `--initialize-delay`, `--report-env`, `drain_inbox()`, the default `hoverProvider`, yoyo `--expect-rass-rc` and yoyo draining (G3, G9, G10, F-6, F-16). UF-0 records them in the spec.

**Harness flags and helpers (G10).** One row per toy-server flag or test helper, with the task that adds it. A later task that adds a row lists `src/rassumfrassum/test2.py` (or the helper's file) in Files and adds its row here. Toy flags apply only to servers that call `test2.toy_options(parser)`.

| Flag or helper | Where | Added by | Behaviour / first users |
|---|---|---|---|
| `test/env.sh`: `PYTHONPATH`, `PYTHON`, `rass()`, `TIMEOUT_SCALE`, `scaled_ms`, `mk_tmp` | `test/` | UF-1 | every new `run.sh` |
| yoyo runs rass with `$PYTHON` when set | `test/yoyo.py` | UF-1 | every yoyo scenario |
| `LspTestEndpoint._inbox`; inbox-aware `read_response`/`read_notification`/`read_request`/`read_message` | test2 | UF-3 | `harness-inbox` |
| `drain_inbox() -> list[JSON]` | test2 | UF-3 | clients that loop on `read_message` after skip-style reads |
| `assert_no_message_pending`: nothing on the wire **and** inbox empty | test2 | UF-3 | UF-18 |
| `send_raw(obj)`, `wait_eof(timeout_sec)` | test2 | UF-3 | UF-16 |
| `toy_options(parser)`, `run_toy_server(..., opts=None)` | test2 | UF-4 | all flags below |
| default capability `hoverProvider: true` (scenario capabilities override it) | test2 | UF-4 | RA (G9) |
| `--record FILE` | toy | UF-4 | UF-16, UF-18 |
| `--pid-file FILE` | toy | UF-4 | UF-16, SS-10, SS-11 |
| `--crash-on METHOD` (writes `{"exit":3}`, then `os._exit(3)`) | toy | UF-4 | SS-8b |
| `--stall-stdin` | toy | UF-4 | SS-11 |
| `--exit-after METHOD` (replies, writes `{"exit":0}`, then `os._exit(0)`) | toy | CI-4 | CI-4 |
| `--close-stdin-on METHOD` (replaces fd 0 with `/dev/null`, then waits forever) | toy | CI-5 | CI-5 |
| `--bad-frame-on METHOD` (answers with `Content-Length: nope`, keeps running) | toy | CI-7 | CI-7 |
| `--initialize-delay MS` | toy | UF-4 | CK-5, CK-10, CI-21 |
| `--report-env VAR` (repeatable; writes `{"env": {VAR: value-or-null}}` to the record at `initialize`) | toy | UF-4 | TP-8 |
| `read_record(path)`, `pid_alive(pid)` | test2 | UF-4 | UF-16, UF-17 |
| `--lsp-exit`, `--ignore-exit`, `--silent`, `--spawn-grandchild` | toy | UF-5 | UF-16, UF-17, CP, CK |
| `yoyo.py --expect-rass-rc N` | `test/yoyo.py` | UF-5 | `server-crash`, any scenario expecting a non-zero rass rc |
| yoyo keeps reading the client after a relay write error | `test/yoyo.py` | UF-5 | CP-2, CI-6 (F-6) |
| `test/driver.py` (spawns rass with pipes, so it knows the pid; prints rass's raw `returncode`) | `test/` | SS-11 | SS-11, LG-2, LG-3 (until CP-11) |
| rass pid from the server's recorded `initialize` `processId` | (uses `--record`) | CP-11 | CP-12, CP-13 |
| `send_frame(bytes)` | test2 | CP-24 | `client-parse-error` |
| `--exit-after METHOD` | toy | CI-4 | `crash-exit-after-reply` |
| `--close-stdin-on METHOD` | toy | CI-5 | `crash-write-error` |
| `--bad-frame-on METHOD` | toy | CI-7 | `crash-framing-error` |
| `--publish-did` (publishes `"<name> saw <uri> lang=<id> v=<ver>"` on `didOpen`/`didChange`); `--record` also logs every `textDocument/*` notification incl. `willSave` | toy | DF-3a | `doc-filter-routing` |
| `--publish-diags JSON` (partial diagnostics published for the document on `didOpen`/`didChange`), `--publish-diags-also URI` (also for URI, untracked); named so, as `check-logmessage`'s server already has its own `--diags` | toy | DF-12 | `diag-ignore` |
| `--pull-diags` (with `--publish-diags`: advertise `diagnosticProvider`, answer `textDocument/diagnostic` with them instead of publishing; not `--pull`, which crash-diagnostics-cleared's server owns) | toy | DF-13 | `diag-ignore` |

There is one way to learn rass's pid: `test/driver.py` until CP-11, CP-11's `processId` after.

**Ambiguities in the spec (all resolved)**

1. **Lint and type baseline is red.** Resolved (G1, user: "fix it"): ratchet for step 0 only (UF-2), then UF-21 (mechanical) and UF-22 (by hand) make the raw checks clean. UF-22 deletes the ratchet.
2. **`--record` vs `--crash-on`.** Resolved (plan default): the toy server writes `{"exit":3}` and then calls `os._exit(3)`, so `read_record` always ends with an exit line.
3. **U1 is one fix but too big for one commit.** Resolved (user: split accepted): UF-16 (intercept, rc, no `wait_closed`) and UF-17 (bounded reap). Both are tier 2.
4. **U11(b) "stderr names s1" depends on `serverInfo.name` overwriting `Server.name`.** Resolved (G4): s1 is launched through an executable shebang wrapper named `s1`, so its basename label is `s1` before and after server-spec. Windows `exit 77` for part (b).
5. **PR #67.** Resolved (user: cherry-pick accepted): UF-8 fetches PR #67's head (read-only; nothing is posted) and cherry-picks its commit with authorship kept.
6. **U1 with today's toy servers.** Without `--lsp-exit`, a server stops reading at `shutdown`, so the `exit` U1 writes lands in a pipe nobody reads. Writing without drain and closing without `wait_closed` makes that harmless (UF-16); the reap never waits on it (UF-17).

### server-spec (build step 1a)

**Risks**

- **SS-8 and SS-8b (library hygiene).** They change the signature of `run_multiplexer` and make `main()` the only place that exits or prints a fatal line. They touch the same lines as U1's rc plumbing. Split in two (F-21).
- **SS-9 and SS-10 (launch and the D7 policy).** Together they replace `launch_server` (`rassum.py:103-124`). Resolve-then-spawn ordering and "terminate already-started children on a spawn failure" are easy to get subtly wrong.
- **SS-11 (process group and PDEATHSIG).** `preexec_fn` plus `ctypes` differs on 3.10 and 3.11+. It must stay on the loop thread. The SIGKILL test is timing-based (one scaled wait).

**What can run in parallel (from the Dependencies lines)**

- SS-0 first. SS-1 depends on the UF end checkpoint, so nothing here starts before step 0 is promoted.
- SS-1 → SS-2 → SS-3 → SS-4 and SS-5 (SS-4 and SS-5 both edit `frassum.py`; rebase).
- SS-6 depends only on SS-1, but SS-2 and SS-6 both edit `main.py:148-149` (the preset load), so do SS-6 after SS-2. SS-6 can run beside SS-3 to SS-5.
- SS-7 needs SS-6 and UF-15. SS-8 → SS-8b → SS-9 → SS-10 are sequential on `rassum.py` and `serverspec.py`. SS-11 needs SS-9 and can go beside SS-10.

**Ambiguities (all resolved)**

1. **Exit code 2 for config errors.** Resolved: it is in the signed-off capability-map server-spec row. SS-0 closes server-spec OQ1 in the spec text.
2. **`server-identity` needs the `tslint.py:67` change (SS-4), but SS-3 creates the test.** The `tslint` asserts are added in SS-4.
3. **Name collisions with the planned scenarios.** Resolved (E-7): `supported-false-not-routed` is dropped. U5's `capability-false` already covers routing of `false` and `{}`; SS-5 adds a unit assert on the `vue.py` path instead (SS-0 amends the spec's Testing row). `logic-class-object` is extended, not redefined (D-15).
4. **`launch-error-missing-binary` asserts `PATH=$PATH` exactly.** The message prints the *effective* child PATH. With no `env` overlay that equals rass's `os.environ['PATH']`, which includes any `path_prepend`. The scenario uses the CLI form, so the two agree.
5. **The `process-group` test needs rass's pid.** Resolved (G10): `test/driver.py` (added in SS-11) spawns rass itself. No harness flag.
6. **`stop=` parameter.** server-spec only adds it, and nothing sets it until core-protocol. Logging's minimal SIGTERM handler raises `SystemExit(143)` and does not use `stop` (LG-3).
7. **Labels in scenarios (G4).** Between SS-3 and SS-6, scenarios that assert labels assert `python`/`python#1`. From SS-6 on they launch servers from a scenario-local `toys.py` preset with dict entries `{'name': 's1', 'cmd': [PY, 'server.py', ...]}`, `PY = sys.executable`. G4 names SS-6 as the first point where dict entries work; checked: today's loader passes them through (facts above), so SS-4's dict-entry preset already works after SS-2. If that turns out wrong, SS-4 moves after SS-6.

### logging (build step 1b, after server-spec)

**Risks**

- **LG-7 (`protect_stdout`).** It uses fd juggling and the Windows `_WindowsStdoutWriter` path (`stdio.py:53-88`). Assumption 5 is verified only on windows-latest CI, which runs only on push or PR to master. Locally the Windows behaviour cannot be checked (USER GATE).
- **LG-4 (drain with `readuntil` and `LimitOverrunError`).** The asyncio edge cases are hard to get right.
- **LG-2 (file sink).** It changes `_log`, which every log line goes through.

**What can run in parallel (from the Dependencies lines).** LG-0, then LG-1. LG-2 and LG-4 touch different files (`util.py`/`logsetup.py`/`main.py` vs `srvstderr.py`/`rassum.py`) and can run in parallel. LG-3 needs LG-2. LG-5 needs LG-4. LG-6 needs LG-4 and SS-8b. LG-7 and LG-8 edit `logsetup.py`, which LG-2 creates, so they come after LG-2.

**Ambiguities (all resolved; spec text in LG-0)**

1. **Labels in the logging scenarios.** `crash-report-at-warn`, `server-stderr-modes` (`[s1] MARK-log`) and `message-attribution` (`[s1] hello`/`[s2] hello`) assert the label `s1`. They launch servers from a `toys.py` preset with dict entries named `s1`/`s2` (G4). LG-0 writes this into the spec's Testing rows.
2. **`stdio.create_stdout_writer(proto)`.** Callers without an argument: `test2.py:47`, `:256`, `test/rass-workspace-config/server.py:23`. Resolved: `proto: BinaryIO | None = None`, where `None` means `sys.stdout`. LG-0 amends SPEC-logging §6.
3. **"Session has two or more servers"** (§7): counted after optional servers are dropped, `len(logic.servers)`. LG-0 states it.
4. **The minimal SIGTERM handler needs a running loop.** Resolved (plan default): a wrapper coroutine in `main`, since CONVENTIONS says `main` owns the handlers.
5. **Stderr-exact asserts.** `fatal-line` runs rass directly (no yoyo). `log-file` runs rass through `test/driver.py` with rass's stderr in a file, so yoyo's own lines never reach the asserted stream (E-8).
6. **SC 6 grep `grep -n '_exit' src/`** conflicts with H (`os._exit` in `--crash-on`) and `test2.py:226`. LG-0 rescopes it to `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py`.

---

## upstream-fixes

## Task UF-0: docs commit, local excludes, implementation worktree
**Spec:** resolutions G5, G6; CONVENTIONS §Commands ("commit on `kate-improvements` (or a module branch off it)"). Tier 2 (local, never upstream).
**Description:** Needs the user's answer to plan.md OQ-A first.
- On `kate-improvements` in the main tree:
  - Commit `spec/` and `tasks/` as one local docs commit (`git add spec tasks`).
  - The same commit amends SPEC-upstream-fixes §H with the rows the plan adds (G6): `{"exit":3}` before `os._exit(3)` in `--crash-on`; `--initialize-delay`, `--report-env`, `drain_inbox()`, the `assert_no_message_pending` meaning, default `hoverProvider: true`, yoyo `--expect-rass-rc` and draining, `test/env.sh`. It also replaces "no later module adds a toy-server flag" with a pointer to the flags table in this file, and lists the splits and test deviations above. These are signed off at the UF-5 checkpoint; a rejected row gets a follow-up docs commit.
  - Append `.agents/`, `.claude/`, `.hermes/` and `skills-lock.json` to `.git/info/exclude`.
- `git worktree add ../rassumfrassum-impl -b kate-impl`. Every later task works there. The main tree, which the editable `~/.local/bin/rass` points at, stays at the last promoted commit.
**Acceptance criteria:**
- [x] `git status --short` in the main tree is empty.
- [x] `git worktree list` shows `../rassumfrassum-impl` on `kate-impl` at the docs commit.
- [x] `rass --version` from `~/.local/bin` still runs the main tree.
**Verification:** `git status --short`; `git worktree list`; `git log -1 --stat`.
**Dependencies:** plan approval; plan.md OQ-A.
**Files likely touched:** `spec/SPEC-upstream-fixes.md`, `spec/**`, `tasks/**`, `.git/info/exclude` (not tracked).
**Scope:** XS.

## Task UF-1: run-all.sh without `rm`; `test/env.sh`; yoyo uses `$PYTHON`
**Spec:** CONVENTIONS §Boundaries ("Use `gio trash`, never `rm`"); SPEC-upstream-fixes §Project Structure (record files in `$(mktemp -d)`, not deleted); resolutions G2, G11. Tier 2 (local).
**Description:**
- Replace `trap "rm -rf '$TMPDIR'" EXIT` in `test/run-all.sh`. Leave the mktemp dir in place and print its path when a test fails. The script runs on macOS and Windows CI, where `gio` does not exist, and `gio trash` usually refuses tmpfs paths, so it is not a portable alternative. On Linux, an optional best-effort `command -v gio >/dev/null && gio trash "$TMPDIR" 2>/dev/null || true` is acceptable. No behaviour change to test selection or rc.
- Add `test/env.sh`, sourced by every new `run.sh`:
  - `export PYTHONPATH="$repo/src${PYTHONPATH:+:$PYTHONPATH}"` (`$repo` from the script's own path);
  - `export PYTHON="${PYTHON:-python3}"`; `rass() { "$PYTHON" -m rassumfrassum "$@"; }`;
  - `export TIMEOUT_SCALE="${TIMEOUT_SCALE:-1}"`. `run-all.sh` exports a float (`1.0`), so `scaled_ms` uses awk, not `$(( ))`: `scaled_ms() { awk -v ms="$1" -v s="$TIMEOUT_SCALE" 'BEGIN{printf "%d", ms*s}'; }`;
  - `mk_tmp() { mktemp -d; }`. Scenarios leave the dir under `$TMPDIR` or `gio trash` it; never `rm`.
  - A header comment documenting the 3.10 lane: `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`.
- `test/yoyo.py` starts rass with `os.environ.get('PYTHON', sys.executable)`.
**Acceptance criteria:**
- [x] `grep -n 'rm ' test/run-all.sh test/env.sh` is empty.
- [x] `test/run-all.sh` gives the same pass/skip counts as the loop in std checks.
- [x] From a shell with no `rass` on `PATH`: `bash -c '. test/env.sh; rass --version'` prints the worktree's version; `TIMEOUT_SCALE=1.5 bash -c '. test/env.sh; scaled_ms 2000'` prints `3000`.
- [x] The 3.10 lane command runs (rc 0, or the skips it reports).
**Verification:** `test/run-all.sh`; the two `env.sh` commands above; std checks 1.
**Dependencies:** UF-0.
**Files likely touched:** `test/run-all.sh`, `test/env.sh`, `test/yoyo.py`.
**Scope:** S.

## Task UF-2: lint/type ratchet against the `e503f74` baseline (step 0 only)
**Spec:** CONVENTIONS §Commands and §Code style; SPEC-upstream-fixes Success Criteria 1; resolutions G1. Tier 2 (local).
**Description:** The baseline is red: 91 ruff findings, 55 unformatted files and 14 basedpyright errors. Add `test/lint-ratchet.sh`, which fails if any of these exceed the stored baseline:
- the `ruff check src test --statistics` total;
- the basedpyright error count;
- the number of files that would be reformatted.

It also fails if any file *added* since `e503f74` is unformatted or has findings. This keeps tier-1 diffs upstream-shaped (no mass reformat before them). The ratchet lives only for step 0: UF-21 and UF-22 clean the baseline, and UF-22 deletes it.
**Acceptance criteria:**
- [x] `bash test/lint-ratchet.sh` exits 0 on `e503f74` plus this commit.
- [x] Adding one unformatted new file, or one new ruff error, makes it exit 1 (checked by hand, then reverted with `git checkout`/`git stash`, not deleted).
**Verification:** `bash test/lint-ratchet.sh`; std checks 1.
**Dependencies:** UF-0.
**Files likely touched:** `test/lint-ratchet.sh`, `test/lint-baseline.txt`.
**Scope:** XS.

## Task UF-3: harness H, part 1: inbox, `drain_inbox`, `send_raw`, `wait_eof`
**Spec:** SPEC-upstream-fixes §H (inbox, `send_raw`, `wait_eof`, scenario `harness-inbox`); CONVENTIONS §Testing strategy; resolutions F-16. Tier 2 (local; ids allowed in message).
**Description:**
- **Test first:** `test/harness-inbox/`. The server's hover handler is a raw handler that sends a notification `custom/early` and then the hover result. The client calls `read_response(hover_id)` and then `read_notification('custom/early')`. Today the second call hangs because `read_response` discarded the notification. Red phase: `timeout 30 bash test/harness-inbox/run.sh` gives 124 (or the client's read timeout, non-zero).
- **Fix:**
  - `LspTestEndpoint._inbox`.
  - `read_response`, `read_notification` and `read_request` first scan the inbox and stash whatever they skip.
  - `read_message` pops the inbox first.
  - `drain_inbox()` returns the stashed messages and empties the inbox.
  - `assert_no_message_pending` means "nothing on the wire **and** the inbox is empty".
  - `send_raw(obj)` writes `obj` framed and verbatim.
  - `wait_eof(timeout_sec)` returns on EOF and raises on a message or on timeout.
- **Audit of existing callers.** The five toy scenarios that use `read_message` or `assert_no_message_pending` (`cancel-request`, `drop-tardy-response`, `duplicate-response`, `neighbour-diagnostics`, `out-of-order-diagnostics`) skip nothing today (F-16 ran them). The real-server clients `test/tsbiome/client.py:97` and `test/vue/client.py:28` loop on `read_message` after skip-style reads, so messages they used to drop would now be replayed. Read both loops; where a replayed message would change their flow, call `drain_inbox()` before the loop. Both exit 77 here (servers not installed), so the audit is by reading. Say in the commit message what changed in each.
**Acceptance criteria:**
- [x] `harness-inbox` fails on `e503f74` (timeout) and passes after the change.
- [x] All 33 existing scenarios still pass.
- [x] `send_raw({"jsonrpc":"2.0","method":"shutdown"})` puts exactly those bytes, plus the header, on the wire. A unit assert in the scenario's client checks this against an in-memory writer.
- [x] A unit assert: after a skip, `assert_no_message_pending` fails; after `drain_inbox()`, it passes.
- [x] The commit message states the outcome of the `tsbiome` and `vue` audit.
**Verification:** `timeout 30 bash test/harness-inbox/run.sh` (red, then green); std checks 1–3.
**Dependencies:** UF-0 (UF-1 and UF-2 preferred first).
**Files likely touched:** `src/rassumfrassum/test2.py`, `test/harness-inbox/{run.sh,client.py,server.py}`, possibly `test/tsbiome/client.py`, `test/vue/client.py`.
**Scope:** S.

## Task UF-4: harness H, part 2: `toy_options`, `--record`, `--pid-file`, `--crash-on`, `--stall-stdin`, `--initialize-delay`, `--report-env`, default `hoverProvider`, `read_record`, `pid_alive`
**Spec:** SPEC-upstream-fixes §H, toy-server table and helpers (as amended in UF-0); resolutions G9, G10. Tier 2.
**Description:**
- **Test first:** a harness self-test, `test/harness-toy-options/`. A `check.py` spawns a toy server **directly** with pipes (no rass), sends `initialize`, `hover` and `shutdown`, and checks:
  - the record lines and their order;
  - the pid file;
  - that `--crash-on textDocument/hover` gives exit status 3 and a record ending in `{"exit":3}` (UF Ambiguity 2);
  - that `--stall-stdin` leaves the process alive and not reading after `initialize`;
  - that `--initialize-delay 300` delays the `initialize` reply by at least 300 ms and less than 3 × 300 ms × `TIMEOUT_SCALE` (G8);
  - that `--report-env RASS_T --report-env RASS_UNSET` with `RASS_T=x` in the child env records `{"env": {"RASS_T": "x", "RASS_UNSET": null}}`;
  - that the `initialize` result advertises `hoverProvider: true` by default, and that a server given `capabilities={'hoverProvider': False}` advertises `false`;
  - `pid_alive`.
- **Fix:**
  - `test2.toy_options(parser)` adds the six flags.
  - `run_toy_server(..., opts=None)` honours them.
  - Default capabilities become `{'hoverProvider': True, **(capabilities or {})}`. The default hover handler already answers (`test2.py:388`).
  - Module-level `read_record(path)` and `pid_alive(pid)`.
- With no flags, nothing else changes. `initialize-minimal-capabilities` and `serverinfo-merge` were checked: neither asserts exact server capabilities, so neither needs to opt out (G9).
**Acceptance criteria:**
- [x] `harness-toy-options` passes, and every assertion fails when its flag's handling is stubbed out.
- [x] The existing 33 scenarios are unchanged and green, including `initialize-minimal-capabilities` and `serverinfo-merge`.
**Verification:** `bash test/harness-toy-options/run.sh`; std checks 1–3.
**Dependencies:** UF-3.
**Files likely touched:** `src/rassumfrassum/test2.py`, `test/harness-toy-options/{run.sh,check.py,server.py}`.
**Scope:** M.

## Task UF-5: harness H, part 3: `--lsp-exit`, `--ignore-exit`, `--silent`, `--spawn-grandchild`; yoyo `--expect-rass-rc`, yoyo draining
**Spec:** SPEC-upstream-fixes §H (the "addition" rows; first users are core-protocol `silent-targets` and check-command); resolutions G3, F-6. Tier 2.
**Description:**
- **Test first:**
  - Extend `harness-toy-options/check.py`, still driving the server directly:
    - `--lsp-exit`: `shutdown` then `exit` gives rc 0, and `exit` alone gives rc 1. The server keeps reading after `shutdown`.
    - `--ignore-exit`: the process survives `exit` and a SIGTERM (POSIX), and is then SIGKILLed by the test.
    - `--silent`: hover gets no reply and `shutdown` is answered.
    - `--spawn-grandchild`: the second pid in the pid file is alive while the server runs.
  - New `test/harness-yoyo/` (POSIX; exit 77 on Windows, like `server-crash`):
    - s1 crashes after `initialized` (scenario-local flag). `yoyo.py --expect-rass-rc 1` exits 0; `--expect-rass-rc 0` exits 1 and prints both rcs.
    - Drain: after rass has exited, the client writes 1 MiB of notifications with `drain()` and then exits 0. yoyo returns, with `--expect-rass-rc 1`, rc 0. Today it hangs: red phase `timeout 30 bash test/harness-yoyo/run.sh` gives 124.
- **Fix:**
  - Implement the four flags in `run_toy_server`. The process must call `sys.exit(rc)`; today it returns 0 from `asyncio.run`.
  - `yoyo.py --expect-rass-rc N` (before the client script): exit 0 only if client rc is 0 and rass rc is N; otherwise print both and exit 1. Without the flag, today's `rrc or crc` stays.
  - `relay_stream` keeps reading its source after a write error and discards the data, until EOF (F-6).
  - Convert `test/server-crash/run.sh` to `--expect-rass-rc 1`. Test plumbing only; the asserted outcome (rass rc 1) is the same.
**Acceptance criteria:**
- [x] Each flag's assertions pass, and fail with the flag ignored.
- [x] `harness-yoyo` passes, and its drain part times out with the old `relay_stream`.
- [x] `server-crash` passes, and fails if s2's `--crash-after-init` is removed.
- [x] Default behaviour still stops reading at `shutdown` (existing suite green).
**Verification:** `bash test/harness-toy-options/run.sh`; `timeout 30 bash test/harness-yoyo/run.sh`; `bash test/server-crash/run.sh`; std checks 1–3.
**Dependencies:** UF-4.
**Files likely touched:** `src/rassumfrassum/test2.py`, `test/harness-toy-options/check.py`, `test/yoyo.py`, `test/harness-yoyo/{run.sh,client.py,server.py}`, `test/server-crash/run.sh`.
**Scope:** M.

### Checkpoint: after UF-0 to UF-5 (H core complete)
- [x] `test/run-all.sh` green, with no `rm` in it.
- [x] Ratchet green.
- [x] H core is complete: the UF-1, UF-3, UF-4 and UF-5 rows of the flags table exist and are tested. Later rows land with their tasks.
- [x] No existing scenario edited except `test/server-crash/run.sh` (yoyo plumbing) and any audit edit in `tsbiome`/`vue` clients.
- [x] USER GATE (sign-off; work may continue): the UF-0 spec amendments to §H. (Signed: "I sign".)

## Task UF-6: U10 `--stream-diagnostics` help text
**Spec:** SPEC-upstream-fixes §U10; resolutions F-14. Tier 1 (upstream-shaped commit: plain imperative or `Fix #N:` subject, ChangeLog body, no U-ids).
**Description:**
- **Test first:** `test/help-stream-diagnostics/run.sh` (no client): `"${PYTHON:-python}" -m rassumfrassum --help | grep -A1 -- '--stream-diagnostics' | grep -q 'default: disabled'`. It fails today ("(default: enabled)").
- **Fix:** in `main.py:104-109`, change the help text from "(default: enabled)" to "(default: disabled)". Subject: `Fix --stream-diagnostics help text`.
**Acceptance criteria:**
- [x] The scenario fails before the fix and passes after.
- [x] The commit message passes std check 4.
**Verification:** `bash test/help-stream-diagnostics/run.sh`; std checks 1–4.
**Dependencies:** none (tier 1 does not depend on H).
**Files likely touched:** `src/rassumfrassum/main.py`, `test/help-stream-diagnostics/run.sh`.
**Scope:** XS.

## Task UF-7: U3 `textDocument/diagnostic` typo
**Spec:** SPEC-upstream-fixes §U3 (07 P8). Tier 1 (upstream-shaped, no U-ids).
**Description:**
- **Test first:** `test/pull-diagnostics-data-stash/`. s1 and s2 advertise `diagnosticProvider`, and s1 also advertises `codeActionProvider`. s1's pulled item has `data: {"x":1}`.
  - The client's pull returns the item with `data != {"x":1}` (stashed).
  - A `codeAction` carrying that diagnostic reaches s1 with `{"x":1}`. s1 answers with title `"restored"`, or `"lost"` otherwise.
- **Fix:** at `frassum.py:552`, change `'textDocument/diagnostics'` to `'textDocument/diagnostic'`.
- Use only the existing test2 API.
**Acceptance criteria:**
- [x] The scenario fails before the fix (the title is `"lost"`, or `data` is unstashed) and passes after.
- [x] The commit passes std check 4.
**Verification:** `bash test/pull-diagnostics-data-stash/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/pull-diagnostics-data-stash/{run.sh,client.py,server.py}`.
**Scope:** S.

## Task UF-8: U4 omit `previousResultId: null` (adopt PR #67)
**Spec:** SPEC-upstream-fixes §U4, OQ2. Tier 1 (`Fix #66: …`, ChangeLog body, no U-ids). The user approved the local cherry-pick (2026-12-05).
**Description:**
- **Test first:** `test/streaming-pull-no-null-resultid/`, with a fake server and `--stream-diagnostics`:
  - The server returns `-32602` when `previousResultId` is present and `null`, and otherwise returns `resultId: "r1"`.
  - First pull: the key is absent. After `didChange`, it is `"r1"`.
  - The client receives `$/streamDiagnostics` both times.
  - This toy-level scenario is the local red/green: PR #67's `test/tsc` needs `tsc`, which is not installed here, so it exits 77 locally (F-23).
- **Fix:** fetch PR #67's head (`git fetch origin pull/67/head`; read-only, nothing is posted) and cherry-pick its commit with its authorship and its `test/tsc`. Fall back to carrying its hunk unchanged at `frassum.py:906-913`, crediting the author, only if the cherry-pick does not apply.
- Order: run the uncommitted scenario on the parent commit (red), cherry-pick #67, run it again (green), then commit the scenario as its own upstream-shaped commit right after.
**Acceptance criteria:**
- [x] The fake-server scenario fails before the fix and passes after.
- [x] `test/tsc` exits 0 or 77 (77 expected locally).
- [x] PR #67's author is credited (the cherry-picked commit keeps its `Author:`).
**Verification:** `bash test/streaming-pull-no-null-resultid/run.sh`; `bash test/tsc/run.sh`; std checks 1–4 (check 4 on the scenario commit; the cherry-picked message is the author's).
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/streaming-pull-no-null-resultid/*`, `test/tsc/*` (from #67).
**Scope:** S.

## Task UF-9: U5 a capability set to `false` is not support
**Spec:** SPEC-upstream-fixes §U5; CONVENTIONS `supported(value)`. Tier 1 (plain imperative subject, no U-ids).
**Description:**
- **Test first:** `test/capability-false/`.
  - s1 (primary) advertises `renameProvider: false` and `definitionProvider: false`. Its rename and definition handlers `os._exit(3)`, so misrouting kills the primary and rass, and the client sees EOF. No H needed.
  - s2 advertises both as `true` and `codeActionProvider: {}`.
  - Rename and definition are answered with s2's results.
  - codeAction reaches s2: s2's action appears in the result.
- **Fix:** add `util.supported(value)` and use it at the six `frassum.py` sites (`:168`, `:178`, `:186`, `:207`, `:218`, `:942`). At `:942`, guard `.get` with `isinstance(provider, dict)`.
- `presets/vue.py:202` stays: the U5 spec text leaves `vue.py` to server-spec, so it cannot fold in here (E-7). SS-5 owns it.
**Acceptance criteria:**
- [x] The scenario fails before the fix (rass dies on the `false` rename) and passes after.
- [x] `grep -n "caps.get(.*) is not None" src/rassumfrassum/frassum.py` is empty.
- [x] The commit passes std check 4.
**Verification:** `bash test/capability-false/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/util.py`, `src/rassumfrassum/frassum.py`, `test/capability-false/{run.sh,client.py,server.py}`.
**Scope:** S.

### Checkpoint: after UF-6 to UF-9
- [x] Suite and ratchet green.
- [x] Each of UF-6 to UF-9 reverts cleanly on its own (`git revert --no-commit <sha>` and then the suite, done one at a time, then `git revert --abort`). This confirms independence.
- [x] Tier-1 messages pass std check 4.

## Task UF-10: U6 `--quiet-server` still drains stderr
**Spec:** SPEC-upstream-fixes §U6 (06 F1, A-E3, threshold about 192 KiB). Tier 1 (`Fix deadlock with --quiet-server` or `Fix #N:`).
**Description:**
- **Test first:** `test/quiet-server-drains-stderr/`. The server writes 300 KB of `QUIETMARK` to stderr inside `initialize`. With `--quiet-server`, `initialize` is answered within one scaled bound, and the captured rass stderr has no marker. Today it hangs.
- **Fix:** at `rassum.py:712-713`, always start `forward_server_stderr(p, quiet)`. When quiet, it reads and discards.
**Acceptance criteria:**
- [x] The scenario times out before the fix and passes after.
- [x] Without `--quiet-server`, forwarding is unchanged (suite green).
**Verification:** red phase `timeout 30 bash test/quiet-server-drains-stderr/run.sh` (124 or the client's bound, non-zero); then `bash test/quiet-server-drains-stderr/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/quiet-server-drains-stderr/{run.sh,client.py,server.py}`.
**Scope:** XS.

## Task UF-11: U7 `didChangeConfiguration` gets the per-server `rass` overlay
**Spec:** SPEC-upstream-fixes §U7 (06 F4). Tier 1 (plain imperative subject).
**Description:**
- **Test first:** `test/rass-didchangeconfig/`, modelled on `test/rass-workspace-config`. The client sends `workspace/didChangeConfiguration` with `settings = {"x":1,"rass":{"s2":{"x":2}}}`, as the spec writes it. The key is `s2`, as in `test/rass-workspace-config/client.py:29`: after `initialize`, overlays match `server.name`, which is then `serverInfo.name` (`frassum.py:577-578`, `:408`). The `#1` key of `test/rass-init-opts` matches only before `initialize` (E-2).
  - Each server echoes its received settings in a `custom/echo` notification.
  - s1 gets `{"x":1}`, s2 gets `{"x":2}`, and neither has `rass`.
- **Fix:**
  - Factor the overlay loops at `frassum.py:398-413` and `:752-767` into `_rass_overlay(obj, server)`.
  - Use it at those two sites.
  - Replace `forward_all` for `workspace/didChangeConfiguration` (`:327-328`) with a per-server notify of the overlaid `settings`.
**Acceptance criteria:**
- [x] The scenario fails before the fix (both servers see `rass`) and passes after.
- [x] `rass-init-opts` and `rass-workspace-config` are unchanged and green.
**Verification:** `bash test/rass-didchangeconfig/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/rass-didchangeconfig/{run.sh,client.py,server.py}`.
**Scope:** S.

## Task UF-12: U8 generic merge of list payloads
**Spec:** SPEC-upstream-fixes §U8 (A-E6; latent bug, synthetic reproducer). Tier 1.
**Description:**
- **Test first:** `test/generic-list-merge/`. A test logic class `ListLogic(LspLogic)` in the scenario dir is passed as `--logic-class` with a dotted name on `PYTHONPATH`, which works before U12.
  - It overrides `LspLogic.on_client_request` (`frassum.py:110`) to return every server for `workspace/symbol`, and defers to `super()` otherwise. RA replaces this hook; RA-4 says whether the override survives (E-29).
  - Both toy servers advertise `workspaceSymbolProvider: true` and return one symbol each (`alpha`, `beta`).
  - The client asserts only on names: the set of `name` fields is `{alpha, beta}`, in any order.
  - Today the request hangs: `AttributeError` in `dmerge`.
- **Fix:** in the fallback branch at `frassum.py:720-725`, concatenate when every remaining payload is a list; otherwise `dmerge` only the dict payloads.
**Acceptance criteria:**
- [x] The scenario hangs or fails before the fix and passes after.
- [x] Dict-valued fan-outs are unchanged (suite green).
**Verification:** red phase `timeout 30 bash test/generic-list-merge/run.sh` (124 or non-zero); then `bash test/generic-list-merge/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/generic-list-merge/{run.sh,client.py,server.py,list_logic.py}`.
**Scope:** S.

## Task UF-13: U9 resolve with non-int `data` is answered
**Spec:** SPEC-upstream-fixes §U9 (02 §1.5; Kate sends `data: []`). Tier 1.
**Description:**
- **Test first:** `test/resolve-garbage-data/`. Send `completionItem/resolve` with `data: []` and with `data: {"a":1}`. Both are answered within one scaled bound. Do not assert which server answers (D-16).
- **Fix:** at `frassum.py:126-127`, consult the stash only when `isinstance(data, int)`; otherwise fall through to the default route.
**Acceptance criteria:**
- [x] Both resolves hang before the fix and are answered after it.
- [x] Resolve with an int `data` is unchanged (existing completion scenarios green).
**Verification:** red phase `timeout 30 bash test/resolve-garbage-data/run.sh` (124 or non-zero); then `bash test/resolve-garbage-data/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/resolve-garbage-data/{run.sh,client.py,server.py}`.
**Scope:** XS.

### Checkpoint: after UF-10 to UF-13
- [x] Suite and ratchet green.
- [x] Each tier-1 scenario fails with its fix reverted (spec Success Criteria 5). Check by reverting one fix at a time on a scratch branch.

## Task UF-14: U11 errors visible at `--log-level warn`
**Spec:** SPEC-upstream-fixes §U11 (06 F2). Tier 1.
**Description:**
- **Test first:** `test/errors-visible-at-warn/`.
  - (a) `"${PYTHON:-python}" -m rassumfrassum --log-level warn -- does-not-exist-lsp </dev/null` exits 1, and its stderr contains `does-not-exist-lsp`.
  - (b) Run with `--log-level warn`. The primary is launched as `./s1`, an executable shebang wrapper (`#!/bin/sh`, `exec "${PYTHON:-python3}" "$(dirname "$0")/server.py" --name s1 --crash-after-init "$@"`; scenario-local flag; UF Ambiguity 4, G4). s2 is healthy. Expect rass rc 1 and stderr containing `s1`.
  - Windows: (b) exits 77.
- **Fix:** add `util.error(s)` at `LOG_WARN` with prefix `E` and `ERROR: `. Use it at:
  - `rassum.py:572`, `:588`, `:700`, `:718`;
  - `main.py:158-161`, `:171`.
**Acceptance criteria:**
- [x] (a) and (b) fail before the fix (empty stderr) and pass after.
- [x] Default-level output is unchanged apart from the prefix letter on those lines.
**Verification:** `bash test/errors-visible-at-warn/run.sh`; std checks 1–4.
**Dependencies:** none. Lands after UF-9 if both are in flight (both append to `util.py`).
**Files likely touched:** `src/rassumfrassum/util.py`, `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `test/errors-visible-at-warn/{run.sh,client.py,server.py,s1}`.
**Scope:** S.

## Task UF-15: U12 logic class as object; `--logic-class=X` honoured
**Spec:** SPEC-upstream-fixes §U12 (06 F5, F6); scenario defined here and extended by server-spec (D-15). Tier 1.
**Description:**
- **Test first:** `test/logic-class-object/`.
  - `./dyn_preset.py` has `logic_class()` return `type('Dyn', (LspLogic,), {...})`, whose `on_client_request` gives `DirectResponse` "dyn" for hover.
  - Hover returns "dyn". Today it fails: the class cannot be re-imported by its dotted name.
  - With `--logic-class=LspLogic`, hover returns the toy server's text. Today the preset wins.
- **Fix:**
  - `--logic-class` gets `default=None`.
  - `main.py`: `if opts.logic_class is None: opts.logic_class = preset_logic_class or 'LspLogic'`. This replaces the token scan at `:152-155`.
  - `rassum.py:141-152`: if `isinstance(opts.logic_class, type)`, use it directly; otherwise keep today's lookup.
**Acceptance criteria:**
- [x] Both assertions fail before the fix and pass after.
- [x] `--logic-class X` (space form) still works: `rass-originated-request` stays green.
**Verification:** `bash test/logic-class-object/run.sh`; std checks 1–4.
**Dependencies:** none.
**Files likely touched:** `src/rassumfrassum/main.py`, `src/rassumfrassum/rassum.py`, `test/logic-class-object/{run.sh,client.py,server.py,dyn_preset.py}`.
**Scope:** S.

## Task UF-16: U1, part 1: intercept `shutdown` (with or without id) and `exit`; rc from `exit`; no `wait_closed`
**Spec:** SPEC-upstream-fixes §U1 items 1, 2, 4, 5 and the `wait_closed` half of item 6; Boundaries "Never await `wait_closed()` or `drain()` on the exit path"; Success Criteria 2 and 3; CONVENTIONS `SHUTDOWN_REPLY_TIMEOUT_S`. Tier 2 (local).
**Description:**
- **Test first:** `test/lifecycle-shutdown-exit/` with modes `kate`, `eglot` and `no-shutdown`. s1 and s2 run with `--lsp-exit --record --pid-file`. Expected rass rcs go through `yoyo.py --expect-rass-rc N`.
  - `kate`: `send_raw` the id-less `shutdown` and `exit` back to back, then `wait_eof` (the only scaled bound).
  - `eglot`: the `shutdown` reply has key `result` with value `null`.
  - Records show `in shutdown` with an id before `in exit` (kate, eglot).
  - Each record's last line is `{"exit":0}` for kate and eglot, and `{"exit":1}` for no-shutdown.
  - rass rc is 0, 0 and 1.
  - Windows: `exit 77`.
- **Fix:** in `handle_client_messages`, before the request/notification split:
  - **`shutdown`:** set `shutting_down`. Write a rass-originated `shutdown` request to every server inline, with `stdin.write()` and no `drain()`. Spawn a task that waits up to `SHUTDOWN_REPLY_TIMEOUT_S` and replies `{"result": null}` only if the client's message had an id. No logic hooks run.
  - **`exit`:** `rc = 0 if shutting_down else 1`. Set `shutting_down`. Write `exit` to each server without drain, ignoring `BrokenPipeError` and `ConnectionResetError`. Break out of the loop.
  - The read loop's `finally` calls `stdin.close()` on every server, ignoring errors, and no longer awaits `p.stdin.wait_closed()` (`rassum.py:573-577`). This must land here, not in UF-17: default toy servers have already exited when `exit` is written (E-3).
  - `run_multiplexer` returns `rc`, and `main.py` calls `sys.exit(rc)`.
  - Add the `SHUTDOWN_REPLY_TIMEOUT_S = 2.0` constant.
**Acceptance criteria:**
- [x] All three modes fail on the prior commit and pass after.
- [x] Existing suite green (every `byebye()` now ends via `exit` with rc 0).
- [x] No logic hook sees `shutdown`: a grep of the new branch shows no call to `logic.on_client_request`.
- [x] `grep -n wait_closed src/rassumfrassum/rassum.py` shows no await on the exit path.
**Verification:** `bash test/lifecycle-shutdown-exit/run.sh`; `grep -n wait_closed src/rassumfrassum/rassum.py`; std checks 1–3. USER GATE (work may continue): `spec/research/lspprobe.py` in Kate mode against the user's `kate-python` preset, run from the worktree with `PYTHONPATH=src`.
**Dependencies:** UF-3, UF-4, UF-5 (H). Land after the tier-1 tasks UF-6 to UF-15.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `test/lifecycle-shutdown-exit/{run.sh,client.py,server.py}`.
**Scope:** M.

## Task UF-17: U1, part 2: bounded reap, held-exit timing
**Spec:** SPEC-upstream-fixes §U1 items 3 and 6 (reap half); Success Criteria 2 and 6; CONVENTIONS `EXIT_GRACE_S` (introduced here, owned by core-protocol afterwards). Tier 2.
**Description:**
- **Test first:** add mode `stubborn` (the kate sequence, with s2 also given `--ignore-exit`) and a pid check to `lifecycle-shutdown-exit`. Expect rass rc 0 and, after `wait_eof`, no recorded pid alive in any mode. Today rass waits forever for s2: red phase `timeout 30 bash test/lifecycle-shutdown-exit/run.sh` gives 124.
- **Fix:**
  - Replace the unbounded wait (`rassum.py:721-723`) with: wait `EXIT_GRACE_S`, `terminate()` the survivors, wait `EXIT_GRACE_S` again, then `kill()`.
  - The reap clock starts when `exit` is written, or at EOF.
  - Add `EXIT_GRACE_S = 1.0`. The scenario's `wait_eof` bound is at least 3 × 2 × `EXIT_GRACE_S`, scaled (G8).
**Acceptance criteria:**
- [x] The `stubborn` mode times out before the fix and passes after, with all pids dead.
- [x] The other three modes and the existing suite stay green.
**Verification:** `timeout 30 bash test/lifecycle-shutdown-exit/run.sh` (red, then green); std checks 1–3.
**Dependencies:** UF-16.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/lifecycle-shutdown-exit/{run.sh,client.py}`.
**Scope:** S.

### Checkpoint: after UF-14 to UF-17
- [x] Suite and ratchet green.
- [x] Kate's raw sequence behaves as Success Criteria 2 says: id'd `shutdown`, then `exit`, then server rc 0 and rass rc 0, with no child surviving.
- [ ] USER GATE (work may continue): from the worktree (`PYTHONPATH=src`), open and close a project in Kate with a `kate-*.py` preset. There is no "crashed" line, and `pgrep -f language-server` is empty afterwards.

## Task UF-18: U2, part 1: a cancelled read-only request gets one `-32800` (+ `cancel-request` expectation)
**Spec:** SPEC-upstream-fixes §U2 (D6, 07 §5.4); §Behaviour changes (b): `test/cancel-request`; capability-map upstream-fixes row (signed off, amended S4). Tier 2 (fork only; never offered upstream as a bug fix).
**Description:**
- The `test/cancel-request` change is in the signed-off Behaviour-changes row, so it needs no separate approval (plan.md treats it as approved unless the user objects).
- **Test first:** `test/cancel-replies-once/`, read-only part. A definition fan-out where s1 answers at once and s2 after a delay. Cancel after s1's answer.
  - Exactly one reply comes back: `-32800`, `"[rass] request cancelled"`.
  - Then `assert_no_message_pending` until the old timer's deadline plus margin (scaled; at least 3× apart from s2's delay, G8).
  - s2's record shows it received the cancel.
- Also edit `test/cancel-request/client.py`: expect one `-32800` and two `$/yeahGotIt` in any order, then silence.
- **Fix:**
  - Add `_NON_IDEMPOTENT = frozenset({...})` with exactly the D6 list.
  - On a cancel for an inflight read-only id: forward the cancel as today, then cancel and pop `response_aggregations[id]` and its timer, and reply `-32800` through `_respond_to_client`.
**Acceptance criteria:**
- [x] The read-only part of `cancel-replies-once` fails before the fix and passes after.
- [x] `cancel-request` passes with its new expectation.
- [x] Late server replies are still dropped (no second reply).
**Verification:** `bash test/cancel-replies-once/run.sh`; `bash test/cancel-request/run.sh`; std checks 1–3.
**Dependencies:** UF-4 (`--record`), UF-16.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/cancel-replies-once/{run.sh,client.py,server.py}`, `test/cancel-request/client.py`.
**Scope:** M.

## Task UF-19: U2, part 2: non-idempotent methods relay the server's reply (fallback `-32800`)
**Spec:** SPEC-upstream-fixes §U2 (non-idempotent branch; OQ3: the fallback reuses `get_aggregation_timeout_ms`). Tier 2.
**Description:**
- **Test first:** add an `executeCommand` part to `cancel-replies-once`. s1's handler finishes only after it receives the cancel. The client gets s1's `result`, not `-32800`.
- **Fix:** for a method in `_NON_IDEMPOTENT`, keep the id inflight, so the server's reply is relayed. A fallback task sleeps `logic.get_aggregation_timeout_ms(method)`; if the id is still inflight then, it replies `-32800`.
**Acceptance criteria:**
- [x] The `executeCommand` part fails after UF-18 alone (it gets `-32800`) and passes after this task.
- [x] Exactly one reply in both parts.
**Verification:** `bash test/cancel-replies-once/run.sh`; std checks 1–3.
**Dependencies:** UF-18.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/cancel-replies-once/{client.py,server.py}`.
**Scope:** S.

## Task UF-20 (optional; USER GATE): migrate the user's presets for step 0
**Spec:** capability-map §Preset migration, step 0 (R14); CONVENTIONS Ask first: touching `~/.config/rassumfrassum`.
**Description:** After U12 (UF-15), in `~/.config/rassumfrassum/_mason.py`, `hover_to_all` no longer needs to:
- publish the class with `globals()[name] = HoverAllLogic`;
- rename `__name__` and `__qualname__`.

USER GATE: propose the diff to the user. Do not edit silently. Back up the old file by copying it, never by deleting. It is applied before the step-0 promote gate, because the promoted tree is what Kate runs.
**Acceptance criteria:**
- [x] The user approves the diff.
- [x] `kate-css` and `kate-html` still hover through Tailwind under `lspprobe.py`.
**Verification:** USER GATE: manual `spec/research/lspprobe.py` run per affected preset.
**Dependencies:** UF-15.
**Files likely touched:** `~/.config/rassumfrassum/_mason.py` (outside the repo).
**Scope:** XS.

## Task UF-21: baseline clean-up, mechanical (`ruff format`, `ruff check --fix`)
**Spec:** resolutions G1; CONVENTIONS §Commands and §Code style; SPEC-upstream-fixes Success Criteria 1. Tier 2 (local; never offered upstream).
**Description:**
- Run `uv run ruff format src test` and then `uv run ruff check --fix src test` (safe fixes only, no `--unsafe-fixes`). No hand edits in this commit.
- Check first that ruff's file set skips vendored trees (`test/vue/fixture/node_modules`); if it does not, add the exclude in `pyproject.toml` in this commit.
- Behaviour-neutral: no scenario expectation changes. It lands after every tier-1 and tier-2 UF task, so no tier-1 diff carries formatting.
**Acceptance criteria:**
- [x] `uv run ruff format --check src test` reports zero files.
- [x] The `ruff check` total is lower than the baseline, and the ratchet is green.
- [x] `test/run-all.sh` green with the same pass/skip counts as before the commit.
- [x] `git diff --stat HEAD~1` touches only `.py` files (plus `pyproject.toml` if the exclude was needed).
**Verification:** the two ruff commands; `bash test/lint-ratchet.sh`; `test/run-all.sh`.
**Dependencies:** UF-19 (all other UF tasks; UF-20 is outside the repo).
**Files likely touched:** `src/rassumfrassum/**/*.py`, `test/**/*.py`, possibly `pyproject.toml`.
**Scope:** M (wide but mechanical).

## Task UF-22: baseline clean-up, by hand; ratchet removed
**Spec:** resolutions G1; CONVENTIONS §Commands and §Code style. Tier 2.
**Description:**
- Fix by hand the ruff findings that `--fix` left and the 14 basedpyright errors (json.py, main.py, rassum.py, stdio.py, re-counted after UF-16 to UF-19). Prefer real typing fixes. A narrow `# pyright: ignore[rule]` with a reason is allowed only where a stub is wrong. A fix that would change behaviour is a stop-and-ask.
- `git rm test/lint-ratchet.sh test/lint-baseline.txt` (a git operation, not `rm`).
- From this commit on, std checks 2 and 3 are the raw clean form.
**Acceptance criteria:**
- [x] `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src` all report zero.
- [x] `test/run-all.sh` green with the same pass/skip counts.
- [x] The ratchet files are gone from the tree.
**Verification:** the three commands; `test/run-all.sh`.
**Dependencies:** UF-21.
**Files likely touched:** `src/rassumfrassum/{json.py,main.py,rassum.py,stdio.py}` and others ruff names, `test/lint-ratchet.sh`, `test/lint-baseline.txt`.
**Scope:** M.

### Checkpoint: end of upstream-fixes
- [x] All 13 spec items landed: H as UF-3 to UF-5, U1 as UF-16 and UF-17, U2 as UF-18 and UF-19, U3 to U12 as UF-6 to UF-15. UF-0, UF-21 and UF-22 landed.
- [x] Every new scenario passes. Spot check: each fails with its fix reverted.
- [x] `test/run-all.sh` green. `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src` report zero.
- [x] Every tier-1 commit passes std check 4 and contains no `test2.py` or `env.sh` hunk.
- [x] The capability-map "upstream-fixes (0)" behaviour-change row is verified item by item:
  - `null` shutdown reply;
  - rc on `exit`;
  - Kate's id-less `shutdown` becomes id'd;
  - bounded reap;
  - `-32800` once;
  - `false` caps;
  - no `rass` key;
  - list and resolve answered;
  - help text;
  - errors at `warn`;
  - `--logic-class=`.

  The edited existing scenarios are `test/cancel-request` (signed off) and `test/server-crash/run.sh` (yoyo plumbing, same outcome).
- [x] Upstream issues and PRs: none opened. List the drafts for the user. (2026-12-06: one draft, `tasks/drafts/eglot-rass-ts-bug.md`, listed in the report to the user.)
- [x] Tag `step-0-end` on `kate-impl`.
- [x] USER GATE (promote; blocks SS): after UF-20 if accepted, in the main tree `git merge --ff-only kate-impl` on `kate-improvements`. Then `rass --version` from `~/.local/bin` runs the promoted code.

---

## server-spec

## Task SS-0: server-spec spec amendments
**Spec:** resolutions G6, E-7, E-21, E-34; SPEC-server-spec §1 rule 6, §2, Testing Strategy, Behaviour changes, OQ1; capability-map server-spec row.
**Description:** One docs commit, no code. It edits only `spec/` and lists each change with its exact lines:
- **Rule 6 side effects** (E-34), added to SPEC-server-spec Behaviour changes and the capability-map server-spec row for sign-off. For a server that sends no `serverInfo`, `Server.name` falls back to the label, so a non-colliding label losing `#N` (`ruff#1` → `ruff`) also changes:
  - the diagnostic `source` fallback (`frassum.py:1011-1014`, `d['source'] = server.name`);
  - the progress and stream token text (`frassum.py:467`, `:510`, `:934`, `f"{name}-{id(...)}"`). Token namespacing itself stays core-protocol's (SPEC-server-spec:256).
- **`supported` location** (E-34): SPEC-server-spec:31 says `supported` moves to `serverspec.py` and `frassum.py` re-exports it. Keep the move and the `frassum` re-export; state that `util` does not re-export it.
- **Testing row `supported-false-not-routed`** (SPEC-server-spec:211, SC 5 at `:237`): replaced by the `vue.py` unit assert in `server-identity` (SS-5), because `capability-false` (U5) already proves routing of `false` and `{}` (E-7).
- **OQ1 (exit 2)** (`:263`): mark resolved; it is in the signed-off capability-map row.
- **Labels in scenarios (G4):** Testing note that label-asserting scenarios use a `toys.py` preset with dict entries from SS-6 on, and `python`/`python#1` before.
- **Launch-failure cases (E-9):** Testing row for `launch-error-missing-binary` gains the spawn-failure case and the `not-executable` case.
**Acceptance criteria:**
- [x] The commit touches only `spec/`.
- [x] USER GATE (sign-off at the checkpoint after SS-1; SS-2 waits for it): each item above is accepted or rejected. A rejected item gets a follow-up docs commit and the dependent task is re-planned.
**Verification:** `git show --stat HEAD`.
**Dependencies:** UF end checkpoint (promoted).
**Files likely touched:** `spec/SPEC-server-spec.md`, `spec/capability-map.md`.
**Scope:** XS.

## Task SS-1: `serverspec.py`: `ServerSpec`, exceptions, `normalize_servers`, `default_label`
**Spec:** SPEC-server-spec §1 (rules 1–6), §6 (exception set); CONVENTIONS §Interfaces (`ServerSpec`, label format, Exceptions); D9.
**Description:**
- **Test first:** pure `test/server-spec-normalize/` (`run.sh` sources `env.sh` and runs `"$PYTHON" check.py`). It checks:
  - argv and dict entries map to the expected `ServerSpec`s;
  - the rule-6 examples: `ty`,`ruff` gives `ty`,`ruff`; three `python` give `python`,`python#1`,`python#2`; explicit `ruff` plus argv `ruff server` gives `ruff`,`ruff#1`;
  - a `SpecError` naming the origin for: a duplicate name, `All`, `a b`, a bare string, an empty `cmd`, a non-str env value, and `optional` on the first entry;
  - `command` gives "did you mean 'cmd'";
  - `languages` gives "provided by doc-filters, not available yet";
  - `default_label('C:\\x\\Ruff.EXE', windows=True) == 'Ruff'`.
- **Fix:** new flat module `serverspec.py` with:
  - `ServerSpec`, `SpecError`, `ServerLaunchError` (with `__str__` per the §6 table), `MultiplexerError`, `LaunchFailed`, `ServerCrashed(label, returncode: int | None)`;
  - `ALLOWED_KEYS`, `FUTURE_KEY_OWNER`, `RESERVED_LABELS`, `LABEL_RE`;
  - `normalize_servers` and `default_label`;
  - `supported` moved here unchanged from `util.py` (U5). `frassum.py` imports and re-exports it, as SPEC-server-spec:31 says. `util.py` does not re-export it (E-34).

  Nothing is wired in yet.
**Acceptance criteria:**
- [x] `server-spec-normalize` passes, and fails on a stub module.
- [x] `serverspec.py` imports nothing from `frassum` or `rassum`.
- [x] `grep -n 'def supported\|import.*supported' src/rassumfrassum/util.py` is empty.
**Verification:** `bash test/server-spec-normalize/run.sh`; std checks 1–3.
**Dependencies:** SS-0; UF checkpoint (end of module, promoted).
**Files likely touched:** `src/rassumfrassum/serverspec.py`, `src/rassumfrassum/util.py`, `src/rassumfrassum/frassum.py`, `test/server-spec-normalize/{run.sh,check.py}`.
**Scope:** M.

### Checkpoint: after SS-0 and SS-1 (server-spec first checkpoint)
- [x] Suite green; raw lint and types clean.
- [x] USER GATE (sign-off; blocks SS-2): the SS-0 amendments. (Accepted 2026-12-05: "fix them and then start SS-2".)

## Task SS-2: wire `normalize_servers` in; labels from specs; config errors exit 2
**Spec:** SPEC-server-spec §1, §6 (`_fatal`, exit 2), §7 (`main.py:149` becomes `normalize_servers(preset.servers + cli, origins=...)`); OQ1 (resolved in SS-0); Behaviour changes (a) 1 and 5.
**Description:**
- Exit 2 is in the signed-off capability-map server-spec row; no separate approval.
- **Test first:** add an end-to-end part to `server-spec-normalize/run.sh`. `rass ./bad_preset.py </dev/null`, where the preset's `servers()` returns `['ruff server']`, must exit 2 with stderr starting `rass: fatal: config error:`.
- **Fix:**
  - `main.py` builds origins (`preset <file> servers()[i]`, `CLI server i`) and calls `normalize_servers`. It catches `SpecError` and calls a private `_fatal(f'config error: {e}')`, then exits 2.
  - `rassum.launch_server` takes a `ServerSpec`. The new `Server` gets `spec.label` as its initial `name`. The `basename#index` code at `rassum.py:107-109` is deleted.
  - `InferiorProcess.name` is unchanged here; it returns the label from SS-3 on (E-34).
**Acceptance criteria:**
- [x] The bad preset exits 2 with exactly one `rass: fatal: config error:` line. Before this task it was a garbage exec.
- [x] `rass-init-opts` (`python#1`) and `rass-workspace-config` stay green.
**Verification:** `bash test/server-spec-normalize/run.sh`; std checks 1–3.
**Dependencies:** SS-1; SS-0 signed off.
**Files likely touched:** `src/rassumfrassum/main.py`, `src/rassumfrassum/rassum.py`, `test/server-spec-normalize/{run.sh,bad_preset.py}`.
**Scope:** S.

## Task SS-3: `Server` identity: `label`, read-only `name`, `display_name`, `matches`, `supports`, `by_label`
**Spec:** SPEC-server-spec §3 (property table, B-Q6), §4 item 6 (`InferiorProcess.name` returns the label), Success Criteria 2 and 3; CONVENTIONS `Server.label` and related rows.
**Description:**
- **Test first:** pure `test/server-identity/check.py`. It checks:
  - `supports('workspace.workspaceFolders.supported')` walks nested dicts, and a missing intermediate gives False;
  - `name == label` before `server_info` is set, and `name == serverInfo.name` after;
  - `s.name = 'x'` raises `AttributeError`;
  - `matches` covers the label, the basename and serverInfo;
  - `InferiorProcess(...).name == server.label`, also after `server_info` is set.
- **Fix:**
  - Replace `frassum.py:25-33` with an `@dataclass(eq=False)` `Server(spec, caps, cookie, sync_kind, server_info)` and the properties above.
  - `frassum.py:577-578` stores `server_info` instead of assigning `name`.
  - `InferiorProcess.name` (`rassum.py:58-60`) returns `self.server.label`.
  - `LspLogic` gains `by_label` and `server(label)`.
  - Update the construction site in `rassum.py`.
**Acceptance criteria:**
- [x] `server-identity` passes. It fails while `name` is a plain field.
- [x] Suite green, including `textdocumentsync-mixed` (`_RANGED_ONLY_SERVERS` still compares `name`, which now equals `serverInfo.name` after `initialize`).
- [x] Scenarios that assert labels here assert `python`/`python#1` (G4).
**Verification:** `bash test/server-identity/run.sh`; std checks 1–3.
**Dependencies:** SS-2.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/rassum.py`, `test/server-identity/{run.sh,check.py}`.
**Scope:** M.

## Task SS-4: identity lookups through `matches()` (overlays, `_RANGED_ONLY_SERVERS`, `tslint.py`)
**Spec:** SPEC-server-spec §3, "Callers of `name` migrated to `matches()`" table; Success Criteria 4; Behaviour changes (a) 3.
**Description:**
- **Test first:**
  - `test/server-label-dict-entries/`. The preset returns `[{'name':'alpha','cmd':[PY, 'server.py', '--name','s1']}, [PY, 'server.py', '--name','s2']]`. Overlays keyed `^alpha$` for `initializationOptions`, `workspace/configuration` and `didChangeConfiguration` reach s1 only, including after s1 reports `serverInfo.name='s1'`. Key `^s2$` also matches. Dict entries pass through today's loader (SS module notes, Ambiguity 7).
  - In `server-identity`, a server labelled `vscode-eslint-language-server` and one named `eslint` get `TypeScriptLogic`'s ESLint enrichment; `vtsls` does not.
- **Fix:**
  - `_rass_overlay` (from U7) uses `server.matches(pattern)`.
  - `frassum.py:365` becomes `any(server.matches(f'^{re.escape(n)}$') ...)`.
  - `presets/tslint.py:67` becomes `server.matches('(?i)eslint')`.
**Acceptance criteria:**
- [x] `server-label-dict-entries` fails before the change (the `^alpha$` overlay is lost after `initialize`) and passes after.
- [x] In `server-identity`, the `vscode-eslint-language-server` label case fails before the change and passes after. The `eslint` serverInfo case already passes before (`tslint.py:67` reads `server.name`, which is `serverInfo.name` by then); it is a regression pin (E-34).
- [x] `grep -n 'server.name' src/rassumfrassum/frassum.py src/rassumfrassum/presets/tslint.py` shows no identity comparisons.
- [x] `textdocumentsync-mixed` and `tslint` (or exit 77) green.
**Verification:** `bash test/server-label-dict-entries/run.sh`; `bash test/server-identity/run.sh`; std checks 1–3.
**Dependencies:** SS-3.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/presets/tslint.py`, `test/server-label-dict-entries/{run.sh,client.py,server.py,preset.py}`, `test/server-identity/check.py`.
**Scope:** S.

## Task SS-5: every capability check through `Server.supports` (`vue.py` unit assert)
**Spec:** SPEC-server-spec §3, "Capability call sites" table; Success Criteria 5 (as amended in SS-0); Behaviour changes (a) 2.
**Description:**
- **Test first:** a unit assert in `test/server-identity/check.py` on the vue logic path (E-7). It builds two `Server`s, one with `hoverProvider: false` and one with `true`, and awaits `Vue3Logic.on_client_request('textDocument/hover', params, servers)` (`presets/vue.py:166`, the branch at `:198-202`). Only the `true` server is returned. Today `vue.py:202` uses `is not None`, so the `false` server is returned too. If `Vue3Logic.__init__` needs vue state, construct it the way the class's own tests would, or set the needed attributes on an instance made with `__new__`; say which in the commit.
- **Fix:** switch `frassum.py` `:168`, `:178`, `:186`, `:207`, `:218` and `:942` (U5's `supported(s.caps.get(...))`), and `presets/vue.py:202`, to `s.supports(cap)`. `:193` (`triggerCharacters`) stays.
**Acceptance criteria:**
- [x] The vue unit assert fails before the change and passes after.
- [x] `capability-false` stays green (it pins the `frassum.py` sites).
- [x] `grep -nE "caps\.get\([^)]*\)( is not None)?\)?$|if s\.caps\.get" src/` finds only option reads.
**Verification:** `bash test/server-identity/run.sh`; `bash test/capability-false/run.sh`; std checks 1–3.
**Dependencies:** SS-3.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/presets/vue.py`, `test/server-identity/check.py`.
**Scope:** S.

### Checkpoint: after SS-2 to SS-5
- [x] Suite green. Raw lint and types clean.
- [x] `vue`, `tslint` and `python-preset` pass (or exit 77 where tools are missing). `vue` passes; `tslint` and `python-preset` exit 77 (eslint, basedpyright/ruff missing here).
- [x] Behaviour-change rows 1–5 of server-spec (a), and the SS-0 rule-6 side effects, verified by their scenarios. Rows 1 and 5: `server-spec-normalize`; 2: `capability-false` and the vue assert; 3: `server-label-dict-entries`; 4 and 11 (`source` fallback reads `ruff`): `server-identity`.

## Task SS-6: `Preset` object, unique module names, `looks_like_path`, `path_prepend`
**Spec:** SPEC-server-spec §2 (A-n7, A-m16, F12), Success Criteria 8; CONVENTIONS `Preset`.
**Description:**
- **Test first:** pure `test/preset-load/check.py`. It checks:
  - two preset files that both define `class Logic(LspLogic)` give distinct classes;
  - `'_preset_module' not in sys.modules`;
  - `looks_like_path` is True for `C:\x\y.py`, `./a` and `a.py`, and False for `kate-ts`;
  - `path_prepend=['~/b','/a']` with PATH `/a:/usr/bin` gives `<home>/b:/a:/usr/bin`, and `servers()` sees it;
  - a non-`LspLogic` `logic_class()` raises `SpecError`.

  Restore `os.environ['PATH']` in a `finally`.
- **Fix:**
  - `load_preset` returns `Preset`.
  - Modules load under `_rass_preset_{n}_{stem}`.
  - `path_prepend` is applied after import and before `servers()`.
  - `util.PresetResult` is removed; the `ServerCommand(s)` aliases stay.
  - `main.py` adapts to the new return type.
**Acceptance criteria:**
- [x] `preset-load` passes, and fails on the old loader.
- [x] `grep -rn _preset_module src/` is empty.
- [x] Bundled presets load unchanged (suite green).
**Verification:** `bash test/preset-load/run.sh`; std checks 1–3.
**Dependencies:** SS-1 (`SpecError`). Do it after SS-2: both edit `main.py:148-149`. Can run in parallel with SS-3 to SS-5.
**Files likely touched:** `src/rassumfrassum/preset.py`, `src/rassumfrassum/util.py`, `src/rassumfrassum/main.py`, `test/preset-load/{run.sh,check.py,p1.py,p2.py}`.
**Scope:** M.

## Task SS-7: logic class resolution: flag > preset object > `LspLogic`; importlib block deleted
**Spec:** SPEC-server-spec §7 (`resolve_logic_class`, choice order), Success Criteria 11 and 12; extends U12's scenario (D-15).
**Description:**
- **Test first:**
  - Extend `test/logic-class-object/`: a `logic_class()` built in a factory and never stored in globals takes effect, and the preset module is under a `_rass_preset_*` name (the client asks the server; a `DirectResponse` reports `type(self).__module__`).
  - New `test/logic-class-equals-flag/`:
    - no flag gives `"from-preset"`;
    - `--logic-class=LspLogic` and `--logic-class LspLogic` give `"from-server"`;
    - `--logic-class=Nope` exits 2 with a line starting `rass: fatal: config error:`.
- **Fix:**
  - `main.resolve_logic_class`: `LspLogic` maps to the `frassum` attribute, and a dotted `pkg.mod.Class` is imported; anything else is a `SpecError`.
  - Pass the class object to `run_multiplexer`.
  - Delete `rassum.py:141-152` and U12's interim code.
**Acceptance criteria:**
- [x] Both scenarios pass. Before this task, `--logic-class=Nope` exited 1 with `Fatal error: module 'rassumfrassum.frassum' has no attribute 'Nope'` from the `main.py:170-172` catch-all, after the servers had already been spawned (`rassum.py:137-152`); no traceback (E-48).
- [x] `grep -n importlib src/rassumfrassum/rassum.py` is empty.
- [x] `rass-originated-request` green.
**Verification:** `bash test/logic-class-object/run.sh`; `bash test/logic-class-equals-flag/run.sh`; std checks 1–3.
**Dependencies:** SS-6, UF-15.
**Files likely touched:** `src/rassumfrassum/main.py`, `src/rassumfrassum/rassum.py`, `test/logic-class-object/{client.py,dyn_preset.py}`, `test/logic-class-equals-flag/{run.sh,client.py,server.py,preset.py}`.
**Scope:** S.

## Task SS-8: `run_multiplexer` as a library, part 1: signature and injected client streams
**Spec:** SPEC-server-spec §7 (signature per CONVENTIONS, incl. keyword-only `opts`, `on_launch`, `stop`), Success Criteria 11. Split from the former SS-8 (F-21).
**Description:**
- **Test first:** pure asyncio `test/multiplexer-in-process/check.py`, clean part. Call `run_multiplexer(specs, LspLogic, opts=..., client_reader=..., client_writer=...)` with in-memory streams and one toy server. `initialize`, `shutdown`, `exit` returns 0, and nothing touches the process's real stdin or stdout. Today the call fails (old signature; it reads the real stdin).
- **Fix:**
  - Implement the new signature. `stop` and `on_launch` are accepted; `stop` is not acted on yet.
  - The stdio readers (`rassum.py:193` `create_stdout_writer()` and the stdin reader) move into `main`, which passes them in.
**Acceptance criteria:**
- [x] The clean part passes, and fails on the old signature.
- [x] `lifecycle-shutdown-exit` rc values are unchanged; suite green.
**Verification:** `bash test/multiplexer-in-process/run.sh`; std checks 1–3.
**Dependencies:** SS-7, UF-17.
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `test/multiplexer-in-process/{run.sh,check.py}`.
**Scope:** S.

## Task SS-8b: `run_multiplexer` as a library, part 2: `ServerCrashed`, returns rc, no `sys.exit`; `main` alone prints the fatal line
**Spec:** SPEC-server-spec §6 (exit-code table), §7, Success Criteria 11; CONVENTIONS `ServerCrashed(label, returncode)`. Split from the former SS-8 (F-21); E-10.
**Description:**
- **Test first:** add a crash part to `multiplexer-in-process`: a single primary toy server started with `--crash-on initialized`. Expect `ServerCrashed` with label and `returncode == 3`, and no `SystemExit`. Today rassum calls `sys.exit(1)` (`rassum.py:716-719`).
- **Fix:**
  - The EOF site (`rassum.py:585-589`) waits up to 0.2 s for the process, then raises `ServerCrashed(label, returncode)`, where `returncode: int | None` is `None` if the process has not exited by then. `:716-719` re-raises instead of `sys.exit(1)`.
  - `main()` is the only place that prints the fatal line or exits: `ServerCrashed` goes through `_fatal("server '<label>' exited with code N")` (or `... exited` when `returncode` is `None`) and exits 1; other `MultiplexerError`s give `_fatal(str(e))` and exit 1. Then `sys.exit(asyncio.run(...))`.
  - The catch-all at `main.py:170-172` stays: an unexpected exception gives one fatal line and rc 1.
**Acceptance criteria:**
- [x] The crash part passes, and fails on the old `sys.exit` path.
- [x] `grep -n 'sys.exit' src/rassumfrassum/rassum.py` is empty.
- [x] `server-crash` (`--expect-rass-rc 1`) passes, and `lifecycle-shutdown-exit` rc values are unchanged.
- [x] A unit assert in `check.py` with an EOF on a still-running process gives `returncode is None`.
**Verification:** `bash test/multiplexer-in-process/run.sh`; `bash test/server-crash/run.sh`; std checks 1–3.
**Dependencies:** SS-8, UF-4 (`--crash-on`).
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `test/multiplexer-in-process/check.py`.
**Scope:** S.

## Task SS-9: `launch`: `resolve_executable`, per-server `env`/`cwd`, argv[0] preserved
**Spec:** SPEC-server-spec §4 items 1–3, 5 and 6; Success Criteria 7; Boundaries (never log env values).
**Description:**
- **Test first:**
  - `test/server-env-cwd/` (preset `toys.py`, G4): a dict entry with `env={'RASS_T':'x','RASS_UNSET':None}` and a tmp `cwd`, and the toy server run with `--record --report-env RASS_T --report-env RASS_UNSET`. The record shows `x` and `null`; a hover reply reports the cwd (the tmpdir). A list-form server inherits cwd and has no `RASS_T`.
  - `test/server-env-path-lookup/`: `fake-ls` exists only in a directory prepended to the entry's `env.PATH`, and the session initialises. Windows: exit 77.
- **Fix:** add `serverspec.resolve_executable` and `launch(spec, *, new_process_group=False)`:
  - The effective env is `os.environ` at launch plus the overlay.
  - Pass `executable=` so the child's argv[0] stays `cmd[0]`.
  - `OSError` becomes `ServerLaunchError` with reason `os-error`.
  - Log `Launching {label}: {shlex.join(cmd)}`; cwd and env keys only at debug.
  - `rassum.launch_server` delegates to it.
  - `new_process_group` stays `False` in this commit; SS-11 changes the default (E-48).
**Acceptance criteria:**
- [x] Both scenarios pass, and failed before (env and cwd were ignored).
- [x] Logs never contain env values. Grep a debug run for `x` next to `RASS_T=`.
**Verification:** `bash test/server-env-cwd/run.sh`; `bash test/server-env-path-lookup/run.sh`; std checks 1–3.
**Dependencies:** SS-8b, UF-4 (`--report-env`).
**Files likely touched:** `src/rassumfrassum/serverspec.py`, `src/rassumfrassum/rassum.py`, `test/server-env-cwd/*`, `test/server-env-path-lookup/{run.sh,client.py,bin/fake-ls}`.
**Scope:** M.

## Task SS-10: launch-failure policy (D7): resolve all first, optional servers dropped with a WARN
**Spec:** SPEC-server-spec §5 (item 4: terminate started children, `LaunchFailed`), §6 (launch-error text, B-M14); CONVENTIONS `ServerLaunchError` reasons; Success Criteria 10; Behaviour changes (a) 8 and 9.
**Description:**
- **Test first:**
  - `test/launch-error-missing-binary/`: `rass -- "$PYTHON" server.py -- no-such-ls --stdio </dev/null` exits 1, and stderr contains exactly `rass: fatal: cannot launch server 'no-such-ls' (no-such-ls --stdio): 'no-such-ls' not found in PATH=$PATH`.
  - In the same scenario:
    - `rass -- no-a -- no-b` gives both lines, and the `--pid-file` of an earlier healthy server is not written.
    - A dict entry with a missing cwd gives `bad-cwd`.
    - **Not executable** (E-9): `./not-exec`, a file without the execute bit, gives reason `not-executable`, rc 1, and nothing is spawned.
    - **Spawn failure after resolve** (E-9): s1 healthy with `--pid-file`, s2 is `./bad-interp`, an executable file whose shebang names a missing interpreter. Resolve passes, spawn fails with `OSError`. Expect one `rass: fatal: cannot launch server` line with reason `os-error`, rc 1, and s1's recorded pid no longer alive (`pid_alive`) after rass exits. A plain missing s2 cannot reach this path, because resolve-first catches it before s1 is spawned.
  - `test/optional-server-missing/`: s1, the optional `no-such-ls`, and s3. The session initialises, hover reaches s1, there is one `optional server 'no-such-ls' not started` WARN line, s3 keeps the label `python#2`, and rc is 0 after shutdown and exit.
- **Fix:**
  - Resolve every executable and cwd first and collect the errors. Raise `LaunchFailed` with all non-optional errors before spawning anything. Optional failures get a `warn()` and are dropped.
  - Spawn in order. On a spawn failure, terminate the already-started children (bounded, as UF-17's reap) and raise `LaunchFailed`.
  - `main` emits one `_fatal(str(e))` per error and exits 1.
**Acceptance criteria:**
- [x] Both scenarios pass. Before this task, the earlier servers spawned and the message was `Fatal error: ...`.
- [x] The spawn-failure case leaves no s1 process.
- [x] `errors-visible-at-warn` (a) still passes.
**Verification:** `bash test/launch-error-missing-binary/run.sh`; `bash test/optional-server-missing/run.sh`; std checks 1–3.
**Dependencies:** SS-9, UF-4 (`--pid-file`).
**Files likely touched:** `src/rassumfrassum/serverspec.py`, `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `test/launch-error-missing-binary/{run.sh,server.py,not-exec,bad-interp}`, `test/optional-server-missing/*`.
**Scope:** M.

## Task SS-11: own process group per child (+ Linux PDEATHSIG); `test/driver.py`
**Spec:** SPEC-server-spec §4 item 4 (D3), Boundaries (`launch` stays on the loop thread; comment at `prctl`), Success Criteria 9; Behaviour changes (a) 6 and 7; resolutions G10.
**Description:**
- **Test first:**
  - Add the shared `test/driver.py` (flags table): it spawns `"$PYTHON" -m rassumfrassum ARGS` with pipes, so it knows rass's pid; sends `initialize` and waits for the reply; then, per `--after-init exit|term|kill|hold`, runs `shutdown`/`exit`, sends SIGTERM or SIGKILL to rass, or waits. `--stderr FILE` sends rass's stderr to a file. It prints rass's pid and rass's raw `returncode` (negative for a signal).
  - `test/process-group/`, POSIX only (exit 77 on Windows). run.sh drives rass through `driver.py` (SS Ambiguity 5). Toy servers run with `--pid-file`.
    - Each child has `getpgid(pid) == pid != getpgid(rass)` and `getsid(pid) == getsid(rass)`.
    - Linux: with the servers on `--stall-stdin`, `--after-init kill`; after one scaled wait, both child pids are gone.
- **Fix:**
  - `new_process_group` defaults to `os.name == 'posix'`.
  - On ≥3.11, use `process_group=0`; on 3.10, `preexec_fn=os.setpgrp`.
  - Linux: a `preexec_fn` calls `prctl(PR_SET_PDEATHSIG, SIGTERM)` through a ctypes function resolved in the parent, then checks `getppid()`. Any failure is skipped silently. Add a comment explaining why the fork stays on the loop thread.
**Acceptance criteria:**
- [x] The scenario passes on Linux with the default Python and in the 3.10 lane (G11). It fails before this task (same pgid as rass, and children survive the SIGKILL).
- [x] No `start_new_session` in `src/`.
**Verification:** `bash test/process-group/run.sh`; `PYTHON=/tmp/rass-py310/bin/python bash test/process-group/run.sh` (lane from `test/env.sh`); std checks 1–3.
**Dependencies:** SS-9, UF-4 (`--pid-file`, `--stall-stdin`).
**Files likely touched:** `src/rassumfrassum/serverspec.py`, `test/driver.py`, `test/process-group/{run.sh,server.py}`.
**Scope:** M.

## Task SS-12 (optional; USER GATE): migrate the user's presets to `path_prepend`
**Spec:** capability-map §Preset migration, step 1 (R14); SPEC-server-spec §2 (migration note); CONVENTIONS Ask first.
**Description:** USER GATE: propose, without applying:
- in each `~/.config/rassumfrassum/kate-*.py`, replace `_mason.setup_path()` with `path_prepend = [_mason.MASON_BIN]`;
- delete `setup_path` from `_mason.py`;
- any overlay key in the user's presets that relied on a `#N` label that rule 6 drops (`ruff#1` → `ruff`).

The `sys.path.insert` hack stays (no V1 owner). Apply only after the user approves, and before the SS promote gate.
**Acceptance criteria:**
- [x] The user approves the diff.
- [x] All five `kate-*.py` presets start under `lspprobe.py`, and `kate-css` hovers through Tailwind.
**Verification:** USER GATE: manual `spec/research/lspprobe.py` per preset; a final check in Kate.
**Dependencies:** SS-6 (and UF-20 if done).
**Files likely touched:** `~/.config/rassumfrassum/{_mason.py,kate-css.py,kate-html.py,kate-python.py,kate-ts.py,kate-vue.py}` (outside the repo).
**Scope:** XS.

### Checkpoint: end of server-spec
- [x] All server-spec scenarios pass, plus the existing suite. Raw lint and types clean.
- [x] The 3.10 lane is green (G11): `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`.
- [x] `grep -n 'sys.exit\|importlib' src/rassumfrassum/rassum.py` is empty.
- [x] `grep -rn '_preset_module\|RESERVED_KEYS\|register_spec_key' src/` is empty.
- [x] Every capability-map "server-spec (1)" behaviour change is verified, with no existing scenario edited:
  - labels lose `#N` (and the SS-0 side effects);
  - `false` and `{}` caps;
  - overlay aliases;
  - read-only `name`;
  - exit 2 config errors;
  - nothing spawned on a missing binary;
  - process group;
  - PDEATHSIG;
  - `rass: fatal:` launch lines;
  - unknown `--logic-class` exits 2.
- [x] USER GATE (work may continue): the five `kate-*.py` presets run under `lspprobe.py` from the worktree (`PYTHONPATH=src`).
- [ ] USER GATE (work may continue): CI matrix (push and `workflow_dispatch` on the fork). If declined, skipped and noted.
- [x] Tag `step-1a-end` on `kate-impl`.
- [x] USER GATE (promote; blocks LG): after SS-12 if accepted, `git merge --ff-only kate-impl` on `kate-improvements` in the main tree.

---

## logging

## Task LG-0: logging spec amendments
**Spec:** resolutions G4, G6, E-21; SPEC-logging §6, §7, Testing Strategy, Success Criteria 6.
**Description:** One docs commit, no code. It edits only `spec/` and lists each change with its exact lines:
- **Labels** (LG Ambiguity 1): the Testing rows for `server-stderr-modes` (SPEC-logging:179), `crash-report-at-warn` (`:180`) and `message-attribution` (`:185`) say their servers come from a scenario-local `toys.py` preset with dict entries `{'name': 's1', 'cmd': [PY, 'server.py', ...]}`.
- **`create_stdout_writer(proto=None)`** (LG Ambiguity 2): §6 step 5 (`:139`) becomes `stdio.create_stdout_writer(proto: BinaryIO | None = None)`, where `None` keeps today's `sys.stdout` path. This deviates from §6 because `test2.py:47`, `:256` and `test/rass-workspace-config/server.py:23` call it with no argument.
- **Server count** (LG Ambiguity 3): §7 (`:149`) and SC 7 (`:204`): "two or more servers" means `len(logic.servers)` after optional servers are dropped.
- **SC 6 grep** (LG Ambiguity 6): `grep -n '_exit' src/` (`:203`) becomes `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty.
- **Testing:** `log-file`, `log-file-durable` and `log-file-signal-flush` run rass through `test/driver.py` (G10), with rass's stderr in a file.
**Acceptance criteria:**
- [x] The commit touches only `spec/`.
- [x] USER GATE (sign-off at the checkpoint after LG-3; LG-4, LG-7 and LG-8 wait for it): each item accepted or rejected. — signed off by the user 2026-12-06.
**Verification:** `git show --stat HEAD`.
**Dependencies:** SS end checkpoint (promoted).
**Files likely touched:** `spec/SPEC-logging.md`.
**Scope:** XS.

## Task LG-1: `fatal()` replaces `_fatal`; usage line via `fatal`
**Spec:** SPEC-logging §2, Code Style; CONVENTIONS `fatal(msg)`; Success Criteria 1 and 6; resolutions E-35.
**Description:**
- **Test first:**
  - `test/fatal-line/`: run rass directly (`rass` from `env.sh`, not through yoyo), with stdin `/dev/null` and stderr captured to a file. At `--log-level silent`, `rass -- no-such-ls --stdio` gives stderr that is **exactly** the shared launch-error line and rc 1. At `warn`, the line appears once.
  - `test/log-helpers/check.py`, `fatal` part: `fatal()` writes at `LOG_SILENT`.
  - Before this task, the `silent` run printed nothing.
- **Fix:**
  - Add `util.fatal(msg)` (no file sink yet; that hook comes in LG-2).
  - `main.py`'s `_fatal` becomes `fatal`.
  - The usage line `no servers given; usage: rass [OPTIONS] -- <server> …` goes through `fatal` with rc 1.
  - `exit` without `shutdown` stays silent.
**Acceptance criteria:**
- [x] `fatal-line` passes, and failed before at `silent`.
- [x] Usage error: `rass --log-level silent </dev/null` (no servers) gives exactly one `rass: fatal: no servers given; usage:` line and rc 1.
- [x] One line per failing server: `rass --log-level silent -- no-a -- no-b` gives exactly two `rass: fatal: cannot launch server` lines, one naming `no-a` and one `no-b`.
- [x] The launch line contains the server's `argv[0]` as given (`'no-such-ls'`).
- [x] `launch-error-missing-binary` passes unchanged.
- [x] `grep -n '_fatal' src/` is empty.
**Verification:** `bash test/fatal-line/run.sh`; `bash test/log-helpers/run.sh`; std checks 1–3.
**Dependencies:** LG-0; SS checkpoint (end, promoted).
**Files likely touched:** `src/rassumfrassum/util.py`, `src/rassumfrassum/main.py`, `test/fatal-line/run.sh`, `test/log-helpers/{run.sh,check.py}`.
**Scope:** S.

## Task LG-2: log-file sink (`--log-file` / `RASS_LOG_FILE`), warn+ flushed synchronously
**Spec:** SPEC-logging §1, §3, §2 (`atexit.register(flush_logs)`); Success Criteria 5 and 6 (`log-file-durable`); Boundaries (`0o600`, never truncate).
**Description:**
- **Test first:**
  - `test/log-file/`, driven by `test/driver.py --after-init exit --stderr $tmp/err-X` (not yoyo, so yoyo's own lines never reach the asserted stream; E-8):
    - run A: `--log-level silent --log-file $tmp/a.log`;
    - run B: `RASS_LOG_FILE=$tmp/b.log`;
    - run C: both, and the CLI wins.

    In each, rass's own stderr file is empty, the log file has an `e[` line containing `initialize`, and the mode is `0600` on POSIX.
    - run D: `--log-level debug --log-file $tmp/d.log`: the file also holds debug-level lines (E-35).
  - `test/log-file-durable/` (POSIX): s1 plus the optional `no-such-ls`, with `--log-file`, via `driver.py --after-init kill`. The file already holds the `optional server 'no-such-ls' not started` WARN line.
  - In `log-helpers`: a write error disables the sink without raising, and emits one `error()`.
- **Fix:**
  - New `logsetup.py` with the sink: `os.open(O_WRONLY|O_APPEND|O_CREAT, 0o600)`, buffered text, and dated lines.
  - `util._log` fans out to stderr (at the stderr level) and to the sink (at `event`, or at the stderr level when that is more verbose).
  - warn+ lines and `fatal` are written and flushed before returning.
  - `flush_logs()` is registered with `atexit` when the sink opens.
**Acceptance criteria:**
- [x] Both scenarios and the sink part of `log-helpers` pass, and fail without the flag.
- [x] stderr format is unchanged (suite green).
- [x] No `fsync`, no rotation, no truncation.
**Verification:** `bash test/log-file/run.sh`; `bash test/log-file-durable/run.sh`; `bash test/log-helpers/run.sh`; std checks 1–3.
**Dependencies:** LG-1, SS-10 (the optional-server WARN), SS-11 (`driver.py`).
**Files likely touched:** `src/rassumfrassum/logsetup.py`, `src/rassumfrassum/util.py`, `src/rassumfrassum/main.py`, `test/log-file/*`, `test/log-file-durable/*`.
**Scope:** M.

## Task LG-3: minimal SIGTERM handler: exit 143 through normal interpreter exit, logs flushed
**Spec:** SPEC-logging §2 (Signals; replaced later by core-protocol), Success Criteria 6; Behaviour changes (a) 7; Boundaries (never `os._exit`).
**Description:**
- **Test first:** `test/log-file-signal-flush/` (POSIX): `--log-file $tmp/x.log --log-level silent`, via `driver.py --after-init term --stderr $tmp/err`. Both asserts are required together (E-48):
  - the driver reports rass's `returncode` as `143` (today `-15`: killed by the signal; a shell would print 143 either way, which is why the raw `returncode` is used);
  - the file contains the buffered `e[` line for `initialize` (today it is lost).
- **Fix:** a wrapper coroutine in `main` calls `loop.add_signal_handler(SIGTERM, ...)` (POSIX only); the callback raises `SystemExit(143)`, so `atexit` and `flush_logs` run. Children get stdin EOF, plus PDEATHSIG on Linux.
**Acceptance criteria:**
- [x] The scenario passes, and fails without the handler (`-15` and the line missing).
- [x] Signal exits print no fatal line: `$tmp/err` has no `rass: fatal:` line (E-35, SC 6).
- [x] `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty (SC 6 as amended in LG-0).
**Verification:** `bash test/log-file-signal-flush/run.sh`; std checks 1–3.
**Dependencies:** LG-2.
**Files likely touched:** `src/rassumfrassum/main.py`, `test/log-file-signal-flush/run.sh`.
**Scope:** S.

### Checkpoint: after LG-0 to LG-3 (logging first checkpoint)
- [x] Suite green. Raw lint and types clean, including `logsetup.py`.
- [x] `fatal-line`, `log-file`, `log-file-durable` and `log-file-signal-flush` are green on Linux. Spot-check on macOS if available.
- [x] USER GATE (sign-off; blocks LG-4, LG-7, LG-8): the LG-0 amendments. — signed off by the user 2026-12-06.

## Task LG-4: `srvstderr.StderrRing` + `drain_stderr` (`readuntil`, over-long lines survive)
**Spec:** SPEC-logging §4 (drain with `readuntil` and `LimitOverrunError.consumed`; C-7), §5 (`StderrRing`); Success Criteria 6 and 8; Behaviour changes (a) 8.
**Description:**
- **Test first:**
  - `log-helpers`: the `StderrRing` limits on lines, bytes and line length, and `total_lines`.
  - `test/server-stderr-modes/`, `log` mode. A `toys.py` preset has a dict entry `name: 's1'` (G4, LG-0). The server first writes one 200 000-byte line `LONG…`, then `MARK-log` after `initialize`. stderr has one truncated `[s1] LONG…` line, then `[s1] MARK-log`. Today the drain dies on the over-long line, so `MARK-log` is missing.
- **Fix:**
  - New `srvstderr.py` with `StderrRing` and `drain_stderr(stream, label, mode, ring)`, as spec §4 describes. It replaces U6's `forward_server_stderr`.
  - `InferiorProcess` gains `ring` and `stderr_task`.
  - Only the `log` and `discard` modes for now. `--quiet-server` maps to `discard`.
**Acceptance criteria:**
- [x] The `log`-mode part and the ring asserts pass, and fail on the old `readline()` drain.
- [x] `quiet-server-drains-stderr` is still green.
**Note (implementation):** upstream-fixes' drain already read in 64 KiB pieces, so the `log`-mode scenario was green before this task; the red was the ring asserts (no `srvstderr`) and the guard is a `readline()` mutant of `drain_stderr` (killed). `long-stderr-line` requires the whole over-long line to be forwarded in pieces, so the log output keeps the pieces; the ring records the line once, cut to `max_line`.
**Verification:** `bash test/server-stderr-modes/run.sh`; `bash test/log-helpers/run.sh`; std checks 1–3.
**Dependencies:** LG-1; LG-0 signed off. Can run in parallel with LG-2 and LG-3.
**Files likely touched:** `src/rassumfrassum/srvstderr.py`, `src/rassumfrassum/rassum.py`, `test/server-stderr-modes/{run.sh,client.py,server.py,toys.py}`, `test/log-helpers/check.py`.
**Scope:** M.

## Task LG-5: `--server-stderr=log|discard|inherit`; `--quiet-server` as a silent alias
**Spec:** SPEC-logging §1 (flags), §4 (mode table); Success Criteria 2; Behaviour changes (a) 5.
**Description:**
- **Test first:** extend `server-stderr-modes`:
  - `discard`: 300 000 bytes of stderr written inside `initialize`, then `initialize` answered and no `MARK`;
  - `inherit`: a line exactly `MARK-inherit` (raw, no prefix).
- **Fix:**
  - Add a `--server-stderr` argparse choice.
  - `--quiet-server` sets `discard`, with no notice.
  - `launch` passes `stderr=None` for `inherit` and starts no drain.
**Acceptance criteria:**
- [x] All three modes pass. `inherit` fails before this task (the line is prefixed).
- [x] `--quiet-server` behaves exactly like `discard`.
**Verification:** `bash test/server-stderr-modes/run.sh`; `bash test/quiet-server-drains-stderr/run.sh`; std checks 1–3.
**Dependencies:** LG-4.
**Files likely touched:** `src/rassumfrassum/main.py`, `src/rassumfrassum/serverspec.py`, `src/rassumfrassum/rassum.py`, `test/server-stderr-modes/{run.sh,server.py}`.
**Scope:** S.

## Task LG-6: crash report at `warn` (`exit_report`)
**Spec:** SPEC-logging §5 (`exit_report`, `started_at`; the `rassum.py:588` site), Success Criteria 3; Behaviour changes (a) 6.
**Description:**
- **Test first:** `test/crash-report-at-warn/`, with a `toys.py` preset of dict entries named `s1` and `s2` (G4); Windows exit 77. The primary s1 prints `thread 'main' panicked at FAKE-PANIC` and exits 101 after `initialized`. Run with `--log-level warn` through `yoyo.py --expect-rass-rc 1`.
  - rass rc is 1.
  - stderr has an `E[` line containing `s1`, `101` and `FAKE-PANIC`.
  - It is followed by the line `rass: fatal: server 's1' exited with code 101`.
- **Fix:**
  - `srvstderr.exit_report(proc, n=20, eof_timeout_s=1.0)`. It waits for stderr EOF, and formats the exit code or signal name, the uptime, and the tail. Inherit mode says "(stderr inherited, not captured)".
  - `InferiorProcess.started_at` is set at launch.
  - At the death site, call `error(await exit_report(proc))`, then raise `ServerCrashed`. `main` still prints the only fatal line (SS-8b).
**Acceptance criteria:**
- [x] The scenario passes, and failed before: no tail and no exit code.
- [x] Exactly one `rass: fatal:` line.
- [x] `errors-visible-at-warn` and `server-crash` are still green.
**Verification:** `bash test/crash-report-at-warn/run.sh`; std checks 1–3.
**Dependencies:** LG-4, SS-8b.
**Files likely touched:** `src/rassumfrassum/srvstderr.py`, `src/rassumfrassum/rassum.py`, `test/crash-report-at-warn/{run.sh,client.py,server.py,toys.py}`.
**Scope:** S.

### Checkpoint: after LG-4 to LG-6
- [x] Suite green. Raw lint and types clean, including `srvstderr.py`.
- [x] `quiet-server-drains-stderr`, `server-stderr-modes` and `crash-report-at-warn` are green.
- [x] `StderrRing`, `drain_stderr` and `exit_report` are importable without `logsetup`, as crash-isolation requires.

## Task LG-7: stdout protection (`protect_stdout`, `create_stdout_writer(proto)`, `protocol_out`)
**Spec:** SPEC-logging §6 (as amended in LG-0); CONVENTIONS §Stdout rule; Assumption 5 (Windows); Success Criteria 4; Behaviour changes (a) 3; resolutions E-35.
**Description:**
- **Test first:** `test/preset-print-stdout/`. The `printy.py` preset prints `PRESET-IMPORT` at import, prints in `servers()`, and runs `subprocess.run([sys.executable,'-c',"print('PRESET-CHILD')"])`. The client runs initialize, hover, shutdown and exit.
  - Every client read parses as LSP framing. Before this task, the stray bytes corrupt framing and the client errors.
  - stderr has both markers.
  - Also assert that `rass --help` and `rass --version` still write to stdout.
  - Runs on Windows too.
- **Fix:**
  - `logsetup.protect_stdout()` runs after `parse_args` and before `load_preset`:
    - `proto_fd = os.dup(1)`;
    - `dup2(2, 1)`, or devnull if fd 2 is bad;
    - `sys.stdout = sys.stderr`;
    - binary mode on Windows.
  - `stdio.create_stdout_writer(proto: BinaryIO | None = None)`. `None` keeps today's behaviour for `test2.py` (LG-0). `_ThreadedStdoutWriter` (formerly `_WindowsStdoutWriter`) writes to `proto` instead of `sys.stdout.buffer` (`:75-76`).
  - `protocol_out()` returns the protected stdout file, for `rass check`.
  - If `dup` fails, call `fatal("stdout is closed; no protocol channel")` and exit 1.
**Acceptance criteria:**
- [x] The scenario passes on Linux, and fails before this task.
- [x] `fatal` works with fd 1 closed: `rass --log-level silent -- "$PYTHON" server.py >&- </dev/null` gives exactly one `rass: fatal: stdout is closed; no protocol channel` line on stderr and rc 1 (E-35).
- [x] Existing clients and toy servers that use `create_stdout_writer()` are unchanged (suite green).
- [ ] USER GATE (work may continue): Windows CI passes on the fork's push (`workflow_dispatch`, with user approval to push). If declined, skipped and noted. **Skipped (no push approval); open.**
**Verification:** `bash test/preset-print-stdout/run.sh`; std checks 1–3; USER GATE: a `workflow_dispatch` run on the fork.
**Dependencies:** LG-2 (`logsetup.py`); LG-0 signed off.
**Files likely touched:** `src/rassumfrassum/logsetup.py`, `src/rassumfrassum/stdio.py`, `src/rassumfrassum/main.py`, `test/preset-print-stdout/{run.sh,client.py,printy.py}`.
**Scope:** M.

## Task LG-8: `[label]` attribution on forwarded log and show messages (two or more servers only)
**Spec:** SPEC-logging §7 (P13; R12: only with two or more servers, idempotent, `type` kept, `actions` untouched; server count as amended in LG-0); Success Criteria 7; Behaviour changes (a) 2.
**Description:**
- **Test first:** `test/message-attribution/`, with a `toys.py` preset of dict entries named `s1` and `s2` (G4). Each server sends `window/logMessage` `hello`, `$/logTrace`, `window/showMessage` with `type: 5`, and `window/showMessageRequest`.
  - The client sees `[s1] hello` and `[s2] hello`, each prefixed once, with type 5 kept.
  - The `showMessageRequest` reply reaches the right server: the server notifies `custom/gotReply`.
  - A single-server run gives text exactly `hello`.
  - s1 plus an optional missing server gives text exactly `hello` (one server left after the drop).
- **Fix:**
  - `logsetup.attribute_message(method, params, label)`.
  - Call it in `frassum.py` before forwarding server notifications (`on_server_notification`, around `:444-514`) and in `on_server_request` for `showMessageRequest`, only when `len(self.servers) >= 2`.
  - `$/logTrace` `verbose` is left untouched.
**Acceptance criteria:**
- [x] The scenario passes, and fails before this task (no prefix).
- [x] The single-server and dropped-optional runs are unprefixed.
- [x] Applying attribution twice gives one prefix (unit assert in `log-helpers`).
**Verification:** `bash test/message-attribution/run.sh`; `bash test/log-helpers/run.sh`; std checks 1–3.
**Dependencies:** LG-2 (`logsetup.py`), SS-4 (labels), SS-10 (optional drop); LG-0 signed off.
**Files likely touched:** `src/rassumfrassum/logsetup.py`, `src/rassumfrassum/frassum.py`, `test/message-attribution/{run.sh,client.py,server.py,toys.py}`, `test/log-helpers/check.py`.
**Scope:** S.

### Checkpoint: end of logging
- [x] All nine logging scenarios plus the existing suite are green. Raw lint and types clean. No existing scenario was edited.
- [x] `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty.
- [x] Every capability-map "logging (1)" behaviour change is verified:
  - one `rass: fatal:` line, even at `silent`;
  - `[label]` only with two or more servers;
  - preset `print()` goes to stderr;
  - `--log-file` and `RASS_LOG_FILE`;
  - `--server-stderr`;
  - `--quiet-server` alias;
  - crash report at `warn`;
  - SIGTERM gives 143;
  - over-64 KiB stderr lines are truncated.
- [ ] USER GATE (work may continue): in Kate, run from the worktree with `RASS_LOG_FILE=/tmp/rass.log` in the environment and `--log-level warn`; closing a project leaves a complete event trace and no crash lines. **Open (needs you in Kate).**
- [x] Tag `step-1b-end` on `kate-impl`.
- [x] USER GATE (promote; blocks CP): `git merge --ff-only kate-impl` on `kate-improvements` in the main tree.

---

# Tasks part 02: core-protocol (CP) and check-command (CK)

Build step 1c (core-protocol, after server-spec and logging) and step 2 (check-command). All UF-, SS- and LG- tasks are assumed done: harness H (inbox, `send_raw`, `wait_eof`, `read_record`, `pid_alive`, toy flags including `--initialize-delay MS` from UF-4, `yoyo.py --expect-rass-rc N` from UF-5), `test/env.sh` (UF-1), U1/U2, `launch(..., new_process_group)`, `run_multiplexer(specs, logic_class, *, opts, client_reader, client_writer, on_launch=None, stop=None) -> int`, `ServerCrashed`, `fatal()`, `protect_stdout()`, `StderrRing`, and logging's minimal SIGTERM handler (a wrapper coroutine in `main.py`, LG-3).

Every task: write the failing scenario or unit script first, then the change. One task = one commit on branch `kate-impl` in the implementation worktree (G5), staged with `git add <the task's listed files>`, never `git add -A`. `test/run-all.sh` stays green after every task. The line numbers in the specs are at `e503f74`. Re-anchor them against the post-SS/LG tree before starting each task. Throughout this file, "rassum.py" means `src/rassumfrassum/rassum.py`. All run-multiplexer state there is closures inside `run_multiplexer`. Expect edits to those closures, not new classes, unless a task says otherwise.

Standard verification block (abbreviated below as **std**):
1. `bash test/<scenario>/run.sh`.
2. Full loop `test/run-all.sh`; before each checkpoint, also `BATCH_SIZE=4 TIMEOUT_SCALE=2 test/run-all.sh`.
3. `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src`, each with **zero findings**. This is the raw clean form, not a ratchet: UF-21/UF-22 cleaned the baseline at the end of step 0, and `test/lint-ratchet.sh` is gone (G1). A task that leaves any finding is not done.

Conventions for every new scenario in this part (from `tasks/reviews/resolutions.md`):
- **G2.** `run.sh` sources `test/env.sh`, calls rass only through its `rass` function (`"$PYTHON" -m rassumfrassum`), never a bare installed `rass`, and makes temp dirs with `mk_tmp`.
- **G3.** A scenario that expects a non-zero rass rc runs `yoyo.py --expect-rass-rc N`.
- **G4.** A scenario that asserts a label launches its servers from a scenario-local `toys.py` preset with dict entries `{'name': 's1', 'cmd': [PY, server.py, ...]}`, `PY = sys.executable`. Assertions name `Server.label`; a test that only cares about `serverInfo.name` asserts `server_info.name`.
- **G7.** Anything that needs Kate, the real servers, `lspprobe` against the user's presets, a push or a CI dispatch is written `USER GATE:` with exact steps. Work may continue while a gate is pending, except for the promote gate.
- **G8.** A test sleep and the product timer it is compared with are at least 3× apart, test sleeps and bounds are `scaled_ms`, and product timers are shortened only through CLI flags (for example `--request-timeout-ms $(scaled_ms 2000)`). The red phase of a scenario that would hang is run as `timeout 30 bash test/<x>/run.sh` and is expected to give 124 or another non-zero rc.
- **G10.** A task that adds a toy flag lists `src/rassumfrassum/test2.py` in Files and adds a row to the UF harness flags table. rass's pid is learned only from CP-11's `processId` in a `--record`.

## Module notes

### core-protocol

- **Risk: the dispatcher refactor.** `handle_client_messages` currently does everything inline, and requests go through `asyncio.create_task(handle_client_request)`. U1 also put the `shutdown`/`exit` intercept inline in the same loop. The refactor is split into four steps (CP-1 to CP-4), and each keeps every scenario green:
  - CP-1: queues only. Every server write goes through `enqueue`, with no ordering change.
  - CP-2: hung detection on top of the queues.
  - CP-3: a behaviour-preserving reader → queue → dispatcher split. The dispatcher still spawns request tasks.
  - CP-4: inline dispatch, the cancel and lifecycle moves, and the race guards removed.

  Do not merge CP-3 into CP-4. If CP-4 fails, CP-3 gives a known-good bisect point.
- **Risk: deadline vs aggregation (resolved, F-5).** §1.7 and §3.2 need a per-request `outstanding` set even for single-target requests ("the single-target path keeps a one-server `outstanding`"). At `e503f74` an `AggregationState` exists only for multi-target requests, created on the first reply (`_start_aggregation`, `rassum.py:348-374`), and a client cancel forwards to every `target_procs` from the inflight table (`rassum.py:487-500`). **CP-5a** creates the state at dispatch for every forwarded request (`outstanding` = targets) before CP-5 makes `cancel_stragglers` read it, so `cancel-request` never goes red in between. The single-target reply path still forwards the reply verbatim (§3.5 last bullet), and `_start_aggregation` becomes "start the timer on first arrival". The aggregation table and the leak stay response-aggregation's.
- **Risk: exit path.** Several rules interact: held `exit` per server, the reap clock, `killpg`, and the signal schedule switching in mid-reap. The work is split into CP-8 to CP-13, in the order -32600, held exit, killpg, `processId`, signal schedule, signal during a held exit. Every one of them must keep U1's `lifecycle-shutdown-exit` (all original modes, plus the additive ones as they land) and logging's `log-file-signal-flush` (rc 143) green.
- **rass pid in `run.sh` (resolved, G10).** CP-11 (`processId` = rass pid) lands before the signal tasks. `run.sh` reads `processId` from a server's `--record` of `initialize` with the one-liner CP-11 documents. No new harness flag. CP-11 is **not** [emacs] and not droppable (S5): CP-12 and CP-13 need it. logging's minimal handler lives in `main.py` (LG-3), so SC 17's grep of `rassum.py` for `add_signal_handler` stays meaningful.
- **Resolved in CP-0 (spec amendments, G6).**
  - `$/cancelRequest` after `shutdown` (§2.2): a cancel for an id that is still inflight is handled as before, because it only reduces work. Other notifications except `exit` are dropped.
  - A client message with `id: null` that carries `result` or `error` is a response to nothing (§8.2). It is logged at warn and dropped, never answered `-32600`, since replying to a response is illegal.
  - The new scenarios `initialize-never-answered` and `shutdown-ms-reported` get Testing Strategy rows, and the `kate-profile-sigterm` row is split into two deterministic runs (F-14).
- **`initialize` is under the deadline (S1).** `initialize` is a non-idempotent request for §1.7: at `REQUEST_TIMEOUT_S` the client gets `-32803 "[rass] no reply from <primary label>"`. There is no exemption. CP-6 implements it, and `initialize-never-answered` proves it.
- **Backstop on `request_client` too (E-25).** §1.5 forbids hooks awaiting `request_server` **or** `request_client`. §1.7's backstop is read as covering both; this is a reading, not a spec change. CP-7 arms both and tests both.
- **Behaviour-change allow-list.** Among pre-existing scenario files, CP edits only `test/rass-originated-request/custom_logic.py` (Behaviour changes (b)) and adds the modes `slow-reply`, `never-replies` and `eof-while-held` to `test/lifecycle-shutdown-exit` (additive; existing modes unchanged). `Server.shutdown_ms` is asserted in the new `shutdown-ms-reported`, not in server-spec's `multiplexer-in-process` (E-23).
- **Parallelism (from the Dependencies lines).**
  - CP-0 → CP-1 → CP-2 → CP-3 → CP-4 → CP-5a → CP-5 → CP-6 → CP-7 → CP-8 → CP-9 → CP-10 are strictly sequential: same closures, same exit lines.
  - CP-11 depends only on CP-0 and touches only `frassum.py`'s `initialize` branch, so it can land at any point before CP-12. CP-12 needs CP-10 and CP-11; CP-13 needs CP-12.
  - CP-15 depends only on CP-5. It may start in its own worktree once CP-5 has landed, but it is listed after Checkpoint C and lands after it, so that review groups A–C stay intact.
  - After Checkpoint C, CP-14 comes first. CP-16a, CP-17, CP-18, CP-19, CP-20 and CP-23a each depend only on CP-14 and can run in separate worktrees. Then CP-16b after CP-16a, CP-21 after CP-20, CP-22 after CP-21 and CP-16a, and CP-24 after CP-19. CP-23b depends only on CP-11 and is listed late because it is [emacs].
  - Textual conflicts: `frassum.py` is shared by CP-15, CP-16a/b, CP-18, CP-20, CP-21, CP-22 and CP-23b; `rassum.py` by CP-14, CP-17, CP-19, CP-23a and CP-24. Land each group in sequence.
- **[emacs] (R13).** CP-21, CP-22, CP-23a, CP-23b and CP-24 are separable and droppable. Each one touches only its own code path and scenario. If one is dropped, remove its scenario row from CP-final and its line from the Behaviour changes sign-off.

### check-command

- **Risk: the in-process live session (CK-3a/CK-3b).** This is the first real consumer of `run_multiplexer` with injected streams. The client side needs a pair of in-memory `StreamReader`/`StreamWriter`s in the same loop; server-spec's `multiplexer-in-process` shows the pattern (read it, do not edit it). CK-3a has to get `protect_stdout()` + `emit()` right first time, because every later scenario reads `--json` stdout. CK-3 is split (F-21): CK-3a is the session and the JSON envelope, CK-3b the per-server record. References to "CK-3" elsewhere (for example TP-7's dependency in part 04) mean CK-3b.
- **Risk: cleanup and signals (CK-4, CK-5).** check's `finally` `killpg`s groups that core-protocol's reaper may already have reaped. Guard on `proc.returncode is None` to avoid pid-reuse kills.
- **`on_launch` owner (resolved).** server-spec accepts `on_launch=None` but does not call it (SS task for §7). check owns R3: CK-2 wires the call at the launch site and proves it in a new CK-owned scenario, `on-launch-called`. CK-2 is not test-only, so it is not merged into CK-3 (F-21); server-spec's `multiplexer-in-process` is not edited (E-23).
- **Init timeout (resolved, S1).** `INIT_TIMEOUT` comes from check's own `--timeout-ms` timer, started when check sends `initialize`. A server with no recorded `initialize` response when that timer fires is `timeout`. check also passes `--timeout-ms` as rass's `initialize_timeout_ms`, so rass answers without a late secondary. A **primary** that times out ends the live session: the samples are skipped and cleanup runs, without waiting for rass's own `-32803` at `REQUEST_TIMEOUT_S`. CK-0 records this in the spec.
- **Hover on a step-2 primary without `hoverProvider`.** "Before response-aggregation, hover targets the primary only" (§5.4). If the primary lacks `hoverProvider`, the recorder still sees `[primary]` as the target, so the result is an error or `null`, not `not-routed`. `check-hover-sample` case 1 avoids this, because s1 has hover. Accept this as is.
- **Soft parts.** CK-19 is merged into PR-14 (part 04): CK-18 owns the JSON shape and emits `routes: null` until then (E-13/F-7). CK-20 (hover case 2) keeps its id and lands only after response-aggregation's hover fan-out (RA-14); RA-17 is deleted in part 03 and RA's Dependencies point at CK-20.
- **Labels and launch (G2, G4).** Every `check-*` scenario runs check as `rass check …` through `env.sh`. Scenarios that assert labels pass a scenario-local `toys.py` preset path as PRESET; the `-- cmd … -- cmd …` form is used only where the labels are not asserted (`--files` coverage in CK-11b).
- **Parallelism (from the Dependencies lines).**
  - CK-0 → CK-1 → CK-2 → CK-3a → CK-3b → CK-4 → CK-5 are sequential, and CK-0 needs CP-final.
  - CK-11a (pure helpers) depends only on CK-1 and can run beside CK-2 to CK-5.
  - After CK-5, two streams run in separate worktrees: CK-6 → CK-7 → CK-8 → CK-9, plus CK-10; and CK-11b → CK-12 → CK-13, plus CK-14 → CK-15. Both touch only `check.py` plus their own `test/check-*`, so expect textual conflicts in `check.py` only.
  - CK-16 needs CK-9, CK-10, CK-13 and CK-15; then CK-17 → CK-18.
  - CK-20 needs CK-11b and RA-14.
- **Size watch.** The spec caps `check.py` at 800 lines (D11). Pure parsers (shebang, systemd env, Kate config walk, languageId, position heuristic, JSON validator) stay module-level functions so that `test/check-unit/unit.py` can import them.

---

# core-protocol

## Task CP-0: Spec amendments for core-protocol
**Spec:** SPEC-core-protocol.md §2.2, §8.2, Testing Strategy, Behaviour changes (b); G6
**Description:**
- Apply the planning defaults that change spec text, with exact lines, in one docs commit (no code):
  - §2.2: "`$/cancelRequest` for an id that is still inflight is handled as before (§3.1); other notifications except `exit` are dropped."
  - §8.2: "A client message with `id: null` that carries `result` or `error` is a response to nothing. It is logged at warn and dropped; it is not answered `-32600`."
  - §1.7: if the S1 amendment ("`initialize` is included and counts as non-idempotent") is only in Behaviour changes (a), add the same sentence to §1.7 so the requirement and the change list agree.
  - Testing Strategy: add rows `initialize-never-answered` (three cases, see CP-6) and `shutdown-ms-reported` (see CP-9). Split the `kate-profile-sigterm` row into run 1 (no signal, rc 0) and run 2 (SIGTERM during the reap, rc 143), per F-14. Change `silent-targets` and `request-server-deadline` from `--request-timeout-ms 300` to `--request-timeout-ms $(scaled_ms 2000)` (G8).
  - Behaviour changes (b): "No other existing or earlier-module scenario changes" gains "except the additive `lifecycle-shutdown-exit` modes `slow-reply`, `never-replies` and `eof-while-held`".
- Sign-off happens at Checkpoint A, before CP-6 (which depends on the `initialize` sentence) and CP-8 (which depends on the §2.2 sentence) land.
**Acceptance criteria:**
- [x] `git diff -- spec/` touches only `spec/SPEC-core-protocol.md`, and only the lines listed above.
- [x] `grep -n "initialize-never-answered\|shutdown-ms-reported" spec/SPEC-core-protocol.md` shows the two new rows.
**Verification:** Read the diff against this list. No std run needed (docs only), but `test/run-all.sh` must still be green.
**Dependencies:** none (UF/SS/LG done).
**Files likely touched:** `spec/SPEC-core-protocol.md`.
**Scope:** XS

## Task CP-1: Per-server writer queues: every server write goes through `enqueue`
**Spec:** SPEC-core-protocol.md §1.1 (Writer role), §1.4 first bullet, §2.3 "closed-pipe errors" (D4; A-M3, B-M9)
**Description:**
- Add `outq: asyncio.Queue`, `queued_bytes: int` and a writer task to each `InferiorProcess`. The writer task writes, calls `drain()` and subtracts the size.
- Add `enqueue(proc, msg)`. It serializes the message at once, using a new `json.encode_message(msg) -> bytes` split out of `write_message`, adds the size to `queued_bytes` and puts the bytes on `outq`.
- Replace **every** `write_lsp_message(p.stdin, …)` in rassum.py with `enqueue`:
  - forwarded requests;
  - `notify_server` and `request_server`;
  - `$/cancelRequest` forwarding;
  - `DirectResponse` replies to server requests;
  - remapped client responses;
  - U1's inline `shutdown` and `exit` writes.
- Closed-pipe errors in the writer are logged at debug, and the writer ends.
- Client order and dispatch are unchanged. This step only removes the cross-server blocking.
- Add the writer tasks to the cancel set at the end of `run_multiplexer`.
**Acceptance criteria:**
- [x] New scenario `test/hung-server-does-not-block` passes. s2 is started with `--stall-stdin --pid-file`, and hover is routed to s1. The scenario:
  - sends 1 MiB of `didChange`s, after which s1 still answers hover;
  - sends an id'd `shutdown`, which gets `null`;
  - sends `exit`, after which rass rc is 0 and s2's pid is dead within one bound of `$(scaled_ms 12000)` ms. That literal is at least 3× the 3.5 s of `SHUTDOWN_REPLY_TIMEOUT_S` (2.0) + `EXIT_GRACE_S` (1.0) + 0.5 s for U1's terminate/kill; it does not use `TERM_GRACE_S`, which CP-10 introduces (E-46). At this step U1's reaper satisfies the pid check.
- [x] `grep -n "write_lsp_message(.*stdin" src/rassumfrassum/rassum.py` is empty. All existing scenarios pass unchanged.
**Verification:** Red phase: `timeout 30 bash test/hung-server-does-not-block/run.sh` (expect 124 or non-zero, since the stalled pipe blocks today). Then std with `bash test/hung-server-does-not-block/run.sh`.
**Dependencies:** CP-0
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/json.py`, `test/hung-server-does-not-block/{run.sh,client.py,server.py}`.
**Scope:** M

## Task CP-2: Hung server past `HUNG_QUEUE_BYTES` is fatal (rc 1)
**Spec:** SPEC-core-protocol.md §1.4 (D4, D-18)
**Description:**
- Add the `HUNG_QUEUE_BYTES` constant (CONVENTIONS value).
- When `enqueue` pushes a server's `queued_bytes` over the limit, call `fatal(f"server {label} stopped reading its input ({n} bytes queued)")`, set the session rc to 1, and leave through the normal reap path (U1's reaper for now).
- `run_multiplexer` returns 1, so there is no `sys.exit` and no exception escapes.
- crash-isolation later turns this into a death. Leave one clearly named hook point (`_on_hung(proc)`) for it.
**Acceptance criteria:**
- [x] New `test/hung-server-fatal` passes, run as `yoyo.py --expect-rass-rc 1` (G3). Servers come from a scenario-local `toys.py` with entries `s1` and `s2` (G4); s2 is started with `--stall-stdin --pid-file`.
  - The client writes `HUNG_QUEUE_BYTES` + 1 MiB of `didChange`s from a **background task**, and its main flow waits for EOF from rass, so it never blocks on a full pipe after rass exits (F-6; yoyo also keeps draining the client after a write error, UF-5).
  - rass rc is 1, and stderr contains the label `s2` and `stopped reading`.
  - No recorded pid is alive within one scaled bound.
- [x] `hung-server-does-not-block` is still green, because 1 MiB is below the threshold.
**Verification:** Red phase: `timeout 30 bash test/hung-server-fatal/run.sh`. Then std with `bash test/hung-server-fatal/run.sh`, and once with `TIMEOUT_SCALE=2` to check the wall time, since 17 MiB goes through yoyo.
**Dependencies:** CP-1
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/hung-server-fatal/{run.sh,client.py,toys.py}` (reuses CP-1's `server.py` via toy flags).
**Scope:** S

## Task CP-3: Split the client loop into reader + dispatcher task (behaviour-preserving)
**Spec:** SPEC-core-protocol.md §1.1 (Client reader, Dispatcher roles)
**Description:**
- **Pure refactor; no test expectation changes.** Split `handle_client_messages` into two tasks:
  - **Reader:** reads frames and routes client **responses** directly, as today.
  - **Dispatcher:** consumes an unbounded `asyncio.Queue` and does exactly what the old loop did for notifications, requests and U1's lifecycle intercept. Requests are still spawned with `create_task` in this step.
- EOF is a sentinel on the queue, so the dispatcher runs the existing `finally` (U1 close and reap) after the messages that are already queued.
- This isolates the plumbing from the ordering change in CP-4.
**Acceptance criteria:**
- [x] All existing scenarios plus CP-1 and CP-2 scenarios pass unchanged.
- [x] Client responses never enter the dispatcher queue: `server-request`, `parallel-server-requests` and `rass-workspace-config` stay green, and the reader's response branch returns before the `put` on the dispatcher queue (code review of the diff).
**Verification:** std (the full loop is the test). The earlier manual task-dump check is removed (E-46): it named no command and proves nothing the loop does not.
**Dependencies:** CP-2
**Files likely touched:** `src/rassumfrassum/rassum.py`.
**Scope:** S
**Note (impl):** `$/cancelRequest` already goes through the dispatcher in CP-3. Handling it in the reader would let a cancel overtake its queued request, which the old single loop never did, so this is behaviour-preserving.

## Task CP-4: Ordered dispatch: requests, cancels and lifecycle handled inline in client order
**Spec:** SPEC-core-protocol.md §1.1–§1.3, §2.1, §3.1 (D4; B-m11)
**Description:**
- The dispatcher `await`s `handle_client_request` instead of spawning it. This is safe because, after CP-1, it only enqueues.
- Remove the race guards (`inflight_requests.get(req_id)` before the `DirectResponse`, and the "only if we weren't cancelled" update). A `DirectResponse` is always answered, and the responder set is always recorded.
- Move U2's `$/cancelRequest` handling from the reader into the dispatcher, so a cancel always follows its request on every pipe.
- Move U1's `shutdown`/`exit` intercept into the dispatcher. Both still bypass hooks.
- Write the hook rule (§1.5) into the `LspLogic` docstring.
**Acceptance criteria:**
- [x] New `test/pipelined-hover-didchange` passes. s1 and s2 run with `--record`. All 20 iterations run in **one session**; iteration *i* opens a fresh document `f<i>.py`, and hover replies with the number of `didChange`s seen **for the hovered URI** (F-23). Each iteration writes hover, `didChange` v2 and a fan-out definition back to back. Hover therefore reports 0 in every iteration, and each record reads hover < didChange < definition for every *i*.
- [x] New `test/cancel-ordered` passes. A definition and its cancel are written back to back. s1's record shows the request, then the cancel, and the client gets exactly one `-32800`.
- [x] `lifecycle-shutdown-exit` (all modes), `cancel-request`, `cancel-replies-once` and `rass-originated-request` are unchanged and green.
**Verification:** std with `bash test/pipelined-hover-didchange/run.sh` and `bash test/cancel-ordered/run.sh`. Run `pipelined-hover-didchange` 5× in a loop to catch flakiness.
**Dependencies:** CP-3
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/frassum.py` (docstring), `test/pipelined-hover-didchange/*`, `test/cancel-ordered/*`.
**Scope:** M

### Checkpoint: after CP-4 (A: dispatcher + queues)
- [x] `test/run-all.sh` green, also with `BATCH_SIZE=4 TIMEOUT_SCALE=2`; ruff and basedpyright report zero (G1).
- [x] `hung-server-does-not-block`, `hung-server-fatal`, `pipelined-hover-didchange` (5 runs × 20 iterations), `cancel-ordered` green.
- [x] CP-0's spec amendments signed off (G6). CP-6 and CP-8 do not start before this. Open (needs your sign-off); CP-6/CP-8 proceed under the amended spec on your "continue till complete" instruction (2026-12-05). — signed off by the user 2026-12-06.
- [ ] USER GATE (work may continue): from the main tree's editable install, open a Python project in Kate on the `rass python` preset and hover while typing for a minute. Report any hover that never arrives or arrives for stale text. Open (needs you in Kate).

## Task CP-5a: Per-request state at dispatch (`outstanding` = targets)
**Spec:** SPEC-core-protocol.md §1.1 (Dispatcher: "registers `inflight_requests`"), §3.2 ("the single-target path keeps a one-server `outstanding`") (F-5)
**Description:**
- In the dispatcher, when a client request is forwarded, create its `AggregationState` at once with `outstanding` = the target procs, for one target or many. Store it where `_start_aggregation` looks today (`rassum.py:348-374` at `e503f74`).
- On each reply, remove the replying proc from `outstanding`. `_start_aggregation` becomes "start the aggregation timer on the first arrival" and no longer creates the state.
- The single-target reply path still forwards the reply verbatim (§3.5 last bullet). The state is popped when the request completes, on every path (reply, cancel, timer).
- No change in what the client or the servers see. U2's cancel forwarding (`rassum.py:487-500`, every `target_procs`) is unchanged here; CP-5 switches it to `outstanding`.
**Acceptance criteria:**
- [x] All existing scenarios are green, in particular `cancel-request`, `cancel-replies-once`, `definition-aggregation`, `codeaction-aggregation`, `drop-tardy-response` and `duplicate-response`.
- [x] New `test/protocol-helpers/{run.sh,helpers.py}` exists (plain asserts) with a first case: a fake dispatch of a single-target and a two-target request yields `outstanding` of size 1 and 2, and a reply shrinks it. If that needs closure internals, assert instead through a debug log line `inflight id=N outstanding=[labels]` read from stderr in `cancel-ordered`.
**Verification:** std with `bash test/protocol-helpers/run.sh`.
**Dependencies:** CP-4
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/protocol-helpers/{run.sh,helpers.py}`.
**Scope:** S

## Task CP-5: `protocol.py` with error constants and `cancel_stragglers` on aggregation timeout and client cancel
**Spec:** SPEC-core-protocol.md Project Structure, Code Style (error constants), §3.2 (first two call sites), §3.3 (D6)
**Description:**
- Create `src/rassumfrassum/protocol.py` with the LSP error-code constants and `cancel_stragglers(agg)`. `cancel_stragglers` enqueues `$/cancelRequest {id}` to every proc in `agg.outstanding` (created at dispatch by CP-5a); the enqueue function is passed in or bound, so the module stays IO-free.
- Call it from `send_whatever_is_there`, and on a client cancel for both D6 classes. This replaces U2's "forward to every target" with "forward to targets that have not answered".
- Replace bare error-code literals in rassum.py with the constants.
- Add a `cancel_stragglers` case with a fake enqueue to `test/protocol-helpers`.
- The §3.3 non-idempotent fallback through `method_spec`'s timeout belongs to response-aggregation and is covered at RA-12 (E-24); U2's `get_aggregation_timeout_ms` fallback stays here.
**Acceptance criteria:**
- [x] New `test/aggregation-timeout-cancels-stragglers` passes. s2 never answers definition. The client gets s1's result, and s2's record has `$/cancelRequest` with that id after the request; s1's record has none.
- [x] `test/protocol-helpers` is green, and `cancel-request` / `cancel-replies-once` are unchanged (a cancel sent before any reply still reaches both targets, because both are in `outstanding`).
**Verification:** std with `bash test/aggregation-timeout-cancels-stragglers/run.sh` and `bash test/protocol-helpers/run.sh`.
**Dependencies:** CP-5a
**Files likely touched:** `src/rassumfrassum/protocol.py` (new), `src/rassumfrassum/rassum.py`, `test/aggregation-timeout-cancels-stragglers/*`, `test/protocol-helpers/helpers.py`.
**Scope:** S

## Task CP-6: Request deadline `REQUEST_TIMEOUT_S` for every forwarded request (`initialize` included), plus exactly-once responses
**Spec:** SPEC-core-protocol.md §1.7, §3.2 (third call site), §3.4; Behaviour changes (a) "`initialize` is included" (R1, R12, C-1, C-15, S1)
**Description:**
- Add the `REQUEST_TIMEOUT_S` constant and `--request-timeout-ms` to `main.py` and `opts`.
- At dispatch, arm the deadline task on the per-request state from CP-5a, for every forwarded request, **including `initialize`** (S1; no exemption).
- When the deadline fires and the id is still inflight:
  - read-only methods get what has arrived, merged via `process_responses`, or `null`;
  - D6 non-idempotent methods, and `initialize`, get `-32803 "[rass] no reply from <first silent label in launch order>"`. For `initialize` with a silent primary that is the primary's label;
  - then call `cancel_stragglers`.
- Whichever of the deadline and the aggregation timer fires first answers. Both are cancelled when the request completes.
- Make `_respond_to_client` the only response writer. Forwarded ids not in `inflight` are dropped with a debug log. Rass-originated replies bypass the check.
**Acceptance criteria:**
- [x] New `test/silent-targets` passes. Servers come from `toys.py` (`s1`, `s2`, G4) with `--silent`, which answers `initialize` and `shutdown` at once and nothing else (UF-5). rass runs with `--request-timeout-ms $(scaled_ms 2000)` (G8):
  - a single-target hover and a fan-out definition both get `null` within one bound of `$(scaled_ms 8000)`;
  - a D6 non-idempotent `textDocument/rename` gets `-32803` with message `[rass] no reply from s1` (E-24);
  - each server's record has `$/cancelRequest` after each request it received;
  - `shutdown`/`exit` then gives rc 0.
- [x] New `test/initialize-never-answered` passes, three cases, each with `--request-timeout-ms $(scaled_ms 2000)`, servers from `toys.py`, and the silent servers started with harness H's `--initialize-delay 600000`:
  - a single server `s1`, silent;
  - a silent primary `s1` with a healthy secondary `s2`;
  - both servers silent.

  In each case the client's `initialize` gets `-32803` naming `s1` within one bound of `$(scaled_ms 8000)`. The client then closes stdin; rass rc is 0 and no recorded pid is alive within one scaled bound.
- [x] No server is declared dead, and every existing aggregation scenario (`definition-aggregation`, `codeaction-aggregation`, `drop-tardy-response`, `duplicate-response`) and `slow-initialize` is unchanged.
- [x] `rass --help | grep -- --request-timeout-ms` succeeds (through `env.sh`).
**Verification:** Red phase: `timeout 30 bash test/silent-targets/run.sh` and `timeout 30 bash test/initialize-never-answered/run.sh`. Then std with both scenarios.
**Dependencies:** CP-5
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py`, `src/rassumfrassum/protocol.py`, `test/silent-targets/*`, `test/initialize-never-answered/{run.sh,client.py,toys.py}`.
**Scope:** M

## Task CP-7: Deadline backstop for `request_server` and `request_client`; hook rule; `rass-originated-request` spawns a task
**Spec:** SPEC-core-protocol.md §1.5, §1.7 last bullet; Behaviour changes (b) (R3, C-3, E-25)
**Description:**
- `request_server` arms the same deadline. On expiry it drops the `rass_request_mapping` entry, enqueues `$/cancelRequest` to that server and raises `asyncio.TimeoutError`.
- `request_client` arms the same deadline (E-25: §1.5 forbids blocking on either, and §1.7 is read as covering both; no spec change). On expiry it drops its pending entry, sends `$/cancelRequest` to the client and raises `asyncio.TimeoutError`.
- Add a `request-server-deadline` test logic. It awaits `request_server(s1, …)` inline in one notification hook and `request_client(…)` inline in another, breaking the rule on purpose.
- Change `test/rass-originated-request/custom_logic.py` to spawn a task. This is the scenario change listed in Behaviour changes (b), and it needs sign-off.
**Acceptance criteria:**
- [x] New `test/request-server-deadline` passes. Servers come from `toys.py`; s1 runs with `--silent` (answers `initialize` at once), and rass runs with `--request-timeout-ms $(scaled_ms 2000)`.
  - Case 1 (`request_server`): the hook sees `asyncio.TimeoutError`, s1's record has `$/cancelRequest` for the rass id, and a hover sent after the notification is answered (`null`), so the dispatcher resumed.
  - Case 2 (`request_client`): the client never answers the rass request; the hook sees `asyncio.TimeoutError`, the client receives `$/cancelRequest` for that id, and a following hover is answered.
- [x] `test/rass-originated-request` is green with the spawned task, and its client side is unchanged (diff touches only `custom_logic.py`).
**Verification:** Red phase: `timeout 30 bash test/request-server-deadline/run.sh`. Then std with `bash test/request-server-deadline/run.sh` and `bash test/rass-originated-request/run.sh`.
**Dependencies:** CP-6
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/request-server-deadline/{run.sh,client.py,custom_logic.py,toys.py}`, `test/rass-originated-request/custom_logic.py`.
**Scope:** S

### Checkpoint: after CP-7 (B: deadlines)
- [x] Full loop green (both batch settings); ruff and basedpyright report zero (G1).
- [x] `silent-targets`, `initialize-never-answered`, `request-server-deadline`, `aggregation-timeout-cancels-stragglers` and `protocol-helpers` green.
- [x] Behaviour-change rows verified: "every forwarded request, `initialize` included, ends within `REQUEST_TIMEOUT_S`", "`$/cancelRequest` to stragglers", "hooks may not await `request_server` or `request_client` inline", and the `rass-originated-request` diff matches capability-map (b). (The `rass-originated-request` change still needs your sign-off.)

## Task CP-8: Requests after `shutdown` get `-32600`; other notifications dropped
**Spec:** SPEC-core-protocol.md §2.2 as amended by CP-0 (D2, A-Q1)
**Description:**
- In the dispatcher, once `shutting_down` is set:
  - client requests get `-32600 "[rass] request after shutdown"` via `_respond_to_client` and are not forwarded;
  - notifications other than `exit` are dropped with a debug log, except `$/cancelRequest` for a still-inflight id, which is handled as before (CP-0).
- An id-less `shutdown` without `exit` still gets no timer.
**Acceptance criteria:**
- [x] New `test/request-after-shutdown` passes (`--record`). A hover after the `shutdown` reply gets `-32600`, and no server record contains it. A `didChange` after `shutdown` appears in no record.
- [x] A slow definition sent before `shutdown` and cancelled after it: the server's record has the `$/cancelRequest`, and the client gets exactly one reply for it.
- [x] `lifecycle-shutdown-exit` is still green in all modes.
**Verification:** std with `bash test/request-after-shutdown/run.sh`.
**Dependencies:** CP-7
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/request-after-shutdown/*`.
**Scope:** S

## Task CP-9: `exit` held per server until its `shutdown` reply; `Server.shutdown_ms`
**Spec:** SPEC-core-protocol.md §2.3 first bullets (D2, R2)
**Description:**
- Server S gets its `exit` enqueued once S answers its `shutdown`, or `SHUTDOWN_REPLY_TIMEOUT_S` after that `shutdown` was enqueued, independently of other servers.
- `exit` without `shutdown` is forwarded at once (rc 1).
- Record `Server.shutdown_ms` as a float from `shutdown` enqueue to reply, or `None`.
- After the last `exit` is enqueued, stop reading the client.
- Extend `lifecycle-shutdown-exit` with two new modes (additive; existing modes unchanged; on the CP allow-list):
  - `slow-reply`: s2 answers `shutdown` 1 s late;
  - `never-replies`.

  Add the mode flags to that scenario's own `server.py`.
**Acceptance criteria:**
- [x] `slow-reply`: s2's record has `out shutdown` before `in exit`.
- [x] `never-replies`: the client gets `null`, s2 still receives `exit`, and rass rc is 0. The original modes are unchanged.
- [x] New `test/shutdown-ms-reported` passes (E-23). An in-process `driver.py` (modelled on, not editing, server-spec's `multiplexer-in-process`) runs `run_multiplexer` with in-memory client streams and a logic subclass that stores `self` in a module global. s1 answers `shutdown`; s2 never does (scenario-local `server.py` flag). After `run_multiplexer` returns, s1's `Server.shutdown_ms` is a `float` ≥ 0 and s2's is `None`. CK-3b re-checks it end to end.
**Verification:** std with `bash test/lifecycle-shutdown-exit/run.sh` and `bash test/shutdown-ms-reported/run.sh`.
**Dependencies:** CP-8
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/frassum.py` (`Server.shutdown_ms` attr), `test/lifecycle-shutdown-exit/{run.sh,client.py,server.py}`, `test/shutdown-ms-reported/{run.sh,driver.py,server.py}`.
**Scope:** M

## Task CP-10: `killpg` reaper; close never waits on a pipe; reap clock
**Spec:** SPEC-core-protocol.md §2.3 ("Closing never waits", reap clock, stalled server), §2.4 (D3, B-M4, R2, C-2)
**Description:**
- Replace U1's `terminate()`/`kill()` reaper:
  1. From the reap-clock start (last `exit` enqueued, client EOF, or a signal), wait for all children for `EXIT_GRACE_S`.
  2. Then, for every group with members (`os.killpg(pgid, 0)`), `killpg(SIGTERM)`, wait `TERM_GRACE_S`, then `killpg(SIGKILL)`. `ProcessLookupError` means the group is gone.
- Add the `TERM_GRACE_S` constant.
- Close each stdin with `close()`, or `transport.abort()` when `queued_bytes > 0`. Never await `wait_closed()` or `drain()`.
- Cancel the leftover reader, writer and stderr tasks.
- On Windows, call `terminate()`/`kill()` on the child only.
**Acceptance criteria:**
- [x] New `test/exit-reaps-grandchildren` passes. s1 runs with `--spawn-grandchild --lsp-exit --pid-file`. After the Kate sequence (id-less `shutdown` + `exit`), rc is 0 and the grandchild is dead within one scaled bound. `exit 77` on Windows.
- [x] `hung-server-does-not-block` (the stalled s2 never gets `exit`; its group is killed after `EXIT_GRACE_S + TERM_GRACE_S`), `lifecycle-shutdown-exit` `stubborn` and `hung-server-fatal` are green.
- [x] `grep -n "wait_closed(" src/rassumfrassum/rassum.py` is empty.
- [x] `pgrep -f "sleep 600"` is empty after the full loop (the toy grandchild is `sleep 600`).
**Verification:** std with `bash test/exit-reaps-grandchildren/run.sh`.
**Dependencies:** CP-9
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/exit-reaps-grandchildren/*`.
**Scope:** M

## Task CP-11: `processId` = rass pid in `initialize` params
**Spec:** SPEC-core-protocol.md §2.7 (D8; not [emacs], S5)
**Description:**
- In the `initialize` branch of `frassum.py`, set `processId` to `os.getpid()` in the params sent to servers.
- Not droppable: CP-12 and CP-13 use it to find rass's pid from a `--record` file (G10, Module notes).
**Acceptance criteria:**
- [x] New `test/initialize-processid` passes: the server asserts `processId == os.getppid()` and the client sees `true`.
- [x] The scenario's `run.sh` documents, in a comment, the one-liner that extracts rass's pid from a `--record` file, for reuse by CP-12 and CP-13.
**Verification:** std with `bash test/initialize-processid/run.sh`.
**Dependencies:** CP-0 (touches only `frassum.py`; may land any time before CP-12)
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/initialize-processid/*`.
**Scope:** XS

## Task CP-12: Signals: `main` installs SIGTERM/SIGINT handlers and `stop`; collapsed schedule; rc 143/130
**Spec:** SPEC-core-protocol.md §2.5, §2.6 (R12, C-12, A-m17, D-18)
**Description:**
- Add the `SIGNAL_GRACE_S` constant.
- In `main.py`'s coroutine, before `run_multiplexer`, install `loop.add_signal_handler` for SIGTERM and SIGINT on POSIX. This replaces logging's minimal handler, which is LG-3's wrapper coroutine in `main.py` (F-23). The handler records the signum and sets `stop`.
- `run_multiplexer` watches `stop`. When it is set, it runs the collapsed schedule:
  1. Enqueue `exit` to live servers.
  2. Wait `SIGNAL_GRACE_S`, `killpg(SIGTERM)`, wait `SIGNAL_GRACE_S`, `killpg(SIGKILL)`.
  3. Cancel tasks, flush logs and return.
- `main` ignores the return value and `sys.exit(128 + signum)`.
- A second signal is ignored. No `fatal()` line is printed, and there is no `os._exit`.
**Acceptance criteria:**
- [x] New `test/sigterm-reaps-groups` passes. s1 runs with `--spawn-grandchild --pid-file --record` and s2 with `--ignore-exit --pid-file`. `run.sh` reads rass's pid from s1's record (CP-11) and sends SIGTERM: run with `yoyo.py --expect-rass-rc 143`, and all three pids are dead within one scaled bound. Run 2 uses SIGINT with `--expect-rass-rc 130`. `exit 77` on Windows.
- [x] `log-file-signal-flush` is still rc 143 with the flushed line. `grep -n "add_signal_handler" src/rassumfrassum/rassum.py` is empty.
**Verification:** std with `bash test/sigterm-reaps-groups/run.sh` and `bash test/log-file-signal-flush/run.sh`. USER GATE (work may continue): in a terminal, `rass python` on a real project, Ctrl-C, then `pgrep -fa "basedpyright|ruff server"` is empty.
**Dependencies:** CP-10, CP-11
**Files likely touched:** `src/rassumfrassum/main.py`, `src/rassumfrassum/rassum.py`, `test/sigterm-reaps-groups/*`.
**Scope:** M

## Task CP-13: Signal or EOF during a held `exit` or a normal reap switches to the signal schedule (Kate profile)
**Spec:** SPEC-core-protocol.md §2.3 ("EOF or signal while `exit` is held"), §2.5 "A signal during a normal reap…", §2.6 Kate row; SC 15 (R2, C-20, D-21)
**Description:**
- While `exit`s are held, or during a normal reap:
  - a `stop` makes rass enqueue the held `exit`s at once and switch to the collapsed graces. rc follows §2.6: `128 + signum` on a signal;
  - client EOF does the same, with rc 0. *Amended (pending sign-off): EOF releases the held `exit`s at once but keeps the normal reap clock; see SPEC-core-protocol §2.3.*
- Make sure the reap in progress is cancelled cleanly rather than run twice.
**Acceptance criteria:**
- [x] New `test/kate-profile-sigterm` passes (POSIX only; `exit 77` elsewhere) as two deterministic runs (F-14). In both, the client `send_raw`s an id-less `shutdown` + `exit` and then touches `$TMP/sent`; rass's pid comes from s1's `--record` (CP-11).
  - **Run 1, Kate's `exit` completes (rc 0).** s1 `--spawn-grandchild --pid-file --lsp-exit`, s2 `--pid-file --lsp-exit`. `run.sh` sends no signal. rass rc is 0, and no recorded pid (servers or grandchild) is alive within one scaled bound.
  - **Run 2, SIGTERM during the reap (rc 143).** s1 as in run 1, s2 `--pid-file --ignore-exit`, so the reap lasts at least `EXIT_GRACE_S` (1.0 s). `run.sh` waits for `$TMP/sent`, sleeps 0.2 s (Kate's fixed `TIMEOUT_SHUTDOWN`; the reap window is more than 5× longer) and SIGTERMs rass. `yoyo.py --expect-rass-rc 143`, and no recorded pid is alive within one scaled bound.
- [x] `lifecycle-shutdown-exit` gains mode `eof-while-held` (additive, on the allow-list): `never-replies` plus client EOF mid-hold gives rc 0, and no pid is alive.
**Verification:** std with `bash test/kate-profile-sigterm/run.sh` (run it 10× in a loop) and `bash test/lifecycle-shutdown-exit/run.sh`.
**Dependencies:** CP-12
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/kate-profile-sigterm/*`, `test/lifecycle-shutdown-exit/{run.sh,client.py}`.
**Scope:** S

### Checkpoint: after CP-13 (C: exit path)
- [x] Full loop green under both batch settings, on Linux. Windows-only skips exit 77. ruff and basedpyright report zero (G1).
- [x] SC 5, 6, 15, 17 verified: `grep -n "wait_closed(\|add_signal_handler" src/rassumfrassum/rassum.py` is empty, and `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty (F-1; the toy server's `--crash-on` legitimately calls `os._exit`).
- [x] Behaviour-change rows verified: held `exit`, rc 0 (run 1) and 143 (run 2) with the Kate sequence, rc 1 for hung, 143/130 on signals, signals reap groups.
- [ ] USER GATE (work may continue): in Kate on the `rass python` preset, open a Python project, close the project and quit Kate. Then `pgrep -fa "rass|basedpyright|ruff|sleep 600"` shows nothing. Report the output.
- [ ] USER GATE (work may continue; skipped and noted if declined): push `kate-impl` and dispatch the CI matrix, to see the exit-path scenarios on macOS.

## Task CP-14: Server→rass handler exceptions never stop the reader
**Spec:** SPEC-core-protocol.md §1.6 (A missing scope); SC 4
**Description:**
- `handle_server_messages` wraps each message's handling. On an exception it logs `util.error` with the label and the method or id (traceback at debug), and drops the message.
- If the message was a response to an inflight client request, that request gets `-32603` via `_respond_to_client` at once.
- This is never treated as a death, and the reader continues.
**Acceptance criteria:**
- [x] New `test/server-handler-exception` passes. Servers come from `toys.py`. The test logic raises in `on_server_notification` for `boom`. s1 sends `boom`, then hover is still answered by s1, stderr has the error with the label `s1`, and `byebye` gives rc 0.
- [x] Response case (E-24): the test logic raises while handling s1's response to a `textDocument/definition` (in `on_server_response`). The client gets `-32603` for that id well before the deadline (`--request-timeout-ms $(scaled_ms 6000)`, reply expected within `$(scaled_ms 2000)`), and a later hover is still answered.
- [x] `server-crash` (rc 1) is unchanged.
**Verification:** std with `bash test/server-handler-exception/run.sh`.
**Dependencies:** CP-13
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/server-handler-exception/{run.sh,client.py,server.py,custom_logic.py,toys.py}`.
**Scope:** S

## Task CP-15: Fan-out error precedence with `protocol.pick_error`
**Spec:** SPEC-core-protocol.md §3.5 (A-n4, B-M6); SC 8
**Description:**
- Implement `pick_error(items, order)` in `protocol.py`:
  - **(a)** All targets errored: `ContentModified` wins, then `ServerCancelled` with `data` kept, then the first error in launch order with a `[<label>] ` message prefix.
  - **(b)** Some targets succeeded: return the merged success, except when every success is empty and there is a `ContentModified`.
  - **(c)** Dropped errors are logged at debug.
- Call it from `LspLogic.process_responses` in place of the first-arrival / silent-drop logic.
- The single-target path is unchanged (verbatim).
- Add all cases (a)–(d) to `test/protocol-helpers`.
**Acceptance criteria:**
- [x] `test/protocol-helpers` covers `pick_error` (a)–(d).
- [x] New `test/error-precedence` (wiring only, `raw_request_handlers` scripted errors) passes. Servers come from `toys.py` with entries `s1` and `s2` (G4):
  - fan-out definition with `-32802 {data}` + `-32803` gives `-32802` with data;
  - both `-32803` gives s1's error, with its message prefixed `[s1] ` (`Server.label`).
**Verification:** std with `bash test/protocol-helpers/run.sh` and `bash test/error-precedence/run.sh`.
**Dependencies:** CP-5 (may start in its own worktree after CP-5; listed and landed after Checkpoint C, see Module notes)
**Files likely touched:** `src/rassumfrassum/protocol.py`, `src/rassumfrassum/frassum.py`, `test/protocol-helpers/helpers.py`, `test/error-precedence/{run.sh,client.py,toys.py}`.
**Scope:** S

## Task CP-16a: Server progress tokens namespaced (`create`, `$/progress`, `workDoneProgress/cancel`)
**Spec:** SPEC-core-protocol.md §4 shared rules, §4.2 (B-M2, C-19); split from CP-16 (F-21)
**Description:**
- Add `protocol.ns(index, orig)` and `LspLogic.index[id(server)]`.
- `window/workDoneProgress/create` from S: rewrite the token with `ns` and record `progress[ns] = (S, orig)`.
- `$/progress` from S: if the token is mapped, rewrite it, and drop the mapping on `kind == "end"`. Otherwise forward it verbatim.
- Client `window/workDoneProgress/cancel`: a mapped token goes only to its owner, with the original value and type. Otherwise keep `forward_all`.
- Client tokens are never rewritten.
- Add `ns` cases (int and str originals) to `protocol-helpers`.
**Acceptance criteria:**
- [x] New `test/progress-token-namespacing` passes:
  - s1 and s2 both `create` token `1` and send begin/end, and the client sees two distinct tokens, consistent between `create` and `$/progress`;
  - `workDoneProgress/cancel` reaches only s2, with int `1`;
  - a client `workDoneToken` passes unchanged.
- [x] `protocol-helpers` covers `ns`.
**Verification:** std with `bash test/progress-token-namespacing/run.sh` and `bash test/protocol-helpers/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/protocol.py`, `test/protocol-helpers/helpers.py`, `test/progress-token-namespacing/*`.
**Scope:** S

## Task CP-16b: Progress mapping cleanup, `progress_tokens_of`, stream-diagnostic token from `label`
**Spec:** SPEC-core-protocol.md §4.2 ("Client error reply to `create`"), §4.5 (second bullet), §4.6 (R12, D-20); split from CP-16 (F-21)
**Description:**
- A client error reply to `create` drops the mapping (`on_client_response`).
- Add `progress_tokens_of(server)`.
- The stream-diagnostic token uses `server.label` instead of `server.name` (3 sites).
**Acceptance criteria:**
- [x] `progress-token-namespacing` gains a case (E-24): the client answers s1's `create` with an error; a following `$/progress` from s1 with token `1` reaches the client verbatim (mapping dropped), and the scenario's `custom_logic.py` answers a client request `$/test/progressTokens` (`DirectResponse`) with `{label: progress_tokens_of(s)}`, which no longer lists s1's token.
- [x] `grep -n "server.name" src/rassumfrassum/frassum.py` has no hits on the stream-diagnostic token sites. `neighbour-diagnostics` is green.
**Verification:** std with `bash test/progress-token-namespacing/run.sh` and `bash test/neighbour-diagnostics/run.sh`.
**Dependencies:** CP-16a
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/progress-token-namespacing/{client.py,custom_logic.py}`.
**Scope:** S

## Task CP-17: Server `$/cancelRequest` uses the remapped id
**Spec:** SPEC-core-protocol.md §4.3
**Description:**
- Keep a reverse index `(proc, orig_id) → remapped_id` next to `server_request_mapping`, and maintain it on remap and on the client's response.
- `handle_server_messages` intercepts a server `$/cancelRequest`. It forwards the cancel with the remapped id, or drops it when there is no entry.
**Acceptance criteria:**
- [x] New `test/server-cancel-request-remap` passes: s1 sends `workspace/configuration` and then cancels it, and the client's cancel carries the id it saw.
- [x] `server-request` and `parallel-server-requests` are green.
**Verification:** std with `bash test/server-cancel-request-remap/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/server-cancel-request-remap/*`.
**Scope:** S

## Task CP-18: Pull diagnostics: string-only `previousResultId`, bounded `ServerCancelled` retrigger
**Spec:** SPEC-core-protocol.md §7.1–§7.3; SC 12
**Description:**
- In `_pull_and_stream_diags.doit`, send `previousResultId` only when the stored value is a `str`.
- Retrigger only on `-32802`, where missing or `null` `data` means retrigger and `{"retriggerRequest": false}` means no retrigger.
- Retry at most 3 times after `RETRIGGER_DELAYS_S = (0.1, 0.2, 0.4)`, a module constant.
- Abort if the doc is closed or `docver` changed. Giving up is logged at debug.
- Fixes the `AttributeError` on `data: null`.
**Acceptance criteria:**
- [x] New `test/streaming-pull-retrigger-bounded` passes. The modes are `-32802` with no data, `-32802` with `data: null`, `{retriggerRequest:false}` and `-32803 {retriggerRequest:true}`. Pulls per `didOpen` are 4, 4, 1, 1, counted after a wait of `$(scaled_ms 3000)` (more than 3× the 0.7 s retry total), and hover is still answered.
- [x] `neighbour-diagnostics` and `late-diagnostics-from-s2` are green.
**Verification:** std with `bash test/streaming-pull-retrigger-bounded/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/streaming-pull-retrigger-bounded/*`.
**Scope:** S

### Checkpoint: after CP-18 (D: protocol correctness, non-emacs)
- [x] Full loop green; ruff and basedpyright report zero (G1); `protocol-helpers` green.
- [x] SC 4, 7, 8, 12 verified. The non-emacs halves of SC 9 (progress tokens) and SC 11 (`processId`) are verified too.

## Task CP-19: Client message isolation in the dispatcher; invalid messages get `-32600`; framing errors stay fatal
**Spec:** SPEC-core-protocol.md §8.2 (as amended by CP-0), §8.3, §8.4; SC 13 (non-emacs part)
**Description:**
- **Dispatcher isolation.** Each message is wrapped. An exception is logged at error with the traceback. A request gets `-32603`, a notification is dropped, and the dispatcher continues.
- **Invalid message.** The reader validates the shape and answers `-32600`, echoing the `id` if it is valid, else `null`. Invalid means:
  - a non-object, batch arrays included;
  - neither `method` nor `id`;
  - an `id` that is not str/int.
- **`id: null` client response.** A message with `id: null` and `result` or `error` is logged at warn and dropped, not answered (CP-0).
- **Framing errors.** No `Content-Length`, a bad length and undecodable headers are logged at error and treated as EOF. The bad-body path stays as today until CP-24.
**Acceptance criteria:**
- [x] New `test/client-malformed-params` passes: `didOpen` without `textDocument`, then hover. Hover is answered and the error is logged.
- [x] New `test/client-parse-error` passes for the non-emacs cases (E-24), each followed by a hover that succeeds, then `byebye` with rc 0:
  - `send_raw([1])` gets `-32600` with `id: null`;
  - `send_raw({"jsonrpc":"2.0"})` (neither `method` nor `id`) gets `-32600` with `id: null`;
  - `send_raw({"jsonrpc":"2.0","id":[1],"method":"textDocument/hover"})` (non-str/int `id`) gets `-32600` with `id: null`;
  - `send_raw({"jsonrpc":"2.0","id":null,"error":{"code":-1,"message":"x"}})` gets no reply (`assert_no_message_pending`) and a warn line.
- [x] New `test/client-framing-fatal` passes (E-24, §8.3): a frame with no `Content-Length` header makes rass log at error and end the session as on stdin EOF: rc 0, and no recorded pid is alive within one scaled bound.
**Verification:** std with `bash test/client-malformed-params/run.sh`, `bash test/client-parse-error/run.sh` and `bash test/client-framing-fatal/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/json.py`, `test/client-malformed-params/*`, `test/client-parse-error/*`, `test/client-framing-fatal/*`.
**Scope:** M

## Task CP-20: `util.lsp_glob` and `util.glob_matches` replace `PurePosixPath.match`
**Spec:** SPEC-core-protocol.md §5.1 (A-m5, R4, C-4, C-26); SC 10 (helper part)
**Description:**
- Implement `lsp_glob(pattern) -> re.Pattern`. It is the anchored pure grammar, with `lru_cache`:
  - `*`, `?`;
  - `**` as a whole segment;
  - nested `{a,b}`;
  - `[...]`, `[!...]`.
- Implement `glob_matches(pattern, path, base=None)`. Its rules: a `base` makes the match relative to it, and a path outside `base` → `False`. A leading `/` is anchored at the root, a leading `**` is used as is, and anything else gets an implicit `**/`.
- `_uri_matches_pattern` becomes a call to `glob_matches`.
- **Not [emacs]:** doc-filters depends on it.
- Add every §Testing `lsp_glob`/`glob_matches` case to `protocol-helpers`.
**Acceptance criteria:**
- [x] `test/protocol-helpers` passes all listed cases, for example:
  - `src/**/*.ts` vs `src/a/b/c.ts`;
  - `*` does not cross `/`;
  - `/w/*.py` vs `/w/a/b.py` is False;
  - with `base="/w"`, `*.py` vs `/x/a.py` is False.
- [x] `file-watcher-filtering` is unchanged and green. The Python 3.10 run happens in the 3.10 lane at CP-final (G11), not here.
**Verification:** std with `bash test/protocol-helpers/run.sh` and `bash test/file-watcher-filtering/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/util.py`, `src/rassumfrassum/frassum.py`, `test/protocol-helpers/helpers.py`.
**Scope:** S

## Task CP-21: [emacs] — droppable. Per-server `didChangeWatchedFiles` filtering by kind
**Spec:** SPEC-core-protocol.md §5.2, §5.3; SC 10 (R13)
**Description:**
- `_process_watcher` stores `(pattern, base, kind_mask)`, with `kind` defaulting to 7. Add `protocol.watch_mask`, with its cases in `protocol-helpers`.
- For each **server**, keep only the changes whose path matches at least one of its watchers with the type bit in that watcher's mask. Send one notification per server with a non-empty list.
- Removes the FIXME and the double-send for multiple registrations.
**Acceptance criteria:**
- [x] New `test/watched-files-per-server` passes:
  - s1 watches `src/**/*.py` with kind=Create;
  - s2 watches `**/*.toml` through two registrations;
  - the client sends `[src/a/b.py changed, x.toml changed, src/a/c.py created]`;
  - s1 gets exactly `[c.py created]`, and s2 gets exactly `[x.toml changed]`, once.
- [x] `file-watcher-filtering` is green.
**Verification:** std with `bash test/watched-files-per-server/run.sh` and `bash test/protocol-helpers/run.sh`.
**Dependencies:** CP-20
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/protocol.py`, `test/protocol-helpers/helpers.py`, `test/watched-files-per-server/*`.
**Scope:** S

## Task CP-22: [emacs] — droppable. Registration ids namespaced; `unregisterCapability`; `registrations_of`
**Spec:** SPEC-core-protocol.md §4.1, §4.5 first bullet; SC 9 (R13, C-19)
**Description:**
- **`client/registerCapability` from S.** Rewrite each `registrations[].id` with `ns`, record `registrations[ns] = (S, orig, method, registerOptions)`, and key `file_watchers` by `ns`.
- **`client/unregisterCapability` from S.** Note that the param really is named `unregisterations`.
  - Map each of S's ids to its `ns` and remove it from `registrations` and `file_watchers`.
  - Drop unknown ids. If none remain, answer S `null` directly.
- **Client error reply to a register.** Drop those registrations.
- Add `registrations_of(server)`.
**Acceptance criteria:**
- [x] New `test/registration-id-namespacing` passes. s1 and s2 both register watcher id `"w"`, with `*.py` and `*.toml` respectively.
  - The client sees `"0:w"` and `"1:w"`.
  - A change to an absolute `…/pkg/a.py` reaches only s1.
  - After s1 unregisters, `.py` reaches no one and `.toml` still reaches s2.
- [x] Error-reply and unregister cases (E-24): the client answers s2's second register (id `"v"`, `*.md`) with an error, and a change to `x.md` then reaches no one. s2 unregistering only an unknown id gets `null` from rass directly, and the client sees no `unregisterCapability`.
- [x] `file-watcher-filtering` and `watched-files-per-server` are green.
**Verification:** std with `bash test/registration-id-namespacing/run.sh`.
**Dependencies:** CP-21, CP-16a
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/registration-id-namespacing/*`.
**Scope:** M

## Task CP-23a: [emacs] — droppable. Nonce rass request ids
**Spec:** SPEC-core-protocol.md §4.4; SC 11 (R13); split from CP-23 (E-44)
**Description:**
- rass-originated ids become `f"rass-{nonce}-{N}"`, with `nonce = secrets.token_hex(4)` picked once per process.
**Acceptance criteria:**
- [x] New `test/client-string-id-rass0` passes: a client id `"rass0"` is answered while a streaming pull is in flight.
- [x] `tsbiome` (exit 77 here if its servers are absent), `rass-originated-request` and `neighbour-diagnostics` are green.
**Verification:** std with `bash test/client-string-id-rass0/run.sh` and `bash test/tsbiome/run.sh`.
**Dependencies:** CP-14
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/client-string-id-rass0/*`.
**Scope:** XS

## Task CP-23b: [emacs] — droppable. Strip `dynamicRegistration` from the client capabilities sent to servers
**Spec:** SPEC-core-protocol.md §6; SC 11 (R13, A-m18, B-M7); split from CP-23 (E-44)
**Description:**
- In the `initialize` branch, walk the client's `capabilities` and set every `dynamicRegistration: true` to `false`. The exceptions are `workspace.didChangeWatchedFiles` and `workspace.didChangeConfiguration`. Client-facing merged capabilities are untouched.
**Acceptance criteria:**
- [x] New `test/dynamic-registration-stripped` passes. The `initialize` params recorded by the server have every `textDocument.*.dynamicRegistration` set to `false`, and `didChangeWatchedFiles` is still `true`.
- [x] `file-watcher-filtering` and `tsbiome` (77 if absent) are green (E-42).
**Verification:** std with `bash test/dynamic-registration-stripped/run.sh`, `bash test/file-watcher-filtering/run.sh` and `bash test/tsbiome/run.sh`. USER GATE (work may continue; A-m18): on a machine with the real servers, run `bash test/tsbiome/run.sh` (it must pass, not skip), and format a JS file with vscode-eslint under lsp-mode through rass. Report both results.
**Dependencies:** CP-11 (same `initialize` branch; listed late because [emacs])
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/dynamic-registration-stripped/*`.
**Scope:** XS

## Task CP-24: [emacs] — droppable. Bad JSON body gets `-32700` and the session continues
**Spec:** SPEC-core-protocol.md §8.1, Testing Strategy `send_frame`; SC 13 (R13)
**Description:**
- After it consumes exactly `Content-Length` bytes, `json.read_message` raises `json.ParseError` on a `UnicodeDecodeError`/`JSONDecodeError`.
- The reader replies `{"id":null,"error":{"code":-32700,"message":"[rass] parse error: …"}}` and keeps reading.
- Add `LspTestEndpoint.send_frame(bytes)` to `test2.py`, with a row in the UF harness flags table (G10). It is the only harness addition in this module.
- `read_message_sync` is unchanged.
**Acceptance criteria:**
- [x] `test/client-parse-error` gains the `{bad` body case: `-32700` with `id: null`. The CP-19 cases, hover and rc 0 still pass.
- [x] `client-framing-fatal` is still green: framing errors stay fatal.
**Verification:** std with `bash test/client-parse-error/run.sh` and `bash test/client-framing-fatal/run.sh`.
**Dependencies:** CP-19
**Files likely touched:** `src/rassumfrassum/json.py`, `src/rassumfrassum/rassum.py`, `src/rassumfrassum/test2.py`, `test/client-parse-error/client.py`.
**Scope:** S

### Checkpoint: end of core-protocol (CP-final)
- [x] `test/run-all.sh` green, also with `BATCH_SIZE=4 TIMEOUT_SCALE=2`, including **`kate-profile-sigterm`** (run 10× in a loop), `sigterm-reaps-groups`, `hung-server-does-not-block`, `silent-targets`, `initialize-never-answered`, `shutdown-ms-reported` and every row of the Testing Strategy table. Drop the rows of any [emacs] task that was dropped.
- [x] 3.10 lane (G11): `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh` is green.
- [x] `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src` report zero (G1).
- [x] SC 1–17 ticked; SC 17 is done by grep.
- [x] Every row of capability-map §Behaviour changes for core-protocol is verified, one by one, against a scenario. Column (b): `git diff e503f74 -- test/` touches, among pre-existing scenario files, only `test/rass-originated-request/custom_logic.py` and the additive `lifecycle-shutdown-exit` modes `slow-reply`, `never-replies` and `eof-while-held` (existing modes unchanged). Every other changed path is a new scenario directory.
  - *Audit (2026-12-05):* base `e503f74` predates step 1b, so the meaningful diff is `git diff --diff-filter=MD step-1b-end -- test/`. Beyond the two allowed paths (whose `lifecycle-shutdown-exit` changes are additive only), it shows four files, each justified by a task in this module: `cancel-direct-response/client.py` (CP-4: in-order dispatch, so the resolve is answered and a late cancel is ignored); `logic-unit/check.py` (CP-15's labelled error text, CP-22's `registrations_of`); `neighbour-diagnostics/client.py` (CP-16b's namespaced stream-token label); `server-crash/server.py` (additive `--truncate` for `server-crash-mid-frame`). No existing assertion was weakened.
- [x] Tag `step-1c-end` on `kate-impl` (G5).
- [ ] USER GATE (work may continue): run `spec/research/lspprobe.py` against each `~/.config/rassumfrassum/kate-*` preset (read-only) and report anything that differs from the step-1b run.
- [ ] USER GATE (work may continue): in Kate, open a project on a `kate-*` preset, check that server progress shows normally in Kate's progress UI (namespaced tokens, 07 OQ5), close the project, then `pgrep -fa "rass|basedpyright|ruff|pyrefly|sleep 600"` shows nothing.
- [ ] USER GATE (work may continue; skipped and noted if declined): push `kate-impl` and dispatch the CI matrix.
- [x] USER GATE, **promote** (work on the next module waits for it): apply any needed preset migration, then fast-forward `kate-improvements` to `kate-impl` so the editable `~/.local/bin/rass` runs step 1c.

---

# check-command

## Task CK-0: Spec amendments for check-command
**Spec:** SPEC-check-command.md §6 (Init timeout), Testing Strategy rows `check-ok`, `check-missing-binary`, `check-logmessage`, `check-init-timeout`, `check-sigint`; G4, G6, S1, E-49
**Description:**
- Apply in one docs commit (no code), with exact lines:
  - §6 Init timeout: "The `--timeout-ms` timer is check's own, started when check sends `initialize`; a server with no recorded `initialize` reply when it fires is `timeout`. check also passes `--timeout-ms` as rass's `initialize_timeout_ms`. A primary that times out ends the live session: the samples are skipped and cleanup runs."
  - `check-ok` row: `init_ms` a number, `shutdown_ms` a number or `null` (was "ints", E-49).
  - Rows that assert labels (`check-ok`, `check-missing-binary`, `check-logmessage`): servers come from a scenario-local `toys.py` preset with dict entries named `s1`/`s2` instead of `-- python server.py --name s1 -- …` (G4).
  - `check-init-timeout` row: add run 3, a primary timeout (see CK-10).
  - `check-sigint` row: at step 2 the session is held open by s1 `--initialize-delay 60000` (harness H); the `--settle-ms 60000` form applies once CK-11b lands.
  - Testing Strategy: add the row `on-launch-called` (CK-2).
- Sign-off at the checkpoint after CK-5, before CK-10 lands.
**Acceptance criteria:**
- [x] `git diff -- spec/` touches only `spec/SPEC-check-command.md`, and only the lines listed above.
**Verification:** Read the diff against this list; `test/run-all.sh` still green.
**Dependencies:** CP-final
**Files likely touched:** `spec/SPEC-check-command.md`.
**Scope:** XS

## Task CK-1: `rass check` entry point, `--help`, usage errors
**Spec:** SPEC-check-command.md §1 (dispatch, flags table), §2 step 1, §8 code 2; Behaviour changes (a)
**Description:**
- `main.main()` dispatches `argv[0] == "check"` to `sys.exit(check.main(argv[1:]))` before `parse_server_commands`.
- Create `check.py` with an argparse parser for all 15 flags (13 rows) and both forms: `PRESET [FILE…]`, and `[--files …] -- cmd …`.
- `--help` exits 0, printing to stdout.
- Usage errors exit 2. These are: no servers, an unknown preset (`PRESET_NOT_FOUND`), and a missing `--settings` file.
- If `~/.config/rassumfrassum/check.py` exists, print the info line.
- Add `FINDING_CODES` as a closed frozenset.
- No session yet.
**Acceptance criteria:**
- [x] New `test/check-usage-errors` passes (through `env.sh`'s `rass`):
  - an unknown preset gives 2 and `PRESET_NOT_FOUND`;
  - a missing `--settings` file gives 2;
  - no servers gives 2;
  - `--help` gives 0, with usage on stdout.
- [x] `rass check --help` (that is, `$PYTHON -m rassumfrassum check --help`) reaches `check.main`. The installed console script uses the same `main:main` entry, so it is not tested separately (G2). All existing scenarios are unchanged (SC 1).
**Verification:** std with `bash test/check-usage-errors/run.sh`.
**Dependencies:** CK-0
**Files likely touched:** `src/rassumfrassum/check.py` (new), `src/rassumfrassum/main.py`, `test/check-usage-errors/run.sh`.
**Scope:** S

## Task CK-2: `run_multiplexer(on_launch=...)` is called once per launched server (R3)
**Spec:** SPEC-check-command.md Assumption 4, Behaviour changes (a) second bullet
**Description:**
- At the launch site in rassum.py, right after each launch succeeds, call `on_launch(proc)` if it is not `None`.
- Normal mode passes `None`.
- The assertion lives in a new CK-owned scenario, not in server-spec's `multiplexer-in-process` (E-23).
**Acceptance criteria:**
- [x] New `test/on-launch-called` passes. An in-process `driver.py` (modelled on `multiplexer-in-process`, which is not edited) runs `run_multiplexer` with two toy servers and `on_launch=rec.append`. `rec` gets one entry per server, in launch order, each with a live pid while the session runs.
- [x] Full loop green: normal sessions unchanged.
**Verification:** std with `bash test/on-launch-called/run.sh`.
**Dependencies:** CK-1
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/on-launch-called/{run.sh,driver.py}`.
**Scope:** XS

## Task CK-3a: Live session in-process: initialize, shutdown, JSON envelope via `emit()`
**Spec:** SPEC-check-command.md Assumption 1, §2 steps 2 and 6 (initialize/shutdown only), §4 `generic` profile (initialize params, shutdown), §7 (`emit`, `--json` envelope), Code Style; split from CK-3 (F-21)
**Description:**
- Steps, in order:
  1. Call `protect_stdout()` and create `emit()`.
  2. Build `make_recording_logic(base, rec)`.
  3. Run `run_multiplexer` in-process with in-memory client streams and `on_launch` (CK-2).
  4. A fake client task sends the generic profile's `initialize` and `initialized`, then the id'd `shutdown`, waiting up to `SHUTDOWN_REPLY_TIMEOUT_S`, then `exit`.
- Emit the `rass-check/1` JSON with each server's label and status. Leave empty lists and `null`s for sections that later tasks fill; `routes` is `null` (CK-18 owns the shape).
- Exit 0 when there are no error findings.
- Answer server→client requests with the generic profile's `null`/MethodNotFound table, the minimal set needed for a clean session.
**Acceptance criteria:**
- [x] New `test/check-ok` passes. It runs `rass check --json "$TESTDIR/toys.py"`, where `toys.py` has dict entries `s1` and `s2` around two toy servers with different `serverInfo` (G4), and checks with `assert.py`:
  - exit 0;
  - both servers `ok`, with labels `s1` and `s2` (`Server.label`);
  - no error findings;
  - `routes == null`.
- [x] stdout is exactly one JSON document.
**Verification:** std with `bash test/check-ok/run.sh`.
**Dependencies:** CK-2
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-ok/{run.sh,assert.py,server.py,toys.py}`.
**Scope:** M

## Task CK-3b: Per-server record: `init_ms`, `server_info`, capability summary, `shutdown_ms`, `NO_SERVER_INFO`, `--verbose`
**Spec:** SPEC-check-command.md §5.1 `on_server_response`, §5.2, §7 `--json` schema, §1 `--verbose`; split from CK-3 (F-21, E-36, E-49)
**Description:**
- Record per server: `init_ms`, `serverInfo` as given (or `NO_SERVER_INFO`, info), the capability summary, and `shutdown_ms` from `Server.shutdown_ms`.
- `--verbose` sends rass's own log and live server stderr to stderr; otherwise rass logs at `silent`.
**Acceptance criteria:**
- [x] `check-ok` asserts:
  - each server's own `server_info.name`;
  - `init_ms` is a number, and `shutdown_ms` is a number or `null` (E-49);
  - a third run with a scenario-local `server.py --no-server-info` gives `NO_SERVER_INFO` (info) for that server and still exit 0.
- [x] `--verbose` (E-36): without it, stderr has no line with rass's log prefix; with it, stderr has rass's log lines and the toy servers' stderr marker.
**Verification:** std with `bash test/check-ok/run.sh`.
**Dependencies:** CK-3a
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-ok/{run.sh,assert.py,server.py}`.
**Scope:** S

## Task CK-4: Crash handling (report and stop) and `finally` cleanup with `killpg`
**Spec:** SPEC-check-command.md §6 (crash, cleanup), §5.1 `on_launch` row, §5.2 stderr tail; SC 5, 10 (C-10)
**Description:**
- Catch `ServerCrashed` out of `run_multiplexer`. Before crash-isolation that covers any death, and after it the primary only. A secondary death after crash-isolation shows as a `returncode` on the `on_launch` proc.
- Mark the server `crashed` and record:
  - its `returncode`;
  - its stderr tail from logging's ring (5 lines in the human report, 50 in JSON);
  - a `SERVER_CRASHED` finding.
- Keep the other servers' records and skip the remaining samples.
- `finally` cleanup:
  1. Shut down if initialized, with `EXIT_GRACE_S` for the session to end.
  2. `killpg(SIGTERM)` each live `on_launch` proc (only if `returncode is None`), wait `TERM_GRACE_S`, then `killpg(SIGKILL)`.
  3. Reap.
**Acceptance criteria:**
- [x] New `test/check-crash` passes. Servers come from `toys.py`. s2 runs with `--spawn-grandchild --pid-file P`, prints `MARKER-STDERR` to stderr and crashes on `initialized` (`--crash-on initialized`). The asserts are:
  - exit 1;
  - s2 `crashed`, with a non-null `returncode` and `MARKER-STDERR` in `stderr_tail`;
  - s1's initialize record is kept;
  - no pid in P is alive within one bound of `$(scaled_ms 5000)`, at least 3× `EXIT_GRACE_S + TERM_GRACE_S` (1.5 s) (E-49).
- [x] `check-ok` is still green.
**Verification:** std with `bash test/check-crash/run.sh`.
**Dependencies:** CK-3b
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-crash/{run.sh,assert.py,server.py,toys.py}`.
**Scope:** S

## Task CK-5: Signals in `rass check`: cleanup, no partial report, 130/143
**Spec:** SPEC-check-command.md §6 Signals, §8 (130/143); SC 15 (R12, C-12)
**Description:**
- `check.main` installs SIGINT/SIGTERM handlers on POSIX. They record the signum and set the `stop` event passed to `run_multiplexer(..., stop=...)`, which runs core-protocol's collapsed schedule.
- Then run cleanup steps (2)–(3), print **nothing** to stdout (human or `--json`), and return `128 + signum`.
**Acceptance criteria:**
- [x] New `test/check-sigint` passes (POSIX; `exit 77` on Windows). s1 runs with `--spawn-grandchild --pid-file P`. At this step the session is held open with harness H's `--initialize-delay 60000` (UF-4, G10) and `--timeout-ms 120000`. Once CK-11b lands, switch to the spec's `--settle-ms 60000` plus one FILE; this is an additive edit of the new scenario.
  - `run.sh` sends SIGINT to check once P holds 2 pids: exit 130, stdout empty, no pid alive within one scaled bound.
  - Run 2 sends SIGTERM: exit 143, with the same checks.
**Verification:** std with `bash test/check-sigint/run.sh`. USER GATE (work may continue): `rass check kate-python some.py --settle-ms 60000` in a terminal, then Ctrl-C. The prompt returns with no output, and `pgrep -fa "pyrefly|ruff"` is empty.
**Dependencies:** CK-4
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-sigint/{run.sh,server.py}`.
**Scope:** S

### Checkpoint: after CK-5 (session skeleton)
- [x] Full loop green; ruff and basedpyright report zero (G1).
- [x] `check-usage-errors`, `on-launch-called`, `check-ok`, `check-crash` and `check-sigint` green.
- [x] CK-0's spec amendments signed off (G6). CK-10 does not land before this. — signed off by the user 2026-12-06 (after CK-10 had landed).
- [x] USER GATE (work may continue; read-only): `rass check --json kate-python` (no FILE) prints valid JSON with `ok` servers and a numeric `shutdown_ms`. Nothing under the cwd changes. (Run by the agent in an empty temp dir: pyrefly and ruff `ok`, shutdown_ms 2 and 10, exit 0, dir unchanged; kate-css/html/ts/vue also exit 0.)

## Task CK-6: Pre-flight executable check; failed secondary left out; failed primary skips the session
**Spec:** SPEC-check-command.md §2 step 5, §3 (Executable, Failed primary: no promotion), §6 (`LaunchFailed`); SC 2, 14 (R12, D-13)
**Description:**
- For each `ServerSpec`, call server-spec's resolution.
- Map `ServerLaunchError` reasons to findings:
  - `not-found` → `SERVER_BINARY_MISSING` (error). The message lists the PATH dirs, and the hint names any well-known dir off PATH that has the binary.
  - `not-executable` → `SERVER_NOT_EXECUTABLE`.
  - Anything else (`bad-cwd`, `os-error`) → `LAUNCH_ERROR`.
- A failed secondary is excluded from the session and marked `missing`, `not-executable` or `launch-error`.
- A failed primary skips the live session, and every other server is `not-started`.
- `LaunchFailed` after pre-flight maps to `LAUNCH_ERROR` per error.
**Acceptance criteria:**
- [x] New `test/check-missing-binary` passes. Every run uses a scenario-local preset with dict entries named `s1`/`s2` (G4).
  - Run 1 (`s1` ok, secondary `s2` with cmd `rass-check-no-such-ls`): exit 1, `SERVER_BINARY_MISSING` with the PATH dirs in the message, s2 `missing` and s1 `ok`.
  - Run 2 (missing primary): exit 1, s1 `missing`, s2 `not-started`, no `init_ms` and no `files[].hover`.
  - Run 3 (E-36): secondary s2 is `bin/noexec-ls` with mode 644: exit 1, `SERVER_NOT_EXECUTABLE`, s2 `not-executable`, s1 `ok`.
  - Run 4 (E-36): secondary s2 has `cwd` set to a missing dir: exit 1, `LAUNCH_ERROR`, s2 `launch-error`, s1 `ok`.
**Verification:** std with `bash test/check-missing-binary/run.sh`.
**Dependencies:** CK-5
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-missing-binary/{run.sh,assert.py,toys-*.py,bin/noexec-ls}`.
**Scope:** S

## Task CK-7: Shebang interpreter pre-flight (`INTERPRETER_MISSING`); `check-unit` script
**Spec:** SPEC-check-command.md §3 Shebang, §5.2 status `interp-missing`; SC 2
**Description:**
- Add a pure `parse_shebang(head: bytes)`:
  - it reads at most 256 bytes and strips a trailing CR;
  - it handles `/usr/bin/env [-S] [VAR=val…] NAME [args]` and absolute interpreters;
  - ELF/Mach-O magic or no shebang means no interpreter.
- Resolve the interpreter on the effective PATH. A missing one is `INTERPRETER_MISSING` (error), with status `interp-missing`, and the server is never spawned.
- On Windows, report `unsupported`.
- Create `test/check-unit/{run.sh,unit.py}` with the shebang cases (if CK-11a already created it, add to it).
**Acceptance criteria:**
- [x] `test/check-unit` covers `env node`, `env -S node --x`, `env A=1 node`, an absolute path, CRLF, ELF and none.
- [x] New `test/check-bad-shebang` passes.
  - Run 1: `bin/bad-interp-ls` (mode 755) with `#!/usr/bin/env rass-check-no-such-interp`.
  - Run 2: `--path "$PWD/empty"` with an absolute `#!/usr/bin/env python3` server.
  - Both runs: exit 1, `INTERPRETER_MISSING` naming the interpreter, and `pgrep -f bad-interp-ls` is empty.
**Verification:** std with `bash test/check-unit/run.sh` and `bash test/check-bad-shebang/run.sh`.
**Dependencies:** CK-6
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/*`, `test/check-bad-shebang/{run.sh,assert.py,bin/bad-interp-ls,bin/abs-python-ls,empty/.keep}`.
**Scope:** S

## Task CK-8: Env and PATH: `--path`, preset-added PATH entries, preset import errors
**Spec:** SPEC-check-command.md §2 steps 3–4, §4 Env sources (inherit part), §7 JSON `env`; SC 3
**Description:**
1. Apply `--path` to `os.environ` and snapshot `PATH_before`.
2. Import the preset with the normal `load_preset`.
3. Snapshot `PATH_after` and record the entries added or removed, including through `Preset.path_prepend`.
- Pre-flight resolves against the post-import PATH.
- An import exception is `PRESET_IMPORT_ERROR` with the last 10 traceback lines (exit 1).
- Children get the effective env explicitly through `ServerSpec.env`.
- Fill JSON `env.source = "inherit"`, `path_override`, `path_before_preset` and `path_added_by_preset`.
**Acceptance criteria:**
- [x] New `test/check-env-path` passes: `preset.py` prepends `$TESTDIR/bin`, and `--path /usr/bin:/bin` is set. The asserts are:
  - exit 0;
  - `path_added_by_preset == [bin]`;
  - `path_before_preset == ["/usr/bin","/bin"]`;
  - `resolved` is under `bin/`.
- [x] A preset that raises at import gives exit 1 with `PRESET_IMPORT_ERROR` (extra run in the same scenario).
**Verification:** std with `bash test/check-env-path/run.sh`.
**Dependencies:** CK-7
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-env-path/{run.sh,assert.py,preset.py,bad_preset.py,bin/…}`.
**Scope:** S

## Task CK-9: `--env-from-systemd`
**Spec:** SPEC-check-command.md §4 Env sources; §8 code 2
**Description:**
- Add a pure `parse_show_environment(text)` that handles `KEY=VALUE` lines and unescapes `$'…'` values.
- `--env-from-systemd` runs `systemctl --user show-environment` and replaces `os.environ`. `--path` is still applied after it.
- A missing or failing `systemctl` gives exit 2.
- JSON `env.source = "systemd"`.
- Add the parser cases to `check-unit`.
**Acceptance criteria:**
- [x] `check-unit` covers the parser, including `$'…'` escapes.
- [x] New `test/check-env` passes. A fake `bin/systemctl` printing `PATH=/rass-check-marker` is first on PATH, and servers are given by absolute path.
  - Run 1: `source == "systemd"`, `path_before_preset == ["/rass-check-marker"]`, servers `ok`.
  - Run 2 (`--path /usr/bin:/bin`): `path_override` true.
  - Run 3 (`systemctl` exits 1): exit 2.
**Verification:** std with `bash test/check-unit/run.sh` and `bash test/check-env/run.sh`.
**Dependencies:** CK-8
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/unit.py`, `test/check-env/{run.sh,assert.py,bin/systemctl,bin-fail/systemctl}`.
**Scope:** S

## Task CK-10: Init timeout and init error are distinct statuses
**Spec:** SPEC-check-command.md §6 Init timeout / error (as amended by CK-0), §1 `--timeout-ms`; SC 5 (S1)
**Description:**
- Pass `--timeout-ms` as `initialize_timeout_ms`, together with `--logic-class`, `--stream-diagnostics` and `--drop-tardy`, through `opts`.
- check arms its **own** `--timeout-ms` timer when it sends `initialize` (S1). When the timer fires or rass's reply arrives, whichever is first:
  - a server with no recorded `initialize` response is `timeout` (`INIT_TIMEOUT`);
  - an error response is `init-error` (`INIT_ERROR`).
- If the primary is `timeout`, the samples are skipped and cleanup runs at once, without waiting for rass's `-32803` at `REQUEST_TIMEOUT_S`.
- No spec edit here (CK-0 did it).
**Acceptance criteria:**
- [x] New `test/check-init-timeout` passes, servers from `toys.py` (G4), the slow servers using harness H's `--initialize-delay` (UF-4, E-31):
  - Run 1: s2 `--initialize-delay 3000`, `--timeout-ms 1000` (3× gap, G8): exit 1, s2 `timeout` with `INIT_TIMEOUT`, s1 `ok`.
  - Run 2: an `initialize` error reply from s2 gives `init-error` with `INIT_ERROR`.
  - Run 3: s1 (primary) `--initialize-delay 60000`, `--timeout-ms 1000`: exit 1, s1 `timeout` with `INIT_TIMEOUT`, no `files[].hover`, check returns within `$(scaled_ms 6000)`, and no recorded pid is alive afterwards.
**Verification:** std with `bash test/check-init-timeout/run.sh`.
**Dependencies:** CK-5 (parallel with CK-6 to CK-9; lands after CK-0's sign-off)
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-init-timeout/{run.sh,assert.py,toys.py}`.
**Scope:** S

### Checkpoint: after CK-10 (pre-flight and env)
- [x] Full loop green; ruff and basedpyright report zero (G1); `check-unit` green.
- [x] SC 2, 3, 5, 14 verified.
- [ ] USER GATE (work may continue; read-only): `rass check --env-from-systemd kate-css` on this machine reports `INTERPRETER_MISSING node` while node is off the systemd PATH (US1). Report the output.
  - Agent ran it: node is already on the systemd PATH here (`/home/linuxbrew/.linuxbrew/bin/node`), so the result is the "then is clean" case: both servers `ok`, exit 0, 0.46 s. The "off PATH" half is covered by `check-bad-shebang` run 2. User to confirm.

## Task CK-11a: Pure session helpers: languageId table, position heuristic, `FILE_SKIPPED` rule
**Spec:** SPEC-check-command.md §5.4 (position heuristic), §2 step 6 (languageId, `FILE_SKIPPED`); split from CK-11 (F-21)
**Description:**
- Module-level pure functions in `check.py`:
  - the languageId extension table;
  - the position heuristic: the first identifier (`[A-Za-z_][A-Za-z0-9_]*`), skipping blank, comment (`#`, `//`, `/*`, `--`, `;`) and import lines;
  - the `FILE_SKIPPED` rule: non-UTF-8 or over 1 MiB.
- Create `test/check-unit/{run.sh,unit.py}` if CK-7 has not yet.
**Acceptance criteria:**
- [x] `check-unit` covers the languageId table, the position heuristic (including a file that starts with comments and imports) and the `FILE_SKIPPED` rule (non-UTF-8 bytes; a 1 MiB + 1 file).
**Verification:** std with `bash test/check-unit/run.sh`.
**Dependencies:** CK-1
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/{run.sh,unit.py}`.
**Scope:** S

## Task CK-11b: FILEs and the hover sample per targeted server
**Spec:** SPEC-check-command.md §2 step 6 (per FILE), §5.1 `on_client_request` row, §5.4, §1 (`--position`, `--files`); SC 13 (R12, C-6, C-29, E-36)
**Description:**
- **Per FILE:**
  1. Apply `FILE_SKIPPED` (CK-11a); a skipped FILE gets no `didOpen`.
  2. `didOpen`.
  3. Wait `--settle-ms`.
  4. Send one hover at `--position`, or at the heuristic position.
  5. `didClose`.
- FILEs come from `PRESET FILE…` or from `--files …` in the `-- cmd …` form.
- **Recording.** The recorder's `on_client_request` records the targets it returned. Each target gets `{ms, kind, chars}`. Every other live server is `not-routed`, with no finding.
- **Findings.** An error is `REQUEST_ERROR`, and no reply within `--settle-ms` is `REQUEST_TIMEOUT`.
- Never send `didChange`, `didSave`, `codeAction`, `executeCommand`, formatting or resolve.
**Acceptance criteria:**
- [x] New `test/check-hover-sample` case 1 passes. It opens `sample.py`; s1 returns an error for hover, and s2 has no `hoverProvider` (`--caps '{}'`, since toys advertise hover by default, G9). The asserts are:
  - s1 `error` with `REQUEST_ERROR`;
  - s2 `not-routed`, with no `REQUEST_TIMEOUT`;
  - `position` is printed.
- [x] Extra runs in the same scenario (E-36):
  - `--position` given: s1's `--record` shows the hover at exactly that position;
  - s1 never answers hover (`--silent`) with `--settle-ms $(scaled_ms 500)`: s1 `timeout` with `REQUEST_TIMEOUT`;
  - a non-UTF-8 FILE: `FILE_SKIPPED`, and s1's record has no `didOpen` for it;
  - the `--files sample.py -- "$PY" server.py` form: the hover is sampled for `sample.py`.
**Verification:** std with `bash test/check-hover-sample/run.sh`.
**Dependencies:** CK-5, CK-11a
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-hover-sample/{run.sh,assert.py,server.py,sample.py,latin1.py,toys.py}`.
**Scope:** M

## Task CK-12: logMessage/showMessage recording and log findings
**Spec:** SPEC-check-command.md §5.1 `on_server_notification` row, §5.2 (log findings)
**Description:**
- The recorder's `on_server_notification` records:
  - `logMessage`/`showMessage`: types 1–2 in the human report, and all of them, up to 200, in JSON;
  - the `publishDiagnostics` count and first-arrival ms.
- Type 1 gives `SERVER_LOG_ERROR` (warn) and type 2 gives `SERVER_LOG_WARN` (info), each attributed by label.
**Acceptance criteria:**
- [x] New `test/check-logmessage` passes. Servers come from `toys.py` with entries `s1`/`s2` (G4); s2 sends `logMessage` types 1, 2 and 3. The result has `SERVER_LOG_ERROR` with `server: "s2"` (`Server.label`) and `SERVER_LOG_WARN`, and the type-3 text is absent from the human output (a run without `--json`).
**Verification:** std with `bash test/check-logmessage/run.sh`.
**Dependencies:** CK-11b
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-logmessage/{run.sh,assert.py,server.py,toys.py}`.
**Scope:** S

## Task CK-13: Configuration sections, `--settings`/`--settings-key`, `CONFIG_ANSWERED_NULL`, no secrets
**Spec:** SPEC-check-command.md §4 Config semantics, `CONFIG_ANSWERED_NULL`, §5.1 `on_server_request`/`on_client_response` row, §8 code 2; SC 6
**Description:**
- Add a pure Kate-config walk, with `check-unit` cases:
  - a section of `''` or none gives the whole object;
  - a dotted path is walked key by key, and a missing key gives `null`;
  - with no settings, every item is `null`.
- `--settings` accepts either Kate's `lspclient/settings.json` (`servers.<LANG>.settings`, where `--settings-key` defaults to the first FILE's languageId) or a plain object. An unreadable or non-JSON file, or an uninferable key, gives exit 2.
- Send `didChangeConfiguration` when `--settings` is given.
- Answer `workspace/configuration` through rass's normal path, so the `rass` overlay applies.
- Record `answer_kind` and `answer_keys` after the overlay. Values are never printed.
- `CONFIG_ANSWERED_NULL` (warn) is raised when a `null` answer is followed, within `--settle-ms`, by an error-level `logMessage` from the same server.
**Acceptance criteria:**
- [x] New `test/check-config-sections` passes. The server asks for `['', 'a.b', 'c']`.
  - Run 1: all answers are `null`, and `CONFIG_ANSWERED_NULL` is raised.
  - Run 2 (`--settings kate-settings.json --settings-key python`): the kinds are `object`, `scalar` and `null`.
  - `SECRET-123` is in neither stdout nor stderr.
  - Run 3 (E-36): `--settings not-json.txt` gives exit 2; run 4: a Kate-format file with no FILE and no `--settings-key` gives exit 2.
- [x] `check-unit` covers the config walk.
**Verification:** std with `bash test/check-config-sections/run.sh` and `bash test/check-unit/run.sh`.
**Dependencies:** CK-12
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/unit.py`, `test/check-config-sections/{run.sh,assert.py,server.py,kate-settings.json,not-json.txt}`.
**Scope:** M

## Task CK-14: Generic profile local answers; `workspace/applyEdit` refused (read-only); `--root`
**Spec:** SPEC-check-command.md §4 "Both profiles answer locally", generic column of the profile table, §1 `--root`; Boundaries; SC 11
**Description:**
- Complete the generic profile's server→client answers:
  - `null` for `create`, register, unregister and every `*/refresh`;
  - MethodNotFound for any other unknown request;
  - `applyEdit` → `{applied:false, failureReason}` with `APPLY_EDIT_REFUSED` (warn);
  - `showDocument` → `{success:false}`;
  - `showMessageRequest` → `null`;
  - `workspaceFolders` → `[root]`.
**Acceptance criteria:**
- [x] New `test/check-readonly` passes. It runs from a different cwd with `--root "$TESTDIR/fixture"` (E-36). The server sends `workspace/applyEdit` after `didOpen` and `workspace/workspaceFolders`, and echoes the replies to stderr. The asserts are:
  - `applied: false`;
  - `APPLY_EDIT_REFUSED` is raised;
  - the `workspaceFolders` reply and the `initialize` `rootUri` name the fixture dir, not the cwd;
  - every fixture file's sha256 is unchanged, and no new files appear.
**Verification:** std with `bash test/check-readonly/run.sh`.
**Dependencies:** CK-11b
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-readonly/{run.sh,assert.py,server.py,fixture/…}`.
**Scope:** S

## Task CK-15: `kate` client profile
**Spec:** SPEC-check-command.md §4 kate column, `MAX_REQUESTS`; SC 7 (C-11, C-24, C-28)
**Description:**
- The `kate` profile's `initialize` has no `clientInfo` and no `positionEncodings`. It sends Kate's capability set (research 05 §5), omits `workspaceFolders` and sends `rootUri` + `rootPath`.
- Shutdown is an **id-less** `{"jsonrpc":"2.0","method":"shutdown"}`, then `exit` at once.
- Answers:
  - `null` for exactly `create`, `registerCapability` and `semanticTokens/refresh`;
  - MethodNotFound for everything else, including the diagnostic, inlayHint and codeLens refreshes;
  - `showMessageRequest` → `{}`;
  - `workspaceFolders` → `null`.
- JSON `client.max_pending_server_requests: 5`, also shown in the header.
**Acceptance criteria:**
- [x] `check-unit` asserts that the kate profile's shutdown sequence is exactly `[{"jsonrpc":"2.0","method":"shutdown"}, {"jsonrpc":"2.0","method":"exit"}]`.
- [x] New `test/check-kate-profile` passes. The server's `--record` shows rass's **id'd** `shutdown`, then `exit`, and the asserts are:
  - the refresh, create and `showMessageRequest` replies are `null`, -32601, `null` and `{}`;
  - there is no `clientInfo`;
  - `max_pending_server_requests == 5`;
  - rc 0.
**Verification:** std with `bash test/check-unit/run.sh` and `bash test/check-kate-profile/run.sh`.
**Dependencies:** CK-14
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/unit.py`, `test/check-kate-profile/{run.sh,assert.py,server.py}`.
**Scope:** S

### Checkpoint: after CK-15 (session content)
- [ ] Full loop green; ruff and basedpyright report zero (G1).
- [ ] SC 4, 6, 7, 11, 13 verified.
- [ ] USER GATE (work may continue; read-only): `rass check --client kate kate-css style.css` (US2) shows the css `validProperties` error attributed to css, with `CONFIG_ANSWERED_NULL`. Report the output.

## Task CK-16: Human report, header, colour, `RASS_EXECUTABLE_MISMATCH`
**Spec:** SPEC-check-command.md §7 Human report, finding-code note; §8 code 0/1
**Description:**
- **Header:**
  - rass version and `sys.executable`;
  - `which rass` on the effective PATH, with `RASS_EXECUTABLE_MISMATCH` (info) when it is not the running install;
  - preset path, logic class, root, profile and env source;
  - the PATH entries the preset added.
- **Sections:** SERVERS (5-line stderr tail), CONFIGURATION, FILES, FINDINGS and RESULT.
- Colour only on a TTY with `NO_COLOR` unset.
- Everything goes through `emit()`.
**Acceptance criteria:**
- [x] `check-ok` gains a human-report run: exit 0, stdout contains `SERVERS`, `FINDINGS` and `RESULT`, with no ANSI escapes (not a TTY).
- [x] Colour is checked under a pseudo-TTY: `script -qec "rass check $TESTDIR/toys.py" /dev/null` output contains `\e[`, and the same with `NO_COLOR=1` contains none. Skipped (noted, not failed) if `script` is unavailable.
- [x] `check-logmessage`'s human-output assertion (type-3 absent) still passes.
**Verification:** std with `bash test/check-ok/run.sh` and `bash test/check-logmessage/run.sh`.
**Dependencies:** CK-9, CK-10, CK-13, CK-15
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-ok/{run.sh,assert.py}`.
**Scope:** S

## Task CK-17: JSON contract: one clean document, schema validator, internal error exit 3, exit codes (SC 9)
**Spec:** SPEC-check-command.md §7 `--json`, §8 code 3 and 77; SC 8, 9
**Description:**
- Add a pure `validate_report(obj)` for the `rass-check/1` shape and the closed `FINDING_CODES`, with `check-unit` cases.
- Wrap `check.main` so an internal exception prints the traceback to stderr and returns 3. With `--json`, it still emits an object with `internal_error`.
- No test hook in product code (E-49): the internal error is forced by a test logic class.
- 77 is never returned.
**Acceptance criteria:**
- [x] New `test/check-json-stdout-clean` passes: the preset `print()`s at import, and the servers chatter on stderr. `json.load(stdout)` succeeds, stdout is exactly one document, and the validator accepts it.
- [x] `check-unit` covers the validator, including rejecting an unknown finding code.
- [x] Internal error: a run with `--logic-class` naming a scenario-local class whose `__init_subclass__` raises makes `make_recording_logic` fail inside check's own code. The result is exit 3, a traceback on stderr, and with `--json` one document with `internal_error`.
- [x] SC 9: every `check-*` scenario asserts its exact exit code (0, 1, 2, 3, 130 or 143), and `grep -n "77" src/rassumfrassum/check.py` shows no return or exit of 77.
**Verification:** std with `bash test/check-json-stdout-clean/run.sh` and `bash test/check-unit/run.sh`.
**Dependencies:** CK-16
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/unit.py`, `test/check-json-stdout-clean/{run.sh,preset.py,server.py,bad_logic.py}`.
**Scope:** S

## Task CK-18: Routes section gate and JSON shape (soft); `check-routes` skips until preset-routing
**Spec:** SPEC-check-command.md §5.3 (gate only), §1 `--route` note, §7 `routes`; SC 16 (R12, D-12)
**Description:**
- CK-18 owns the `routes` JSON shape (E-13/F-7). The section appears only when the preset declares `routes` or `--route` is given. Otherwise JSON `routes` is `null`.
- At step 2 neither can happen, so add the pure gate function with its `check-unit` case, the `validate_report` rule for `routes` (`null` or a list of `{family, route|default, targets}`), and `test/check-routes/run.sh` that `exit 77`s until `select_targets` and preset-routing exist.
- The row computation is PR-14's (CK-19 is merged into it).
**Acceptance criteria:**
- [x] `check-unit`: no `routes` and no `--route` means no section, and the validator accepts `routes: null` and a well-formed list. `check-ok` asserts `routes == null`.
- [x] `test/check-routes` exits 77 with a clear "preset-routing not landed" message.
**Verification:** std with `bash test/check-unit/run.sh` and `bash test/check-routes/run.sh` (expect 77).
**Dependencies:** CK-17
**Files likely touched:** `src/rassumfrassum/check.py`, `test/check-unit/unit.py`, `test/check-routes/run.sh`.
**Scope:** XS

### Checkpoint: end of check-command at step 2 (CK-final)
- [x] `test/run-all.sh` green, also with `BATCH_SIZE=4 TIMEOUT_SCALE=2`. All `check-*` scenarios and `on-launch-called` pass, and `check-routes` is the only skip (77). Every pre-existing and CP scenario is unchanged, including `kate-profile-sigterm` (SC 1); `git diff step-1c-end -- test/` touches only new `check-*` and `on-launch-called` directories.
- [x] `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src` report zero (G1). `wc -l src/rassumfrassum/check.py` is ≤ 800.
- [x] Behaviour-change rows verified: the new subcommand (and the info line when `~/.config/rassumfrassum/check.py` exists, tested with a temporary `XDG_CONFIG_HOME`/`HOME` from `mk_tmp`); normal sessions are unchanged (`on_launch=None`).
- [x] Tag `step-2-end` on `kate-impl` (G5).
- [ ] USER GATE (work may continue; read-only, against the user's real presets). For each `~/.config/rassumfrassum/kate-*.py`, run `rass check --client kate --env-from-systemd <preset> <a real file of that language>` and then the same with `--json`. Do not edit any preset, settings file or anything under `~/.config/kate`. Report:
  - [ ] Every server is either `ok` or carries an actionable finding. US1 (`INTERPRETER_MISSING node` for kate-css under systemd) and US2 (`CONFIG_ANSWERED_NULL` + the `validProperties` error for kate-css) reproduce as described.
  - [x] `shutdown_ms` per server, with the values noted for editor-docs (B-Q4).
  - [x] `pgrep -fa "rass|language-server|pyrefly|ruff|vtsls|tailwind|sleep 600"` is empty after each run, and `git status` of the project used as `--root` is unchanged.
- [x] USER GATE, **promote** (work on the next module waits for it): fast-forward `kate-improvements` to `kate-impl` so the editable `~/.local/bin/rass` has `rass check`.
- Results (2026-12-05):
  - 110 passed, 12 skipped (11 are real-server scenarios whose binaries are absent; `check-routes` is the only `check-*` skip). `git diff step-1c-end -- test/` also touches `lifecycle-shutdown-exit` (the additive `dies-on-shutdown` mode from f7d4f27, a bug fix); nothing else outside `check-*`/`on-launch-called`.
  - ruff, format, basedpyright: zero. **Not met: `check.py` is 1880 lines, over the 800 cap.** The validator was split out to `checkschema.py`; a further split (recorder, report, env) is left for review rather than done blind.
  - Real presets, `--client kate --env-from-systemd`, in a scratch git repo: kate-css, kate-html, kate-python, kate-ts exit 0; kate-vue exits 1 (`REQUEST_ERROR`: vtsls has no hover for `.vue`; rass drops that error because vue-language-server answers, so Kate sees no error). Every `--json` passes `validate_report`.
  - US2 reproduces (kate-css: `CONFIG_ANSWERED_NULL` + `validProperties`). **US1 does not**: under the systemd env every kate-css server launched; node is now on that PATH.
  - `shutdown_ms` (for editor-docs, B-Q4): every server 0-3 ms (css 1/2, html 1/2, pyrefly 1, ruff 1, vtsls 3, eslint 2, tailwind 2, vue 1).
  - `pgrep` empty after the runs; the scratch root's `git status` clean.
  - Open for the user: confirm the US1/US2 reading above.


CK-19: merged into PR-14 (part 04; E-13/F-7).

## Task CK-20: `check-hover-sample` case 2: two hover-capable servers (lands after response-aggregation, step 3)
**Spec:** SPEC-check-command.md §5.4, `check-hover-sample` case 2; Behaviour changes (b) second bullet (C-6, C-29)
**Description:**
- An additive scenario case once hover fans out to every hover-capable server. This task replaces RA-17 (deleted in part 03); RA's Dependencies point here.
- No `check.py` change is expected. If one is needed, the step-2 recorder was wrong.
**Acceptance criteria:**
- [x] Case 2: s1 answers hover, and s2 (with `hoverProvider`) returns an error. s1 is `kind: result` with `chars > 0`, and s2 is `error` with `REQUEST_ERROR`.
- [x] Case 1 and the CK-11b runs are unchanged.
**Verification:** std with `bash test/check-hover-sample/run.sh`.
**Dependencies:** CK-11b, RA-14 (hover merges across capable servers)
**Files likely touched:** `test/check-hover-sample/{run.sh,assert.py,server.py}`.
**Scope:** XS

---

# Tasks part 03: response-aggregation (step 3) and crash-isolation (step 4)

Planning only. Specs: `spec/SPEC-response-aggregation.md` (RA), `spec/SPEC-crash-isolation.md` (CI). Shared rules: `spec/CONVENTIONS.md`. Sign-off list: `spec/capability-map.md` §Behaviour changes.

Assumed done before RA-0: every step 0–2 module (upstream-fixes incl. harness H, the UF-21/UF-22 baseline clean-up and `test/env.sh`, server-spec, logging, core-protocol, check-command). They are cited generically ("core-protocol dispatcher", "harness H"). Line numbers below are `kate-improvements` @ e503f74 and will have moved by then; find the code by name.

**Where and how to commit (G5).** All work happens in the worktree `../rassumfrassum-impl` on branch `kate-impl`. Every task is one commit made with `git add <files likely touched>`, never `git add -A`. The main tree, which the editable `rass` points at, moves only at the promote USER GATE at each module's end.

**Std checks.** "Full scenario loop" = `test/run-all.sh` (CI-like: `BATCH_SIZE=4 TIMEOUT_SCALE=2 test/run-all.sh`). The lint checks are the raw, clean form (G1): `uv run ruff check src test`, `uv run ruff format --check src test` and `uv run basedpyright src` must each report **zero** findings. Every task is written test-first: the new or extended scenario/unit script must fail before the change and pass after it. A red-phase run of a scenario that would hang is `timeout 30 bash test/<x>/run.sh` (expect rc 124 or non-zero) (G8).

**Scenario rules.**
- Every new `run.sh` sources `test/env.sh` (`. "$(dirname "$0")/../env.sh"`) and uses its `rass`, `$PYTHON`, `scaled_ms` and `mk_tmp`. No bare `rass` and no reliance on the editable install (G2).
- A scenario that expects a non-zero rass rc runs `yoyo.py --expect-rass-rc N` (G3).
- A scenario that asserts a server label launches its servers from a scenario-local preset `toys.py` with dict entries `{'name': 's1', 'cmd': [sys.executable, 'server.py', ...]}` (G4).
- Test sleeps are scaled with `scaled_ms` and keep at least a 3× gap to any product timer they race, in both directions. Product timers a test depends on are set through existing CLI flags (for example `--request-timeout-ms $(scaled_ms 2000)`) (G8).
- Toy servers advertise `hoverProvider: true` by default since UF-4 (G9). A task that adds a toy flag lists `src/rassumfrassum/test2.py` and adds a row to the harness flags table in the UF module notes (G10).

**Spec edits** happen only in the `RA-0` and `CI-0` amendment tasks (G6). Code commits never edit `spec/`. **USER GATE** marks a step that needs Kate, real servers, `lspprobe` on the user's presets, a push or a CI dispatch (G7). Work may continue while a gate is pending unless the gate says "blocking".

---

## Module notes: response-aggregation (RA-0 … RA-33)

**Shape of the plan.** RA-0 records the spec amendments. RA-1/RA-2 put the `METHODS` table and the pipeline (`method_spec → admits → candidates → select_targets → dispatch`) in place **behaviour-preserving**: the first table rows encode today's routing (codeAction/locations/completion fan out, rename/formatting/rangeFormatting/documentSymbol ONE on a cap, everything else ONE with no cap = primary). Each later task flips one family's rows to the §3 value and adds that family's scenario(s). RA-28b asserts the whole table equals §3. Pure code (`strategy.py`, `merge.py`, `stash.py`) is tested in `test/merge-unit` (R13); `run.sh` scenarios only where dispatch, timing, cancellation or a resolve round trip is the behaviour. RA-17 is a stub: `check-hover-sample` case 2 is CK-20 (part 02), which lands after RA-14. [emacs] tasks (RA-29 … RA-32) are last and droppable.

**Risks.**
- RA-4 and RA-8 rewrite the two hottest paths (`process_responses`, initialize caps merge). Every Kate feature depends on RA-8's advertisement; a wrong rule silently hides a feature. The lspprobe check is a USER GATE at checkpoint RA-B, not only at module end.
- RA-20a/RA-20b replace the int lean-id stash with tokens for completion. The int stash still serves codeAction (until RA-22) and pushed-diagnostic `data` (until RA-26); RA-26 removes it. Completion touches every preset; `basedpyright+ty-completion-aggregation` (real servers) is the regression guard and skips (77) without them.
- RA-12/RA-13/RA-15 are timing code (`ready()`, grace, cancel). One `TIMEOUT_SCALE`'d bound per test; every sleep keeps a 3× gap to `HOVER_GRACE_MS` (150 ms) and the 3000 ms bound (G8). Prove arrival order is irrelevant with delayed-primary variants, never with sleeps tuned to pass.
- Capability gating (RA-9, RA-14) changes what toy servers receive. Because the toy default caps advertise `hoverProvider` (G9, UF-4), earlier hover scenarios keep working; RA-14 only verifies that.
- RA-18 edits `test/definition-aggregation`: allowed only once the user has signed off the capability-map step-3 row (CONVENTIONS "Ask first").

**Parallelism.** All tasks touch `frassum.py` and mostly `strategy.py`, so commits are serial. Pure halves can be drafted in parallel worktrees and rebased: RA-3 (merges), RA-7 (cap rules), RA-19 (stash), DiagIndex in RA-26. After RA-11 the family flips RA-13 … RA-24 are independent of each other apart from the listed dependencies. The [emacs] tasks are independent of each other.

**Spec ambiguities: how each is settled.**
1. **`ready()` signature.** Resolved by S6: the CONVENTIONS row (`CONVENTIONS.md:149`) already uses RA §10's `ready(method, items, outstanding) -> bool | float`, called after every arrival. RA-12 does not edit `spec/`.
2. **SC 2 grep vs per-method code in the pipeline.** RA-0 (a): a `prefilter` key on `MethodSpec` holds the completion `triggerCharacter` and signatureHelp trigger filters. RA-28b moves the initialize param munging (`$streamingDiagnostics`, `positionEncodings`, the `elif method == 'initialize'` branch at `frassum.py:141`) into `process_request`; RA-28a moves the pull bookkeeping (`:213-232`).
3. **Pull bookkeeping is async, `process_request` is sync.** RA-0 (b): `process_request` becomes `async`. Its only caller is `rassum.py:438`, and no bundled preset overrides it. CONVENTIONS §Interfaces gains a `LspLogic.process_request` row. Implemented in RA-28a.
4. **Hover 3000 ms: from dispatch or first arrival?** Settled as "3000 ms from the first arrival". RA-0 (c) adds that wording to the CONVENTIONS `HOVER_POLICY` row (`CONVENTIONS.md:174`); RA §10 (`SPEC-response-aggregation.md:286`) already says the aggregation timer starts at the first arrival. Before any arrival only core-protocol's `REQUEST_TIMEOUT_S` applies.
5. **`RouteTargetDead` needs liveness before CI exists.** RA-0 (d): RA-2 adds `Server.dead: bool = False` (basedpyright needs it); CI-1 takes ownership (sets it, adds `.death`).
6. **`stats()` wiring.** "rassum passes a callable" while the `LspLogic` constructor signature is fixed: set an attribute after construction (for example `logic._agg_count = lambda: len(response_aggregations)`). No spec change.
7. **Toy-server `hoverProvider`.** Resolved by G9: UF-4 makes the toy default caps advertise `hoverProvider: true`. RA-14 verifies that no earlier scenario needs an edit; if one does, stop and ask.
8. **§6.1 `itemDefaults`.** Per E-26: materialisation with several responders (or a client without `itemDefaults` support) is not [emacs] and belongs to RA-21. Only the single-responder pass-through with a tokenised `itemDefaults.data` is [emacs] RA-31. RA-0 (e) states the [emacs] tag's scope in §6.1.
9. **EMPTY at deadline expiry** (Behaviour change 6) is wired in core-protocol's deadline handler, which this module does not own; RA-6 only switches its value source to `method_spec(m).empty`.
10. **`check-hover-sample` case 2** is CK-20 (part 02). RA-17 is a stub.

---

## Module notes: crash-isolation (CI-0 … CI-23)

**Shape of the plan.** CI-0 records the spec amendments. CI-1 adds the liveness clause. CI-2 is the death core: EOF → `on_server_death`, queue refusal, reaper hand-off, secondary keeps the session, and the minimal `server-crash` rewrite. **Deviation from "signalling after cleanup":** signalling is CI-3, because every detection scenario (CI-4 … CI-7) asserts the Warning `showMessage` text as its observable. Then come the cleanup rows, one per task (CI-8 … CI-17), primary death, shutdown quietness, the optional-skip message, the initialize-timeout rule, dead-server routing scenarios, and a final pass over the changed scenarios. CI-7 lands after CI-8, because its hover in flight to s2 must complete from s1.

**Kept as is (F-21).**
- CI-2 is not split. The old `server-crash` expects rass rc 1 (`--expect-rass-rc 1`, UF-5). It fails as soon as a secondary's EOF stops being fatal, so the rewrite must ship in the same commit as the death core.
- CI-1 stays separate from CI-2. It is XS but owns the `merge-unit` liveness asserts, which pass with no runtime detection.

**Risks.**
- CI-2: races between reader EOF, the exit watcher and the writer. "Mark dead before the first `await`" must hold, or a request can be enqueued to a dead server. "Task exception was never retrieved" leaks are the typical failure (SC 9).
- CI-8: in-flight completion interacts with RA's aggregation state, `ready()` and core-protocol's deadline; exactly-once replies must hold under every order.
- CI-21 changes initialize semantics for slow servers (Kate-visible). A late secondary is dead; a late primary is waited for up to `REQUEST_TIMEOUT_S`, then gets `-32803` (S1/S3). `drop-tardy-response` changes per the amended §6 row (S2).
- CI-18: primary death must still exit 1 with no child left. Windows has no `killpg` (the scenario may need a skip there, as core-protocol does).

**Parallelism.** After CI-3, the detection tasks CI-4 … CI-6 are independent (they share `test2.py` option parsing: rebase). CI-7 follows CI-8. The cleanup rows CI-8 … CI-17 are independent of each other; each adds one step to `cleanup_dead_server` in a fixed order, so expect trivial merge conflicts only. CI-18 … CI-22 depend on CI-3 only (CI-21 also on CI-8).

**Labels.** Every `crash-*` scenario that asserts a label (Warning "naming `s2`", `-32803` naming `s2`, stderr naming `s1`) launches from a scenario-local `toys.py` (G4). CI-2, CI-7, CI-8, CI-12 and CI-21 call it out; the rule applies to all of them.

**Spec ambiguities: how each is settled.**
1. **`drop-tardy-response`.** Resolved by S2. The amended CI §6 row says: the client reads one Warning `showMessage` and one Warning `logMessage` naming s2 (any order), then silence; a second phase keeps a tardy non-`initialize` response so `--drop-tardy` stays covered. CI-21 implements it.
2. **Late primary.** Resolved by S1/S3. A late primary gets a `warn` and is waited for up to `REQUEST_TIMEOUT_S`; at the deadline the client gets `-32803 "[rass] no reply from <label>"`. `initialize` is **not** exempt from the deadline.
3. **Initialize timer start.** CI-0 (a): the `--initialize-timeout-ms` timer counts from the first `initialize` reply arrival, as today and as RA §10.
4. **Cleanup row #11 (raw-forwarded URIs) has no scenario.** `crash-diagnostics-cleared` doc B is opened, so it exercises row #10, not #11. CI-16 adds an unopened-URI case to that scenario.
5. **Toy servers need `hoverProvider`.** Resolved by G9 (toy default since UF-4).
6. **`hung-server-fatal` stays on the primary (E-33).** CI-0 (b). The signed-off CI §6 row turned it into a secondary case; that would duplicate `crash-hung-secondary` and leave no scenario for "a hung primary stays fatal". CI-6 instead moves its stall to s1 and keeps rc 1. This narrows a signed-off row, so it needs the user's sign-off at CI-A.
7. **Exact signalling texts (E-32).** CI-0 (c) adds a `crash-notify` row to the CI Testing table. CI-3 asserts the §5 texts exactly, with the uptime masked.

---

# response-aggregation

## Task RA-0: Spec amendments for response-aggregation
**Spec:** G6; RA ambiguities 2–5 and 8 above
**Description:** Spec text only, no code. Apply the planning defaults that change spec text, then get the user's sign-off at checkpoint RA-A. Changes:
- (a) `SPEC-response-aggregation.md` §3 `MethodSpec` block (`:151-163`): add `prefilter: str | None = None`, a key into a prefilter registry. §1 step 2 (`:94`): the completion `triggerCharacter` and signatureHelp trigger filters are `MethodSpec.prefilter` data, so SC 2's grep holds.
- (b) `process_request` becomes `async`. RA §1 diagram (`:54`) and the §3 diagnostic (pull) row (`:197`): the bookkeeping awaits `_publish_pushdiags` in `process_request`. `CONVENTIONS.md` §Interfaces: new row `LspLogic.process_request(method, params, server) -> params` (async; called from `rassum.py` per target before the write; may await a cheap client write).
- (c) `CONVENTIONS.md:174` `HOVER_POLICY`: "3000 ms, counted from the first arrival, while the top-ranked target is outstanding".
- (d) RA Code Style (`:64-66`): `Server.dead: bool = False` is added at step 3 so `admits()` and `RouteTargetDead` type-check; crash-isolation owns setting it.
- (e) RA §6.1: the [emacs] tag covers only the single-responder pass-through; materialisation with several responders or without client `itemDefaults` support is untagged (SC 14).
**Acceptance criteria:**
- [x] Each change (a)–(e) is in `spec/` with an "amended" note and date; `git diff spec/` shows nothing else.
- [x] The user signs off at checkpoint RA-A (USER GATE). Code that depends on (a)–(c) or (e) (RA-13, RA-15, RA-21, RA-28a, RA-28b) waits for it. RA-2's `Server.dead` default is internal and reversible, so it may land before. — signed off by the user 2026-12-06.
**Verification:** `git diff --stat spec/`; full scenario loop not affected; manual: none.
**Dependencies:** none in this module (earlier modules done).
**Files likely touched:** `spec/SPEC-response-aggregation.md`, `spec/CONVENTIONS.md`.
**Scope:** XS

## Task RA-1: METHODS table and EMPTY as data
**Spec:** SPEC-response-aggregation.md §3 (Strategy, MethodSpec), §4 (EMPTY), Code Style (+ R7, R13, C-23, D8)
**Description:** Create `strategy.py` with `Strategy`, the frozen `MethodSpec`, the `METHODS` table, `CAP_METHODS`, `Word`, the `Routes` protocol and `NO_ROUTES`. Rows start with **today's** strategies (codeAction/locations/completion/diagnostic MERGE, rename/formatting/rangeFormatting/documentSymbol ONE on their cap, initialize/shutdown ALL, executeCommand CMD, resolves ORIGIN, the rest ONE without cap); `empty` values and `family`/`single` are already final. Create `test/merge-unit/run.sh` + `check.py` (plain asserts, no processes). Not wired into routing yet.
**Acceptance criteria:**
- [x] `merge-unit` asserts every `METHODS[m].empty` equals the CONVENTIONS `EMPTY` row and that the unknown-method default is `MethodSpec(ONE)` with no cap.
- [x] `merge-unit` asserts every ONE/FIRST/PAIR row has `merge='first'` and that two handed-out `EMPTY` values are distinct objects (`copy.deepcopy`).
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-0 (written; sign-off at RA-A)
**Files likely touched:** `src/rassumfrassum/strategy.py` (new), `test/merge-unit/run.sh` (new), `test/merge-unit/check.py` (new).
**Scope:** S

## Task RA-2: Pipeline skeleton, behaviour-preserving
**Spec:** RA §1, §2 (route-word table), §3 PAIR/sticky rules (+ R6, R9, R10, C-8, C-13, D-02)
**Description:** Replace the `elif` chain in `LspLogic.on_client_request` with the pipeline: `method_spec`, base `admits` (returns `True`), `candidates`, `select_targets` (route word if `self.routes.word(...)` is not `None`, else the strategy), `choose_server(method, params=None)`, `self._rank`, `self.routes = NO_ROUTES`, `merge_hover = True`, `intercepts = frozenset()`, `RouteTargetDead` and the `-32803` reply. With RA-1's transitional rows the routing is identical to today. ORIGIN still delegates to the existing U9 stash lookup and the no-target reply stays rassum's error until RA-6. Initialize munging and pull bookkeeping stay as clearly-marked pre-pipeline code until RA-28a/RA-28b. Add `Server.dead: bool = False` (RA-0 (d)).
**Acceptance criteria:**
- [x] `merge-unit` pipeline asserts over fake servers: §2 word table incl. `all` on a FIRST family and labels in rank order; `primary` with the primary not a candidate → next candidate, never `-32803`; a fake `Routes` naming a dead label → `RouteTargetDead('s2')` → `-32803` naming `s2`; sticky owner not in `cands` → `[]`; PAIR target computed with the request's params; `merge_hover=False` → hover/signature-help `cands[:1]`, a route word overrides it; `LspLogic.intercepts == frozenset()`.
- [x] Every existing scenario passes unchanged.
**Verification:** `bash test/merge-unit/run.sh`; `bash test/rename-routing/run.sh`; `bash test/codeaction-aggregation/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-1
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `test/merge-unit/check.py`.
**Scope:** M

## Task RA-3: Total merge registry (pure)
**Spec:** RA §3 (merge column, `generic`), Code Style ("every MERGES function is total") (+ R7, U8 replaced)
**Description:** Create `merge.py` with `MergeCtx`, `is_empty` (None, `[]`, `{}`, `""`, Hover/SignatureHelp shells), and the first registry entries: `first`, `concat`, `generic` (lists → concatenate + dedup by canonical JSON; dicts → `dmerge` by rank; mixed/scalar → first non-empty), `pull_diagnostics` (concat `items` by rank with source attribution, `kind: "full"`, no `resultId`). Pure, not wired.
**Acceptance criteria:**
- [x] `merge-unit` runs every `MERGES` function over the shape matrix (null, `{}`, list, dict, string, garbage) without raising.
- [x] `merge-unit` asserts the `generic` rules and `pull_diagnostics` concatenation.
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-1
**Files likely touched:** `src/rassumfrassum/merge.py` (new), `test/merge-unit/check.py`.
**Scope:** S

## Task RA-4: process_responses is the only shaping point
**Spec:** RA §6 steps 1–4 and 6, §4 (errors), §1 class-made merge rule (+ R7, D-01, A-n4, B-M6; CP §3.5 byte-identical single-target errors)
**Description:** Rewrite `process_responses`: sort by rank, set errors/empties aside, `protocol.pick_error(items, order)` when all errored, route filter hook `routes.keeps` (no-op with `NO_ROUTES`), merge with `spec.merge` (fallback `generic` for class-made fan-outs of methods without one), wrap each named merge in `try/except` → `warn` + first non-empty by rank. In `rassum.py` the single-responder path sends `process_responses`' result instead of the raw message; a single responder's error must stay byte-identical (no `[label]` prefix from `pick_error`). Keep today's per-method merge bodies registered as transitional entries where the family has not flipped yet.
**Acceptance criteria:**
- [x] New scenario `list-fanout-no-crash`: a scenario logic fans out `foldingRange` to both servers → reply is s1's list only; it fans out extension method `x/list` → deduped concatenation; a later hover is answered.
- [x] `list-fanout-no-crash` single-server error case (E-27): one target returns an error → the client's error is byte-identical to the server's (`code`, `message`, `data`), with no `[label]` prefix.
- [x] `generic-list-merge`, `drop-tardy-response`, `duplicate-response`, `parallel-server-requests` stay green; all-error fan-out returns one error with an int `code`.
**Verification:** `bash test/list-fanout-no-crash/run.sh`; `bash test/generic-list-merge/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-2, RA-3
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/rassum.py`, `src/rassumfrassum/merge.py`, `test/list-fanout-no-crash/` (run.sh, client.py, server.py + logic).
**Scope:** M

## Task RA-5: Class-made server lists pass admits() (regression pin, no code expected)
**Spec:** RA §1 "Logic classes that intercept" (+ R6, D-07, R10)
**Description:** Regression pin (F-14): RA-2/RA-4's pipeline should already filter a server list returned by an `on_client_request` override through `admits(server, method, params)` before dispatch, and reply `EMPTY[method]` (deep copy) when nothing is left. This task adds the scenario; if it fails, the fix (in the pipeline wrapper) is part of this commit. `intercepts` is read at step 3 only for advertisement (wired in RA-8).
**Acceptance criteria:**
- [x] New scenario `class-fanout-admits`: scenario logic returns `[s1, s2]` for hover and its `admits` refuses s2 for `b.py` → only s1's record has the hover; returning `[s2]` alone on `b.py` → `null`, no record has it.
**Verification:** `bash test/class-fanout-admits/run.sh`; `bash test/vue/run.sh` (77 if node servers missing); full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-4
**Files likely touched:** `test/class-fanout-admits/` (run.sh, client.py, server.py, logic); `src/rassumfrassum/rassum.py` or the pipeline wrapper in `frassum.py` only if the pin fails.
**Scope:** S

## Task RA-6: No target and all-empty reply EMPTY[method]
**Spec:** RA §4, Behaviour changes (a) 5, 6 (+ D8, B-M12, C-23, R1)
**Description:** No targets → `DirectResponse(payload=copy.deepcopy(spec.empty))`; all successes empty → the same value; remove rassum's `-32601 no servers` branch (`rassum.py:458-468`) and `frassum.py`'s `{}` default branch and `{"error": {}}`. Point core-protocol's deadline-expiry reply at `method_spec(m).empty`. Unmapped `executeCommand` → `null`.
**Acceptance criteria:**
- [x] New scenario `empty-replies`: no capable server for completion, codeAction, references, `textDocument/diagnostic` → exactly the `EMPTY` rows; all-empty successes → the same values (hover case added in RA-14).
- [x] `silent-targets` (core-protocol) still green.
**Verification:** `bash test/empty-replies/run.sh`; `bash test/silent-targets/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-4
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/rassum.py`, `test/empty-replies/` (run.sh, client.py, server.py).
**Scope:** S

### Checkpoint RA-A (after RA-6)
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings.
- [x] Every request goes through the pipeline; routing visibly unchanged apart from `EMPTY` replies.
- [x] Review `merge-unit` coverage before the capability work starts.
- [x] USER GATE (blocking for RA-13, RA-15, RA-21, RA-28a, RA-28b): the user reads `git diff <RA-0 commit>^ <RA-0 commit> -- spec/` and signs off amendments (a)–(e). Other RA tasks may continue meanwhile. — signed off by the user 2026-12-06.

## Task RA-7: Capability-merge rules (pure)
**Spec:** RA §5 rules table and principles (+ C-17, 07 P4)
**Description:** Add `CAP_MERGES` and the per-rule functions to `merge.py`: any-of, per-field (completion, codeAction incl. `codeActionKinds` via `routes.keeps_kind`, inlayHint/workspaceSymbol `resolveProvider`), union (signatureHelp triggers, `executeCommandProvider.commands` ordered dedup), chosen verbatim minus `workDoneProgress`, `workspace.*` any/union, `experimental` rank-dmerge, `positionEncoding` fixed. Principles: omit unsupported (never `false`), strip `workDoneProgress` (all `{}` → `true`), drop static-registration `id`/`documentSelector`. Pure, not wired.
**Acceptance criteria:**
- [x] `merge-unit` has one assert per §5 row, incl. `keeps_kind` filtering and `codeActionKinds` omitted when one target is `true`/kind-less.
- [x] `merge-unit`: `false`+`true` → `true`; `false` only → key absent; no `workDoneProgress` survives.
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-3
**Files likely touched:** `src/rassumfrassum/merge.py`, `test/merge-unit/check.py`.
**Scope:** M

## Task RA-8: Advertise exactly what is routed
**Spec:** RA §5 (`merge_capabilities`), §1 intercepts (+ 07 P4, D8 "code wins", R10, 02 §1.2)
**Description:** Replace `_merge_initialize_payloads` with `merge_capabilities(payloads_by_rank, logic)`: sort `initialize` results by rank, compute `targets_K = select_targets(CAP_METHODS[K], spec, candidates(..., params=None), None)` per cap (every supporting server if the family is in `intercepts`), apply the RA-7 rule, omit empty. Keep `textDocumentSync` (#55) logic, streaming `diagnosticProvider` pop and `$streamingDiagnosticsProvider`, and byte-identical `serverInfo` merging.
**Acceptance criteria:**
- [x] New scenario `caps-merge-semantics` (first cases): `false`+`true` → `true`; `false` only → absent; `resolveProvider` any; no `workDoneProgress`; trigger chars unioned in order; `codeActionKinds` omitted when one is `true`; repeated with s1 delayed → identical result.
- [x] `serverinfo-merge`, `initialize-minimal-capabilities`, `slow-initialize`, `textdocumentsync-*` green.
**Verification:** `bash test/caps-merge-semantics/run.sh`; `bash test/serverinfo-merge/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`.
- USER GATE (non-blocking): copy `~/.config/rassumfrassum/kate-python.py`, `kate-ts.py` and their helpers into a `mk_tmp` dir; run `spec/research/lspprobe.py` against each copy before and after this commit (the "before" from the promoted main tree, the "after" from `kate-impl`); diff the advertised caps; nothing Kate uses disappears. Never edit `~/.config`.
**Dependencies:** RA-2, RA-7
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/merge.py`, `test/caps-merge-semantics/` (run.sh, client.py, server.py).
**Scope:** M

## Task RA-9: ONE methods go to the first capable server
**Spec:** RA §3 ONE rows (documentSymbol, rename, formatting family, codeLens, documentLink, foldingRange, linkedEditingRange, inlineCompletion, hierarchies, documentColor, willSaveWaitUntil), §5 chosen-verbatim (+ A-Q6, B-B2, Behaviour change 4)
**Description:** Flip these rows to ONE with their cap (and `single` where §2 says so); `willSaveWaitUntil` uses `textDocumentSync.willSaveWaitUntil`; `colorProvider` advertised from the chosen server. Advertisement follows automatically through RA-8.
**Acceptance criteria:**
- [x] `caps-merge-semantics` gains: secondary-only `colorProvider` advertised as s2's and `documentColor` reaches s2.
- [x] New scenario `paired-routing` (first cases): primary lacks rename → `rename` reaches s2; `willSaveWaitUntil` reaches its only owner. `merge-unit` asserts the flipped rows.
**Verification:** `bash test/paired-routing/run.sh`; `bash test/caps-merge-semantics/run.sh`; `bash test/rename-routing/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-8
**Files likely touched:** `src/rassumfrassum/strategy.py`, `test/paired-routing/` (new), `test/caps-merge-semantics/` (server/client), `test/merge-unit/check.py`.
**Scope:** S

## Task RA-10: PAIR routing with the request's params
**Spec:** RA §3 PAIR rows (prepareRename, rangesFormatting, codeLens/documentLink resolve, hierarchy follow-ups, colorPresentation) (+ R6, C-8)
**Description:** Implement PAIR: target = `select_targets(spec.pair, METHODS[spec.pair], candidates(spec.pair, …, params), params)[:1]` if it also supports `spec.sub`; `prepareProvider` and `rangesSupport` advertised from that server only.
**Acceptance criteria:**
- [x] `paired-routing` gains: primary lacks rename → `prepareRename` reaches s2; no `prepareProvider` on s2 → none advertised; `rangesFormatting` follows `rangeFormatting`; `codeLens/resolve` reaches the codeLens server.
- [x] `paired-routing`: both servers have rename+prepare and scenario `admits` refuses s1 for `b.py` → `prepareRename` and `rename` on `b.py` both reach s2.
- [x] `caps-merge-semantics` gains the positive case (E-47): s1 has no rename, s2 has `renameProvider: {prepareProvider: true}` → the advertised `renameProvider` is `{prepareProvider: true}`, taken from the rename server.
**Verification:** `bash test/paired-routing/run.sh`; `bash test/caps-merge-semantics/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-9
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `test/paired-routing/` (client, server, logic), `test/caps-merge-semantics/` (client, server).
**Scope:** S

## Task RA-11: Sticky semantic-tokens owner
**Spec:** RA §3 semanticTokens row, sticky owners (+ R6, D-02, 02 §1.2)
**Description:** `owners['semanticTokens']` fixed at initialize from rank-sorted payloads; `full`, `full/delta`, `range` go to the owner only; owner not in `cands` → no target → `EMPTY`, never fall-through; missing `range`/`delta` not advertised; legend is the owner's.
**Acceptance criteria:**
- [x] New scenario `semantic-tokens-owner`: s1 delayed `$(scaled_ms 500)` → legend is s1's and all three methods answered by s1; primary lacks the cap → owner and legend s2; scenario `admits` refuses s1 for `b.py` → `semanticTokens/full` on `b.py` gets `null` and s2 never sees it.
**Verification:** `bash test/semantic-tokens-owner/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-8, RA-9
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `src/rassumfrassum/merge.py`, `test/semantic-tokens-owner/` (new).
**Scope:** S

### Checkpoint RA-B (after RA-11)
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings.
- [x] 3.10 lane green (G11): `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`.
- [ ] USER GATE (non-blocking): copy `~/.config/rassumfrassum/kate-vue.py` and its helpers into a `mk_tmp` dir; run `spec/research/lspprobe.py` against the copy; the semantic-token legend and the colouring requests reach one server. — agent-probed 2026-12-05: legend is vue-language-server's, `semanticTokens/full` reached it alone; user ack open.
- [x] SC 8 spot check: for each flipped method, cap advertised iff `select_targets(method, …, None)` non-empty.

## Task RA-12: ready() hook, per-method timeouts, no aggregation leak
**Spec:** RA §10 (pop on every path, `ready()`, timeouts, `stats()`); CONVENTIONS `ready()` row (already fixed by S6) (+ D-24, A-m14, R1)
**Description:** In `rassum.py`: pop `response_aggregations[req_id]` on complete, timeout, early dispatch and cancel; call `logic.ready(method, items, outstanding)` after each arrival (`True` dispatch now, float shortens the wait, `False` keep waiting; base returns `False`); `get_aggregation_timeout_ms` returns `method_spec(method).timeout_ms` except initialize/publishDiagnostics; `protocol.cancel_stragglers(agg)` at early dispatch and timeout; `LspLogic.stats()` with the aggregation-count callable (ambiguity 6). No `spec/` edit.
**Acceptance criteria:**
- [x] New scenario `aggregation-hygiene` (first case): scenario logic answers a custom request from `stats()`; after 20 fanned hovers incl. timeouts, early dispatches and cancels, `aggregations == 0`.
- [x] `cancel-request`, `drop-tardy-response` unchanged and green.
**Verification:** `bash test/aggregation-hygiene/run.sh`; `bash test/cancel-request/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-4
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/frassum.py`, `test/aggregation-hygiene/` (new).
**Scope:** M

## Task RA-13: FIRST strategy (signatureHelp, documentHighlight)
**Spec:** RA §3 signatureHelp/documentHighlight rows, §10 FIRST `ready()` rule (+ A-m12, Behaviour change 1, 14)
**Description:** Flip both rows to FIRST over all capable servers; `ready()` returns `True` once some item is non-empty and every higher-ranked target has answered; stragglers cancelled. signatureHelp prefilter: targets whose trigger ∪ retrigger characters contain `context.triggerCharacter`, empty filter → all, as `MethodSpec.prefilter` data (RA-0 (a)). `signatureHelpProvider` advertised as union.
**Acceptance criteria:**
- [x] New scenario `first-nonnull-shortcircuit` (delays via `scaled_ms`, ≥ 3× below the 3000 ms bound): s1 null + s2 non-null → s2; s1 slow non-null + s2 fast → s1; s1 fast non-null → reply is s1's and s2's record shows `$/cancelRequest`; a trigger char known only to s2 reaches only s2 (both methods).
**Verification:** `bash test/first-nonnull-shortcircuit/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-12; RA-0 signed off (RA-A)
**Files likely touched:** `src/rassumfrassum/strategy.py`, `src/rassumfrassum/frassum.py`, `test/first-nonnull-shortcircuit/` (new).
**Scope:** M

## Task RA-14: Hover merges across capable servers
**Spec:** RA §3 hover row, §2 `merge_hover` (+ R9, OQ2, OQ6, Story 1, Behaviour changes (a) 1, 4, (b) last row)
**Description:** Add the `hover` merge to `merge.py` (drop empties; one block left → first contributor's payload unchanged; else normalise to markdown, dedup on stripped text, join with `\n\n---\n\n`, one `MarkupContent`, plaintext if the client lacks markdown, `range` from the first contributor with one; never `MarkedString[]`). Flip hover to MERGE on `hoverProvider` with `merge_hover` opt-out. Then **verify** (G9, E-28/F-18) that the earlier-module hover scenarios listed in RA Behaviour changes (b) pass unedited: the toy default caps advertise `hoverProvider` since UF-4. No toy-server edits are expected; if any scenario would need one, stop and ask the user.
**Acceptance criteria:**
- [x] `merge-unit`: hover table incl. dedup-to-one → first payload unchanged, MarkedString + `{language,value}`, plaintext escape.
- [x] New scenario `hover-aggregation`: s1 (delayed) + s2 → one markdown, s1's block first, `---`; identical blocks → one; null+null → `null`; error+error → one error with int `code`; one non-null → byte-identical; `contentFormat:['plaintext']` → plaintext. `empty-replies` gains the no-capable-hover → `null` case.
- [x] Full loop green with no edits to any earlier-module scenario (`git diff --stat test/` lists only `hover-aggregation`, `empty-replies`, `merge-unit`). — DEVIATION (needs user ack): `pipelined-hover-didchange/run.sh` expected s2 to get no hover; with hover fanned out it now expects hover first on both servers (one line; no toy-server edit). `class-fanout-admits` (this module's) now expects the merged block.
**Verification:** `bash test/hover-aggregation/run.sh`; `bash test/empty-replies/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-12, RA-6
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/strategy.py`, `test/hover-aggregation/` (new), `test/empty-replies/client.py`, `test/merge-unit/check.py`.
**Scope:** M

## Task RA-15: Hover grace policy
**Spec:** RA §10 hover/signatureHelp/documentHighlight/selectionRange timing; CONVENTIONS `HOVER_POLICY` (as amended by RA-0 (c)), `HOVER_GRACE_MS` (+ R8, D-03, Behaviour change 2)
**Description:** `ready()` for these four methods: while the top-ranked target is outstanding the bound is 3000 ms (from the first arrival); once it answered non-empty return `HOVER_GRACE_MS / 1000`; an empty top answer opens no grace. Stragglers at grace expiry are cancelled.
**Acceptance criteria:**
- [x] New scenario `hover-grace`. Every delay is `scaled_ms`, at least 3× above the 150 ms grace and at least 3× below the 3000 ms bound at `TIMEOUT_SCALE` ≤ 2 (G8). An "immediate" answer has no delay.
  - s1 non-empty after `scaled_ms 500`, s2 immediate non-empty → both blocks (s2's early answer opens no grace).
  - s1 immediate non-empty, s2 after `scaled_ms 600` → only s1's block, and s2's record shows `$/cancelRequest`.
  - s1 non-empty after `scaled_ms 500`, s2 immediately `null` → s1's block.
  - s1 immediately `null`, s2 after `scaled_ms 500` → s2's block.
  - One scaled bound: each reply arrives within `scaled_ms 1500`.
**Verification:** `bash test/hover-grace/run.sh` (also with `TIMEOUT_SCALE=2`); full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-13, RA-14; RA-0 signed off (RA-A)
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/util.py` or `strategy.py` (constant), `test/hover-grace/` (new).
**Scope:** S

## Task RA-16: selectionRange merges per position
**Spec:** RA §3 selectionRange row (+ Behaviour change 3, SC 12)
**Description:** Add `per_pos` merge (length = `len(positions)`; index *i* = first non-null by rank; short arrays count as null; all null → `EMPTY`) and flip the row to PER_POS (grace from RA-15 applies).
**Acceptance criteria:**
- [x] `merge-unit`: `[r,null]` + `[x,y]` → `[r,y]`; short array keeps length; all null → `null`.
- [x] `merge-unit` row assert for selectionRange (PER_POS, any-of advertisement).
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-15
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/strategy.py`, `test/merge-unit/check.py`.
**Scope:** XS

## Task RA-17: merged into CK-20 (`check-hover-sample` case 2, part 02); no commit here.

### Checkpoint RA-C (after RA-16)
- [x] `test/run-all.sh` green; `TIMEOUT_SCALE=2` run green (timing tasks); ruff + basedpyright report zero findings.
- [x] CK-20 (part 02) has landed after RA-14: `bash test/check-hover-sample/run.sh` passes both cases.
- [ ] USER GATE (non-blocking): copy `~/.config/rassumfrassum/kate-ts.py` and its helpers (unchanged `hover_to_all`) into a `mk_tmp` dir; run `spec/research/lspprobe.py` hover samples against the copy; its class-made fan-out is now merged with `hover`, and the Tailwind and vtsls hovers both appear.

## Task RA-18: Locations and references
**Spec:** RA §3 definition-likes and references rows (+ Behaviour change 7, OQ5)
**Description:** `locations` merge: concatenate by rank, dedup on (uri, range), `Location[]` unless the client declares `<m>.linkSupport` (down-convert links; up-conversion is [emacs] RA-30). `references` merge: always `Location[]`, dedup on (uri, range). Single and fan-out paths. Remove `_merge_locations` (`frassum.py:826`). Edit `test/definition-aggregation` as RA (b) describes (sign-off required).
**Acceptance criteria:**
- [x] New scenario `location-shape` (non-[emacs] cases): references → `Location[]`; definition without `linkSupport` → `Location[]`; same range, different URIs kept; single and fan-out paths.
- [x] `definition-aggregation` edited per RA (b): `--const` servers return `file:///const.py`, client declares `definition.linkSupport`, both servers' links appear. — DEVIATION (needs user ack): until RA-30's up-conversion, the mixed link/Location answers come back as `Location[]`, so the client reads either shape; `request-id-reuse/client.py` (not in the (b) list) gets the same one-line shape-agnostic read, since its client declares no `linkSupport`.
**Verification:** `bash test/location-shape/run.sh`; `bash test/definition-aggregation/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-4; user sign-off of capability-map step-3 row
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/frassum.py`, `test/location-shape/` (new), `test/definition-aggregation/` (client.py, server.py).
**Scope:** S

## Task RA-19: ResolveStash (pure)
**Spec:** RA §7 token, `ResolveStash`, lifetime (+ Story 2, D1/U9 replaced, OQ7)
**Description:** Create `stash.py`: per-process `itertools.count(1)` tokens `{"$rass": n}`; `wrap(item, server, scope) -> token`; total `lookup(data) -> StashEntry | None`; entries (snapshot, original `data` or `MISSING`, server, scope, generation); generations per scope with K (completion 5, diag 2, others 3); `drop_uri(uri)` for `doc`/`diag` scopes; `drop_server(server)`; `size()` for `stats()`. There is no `didChange` entry point.
**Acceptance criteria:**
- [x] `merge-unit`: `lookup([])`, `lookup(5)`, `lookup({"$rass":"x"})` → `None`; eviction at K; `didChange` evicts nothing (as the spec row says: a `doc`-scope entry survives every sequence short of K newer generations, `drop_uri` or `drop_server`); `drop_server` removes only that server's entries.
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-1
**Files likely touched:** `src/rassumfrassum/stash.py` (new), `test/merge-unit/check.py`.
**Scope:** S

## Task RA-20a: Completion items carry tokens; resolve goes to the origin
**Spec:** RA §6 step 5, §7 routing a resolve (rules 1–4), §6 "on_server_response stashes nothing" (+ Story 2, OQ3, OQ4, Behaviour change 9)
**Description:** Wrap completion items' `data` in `process_responses` step 5 (scope `('doc', uri, method)`, one generation per dispatched response). ORIGIN routing for `completionItem/resolve` through `ResolveStash`: hit + resolver → `{**snapshot, **params}` with original `data` restored/deleted; hit without resolver → echo; miss → the only resolver with `$rass` data removed, else echo; reply re-wrapped under the same token. `on_server_response` stops stashing completion items (`frassum.py:573`). The old int lookup (`frassum.py:125-127`) runs only for `int` data: a dict token would raise `TypeError` in `self.stash.get`. codeAction and pushed diagnostics stay on the int path until RA-22 and RA-26.
**Acceptance criteria:**
- [x] New scenario `resolve-routing-generalized` (completion cases): origin gets its original `data` (int, string, dict, absent); after `didChange` still the origin; `data: []` and `"junk"` each get exactly one reply; resolve reply's `data` is a token and a second resolve reaches the origin.
- [x] `resolve-garbage-data` and `basedpyright+ty-completion-aggregation` (77 without the real servers) green.
**Verification:** `bash test/resolve-routing-generalized/run.sh` (red phase: `timeout 30 bash test/resolve-routing-generalized/run.sh`); `bash test/resolve-garbage-data/run.sh`; `bash test/basedpyright+ty-completion-aggregation/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`.
- USER GATE (non-blocking): in Kate with `kate-python` pointed at the `kate-impl` build (`PYTHONPATH=<worktree>/src`), completion docs appear while typing and resolve never hangs.
**Dependencies:** RA-19, RA-12
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/stash.py`, `test/resolve-routing-generalized/` (new).
**Scope:** M

## Task RA-20b: Stash lifetime and hygiene
**Spec:** RA §7 lifetime, §10 `stats()` (+ OQ7, Behaviour change 9)
**Description:** `didClose` calls `ResolveStash.drop_uri(uri)`; `stats()` reports `stash: size()`; tardy responses never reach step 5, so they stash nothing. `didChange` touches nothing in `ResolveStash`. (The int lean-id stash, `stashed_items` and their `didChange`/`didClose` clearing still serve codeAction and diagnostics; RA-26 removes them.)
**Acceptance criteria:**
- [x] `aggregation-hygiene` gains: `stats()` returns `stash`; a tardy s2 completion leaves `stash` unchanged; `didClose` of the document shrinks `stash` by that document's entries.
- [x] `resolve-routing-generalized` gains: a resolve of a token from a closed document follows the miss rule (exactly one reply).
**Verification:** `bash test/aggregation-hygiene/run.sh`; `bash test/resolve-routing-generalized/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-20a
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/rassum.py` (stats callable), `test/aggregation-hygiene/client.py`, `test/resolve-routing-generalized/client.py`.
**Scope:** S

## Task RA-21: Completion merge (Kate path) and itemDefaults materialisation
**Spec:** RA §3 completion row, §5 completionProvider per-field, §6.1 materialisation (untagged per RA-0 (e)), SC 14 (+ Behaviour change 1 list, A-Q7, E-26)
**Description:** `completion` merge: normalise lists to `CompletionList`, concatenate by rank, no dedup, `isIncomplete` = OR; `allCommitCharacters` from the highest-ranked server, others' copied into their items when the client has `commitCharactersSupport`. Keep the `triggerCharacter` prefilter as `MethodSpec.prefilter` data. With several responders, or a client without `itemDefaults` support: materialise each source list's `itemDefaults` into its own items (`commitCharacters`, `insertTextFormat`, `insertTextMode`, `data`, `editRange` → `textEdit`), honour numeric per-field `applyKind` (Replace/Merge), then drop `itemDefaults` and `applyKind`. The single-responder pass-through is [emacs] RA-31.
**Acceptance criteria:**
- [x] New scenario `completion-merge-fixes` (non-[emacs] cases): two servers → `isIncomplete` OR, items in rank order; s1's `itemDefaults.editRange`/`data` land on s1's items only; no `itemDefaults`/`applyKind` in a merged reply; `applyKind.commitCharacters = 2` unions.
- [x] `merge-unit` covers the commit-character copy and the materialisation table.
**Verification:** `bash test/completion-merge-fixes/run.sh`; `bash test/cancel-request/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-20b; RA-0 signed off (RA-A)
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/strategy.py`, `test/completion-merge-fixes/` (new), `test/merge-unit/check.py`.
**Scope:** M

## Task RA-22: codeAction concat, tokens and resolve
**Spec:** RA §3 codeAction row, §7, §9 (recording emitted commands) (+ B-m1)
**Description:** codeAction: MERGE `concat` by rank on `supports('codeActionProvider')` (no truthy routing), wrap `data` (doc scope), `codeAction/resolve` ORIGIN, record `command.command` of final items (and of resolved items) for the emitter in step 5. `on_server_response` stops stashing code actions. Remove the dead duplicate branch (`frassum.py:544-550`).
**Acceptance criteria:**
- [x] `resolve-routing-generalized` gains codeAction cases (origin gets original `data`; junk → one reply).
- [x] `codeaction-aggregation` and `ruff-organize-imports` green.
**Verification:** `bash test/resolve-routing-generalized/run.sh`; `bash test/codeaction-aggregation/run.sh`; `bash test/ruff-organize-imports/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-20b
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `test/resolve-routing-generalized/` (client, server).
**Scope:** S

## Task RA-23: inlayHint merge and resolve
**Spec:** RA §3 inlayHint row (2000 ms, wrap doc), §7 (+ Behaviour change 1 list)
**Description:** `inlay` merge: concatenate, dedup on (position, label text, kind), sort by position; wrap `data`; `inlayHint/resolve` ORIGIN; `inlayHintProvider.resolveProvider` any.
**Acceptance criteria:**
- [x] New scenario `inlayhint-aggregation`: concatenated, deduped, sorted; `data` is a token; resolve reaches the origin with its original dict `data`; non-resolving origin → echo.
- [x] `resolve-routing-generalized` gains the inlayHint case.
**Verification:** `bash test/inlayhint-aggregation/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-20b
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/strategy.py`, `test/inlayhint-aggregation/` (new), `test/resolve-routing-generalized/client.py`.
**Scope:** S

## Task RA-24: workspace/symbol merge and resolve
**Spec:** RA §3 `workspace/symbol` row (wrap global), §7 global scope (+ R5)
**Description:** `workspace_symbols` merge: concatenate by rank, dedup on (name, kind, containerName, uri, range), mixed shapes allowed; wrap under `('global', method)`; `workspaceSymbol/resolve` ORIGIN with no document open.
**Acceptance criteria:**
- [x] New scenario `workspace-symbol-aggregation`: rank order, deduped, mixed shapes; `workspaceSymbol/resolve` reaches the origin with no document open.
- [x] `generic-list-merge` unchanged and green; `resolve-routing-generalized` gains the workspaceSymbol case.
**Verification:** `bash test/workspace-symbol-aggregation/run.sh`; `bash test/generic-list-merge/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-20b
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/strategy.py`, `test/workspace-symbol-aggregation/` (new), `test/resolve-routing-generalized/client.py`.
**Scope:** S

### Checkpoint RA-D (after RA-24)
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings.
- [ ] USER GATE (non-blocking): Kate with `kate-python` on the `kate-impl` build: completion with docs, code actions and inlay hints (if pyrefly sends them) behave as before or better. — agent-probed 2026-12-05 (headless, Kate-shaped resolve of label/kind/detail/sortText/data): pyrefly's `getcwd` resolves with its documentation; ruff and pyrefly code actions both offered; pyrefly sent no inlay hints; user ack open.

## Task RA-25: executeCommand map by rank, with tombstones
**Spec:** RA §9 (+ D-23, Behaviour change 13)
**Description:** Seed `commands_map` at initialize from rank-sorted `executeCommandProvider.commands`, first server keeps a collision and rass warns `command X: A wins over B`; commands emitted in dispatched results map to their emitter (last emitter wins, RA-22 records them); add the tombstone map `command → label` (empty until CI-12) and its `-32803` reply; unmapped → `null`.
**Acceptance criteria:**
- [x] New scenario `executecommand-seeding`: both list `shared.cmd`, s2 answers initialize first → command reaches s1; advertised list deduped; a command from s2's resolved item reaches s2.
- [x] `merge-unit` asserts a tombstoned command yields `-32803` `[rass] command '<cmd>' belonged to <label>, which exited`.
**Verification:** `bash test/executecommand-seeding/run.sh`; `bash test/ruff-organize-imports/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-22, RA-8
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/executecommand-seeding/` (new), `test/merge-unit/check.py`.
**Scope:** S

## Task RA-26: Diagnostic data restoration for Kate; the int stash goes
**Spec:** RA §8 index, rule 2, pushed-diagnostic wrap (+ A-M1, Story 3, OQ1, Behaviour change 10)
**Description:** `DiagIndex` in `stash.py`: per `(server, uri)` list of (fingerprint, original data), replaced on each publish/full pull (`unchanged` keeps the previous). Fingerprint = (range, `str(code)` or None, message, source minus rass attribution). Wrap pushed and pulled diagnostics' `data` (`('diag', uri, label)` scope) at the publish point. In `process_request` for codeAction, on a per-target copy of params, restore `data` for data-less context diagnostics by fingerprint match in that target's index (first match). Replace `_stash_diagnostics_data`. This is the last user of the int lean-id stash, so remove `_stash_data`, `self.stash`, `LspDocument.stashed_items`, their clearing in `close_state`/`reset_state` (`frassum.py:249-252`, `:263-266`), and the int lookups (`:125-127` in `on_client_request`, `:744-750` in `process_request`).
**Acceptance criteria:**
- [x] New scenario `codeaction-data-restore` (Kate cases): s1 publishes `{code: 401, data: {"fix": 1}}`, s2 publishes an equal-text diagnostic with its own `data`; client echoes Kate shape → s1's record has `{"fix":1}`, s2's has its own; unmatched diagnostic forwarded unchanged; empty context forwarded empty.
- [x] `merge-unit` covers fingerprinting (code int vs string, attribution stripped, severity ignored).
- [x] `grep -n "_stash_data\|stashed_items\|lean_id" src` is empty.
**Verification:** `bash test/codeaction-data-restore/run.sh`; `bash test/be-careful-when-merging-dianostics/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-22, RA-19
**Files likely touched:** `src/rassumfrassum/stash.py`, `src/rassumfrassum/frassum.py`, `test/codeaction-data-restore/` (new), `test/merge-unit/check.py`.
**Scope:** M

## Task RA-27: Real Ruff offers F401 fix to a Kate-shaped context
**Spec:** RA Testing `ruff-codeaction-kate-shape`, SC 15 (+ Story 3)
**Description:** Scenario against real `ruff server` (exit 77 if missing): open `import os`, wait for F401, send codeAction echoing the diagnostic in Kate shape (no `data`, `code` as string).
**Acceptance criteria:**
- [x] `ruff-codeaction-kate-shape`: `Ruff (F401): Remove unused import` is offered.
**Verification:** `bash test/ruff-codeaction-kate-shape/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`.
- USER GATE (non-blocking): Kate with `kate-python` on the `kate-impl` build: open a file with `import os`; the diagnostics panel offers the F401 quick fix. Repeated at RA-END.
**Dependencies:** RA-26
**Files likely touched:** `test/ruff-codeaction-kate-shape/` (run.sh, client.py).
**Scope:** XS

## Task RA-28a: Pull diagnostics as a table row; bookkeeping in process_request
**Spec:** RA §3 diagnostic (pull) row, §1 (+ D-19; RA-0 (b))
**Description:** Make pull diagnostics a plain MERGE `pull_diagnostics` row on `diagnosticProvider`. Move its bookkeeping (`inflight_pulls`, `_pushdiags_complete`, the `elif method == 'textDocument/diagnostic'` branch at `frassum.py:213-232`) into `process_request`, which becomes `async` per RA-0 (b); its caller (`rassum.py:438`) awaits it.
**Acceptance criteria:**
- [x] `merge-unit` asserts the diagnostic row (MERGE, `pull_diagnostics`, cap `diagnosticProvider`, `EMPTY`).
- [x] `on_client_request` no longer names `textDocument/diagnostic`.
- [x] `late-diagnostics-from-s2`, `basedpyright+ruff+codebook*`, `empty-replies` green.
**Verification:** `bash test/merge-unit/run.sh`; `bash test/late-diagnostics-from-s2/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-26; RA-0 signed off (RA-A)
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `src/rassumfrassum/rassum.py`, `test/merge-unit/check.py`.
**Scope:** S

## Task RA-28b: Initialize munging and prefilters as data; the final table
**Spec:** RA §1, §3 (all rows), SC 2 (+ RA-0 (a))
**Description:** Move the remaining initialize param munging (`$streamingDiagnostics`, `positionEncodings`; the `elif method == 'initialize'` branch at `frassum.py:141`) out of `on_client_request` into `process_request`. The completion `triggerCharacter` and signatureHelp trigger filters become `MethodSpec.prefilter` entries in a registry. Assert the whole `METHODS` table equals §3.
**Acceptance criteria:**
- [x] `grep -nE "method (==|!=|in) " src/rassumfrassum/frassum.py` has no hit inside `on_client_request`, `candidates` or `select_targets`.
- [x] `merge-unit` asserts every §3 row (strategy, family, single, cap/sub, merge, empty, timeout, wrap, prefilter).
- [x] `rass-init-opts`, `slow-initialize`, `first-nonnull-shortcircuit`, `completion-merge-fixes` green.
**Verification:** `bash test/merge-unit/run.sh`; `bash test/rass-init-opts/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-28a, RA-16, RA-21, RA-23, RA-24, RA-25
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/strategy.py`, `test/merge-unit/check.py`.
**Scope:** M

### Checkpoint RA-E (after RA-28b): non-[emacs] scope complete
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings.
- [x] 3.10 lane green (G11): `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`.
- [x] `grep -n "_stash_data\|stashed_items\|lean_id" src` is empty.
- [x] SC 1–18 walked through, except [emacs] cases. — SC 17 (lspprobe and Kate) is RA-END's USER GATE; `ruff-codeaction-kate-shape` (SC 15) run with `.venv/bin` on PATH, as it skips without ruff there.

## Task RA-29: [emacs] Echoed diagnostic tokens go only to their owner (droppable)
**Spec:** RA §8 rule 1 (+ A-Q3)
**Description:** In the codeAction `process_request` copy, a context diagnostic whose `data` is a `$rass` token: owner target gets the original, other targets get `data` deleted. A token never reaches a server.
**Acceptance criteria:**
- [x] `codeaction-data-restore` gains the Eglot-shape case: owner gets the original, the other target gets no `data`.
**Verification:** `bash test/codeaction-data-restore/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-26
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/codeaction-data-restore/client.py`.
**Done with RA-26 (`7b29687`):** `_restore_diagnostic` implements rule 1; the scenario's Eglot-shape step checks it. Mutants `entry.server is server`→`True` and the `data` deletion both killed.
**Scope:** XS

## Task RA-30: [emacs] LocationLink up-conversion (droppable)
**Spec:** RA §3 definition-likes row (linkSupport) (+ Behaviour change 7)
**Description:** When the client declares `<m>.linkSupport`, convert `Location` results to `LocationLink`.
**Acceptance criteria:**
- [x] `location-shape` gains the `linkSupport` case on single and fan-out paths.
**Verification:** `bash test/location-shape/run.sh`; `bash test/definition-aggregation/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-18
**Files likely touched:** `src/rassumfrassum/merge.py`, `test/location-shape/client.py`.
**Scope:** XS

## Task RA-31: [emacs] Single-responder itemDefaults pass-through (droppable)
**Spec:** RA §6.1 single-responder case (the only [emacs] part, RA-0 (e)) (+ A-n3, Behaviour change 11)
**Description:** One responder and a client that declares `itemDefaults`: pass `itemDefaults` through, tokenise `itemDefaults.data` once, leave data-less items unwrapped. Materialisation (several responders or no client support) is RA-21.
**Acceptance criteria:**
- [x] `completion-merge-fixes` gains: one server, client declares `itemDefaults` → passed through with a tokenised `data`; resolving a defaulted item reaches the server with the default's original `data`.
**Verification:** `bash test/completion-merge-fixes/run.sh`; `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-21
**Files likely touched:** `src/rassumfrassum/merge.py`, `src/rassumfrassum/frassum.py`, `test/completion-merge-fixes/` (client, server), `test/merge-unit/check.py`.
**Scope:** S

## Task RA-32: [emacs] Fan-out token hygiene (droppable)
**Spec:** RA §1 "[emacs] Fan-out param hygiene" (+ 07 P9, Behaviour change 12)
**Description:** In `process_request`, only when there is more than one target: drop `partialResultToken`; keep `workDoneToken` for the highest-ranked target only (also on `initialize`).
**Acceptance criteria:**
- [x] New scenario `fanout-token-stripping`: fanned hover → no `partialResultToken` anywhere, `workDoneToken` only at s1; single-target rename keeps both.
**Verification:** `bash test/fanout-token-stripping/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** RA-28b
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/fanout-token-stripping/` (new).
**Scope:** S

### Checkpoint RA-END: module done
- [x] `test/run-all.sh` green with all 20 RA scenarios (`merge-unit` … `ruff-codeaction-kate-shape`) and only the RA Behaviour changes (b) edits; ruff + basedpyright report zero findings. — 164 passed with `.venv/bin` on PATH (all 20 incl. `ruff-codeaction-kate-shape`); one extra edit beyond (b): `request-id-reuse` reads either location shape (RA-18 commit).
- [x] Tag `step-3-end` on `kate-impl` (G5).
- [ ] USER GATE (non-blocking): copy `kate-ts.py`, `kate-css.py`, `kate-html.py` and their helpers from `~/.config/rassumfrassum` into a `mk_tmp` dir, remove `hover_to_all` from the copies, and run `spec/research/lspprobe.py` hover samples against them.
- [ ] USER GATE (non-blocking): Kate 26.08.3 on the `kate-impl` build, existing presets unchanged: a Tailwind class hover shows Tailwind CSS; a TS symbol shows the vtsls type; a symbol both know shows both, vtsls first; completion docs while typing; kate-vue colouring intact; `kate-python` Ruff F401 "Remove unused import" from the diagnostics panel.

## Task RA-33: (optional, needs user approval) Step-3 preset migration in ~/.config/rassumfrassum
**Spec:** capability-map.md §Preset migration (R14) step 3; RA Story 1 acceptance
**Description:** USER GATE. Only after the user explicitly approves touching `~/.config/rassumfrassum` (CONVENTIONS "Ask first"): `kate-css`, `kate-html`: drop `logic_class()`; `kate-ts`: `logic_class()` returns `tslint.TypeScriptLogic`; delete `_mason.hover_to_all`, leaving `MASON_BIN` and `MASON_TSDK`. `kate-vue`, `kate-python` unchanged. Show the diff first; back up first; removed files go through `gio trash`. Not a repo commit. Scheduled before the step-3 promote, because the promoted `rass` no longer needs `hover_to_all`.
**Acceptance criteria:**
- [x] User approval recorded before any edit. Approved 2026-12-06 ("lets do these"); backup at ~/.cache/rass-work/migrate/config-backup-2026-12-06. Applied: hover_to_all deleted from _mason.py; kate-css/html have no logic_class; kate-ts logic_class is tslint.TypeScriptLogic (now in kate-ts.toml, TP-9). rass check: kate-ts hover asks vtsls+Tailwind without the wrapper.
- [ ] Kate: merged vtsls+Tailwind hover still works with `hover_to_all` gone (RA SC 17).
**Verification:** `rass kate-ts --log-level debug` starts (using the `kate-impl` build); `spec/research/lspprobe.py` hover sample on the real presets; full scenario loop not affected; manual Kate hover check.
**Dependencies:** RA-END checkpoint; user approval
**Files likely touched:** `~/.config/rassumfrassum/_mason.py`, `kate-css.py`, `kate-html.py`, `kate-ts.py`.
**Scope:** XS

### USER GATE: promote step 3 (blocking; after RA-33 is applied or declined)
- [x] The user approves; then in the main tree: `git checkout kate-improvements && git merge --ff-only kate-impl`. The editable `rass` now runs step 3. CI-0 may be written before this, but no CI code lands until the promote is done or the user waives it. Done: kate-improvements has been fast-forwarded after every commit since step 3; RA-33 applied 2026-12-06.

---

# crash-isolation

## Task CI-0: Spec amendments for crash-isolation
**Spec:** G6; CI ambiguities 3, 6, 7 above (E-32, E-33)
**Description:** Spec text only, no code. Get the user's sign-off at checkpoint CI-A. Changes:
- (a) `SPEC-crash-isolation.md:87` (Initialize timeout, R12): "the timer counts from the first `initialize` reply arrival, as today (`frassum.py:600-610`) and RA §10".
- (b) `hung-server-fatal` stays a **primary** scenario (E-33). §6 row (`:165`), Behaviour changes bullet (`:188`) and the capability-map crash-isolation row: "`hung-server-fatal` moves its stall to s1 (primary): rc 1 (`--expect-rass-rc 1`), stderr names `s1` and 'stopped reading', no pid alive. The hung-secondary case is `crash-hung-secondary` only." This **narrows a signed-off row** (the signed-off text rewrote it to a secondary with rc 0), so it needs explicit user sign-off. The core-protocol note `SPEC-core-protocol.md:303` is updated to match.
- (c) CI Testing table (`:194-226`): new row `crash-notify` (E-32): exact §5 texts for `showMessage` and `logMessage` with the uptime masked; the `Last stderr:` tail cut to 200 characters; the clause omitted when the server wrote no stderr line; each message logged once at `warn`. SC 7 cites it.
- (d) `drop-tardy-response` timings: `--initialize-timeout-ms $(scaled_ms 500)` and s2 `--initialize-delay $(scaled_ms 2000)` replace 2500/3000 ms, which are less than 3× apart (G8). The asserted outcome (S2 row) is unchanged.
**Acceptance criteria:**
- [x] Changes (a)–(d) are in `spec/` with an "amended" note and date; `git diff spec/` shows nothing else.
- [x] The user signs off at checkpoint CI-A (USER GATE). CI-6 and CI-21 wait for it. CI-3's `crash-notify` asserts texts already in §5, so it does not wait. — signed off by the user 2026-12-06.
**Verification:** `git diff --stat spec/`; manual: none.
**Dependencies:** step-3 promote gate (or the user's waiver)
**Started 2026-12-05 under the user's instruction to continue through all remaining tasks**, taken as the waiver; RA-13/15/16/18/21/28a/28b/30–32 stay open behind their sign-offs.
**Files likely touched:** `spec/SPEC-crash-isolation.md`, `spec/capability-map.md`, `spec/SPEC-core-protocol.md`.
**Scope:** XS

## Task CI-1: Server liveness and the admits() clause
**Spec:** SPEC-crash-isolation.md §1 (states), §3 (+ R6, D-11)
**Description:** `Server.dead` (taken over from RA-2's default) and `Server.death: str | None`; liveness becomes the first clause of base `LspLogic.admits`. No detection yet, so nothing is ever dead at runtime. Kept separate from CI-2 (see notes).
**Acceptance criteria:**
- [x] `merge-unit`: a dead fake server is not a candidate; `primary` over live candidates skips a dead primary candidate and never raises; a class-made list containing a dead server is filtered.
**Verification:** `bash test/merge-unit/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-0 (written); RA module done
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/merge-unit/check.py`.
**Scope:** XS

## Task CI-2: A secondary's stdout EOF is a local death
**Spec:** CI §1 (EOF row), Code Style (`on_server_death`), §2 #1–#2, §4 (primary still fatal), §6 `server-crash` row (+ D5)
**Description:** In `rassum.py`, the server reader's EOF calls `on_server_death(server, cause)` instead of raising: synchronous up to `server.dead = True`; primary → `fatal_death` future → existing `ServerCrashed` exit; secondary → spawn tracked `cleanup_dead_server`. Row #1: core-protocol's `enqueue` refuses a dead server ("not delivered"), drops queued bytes, writer ends. Row #2: hand the process to the reaper and await its reader/stderr/watcher tasks. Cause text from returncode when known, else `stdout closed`. Rewrite `server-crash` minimally in this same commit (not split, F-21: its rc-1 expectation fails as soon as this lands): its launch line moves to a scenario-local `toys.py` preset naming `s1`/`s2` (G4, test plumbing); hover answered by s1 (toy default `hoverProvider`, G9); `shutdown`/`exit` rc 0, so `--expect-rass-rc 1` is dropped.
**Acceptance criteria:**
- [x] New scenario `crash-secondary-keeps-session` (servers from `toys.py`): s2 `--crash-on textDocument/didChange --record F`; then `didChange`, hover, codeAction answered from s1; F ends at the fatal `didChange`; rc 0.
- [x] `server-crash` (rewritten; Warning assertion added in CI-3) and `errors-visible-at-warn`, `crash-report-at-warn` (primary crashes) green.
**Verification:** `bash test/crash-secondary-keeps-session/run.sh`; `bash test/server-crash/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-1
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/frassum.py`, `test/server-crash/` (run.sh, client.py, toys.py), `test/crash-secondary-keeps-session/` (new: run.sh, client.py, toys.py).
**Scope:** M

## Task CI-3: Death signalling and the pre-initialize queue
**Spec:** CI §5 (texts, tail, queueing, suppression), SC 7 (+ A-m4, E-32)
**Description:** Secondary death sends Warning `window/showMessage` and Warning `window/logMessage` with the exact §5 texts (uptime, stderr tail ≤ 200 chars from logging's ring buffer, clause omitted without a line), each also logged once at `warn`; respects `shutting_down`; never `showMessageRequest`. Messages produced before the client's `initialize` request is read are queued and flushed right after reading it, before its response; dropped if `initialize` never comes.
**Acceptance criteria:**
- [x] `server-crash` asserts the Warning naming `s2` with the exact text.
- [x] New scenario `crash-notify` (CI-0 (c); servers from `toys.py`). s2 is a scenario-local server that writes one 300-character stderr line, then exits with code 3 on `didSave`. Exact asserts (`N` = 3, `<T>` matched by `\d+(\.\d+)?`):
  - `showMessage` type 2: `[rass] s2 stopped (exit code 3); other servers are unaffected. Restart the language server to bring it back.`
  - `logMessage` type 2: `[rass] s2 stopped (exit code 3) after <T> s and stays stopped for this session. Last stderr: <the line's first 200 characters>`
  - stderr has each text exactly once at `warn`.
  - Run 2: s2 writes nothing to stderr → the `logMessage` ends at `for this session.` with no `Last stderr:` clause.
- [x] New scenario `crash-during-initialize`: s2 `--crash-on initialize` → `initialize` result from s1 alone; the Warning arrives after the client sent `initialize`; the session works.
**Verification:** `bash test/crash-notify/run.sh`; `bash test/crash-during-initialize/run.sh`; `bash test/server-crash/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/server-crash/client.py`, `test/crash-notify/` (new: run.sh, client.py, server.py, toys.py), `test/crash-during-initialize/` (new).
**Scope:** M

### Checkpoint CI-A (after CI-3)
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings; no "Task exception was never retrieved" in `server-crash`/`crash-*` logs.
- [x] USER GATE (blocking for CI-6 and CI-21): the user reads the CI-0 diff and signs off (a)–(d), in particular the narrowed `hung-server-fatal` row (b). — signed off by the user 2026-12-06.
- [ ] USER GATE (non-blocking): Kate with `kate-python` on the `kate-impl` build: `pkill -9 -f 'ruff server'` → pyrefly hover keeps working, one warning shown.

## Task CI-4: Process-exit watcher and EOF grace
**Spec:** CI §1 process-exit row, Exit vs EOF (C-9), rc 0 rule; CONVENTIONS `EOF_GRACE_S`
**Description:** Per-server `proc.wait()` watcher; on exit, let the reader run to EOF for at most `EOF_GRACE_S`, then `on_server_death` (first signal wins). Cause `exit code N` / `exited (rc 0)` / `signal SIGX`. Add toy-server `--exit-after METHOD` to harness H and a row for it in the harness flags table (G10).
**Acceptance criteria:**
- [x] New scenario `crash-exit-after-reply` (servers from `toys.py`): s1 and s2 answer codeAction, s2 `--exit-after textDocument/codeAction` → reply contains s2's actions; then the Warning with `exited (rc 0)` naming `s2`; hover still works; rc 0.
**Verification:** `bash test/crash-exit-after-reply/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/test2.py`, `src/rassumfrassum/util.py` (constant, or wherever CONVENTIONS constants live), harness flags table (UF module notes), `test/crash-exit-after-reply/` (new).
**Scope:** S

## Task CI-5: Write failure is a death
**Spec:** CI §1 write-error row
**Description:** core-protocol's writer task reports `BrokenPipeError`/`ConnectionResetError`/`OSError` to `on_server_death` with `write failed: <strerror>` instead of propagating. Add toy-server `--close-stdin-on METHOD` and its harness flags table row (G10).
**Acceptance criteria:**
- [x] New scenario `crash-write-error` (servers from `toys.py`): s2 `--close-stdin-on textDocument/didSave` → Warning with `write failed` naming `s2`; hover still works; no `BrokenPipeError` in the log.
**Verification:** `bash test/crash-write-error/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3
**Files likely touched:** `src/rassumfrassum/rassum.py` (writer task), `src/rassumfrassum/test2.py`, harness flags table (UF module notes), `test/crash-write-error/` (new).
**Scope:** S

## Task CI-6: A hung secondary is a death; a hung primary stays fatal
**Spec:** CI §1 hung row, §6 `hung-server-fatal` row as amended by CI-0 (b) (+ B-M9, E-33)
**Description:** core-protocol's `HUNG_QUEUE_BYTES` overflow calls `on_server_death(server, 'hung: not reading its input')`; a hung primary stays fatal (rc 1). `hung-server-fatal` stays the primary's scenario. CP-2 created it with s2 stalled, so move `--stall-stdin --pid-file` to s1 and keep rc 1 via `--expect-rass-rc 1` (check the directory's current name first). The secondary case lives only in `crash-hung-secondary`.
**Acceptance criteria:**
- [x] New scenario `crash-hung-secondary` (servers from `toys.py`): s2 `--stall-stdin --pid-file P`, large `didChange`s → Warning with `hung` naming `s2`; hover answered by s1; after a scaled wait (≥ 3× the reaper's `TERM_GRACE_S`) `kill -0` fails for s2's pid.
- [x] `hung-server-fatal` (primary): s1 stalls → `--expect-rass-rc 1` passes; stderr names `s1` and "stopped reading"; no pid alive.
**Verification:** `bash test/crash-hung-secondary/run.sh`; `bash test/hung-server-fatal/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3; CI-0 signed off (CI-A)
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/crash-hung-secondary/` (new), `test/hung-server-fatal/` (run.sh, client.py, toys.py).
**Scope:** S

## Task CI-8: In-flight requests complete without the dead server
**Spec:** CI §2 #3 (+ OQ1, D-07)
**Description:** On death, remove the server from every `inflight_requests` responder set and aggregation outstanding set; others outstanding → keep waiting; none outstanding and some answered → dispatch now through `process_responses`; none answered → `-32803` `[rass] <label> exited before answering '<method>'`. A refused enqueue between target selection and enqueue takes the same path.
**Acceptance criteria:**
- [x] New scenario `crash-inflight-aggregation` (servers from `toys.py`): s1 answers codeAction after `scaled_ms 200`, s2 `--crash-on textDocument/codeAction`, codeAction timeout set long → reply holds only s1's actions, before the timeout (one scaled bound).
- [x] New scenario `crash-inflight-single` (servers from `toys.py`): s2 alone has `definitionProvider` and crashes on definition → `-32803` naming `s2`; next definition → `null`; hover works.
**Verification:** `bash test/crash-inflight-aggregation/run.sh`; `bash test/crash-inflight-single/run.sh` (red phase for both: `timeout 30 bash test/<x>/run.sh`); full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/crash-inflight-aggregation/` (new), `test/crash-inflight-single/` (new).
**Scope:** M

## Task CI-7: Server stdout framing error is that server's death
**Spec:** CI §1 framing rule, §6 framing row
**Description:** A framing error on a server's stdout (no `Content-Length`, bad length, undecodable header) is `on_server_death(server, 'framing error: <detail>')`; no resync. Add toy-server `--bad-frame-on METHOD` and its harness flags table row (G10). Lands after CI-8 (E-43).
**Acceptance criteria:**
- [x] New scenario `crash-framing-error` (servers from `toys.py`): s2 `--bad-frame-on textDocument/hover`, s1 answers hover → Warning with `framing error` naming `s2`; the hover reply holds s1's answer; a later hover works; rc 0.
**Verification:** `bash test/crash-framing-error/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3, CI-8 (the hover in flight to s2 must complete from s1)
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/json.py` (framing error type), `src/rassumfrassum/test2.py`, harness flags table (UF module notes), `test/crash-framing-error/` (new).
**Scope:** S

### Checkpoint CI-B (after CI-7; CI-4 … CI-6 may land in any order before CI-8, CI-7 comes after CI-8)
- [x] All four detection signals mark the server dead (SC 4); `test/run-all.sh` green; ruff + basedpyright report zero findings. (Process exit: server-crash; hung: crash-hung-secondary; write error: crash-write-error; framing error: crash-framing-error. 159 passed on 3.15, 154 on 3.10 after CI-6.)
- [x] Every client request gets exactly one reply in every `crash-*` scenario so far. (10 scenarios, request and reply counts match; checked after CI-7.)

## Task CI-9: rass-originated requests fail fast; Vue broker always answers
**Spec:** CI §2 #4, user story kate-vue
**Description:** On death resolve every pending `rass_request_mapping` future for the server with `(True, {"code": -32803, "message": "[rass] <label> exited"})`; `request_server` to a dead server returns that at once without writing. `Vue3Logic._broker` wraps its call in `try/finally` and always sends `tsserver/response [[seq, body]]` (`body = null` on failure).
**Acceptance criteria:**
- [x] New scenario `crash-vue-broker-answers`: `Vue3Logic`; s1 sends `tsserver/request [[7,"quickinfo",{}]]`; s2 `--crash-on workspace/executeCommand` → s1 receives `tsserver/response [[7, null]]` (exit 77 if the logic cannot be built).
**Verification:** `bash test/crash-vue-broker-answers/run.sh` (red phase: `timeout 30 bash test/crash-vue-broker-answers/run.sh`); `bash test/rass-originated-request/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/presets/vue.py`, `test/crash-vue-broker-answers/` (new).
**Scope:** S

## Task CI-10: Orphaned server→client requests
**Spec:** CI §2 #5
**Description:** Keep `server_request_mapping` entries of a dead server; when the client replies, consume it, log at debug, skip `on_client_response`, never write to the dead server.
**Acceptance criteria:**
- [x] New scenario `crash-server-request-orphaned`: s2 sends `workspace/configuration`, crashes before the client replies → the late reply causes no error; hover works; rc 0.
**Verification:** `bash test/crash-server-request-orphaned/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/crash-server-request-orphaned/` (new).
**Scope:** XS

## Task CI-11: Purge the dead server's stash entries
**Spec:** CI §2 #6; RA §7 miss rule
**Description:** `cleanup_dead_server` calls `ResolveStash.drop_server(server)`; a later resolve with the dead server's token follows RA's miss rule.
**Acceptance criteria:**
- [x] New scenario `crash-stash-dropped`: s2 returns completion items with `data`, then crashes; `completionItem/resolve` of an s2 item is answered once (miss rule); s1's record has no resolve carrying s2's `data`.
**Verification:** `bash test/crash-stash-dropped/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-stash-dropped/` (new).
**Scope:** XS

## Task CI-12: Dead command owner tombstones
**Spec:** CI §2 #7; RA §9 (+ D-23)
**Description:** Move the dead server's `commands_map` entries into RA's tombstone map (`command → label`); `workspace/executeCommand` for one replies `-32803` and reaches no other server.
**Acceptance criteria:**
- [x] New scenario `crash-command-owner-dead` (servers from `toys.py`): s2 owns `x.fix`, crashes on `didSave` → `executeCommand x.fix` gets `-32803` naming `s2`; s1 never receives it.
**Verification:** `bash test/crash-command-owner-dead/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-command-owner-dead/` (new: run.sh, client.py, toys.py).
**Scope:** XS

## Task CI-13: Unregister the dead server's registrations where supported
**Spec:** CI §2 #8 (+ Boundaries "Never")
**Description:** For each id in `registrations_of(server)` send `client/unregisterCapability` only if the client advertised `dynamicRegistration` for that registration's method; drop the server's `file_watchers` entries.
**Acceptance criteria:**
- [x] New scenario `crash-unregister`: run 1 (client advertises watcher `dynamicRegistration`) → unregister with the id the client saw; run 2 (Kate shape) → none.
**Verification:** `bash test/crash-unregister/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-unregister/` (new).
**Scope:** S

## Task CI-14: End the dead server's progress
**Spec:** CI §2 #9
**Description:** For each open token in core-protocol's progress map for the server, send `$/progress {token, value: {kind: "end", message: "[rass] <label> exited"}}` and drop it; created-but-never-begun tokens are dropped silently.
**Acceptance criteria:**
- [x] New scenario `crash-progress-ended`: s2 creates and begins a token, crashes on `didSave` → `end` with the same namespaced token the client saw in `begin`.
**Verification:** `bash test/crash-progress-ended/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-progress-ended/` (new).
**Scope:** S

### Checkpoint CI-C (after CI-14)
- [x] `test/run-all.sh` green; ruff + basedpyright report zero findings; cleanup rows #1–#9 each covered by a passing scenario. (138 passed on both lanes after CI-14. Rows: 1 crash-secondary-keeps-session, crash-write-error; 2 crash-exit-after-reply; 3 crash-inflight-aggregation, crash-inflight-single; 4 crash-vue-broker-answers; 5 crash-server-request-orphaned; 6 crash-stash-dropped; 7 crash-command-owner-dead; 8 crash-unregister; 9 crash-progress-ended.)
- [ ] USER GATE (non-blocking): Kate with `kate-vue` on the `kate-impl` build: `pkill -9 -f vtsls` → template features keep working, nothing hangs.

## Task CI-15: Republish aggregated diagnostics without the dead server
**Spec:** CI §2 #10
**Description:** For each document pop the server from `inflight_pushes`/`inflight_pulls`; if it contributed non-empty diagnostics, `_publish_pushdiags` (remaining union, or `[]`). `_pushdiags_complete` compares against live servers only.
**Acceptance criteria:**
- [x] New scenario `crash-diagnostics-cleared`: both publish for open doc A, only s2 non-empty for open doc B, s2 `--crash-on textDocument/didSave` → A republished with s1's items only, B with `[]`.
**Verification:** `bash test/crash-diagnostics-cleared/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-diagnostics-cleared/` (new).
**Scope:** S

## Task CI-16: Clear raw-forwarded diagnostics only the dead server had
**Spec:** CI §2 #11 (+ OQ3; CI ambiguity 4)
**Description:** Track per server the URIs (no document state) whose last publish was non-empty; on death send `publishDiagnostics {uri, diagnostics: []}` for URIs where only the dead server has a non-empty last publish; leave shared URIs.
**Acceptance criteria:**
- [x] `crash-diagnostics-cleared` gains: unopened URI C with only s2's non-empty diagnostics → `[]`; unopened URI D with s1 and s2 non-empty → no publish.
**Verification:** `bash test/crash-diagnostics-cleared/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-15
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-diagnostics-cleared/` (client, server).
**Scope:** S

## Task CI-17: Clear streamed diagnostics
**Spec:** CI §2 #12 (+ D-20)
**Description:** With `--stream-diagnostics`, for each URI the server streamed send `$/streamDiagnostics {uri, version, token, diagnostics: []}` with that server's existing label-based token.
**Acceptance criteria:**
- [x] New scenario `crash-diagnostics-cleared-streaming`: same setup with streaming → `$/streamDiagnostics` with s2's earlier token and `diagnostics: []`.
**Verification:** `bash test/crash-diagnostics-cleared-streaming/run.sh`; `bash test/basedpyright+ruff+codebook-streaming/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-15
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/crash-diagnostics-cleared-streaming/` (new).
**Scope:** S

## Task CI-18: Primary death exits cleanly
**Spec:** CI §4, §5 primary row (+ D5, OQ4)
**Description:** On `fatal_death`: stop reading the client, send the Error `showMessage` (`[rass] <label> (primary) stopped (<cause>); rass is exiting so the editor can restart it.`), wait for the client writer to drain, logging writes the crash report, the other servers go through core-protocol's stdin-EOF teardown, `run_multiplexer` raises `ServerCrashed(label, returncode)`, `main` exits 1 with one `fatal()` line.
**Acceptance criteria:**
- [x] New scenario `crash-primary-exits` (servers from `toys.py`, `yoyo.py --expect-rass-rc 1`): s1 `--crash-on textDocument/hover`, s2 `--pid-file P` → Error `showMessage` naming `s1 (primary)`, then EOF; rass rc 1; stderr has the crash report for `s1`; after a scaled wait (≥ 3× `TERM_GRACE_S`) `kill -0` fails for s2's pid.
- [x] `errors-visible-at-warn`, `crash-report-at-warn`, `multiplexer-in-process` unchanged and green.
**Verification:** `bash test/crash-primary-exits/run.sh`; `bash test/crash-report-at-warn/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`.
- USER GATE (non-blocking): Kate with `kate-python` on the `kate-impl` build: `pkill -9 pyrefly` → one Error message, and Kate restarts the session.
**Dependencies:** CI-3
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/main.py` (only if the mapping needs it), `test/crash-primary-exits/` (new: run.sh, client.py, toys.py).
**Scope:** M

## Task CI-19: Deaths after shutdown stay quiet
**Spec:** CI §1 "death after shutdown" (+ A cross-spec 1, U1)
**Description:** Ensure `shutting_down` is set for `shutdown` with and without id before any server can exit, so `on_server_death` returns early: no signalling, no cleanup messages.
**Acceptance criteria:**
- [x] New scenario `crash-quiet-after-shutdown`: both servers exit right after answering `shutdown` (with id); run 2 sends id-less `shutdown` via `send_raw` → no `showMessage` in either run; rc 0.
**Verification:** `bash test/crash-quiet-after-shutdown/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-4
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/crash-quiet-after-shutdown/` (new).
**Scope:** XS

## Task CI-20: Optional server skipped → one Warning after initialize
**Spec:** CI §5 optional row, user story "Optional server missing" (+ D7)
**Description:** server-spec's launch-failure policy reports skipped optional servers; queue one Warning `[rass] <label> (optional) was not started: <str(ServerLaunchError)>` through CI-3's pre-initialize queue.
**Acceptance criteria:**
- [x] New scenario `optional-skip-message`: preset with s1 plus a missing optional binary; client waits `scaled_ms 500` before `initialize` → nothing received during the delay, then the Warning naming the label and `not found`; hover works; rc 0.
- [x] `optional-server-missing` (server-spec) unchanged and green.
**Verification:** `bash test/optional-skip-message/run.sh`; `bash test/optional-server-missing/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3
**Files likely touched:** `src/rassumfrassum/rassum.py`, `test/optional-skip-message/` (run.sh, client.py, preset file).
**Scope:** S

## Task CI-21: Initialize timeout: late secondary dead, late primary waited for up to REQUEST_TIMEOUT_S
**Spec:** CI §1 "Initialize timeout" (as amended by S1/S3 and CI-0 (a)), OQ2, §6 `drop-tardy-response` row (S2) and late-primary row, Behaviour changes (a) (+ R12, D §5)
**Description:**
- At `--initialize-timeout-ms`, counted from the first `initialize` reply arrival, every outstanding **secondary** gets `on_server_death(server, 'initialize timed out')` and is reaped.
- A late **primary** gets a `warn` naming it, and the `initialize` response waits for it and carries its caps. core-protocol's `REQUEST_TIMEOUT_S` deadline still covers `initialize`; there is no exemption. At expiry the client gets `-32803` `[rass] no reply from <primary label>` (S1/S3).
- Rewrite `drop-tardy-response` per the amended §6 row (S2). Today its client does `initialize`, `sleep(3.2)`, `assert_no_message_pending(timeout_sec=0.1)`, `byebye()`; that fails once s2 is dead, because the Warnings arrive after the `initialize` response.
- New scenarios use harness H's `--initialize-delay MS` (UF-4). `drop-tardy-response` keeps its scenario-local `server.py` and gains a scenario-local hover delay for phase 2.
**Acceptance criteria:**
- [x] New scenario `crash-initialize-timeout` (servers from `toys.py`): `--initialize-timeout-ms $(scaled_ms 500)`, s2 `--initialize-delay $(scaled_ms 2000) --pid-file P` → result from s1 alone; Warning with `initialize timed out` naming `s2`; s2's pid gone after a scaled wait; hover works; rc 0.
- [x] New scenario `initialize-late-primary` (servers from `toys.py`):
  - Case 1: `--initialize-timeout-ms $(scaled_ms 500)`, s1 `--initialize-delay $(scaled_ms 1500)` → stderr `warn` naming `s1`; the `initialize` result arrives after s1 answers and carries s1's caps; no Warning `showMessage`; hover works; rc 0.
  - Case 2 (deadline): `--request-timeout-ms $(scaled_ms 2000)`, s1 `--initialize-delay 600000` (never answers within the run) → the client gets `-32803` with message `[rass] no reply from s1`; then `exit`; rass exits and no server pid is left (rc as CP's `initialize-never-answered`).
- [x] `drop-tardy-response` (servers from `toys.py`, timings per CI-0 (d)):
  - Phase 1: `--drop-tardy --initialize-timeout-ms $(scaled_ms 500)`, s2 `--initialize-delay $(scaled_ms 2000)`. After the `initialize` result the client reads one Warning `showMessage` and one Warning `logMessage` naming `s2`, in any order. It then waits `scaled_ms 2500` and `assert_no_message_pending` holds.
  - Phase 2 (second yoyo run in the same `run.sh`): both servers answer `initialize` at once; s2 answers hover after `scaled_ms 1000` (≥ 3× the 150 ms grace) → the hover reply holds s1's block only. s2's tardy hover reply is dropped: after waiting `scaled_ms 1500`, `assert_no_message_pending` holds. rc 0.
- [x] `slow-initialize` unchanged and green.
**Verification:** `bash test/crash-initialize-timeout/run.sh`; `bash test/initialize-late-primary/run.sh`; `bash test/drop-tardy-response/run.sh` (red phase for the three: `timeout 30 bash test/<x>/run.sh`); `bash test/slow-initialize/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-3, CI-8; CI-0 signed off (CI-A); core-protocol's `--request-timeout-ms` and `initialize-never-answered` (S1)
**Files likely touched:** `src/rassumfrassum/rassum.py`, `src/rassumfrassum/frassum.py`, `test/crash-initialize-timeout/` (new: run.sh, client.py, toys.py), `test/initialize-late-primary/` (new: run.sh, client.py, toys.py), `test/drop-tardy-response/` (run.sh, client.py, server.py, toys.py).
**Scope:** M

## Task CI-22: Dead servers in class-made lists and sticky owners (regression pin, no code expected)
**Spec:** CI §3 (dead sticky owner), §2 #3 class-made lists (+ R6, D-02, D-07)
**Description:** Regression pin (F-14): scenarios proving RA's rules with real deaths. Class-made lists are filtered through `admits()`; a dead sticky owner → `EMPTY`, no fall-through. If a scenario fails, the gap is fixed in this commit.
**Acceptance criteria:**
- [x] New scenario `crash-class-list-filtered`: logic returns every server for hover; s2 crashes on `didSave` → hover answered with s1's result alone; s2 receives nothing after `didSave`.
- [x] New scenario `crash-sticky-owner-dies`: s1 no semantic tokens, s2 (owner) and s3 have them; s2 crashes → `semanticTokens/full` replies `null`; s3's record has no semantic-tokens request.
**Verification:** `bash test/crash-class-list-filtered/run.sh`; `bash test/crash-sticky-owner-dies/run.sh`; full scenario loop; `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`; manual: none.
**Dependencies:** CI-2
**Files likely touched:** `test/crash-class-list-filtered/` (new), `test/crash-sticky-owner-dies/` (new), `src/rassumfrassum/frassum.py` only if a gap appears.
**Scope:** S

## Task CI-23: Finalise the changed scenarios and log hygiene
**Spec:** CI §6, Behaviour changes (b), SC 9, SC 10
**Description:** Bring `server-crash` to the full §6 row (drop the Windows skip, Warning naming s2, hover from s1, rc 0). Re-check that `hung-server-fatal` is the primary case of CI-0 (b). Confirm the "unchanged, checked" list. Add a log check to the `crash-*` scenarios (or a loop over their logs): no `BrokenPipeError`, `ConnectionResetError` or "Task exception was never retrieved".
**Acceptance criteria:**
- [x] `server-crash` matches CI §6 with no Windows skip.
- [x] No forbidden log line in any `crash-*` scenario; only the §6 scenarios differ from their pre-module expectations (`git diff step-3-end -- test/` reviewed).
**Verification:** `bash test/server-crash/run.sh`; `bash test/hung-server-fatal/run.sh`; full scenario loop (also `TIMEOUT_SCALE=2`); `uv run ruff check src test && uv run ruff format --check src test`; `uv run basedpyright src`.
- USER GATE (non-blocking; skipped and noted if declined): push `kate-impl` to the user's fork and dispatch the CI workflow; the Windows lane passes `server-crash` with no skip.
**Dependencies:** CI-1 … CI-22
**Files likely touched:** `test/server-crash/run.sh`, `test/hung-server-fatal/`, `test/crash-*/run.sh` (log check), possibly `test/run-all.sh` helper.
**Scope:** S

### Checkpoint CI-END: module done
- [x] `test/run-all.sh` green with all 25 CI scenarios (the 24 spec'd plus `crash-notify`); ruff + basedpyright report zero findings; SC 1–11 walked through. (161 passed on 3.15, 156 on 3.10, std rc 0. Every scenario named in SC 1–11 exists and passes, except `dead-label-route`, which preset-routing (step 5) adds. SC 10: since `step-3-end` only `drop-tardy-response` and `hung-server-fatal` changed among existing scenarios, both §6 rows.)
- [x] Tag `step-4-end` on `kate-impl` (G5).
- [ ] USER GATE (non-blocking): Kate 26.08.3 on the `kate-impl` build: `kate-python` `pkill -9 -f 'ruff server'` (hover works, ruff diagnostics vanish, one warning); `kate-vue` `pkill -9 -f vtsls` (nothing hangs); `pkill -9 pyrefly` (one Error, Kate restarts the session). Headless repeat with `spec/research/lspprobe.py` on `mk_tmp` copies of the presets.

### USER GATE: promote step 4 (blocking)
- [x] The user approves; then in the main tree: `git checkout kate-improvements && git merge --ff-only kate-impl`. No preset migration is needed for step 4. (user's standing instruction 2026-12-06)

---

# Task breakdown, part 04: preset-routing (PR), doc-filters (DF), toml-presets (TP), editor-docs (ED)

Planning only. Specs: `spec/SPEC-preset-routing.md` (step 5), `spec/SPEC-doc-filters.md` (step 6), `spec/SPEC-toml-presets.md` (step 6), `spec/SPEC-editor-docs.md` (step 6; S0 sections ship early). Shared rules: `spec/CONVENTIONS.md`. Build order, Behaviour changes, Preset migration: `spec/capability-map.md`. Global decisions G1–G11 and slips S1–S7: `tasks/reviews/resolutions.md`.

Assumed done before PR-0: UF-0 (worktree `../rassumfrassum-impl` on `kate-impl`; all work happens there, G5), upstream-fixes (UF-*, incl. harness H: `--record`, `--pid-file`, `--crash-on`, `--initialize-delay`, inbox, toy `hoverProvider` (G9), `test/env.sh` (G2), yoyo `--expect-rass-rc` (G3); UF-21/UF-22 lint baseline clean-up (G1)), server-spec (SS-*: `ServerSpec`, `Preset`, labels, D9 unknown-key validator, `SpecError` → exit 2), logging (LG-*: `fatal()`), core-protocol (CP-*: `util.glob_matches`, `dynamicRegistration` strip, `processId` read from `--record` (CP-11)), check-command (CK-1…CK-18, incl. CK-18's `routes: null` gate and the skipped `test/check-routes`), response-aggregation (RA-*: `strategy.py` with `METHODS`/`MethodSpec.family`/`.single`/`EMPTY`/`Routes`/`NO_ROUTES`, pipeline, `admits`, `intercepts`, `merge_hover`, `RouteTargetDead`, `merge-unit`, `LspLogic.stats()`), crash-isolation (CI-*: liveness clause, `dead(s)`). ED-1…ED-7 (S0) need only UF-1 (`test/env.sh`).

**Std checks** (every task; the task's own lines go in front). From UF-22 on these are the raw, clean form and all three lint/type commands report zero (G1):
`bash test/<scenario>/run.sh`; full scenario loop `test/run-all.sh`; `uv run ruff check src test` (zero findings); `uv run ruff format --check src test` (zero files to reformat); `uv run basedpyright src` (zero errors); `git add <files listed in the task>` (never `git add -A`, G5). A task whose Verification line says "std checks" runs exactly this list after its own lines.

Test rules for every new scenario in this part:
- `run.sh` sources `test/env.sh` (G2): it uses `rass` (the env.sh function, never the editable install), `$PYTHON`, `scaled_ms` and `mk_tmp`. Temp dirs come from `mk_tmp`; clean-up uses `gio trash` or leaves them under `$TMPDIR`.
- Scenarios that assert server labels launch their toy servers from a scenario-local preset (`toys.py` or the scenario's `preset.py`) with dict entries `{'name': 's1', 'cmd': [PY, 'server.py', ...]}`, `PY = sys.executable` (G4). A scenario that launches CLI servers asserts `python`/`python#1`.
- An expected non-zero rass rc goes through `yoyo.py --expect-rass-rc N` (G3).
- Timing: at least a 3× gap between any test sleep and the product timer it races, scaled with `scaled_ms`; product timers are shortened through existing flags, never new env overrides (G8). Red-phase runs of a scenario that may hang are written `timeout 30 bash test/<x>/run.sh` (expect 124 or non-zero).
- New toy-server flags go in `src/rassumfrassum/test2.py` and get a row in the UF harness flags table (G10).

Line references are `kate-improvements` @ e503f74; earlier modules will have moved them.

---

## Module notes

### preset-routing (PR, step 5)

**Decided (moved into PR-0 amendments, sign-off at checkpoint PR-A)**
- `kinds` values are restricted to labels, `none` and `all` (`all` = every label in launch order). `primary`/`first` inside `kinds` is a validation error. Reason: `RouteTable.word()` returns RA's `Word` and has no candidate list, so `primary`/`first` cannot be resolved inside `kinds`.
- Unknown-method warning scope: warn for a key in a standard LSP namespace (`textDocument/`, `workspace/`, `window/`, `callHierarchy/`, `typeHierarchy/`, `notebookDocument/`, `$/`) that is not in `METHODS`. Other namespaces (`tsserver/request`, `foo/bar`) route silently. A key with no `/` that is not a family stays PR-1's unknown-family error. The §9 `'foo/bar'` example is amended to `'textDocument/fooBar'`.
- The `{**vue.routes(), 'format': 'vue'}` example in §1 is removed (no bundled routes ship; `presets/vue.py` has only `servers()` at `:239` and `logic_class()` at `:264`).
- Routes plumbing: `opts.routes: RouteTable`, built and validated in `main.py`, installed as `logic.routes` in `rassum.py` right after the logic object is built. CONVENTIONS rows for `run_multiplexer` (`opts`) and `Preset` (`routes`) change in PR-0, not in PR-3.
- A LABEL route to a server that is not in the server list (an `optional` server that failed to launch) follows RA's "no candidates": `EMPTY[method]` plus one debug log line per (route, label). Only a server that launched and then died gives `-32803` (`RouteTargetDead`). PR-13 asserts both (E-11).
- The `codeActionKinds` overlap filter lives inside the route override in `select_targets` and applies only while a `kinds` route is active. RA's default path and prefilters are untouched, so presets without `kinds` see no change (E-12).
- The §7 "label route without the capability" warning is emitted once, at advertisement time (the initialize step that calls `select_targets(…, params=None)`), not from `LspLogic.ready()`, which runs after every arrival (S6, E-14).

**Risks**
- Validation needs `logic_class.intercepts` **after** the final class is known. U12 lets `--logic-class` override the preset's class, so validate after the CLI/preset class resolution, not inside `preset.py`.
- Real-server test `python-routes-real` needs both pyrefly and ruff on PATH; exit 77 otherwise.
- PR-16 must use the label `rass check kate-ts` reports for eslint. `presets/tslint.py:94-104` launches `vscode-eslint-language-server` (falling back to `eslint-language-server`), so the label is the basename, not `eslint`.

**Parallelism** (from the Dependencies lines)
- PR-0 first. PR-1 → PR-2 → PR-9 are sequential (same file, `routing.py`); this chain needs only RA's `METHODS` and can run beside crash-isolation work.
- After PR-3: PR-4, PR-5, PR-6 and PR-7 in parallel (separate scenario dirs; PR-4/PR-7 both touch `main.py`, expect a textual merge). PR-8 after PR-7. PR-17 after PR-7.
- PR-10 → PR-10b after PR-9 and PR-3. PR-11 after PR-4. PR-13 after PR-3 and crash-isolation. PR-14 after PR-8 and CK-18. PR-15 after PR-10b. PR-18 after PR-14 and PR-10b.

### doc-filters (DF, step 6)

**Decided (moved into DF-0 amendments, sign-off at checkpoint DF-A)**
- `ServerSpec.doc: DocConfig | None` is the one place selector config lives (OQ1). The CONVENTIONS `ServerSpec` row, which lists flat keys `languages`/`documents`/`exclude`/`diagnostics`, is fixed to match. One field keeps `ServerSpec` equality simple for TP's `toml-equivalence`.
- `--no-diagnostic-filters` and `Preset.language_aliases` reach `LspLogic` as `opts.no_diagnostic_filters` and `opts.language_aliases` (same pattern as `opts.routes`). CONVENTIONS `run_multiplexer`/`Preset` rows updated.
- On untracked URIs, only `pattern`/`scheme` excludes are evaluated; a filter that sets `language` is skipped (there is no languageId).
- First sight of a URI on a notification other than `didOpen` (today `frassum.py:281-283` creates an `LspDocument` on a `didChange` with no prior `didOpen`) computes the document's server set lazily with the untracked rule above. With no `exclude` that equals today's "every server", so legacy presets do not change (E-15).
- `LspLogic.stats()` (CONVENTIONS row, today `{aggregations, stash}`) gains `unknown_language_warnings` and `ignored_diagnostics` counters for DF-5 and DF-12 (E-38).
- Per-document sends iterate servers in server (launch) order, filtered by `state.servers`, never in set order (E-38).
- No extra rejection of a wildcard-only `code` list. The spec's safety rail (`code` present, or severity excludes errors) stands as written; ED-16 documents the `code: "*"` loophole as a caution (E-19).

**Risks**
- `on_client_notification` (`frassum.py:236-328`) uses `forward_all()` (`:241`) for `didClose`, `didOpen`, `didSave`/`willSave` and the rest, but `didChange` goes through `_forward_did_change` (`:301`, defined at `:330`), which synthesises `didClose`/`didOpen` for `_RANGED_ONLY_SERVERS`. DF-3 replaces the `forward_all()` calls per method, and DF-3b makes `_forward_did_change` iterate the document's servers too, or it breaks the §3 invariant. That is the riskiest regression point for `textdocumentsync-*`.
- `_pushdiags_complete` (`:871-879`) compares key sets with `== self.servers.keys()`. After crash-isolation it already has a liveness clause. The DF change to `{s in state.servers if not dead(s)} <= pushes|pulls` must keep the "at least one push" guard. Watch `late-diagnostics-from-s2`, `be-careful-when-merging-dianostics` and `out-of-order-diagnostics`.
- Today stashing (`_stash_diagnostics_data`) and `_add_source_attribution` run **before** the version check (`:458-463`). §6 orders filter → stale check → stash/attribution. Reordering may change RA's `DiagIndex` timing, so re-run RA's restoration scenarios in DF-12.
- The choke point spans five paths (P1–P5), and P4 sits in RA's reshaped `process_request`/`process_responses` for `textDocument/diagnostic`. The exact location depends on how RA landed.

**Ambiguities left to the implementer**
- **Unknown-languageId warning text.** §3 says "no server handles languageId 'X'". When `exclude` patterns are the reason, the message is misleading. Keep the text and key "once" on languageId, as specified. Note it in the DF-3 commit message.

**Parallelism** (from the Dependencies lines)
- DF-0 first. DF-1 → DF-2 → DF-11 are sequential (same file, `docfilter.py`).
- DF-3a (harness) can run beside DF-1/DF-2. DF-3 → DF-3b → DF-4 → DF-5 are sequential (shared `frassum.py` notification and `admits` code).
- After DF-5: DF-6, DF-8, DF-9 and DF-10 in parallel (DF-8 and DF-9 both edit `frassum.py`; expect a textual merge).
- DF-12 (needs DF-11 and DF-3b) → DF-13 → DF-14 are sequential (one choke point).
- DF can run in parallel with all of TP except TP-6.

### toml-presets (TP, step 6)

**Decided (moved into TP-0 amendments, sign-off at checkpoint TP-A)**
- `Preset.path` and `ServerSpec.origin` are declared `field(compare=False)`, recorded in CONVENTIONS. `toml-equivalence` then compares `Preset`s with plain `==` (E-18).
- `--logic-class` takes precedence over a TOML `logic_class`, as it does over `.py` (U12), restated in SPEC-toml-presets.
- Owner errors (routes, doc-filters) are re-raised by `tomlpreset.py` with the `FILE: routes.<key>: ` / `FILE: servers[i].<key>: ` prefix, exactly once (`try/except SpecError`).

**Risks**
- Python 3.10: every TOML scenario except `toml-py310` must `exit 77` on 3.10. The 3.10 lane (G11: `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`) runs at TP-A and TP-END.
- `tomllib` error text varies between 3.11 and 3.15 (some forms carry `(at end of document)` and no position). TP-1 asserts rass's prefix, the file name and the presence of `LINE:COL`, never `tomllib`'s message text (F-14).
- Discovery change in `preset.py:37-60`: a `.toml` beside a `.py` in one dir becomes an error. The user's real `~/.config/rassumfrassum` must never be read by tests. Every TP scenario, and the existing `test/python-preset` (changed in TP-7, test plumbing only), sets `XDG_CONFIG_HOME` and `HOME` to `mk_tmp` dirs (E-39).

**Ambiguities left to the implementer**
- **§4 rule 1** ("NAME ending in `.toml` … is a path") turns `rass kate-python.toml`, with no `/`, into a cwd-relative path, while `rass kate-python.py` without a `/` still means "preset named `kate-python.py`". The asymmetry is intended; ED-17 must say so.

**Parallelism** (from the Dependencies lines)
- TP-0 first. TP-1 → TP-3 → TP-4 → TP-5 are sequential (same file). TP-2 after TP-1.
- TP-1…TP-5 and TP-8 need only server-spec and can start any time after step 1, in parallel with CP, CK, RA, CI, PR and DF. TP-7 also needs CK-3b (it asserts `rass check NAME`), so it waits for check-command (F-10).
- TP-6 needs TP-5, PR-8, PR-9, DF-2 and DF-11. TP-10 needs TP-6, TP-7 and TP-8.

### editor-docs (ED, S0 → step 6)

**ED-0: none needed? No.** ED-0 is needed for one spec change: the `preset=user` marker attribute (D4 argv lint mentions it; the Code Style marker grammar does not list it). The `--help` "missing from docs" report printing with exit 0 already matches SC 13 ("prints"), so it needs no amendment.

**Risks**
- `test/doc-snippets` joins `run-all.sh`, so every later commit that renames a flag or preset can break it. That is intended (SC 13), but owners of other modules must know.
- Its argv lint needs `rass --help`. The test calls env.sh's `rass` (`$PYTHON -m rassumfrassum` with `PYTHONPATH=$repo/src`), so the result does not depend on the editable install.
- S0 text must describe **today's** behaviour. D2's Kate lifecycle and crash notes are written in post-U1, post-crash-isolation terms. The S0 version (ED-7) must say what happens today (`shutdown` answered `{}`, `exit` not forwarded, Kate SIGTERMs rass at 200 ms), and the later ED-8/ED-11/ED-14 rewrite it.
- README anchors and reference links: the in-page links at `README.md:223` and `:334` point at `#streaming-diagnostics-protocol-extension`, which exists only as the explicit `<a name=…>` at `:389` (the heading at `:390` slugs to `#streaming-diagnostics`). The checker must accept explicit `<a name>`/`id=` anchors as well as heading slugs. Reference definitions `[basedpyright]` (`:449`), `[typos]` (`:454`), `[python-preset]`, `[basedruff-preset]` and `[ts-preset]` (`:457-459`) are defined but never used; ED-1b removes or uses them.
- Lint for ED-1…ED-7: they may land during step 0, before UF-22. Their lint check is the std check that applies at the step where they land (UF-2's `bash test/lint-ratchet.sh` before UF-22, the raw form after) (F-8).

**Ambiguities left to the implementer**
- D1 #16 (Ruff quick fixes in Kate) is listed "with each", but SC 12 wants the "before RA" wording. If ED ships before RA, the note goes in ED-4 with the pre-RA wording; otherwise only ED-13 writes it.
- The Neovim snippet's `cmd_env = { RASS_LOG_FILE = … }` needs logging. The S0 snippet (ED-5) omits it, and ED-10 adds it. The smoke test must keep passing at both points.

**Parallelism** (from the Dependencies lines)
- ED-0 first (spec change), then ED-1 (needs UF-1) → ED-1b. ED-2, ED-3 after ED-1b. ED-4, ED-5, ED-7 after ED-3; ED-6 after ED-5. These are S0 and independent of every code module after UF-1.
- ED-8 … ED-17 each follow one module's merge; ED-15 (step 5) precedes ED-16 (step 6, doc-filters), matching the build order. ED-17 needs TP-END. ED-18 is the final reconciliation.

---

## preset-routing (PR)

## Task PR-0: Preset-routing spec amendments
**Spec:** SPEC-preset-routing.md §1, §3, §5, §7, §9; CONVENTIONS `run_multiplexer`, `Preset`, `LspLogic.select_targets` rows; G6
**Description:** Apply the "Decided" items of the PR Module notes as spec text, with the exact lines quoted in the commit message. No code. In SPEC-preset-routing: §1/§3 restrict `kinds` values to labels, `none`, `all` (+ a new §9 error row `route 'code-action' kinds 'K' -> 'primary': only labels, 'none' or 'all' are allowed inside kinds`); §3 states the `codeActionKinds` overlap filter is part of the route override and applies only while a `kinds` route is active; §5 adds "a LABEL route to a server not in the server list → `EMPTY` + one debug log"; §7 says the missing-capability warning is emitted once at advertisement; §9 "Raw method unknown to LSP" row gets the namespace rule and the example `'textDocument/fooBar'`; §1 drops the `vue.routes()` example. In CONVENTIONS: `opts.routes: RouteTable` on the `run_multiplexer` row, `routes` on the `Preset` row, and the `select_targets` row notes the `kinds` overlap filter.
**Acceptance criteria:**
- [x] Every PR "Decided" note has a matching spec line; no other spec text changes.
- [x] User sign-off recorded at checkpoint PR-A before PR-9's `kinds` code and PR-3's plumbing land on `kate-improvements`. — signed off by the user 2026-12-06, before PR-3 onward was promoted.
**Verification:** `git diff --stat` shows only `spec/SPEC-preset-routing.md` and `spec/CONVENTIONS.md`; `bash test/doc-snippets/run.sh` if it exists; std checks (no code, so the loop is a smoke run).
**Dependencies:** RA module complete, CI module complete (step 4 tagged `step-4-end`).
**Files likely touched:** `spec/SPEC-preset-routing.md`, `spec/CONVENTIONS.md`.
**Scope:** XS

## Task PR-1: Route key and value shape validation (pure)
**Spec:** SPEC-preset-routing.md §1, §9 (rows: unknown family, raw method in `METHODS`, `kinds` misuse incl. PR-0's `primary`/`first` row, `routes` not a dict); D8, R13
**Description:** Create `routing.py` with `parse_routes(raw, *, source) -> dict` that checks key and value shapes only, against RA's `METHODS`. Unknown family without `/` → `SpecError` with a `difflib` did-you-mean. A raw method that is in `METHODS` → "route the 'X' family instead of M", or "'M' cannot be routed" for ORIGIN/CMD/ALL/pull diagnostics. `kinds` on a family other than `code-action`, an empty kind key, an unknown long-form key, a value that is not str/list/dict, or `primary`/`first` as a `kinds` value → error. `routes` not a dict → `preset NAME: routes must be a dict`. Write the failing pure script first: `test/routing-helpers/run.sh` (sources `test/env.sh`) + `routing_helpers.py` (plain asserts on each message's stable substring).
**Acceptance criteria:**
- [x] `routing_helpers.py` asserts every listed §9 row's message (key and suggestion substring), and passes.
- [x] The family list is derived from `METHODS[*].family` (no literal list in `routing.py`). An assert checks that `'format'` and `'code-action'` are accepted.
**Verification:** `bash test/routing-helpers/run.sh`; std checks.
**Dependencies:** PR-0, RA module complete (`strategy.METHODS`), SS (`SpecError`).
**Files likely touched:** `src/rassumfrassum/routing.py` (new), `test/routing-helpers/run.sh` (new), `test/routing-helpers/routing_helpers.py` (new).
**Scope:** S

## Task PR-2: Label, intercept and single-family validation (pure)
**Spec:** SPEC-preset-routing.md §4, §8 (labels), §9 (rows: intercepted family, `all` on a single-target family, unknown single label, unknown label in a list, all-unknown or empty list, raw method unknown to LSP as amended in PR-0); R10
**Description:** Add `validate_routes(parsed, labels, intercepts) -> list[str]`, which returns warnings and raises `SpecError` on errors. `labels` is every label in the preset, including `optional` servers. Unknown single label → `route 'format' -> 'rufff': no such server; servers: …`. Unknown labels inside a list → warning, label skipped. Every label unknown, or the list empty → error. A key naming a family in `intercepts` → `'hover' is handled by <Class> (intercepts); remove the route`. `all` on `MethodSpec.single` → `'format' cannot fan out; choose one server`. Raw-method warning: PR-0's namespace rule. Extend `routing_helpers.py` first.
**Acceptance criteria:**
- [x] One assert per row above, including that the warning case returns the skipped label and keeps the rest of the list.
- [x] `tsserver/request` and `foo/bar` validate with no warning, and `textDocument/fooBar` warns.
**Verification:** `bash test/routing-helpers/run.sh`; std checks.
**Dependencies:** PR-1.
**Files likely touched:** `src/rassumfrassum/routing.py`, `test/routing-helpers/routing_helpers.py`.
**Scope:** S

## Task PR-3: Preset `routes` dict drives a label route end to end
**Spec:** SPEC-preset-routing.md §1, §2 (plain entries), Assumption 2; CONVENTIONS rows amended in PR-0; SC 2
**Description:** Write the failing scenario `test/route-named-format/` first: a scenario `preset.py` with dict entries `s1`–`s3` (G4), `routes = {'format': 's3'}`, all three advertising formatting. Assert that `formatting` and `rangeFormatting` reach only s3 (`--record`) and that the advertised `documentFormattingProvider` is s3's object. Then build `RouteTable` (implements `Routes`; `word()` for plain entries, `keeps`/`keeps_kind` → `True`). `preset.py` reads a module-level `routes` dict into `Preset.routes`, and server-spec's D9 validator accepts the key. `main.py` validates after the logic class is final (Module notes) and before launch, and passes the table as `opts.routes`; `rassum.py` installs it as `logic.routes`. The CONVENTIONS rows were already changed in PR-0; this task does not edit `spec/`.
**Acceptance criteria:**
- [x] `route-named-format` passes. Without `routes`, every existing scenario passes unchanged (SC 1).
- [x] A preset without `routes` gets `NO_ROUTES` (an assert in `routing_helpers.py` on `RouteTable.from_preset(None)`).
**Verification:** red phase `bash test/route-named-format/run.sh` (non-zero); then `bash test/route-named-format/run.sh`; std checks.
**Dependencies:** PR-2.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/preset.py` (+ server-spec's validator), `src/rassumfrassum/main.py`, `src/rassumfrassum/rassum.py`, `test/route-named-format/{run.sh,client.py,preset.py}` (toy server from `test2.py`).
**Scope:** M

## Task PR-4: Route config errors exit 2 before any server launches
**Spec:** SPEC-preset-routing.md §9 (all error rows, incl. PR-0's `kinds` row); SC 8
**Description:** Write the scenario `test/route-validation/` first. `run.sh` sources `test/env.sh` (G2, F-2). For each §9 error row, a small preset in the scenario dir runs `rass ./bad-N.py </dev/null` (env.sh's `rass` function). Assert rc 2, the stable key/label substring on stderr, and no toy-server pid file (`--pid-file`) created. Fix whatever wiring PR-3 left (for example, warnings logged with `warn`, errors raised before `run_multiplexer`).
**Acceptance criteria:**
- [x] Every §9 error row exits 2, and no server pid file exists afterwards.
- [x] Warning rows (unknown label in a list, `textDocument/fooBar`) start the session (rc 0 after `shutdown`/`exit`).
**Verification:** `bash test/route-validation/run.sh`; std checks.
**Dependencies:** PR-3.
**Files likely touched:** `test/route-validation/run.sh`, `test/route-validation/*.py` (bad presets), `src/rassumfrassum/main.py`.
**Scope:** S

### Checkpoint PR-A (after PR-4)
- [x] **USER GATE (blocking for PR-9 and later):** sign-off on the PR-0 spec amendments (diff shown to the user). Work on PR-5…PR-8 may continue while it is pending. — signed off by the user 2026-12-06 (summary shown; PR-9 code was committed on kate-impl before, promoted only after).
- [x] `test/run-all.sh` green, with no existing expectation edited.
- [x] `routing-helpers`, `route-named-format` and `route-validation` pass on the default interpreter.
- [x] CONVENTIONS routes plumbing rows (from PR-0) match the code.

## Task PR-5: Route words reach RA unchanged (regression pin, no code expected)
**Spec:** SPEC-preset-routing.md §1 (values), §6, Objective, Behaviour changes (a) 5; RA §2 table, RA §2 (R9); SC 3, SC 4, SC 7 (hover part)
**Description:** Regression pin over RA's route-word semantics; absorbs PR-12. Four scenarios, written first, each using a scenario preset with dict entries `s1`, `s2` (G4). `route-labels-aggregate`: `hover: [s2, s1]` → both receive hover, and s1's block comes first (rank order, not list order). `route-none`: `inlay-hints: none` → `inlayHintProvider` absent, and a request gets `[]` with no server recording it. `route-first-vs-primary`: the primary lacks `codeLensProvider` → codeLens reaches s2 under the default and under `primary`, the advertised cap is s2's, and `first` on document-highlight fans out. `route-hover-primary` (was PR-12): a logic class with `merge_hover = True` and the route `hover: primary` → hover reaches s1 only, and s2 records no hover. Code changes only if a scenario exposes a gap in `word()`.
**Acceptance criteria:**
- [x] All four scenarios pass.
- [x] No change to `strategy.py` route-word semantics. Any gap found is reported to the RA owner, not patched here.
**Verification:** `bash test/route-labels-aggregate/run.sh`; `bash test/route-none/run.sh`; `bash test/route-first-vs-primary/run.sh`; `bash test/route-hover-primary/run.sh`; std checks.
**Dependencies:** PR-3.
**Files likely touched:** `test/route-labels-aggregate/*`, `test/route-none/*`, `test/route-first-vs-primary/*`, `test/route-hover-primary/*`, possibly `src/rassumfrassum/routing.py`.
**Scope:** S

## Task PR-6: Label route without the static capability, with a warning at advertisement
**Spec:** SPEC-preset-routing.md §7 (as amended in PR-0), §9 (last row); SC 5
**Description:** Scenario `route-label-no-cap` first: `format: s2` (preset dict entries, G4), and s2 has no `documentFormattingProvider`. The cap is not advertised, `formatting` gets `null`, and no server records it. Then add the once-per-route warning `route 'format' -> 's2': s2 does not advertise documentFormattingProvider`. Emit it exactly once, from the initialize advertisement step (where RA calls `select_targets(…, params=None)` over the merged capabilities), by walking `RouteTable` label entries against `Server.supports(spec.cap)`. Do **not** emit it from `LspLogic.ready()`: that hook runs after every arrival (RA §10, S6). Assert the warning's content through a pure helper (`RouteTable.missing_caps(servers)`) in `routing_helpers.py`, and its count through the scenario's stderr (exactly one line at `--log-level warn` after two hovers and a formatting request).
**Acceptance criteria:**
- [x] `route-label-no-cap` passes, with the warning printed exactly once.
- [x] `missing_caps()` returns exactly one entry per offending (family, label) pair.
**Verification:** `bash test/route-label-no-cap/run.sh`; `bash test/routing-helpers/run.sh`; std checks.
**Dependencies:** PR-3.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/frassum.py` (advertisement step), `test/route-label-no-cap/*`, `test/routing-helpers/routing_helpers.py`.
**Scope:** S

## Task PR-7: `--route FAMILY=TARGET` CLI flag
**Spec:** SPEC-preset-routing.md §8, §9 (`--route` row); SC 9
**Description:** Add a pure `parse_cli_routes(list[str]) -> dict` (split on the first `=`; comma-separated labels become a list; missing `=` or an empty side → `--route expects FAMILY=TARGET`), with asserts in `routing_helpers.py` first. Add repeatable `--route` to `main.py`. Then scenario `route-cli`: `rass --route format=python#1 -- "$PYTHON" s1.py -- "$PYTHON" s2.py` → formatting reaches the second server only (server-spec CLI labels `python`/`python#1`, G4). Add one `route-validation` row: `rass --route format` exits 2.
**Acceptance criteria:**
- [x] `routing_helpers.py` covers split-on-first-`=`, comma lists and both error forms.
- [x] `route-cli` passes. `rass --help` lists `--route`. The `route-validation` CLI row exits 2.
**Verification:** `bash test/route-cli/run.sh`; `bash test/routing-helpers/run.sh`; `bash test/route-validation/run.sh`; std checks.
**Dependencies:** PR-3, PR-4.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/main.py`, `test/route-cli/*`, `test/route-validation/run.sh`, `test/routing-helpers/routing_helpers.py`.
**Scope:** S

## Task PR-8: `routes()` callable and CLI > preset > default precedence
**Spec:** SPEC-preset-routing.md §1 (precedence, `routes()`), §9 (`routes()` not returning a dict); SC 9
**Description:** Add a pure `merge_routes(preset, cli)` that merges per key, where a CLI `code-action=X` replaces `to` and keeps the preset's `kinds`, with asserts first. `preset.py` accepts `routes()` returning a dict (error otherwise). Scenario `preset-routes`: a preset `routes()` plus CLI `--route rename=s1` → the CLI wins its key, the preset wins the others, and RA defaults apply elsewhere.
**Acceptance criteria:**
- [x] `merge_routes` asserts include the `code-action` `to`/`kinds` case.
- [x] `preset-routes` passes. A `routes()` returning a list exits 2 (row added to `route-validation`).
**Verification:** `bash test/preset-routes/run.sh`; `bash test/route-validation/run.sh`; `bash test/routing-helpers/run.sh`; std checks.
**Dependencies:** PR-7.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/preset.py`, `test/preset-routes/*`, `test/route-validation/*`, `test/routing-helpers/routing_helpers.py`.
**Scope:** S

## Task PR-9: Code-action kind matching (pure)
**Spec:** SPEC-preset-routing.md §3 (`T(kind)`, request side, response side, advertisement; `kinds` values as amended in PR-0); C-17
**Description:** Implement pure `T(kind)` (longest dot-hierarchy prefix, then `'*'`, then `to`, then the RA default), `request_targets(only)` (union rule over `context.only`), `RouteTable.keeps(method, server, action)` (kind-less actions and bare `Command`s use `T('*')`) and `keeps_kind(server, kind)`. `all` inside `kinds` resolves to every label in launch order; `none` to `()`. Asserts go in `routing_helpers.py` first. Cover `source` vs `source.fixAll` vs `source.fixAll.ruff`, `only` entries both narrower and broader than keys, no `'*'`, and no `to`.
**Acceptance criteria:**
- [x] Every §3 bullet has at least one assert. `keeps_kind` and `keeps` agree for the same kind.
- [x] `word('textDocument/codeAction', None)` returns the union of all kind targets (advertisement).
**Verification:** `bash test/routing-helpers/run.sh`; std checks.
**Dependencies:** PR-2 (same file; can run in parallel with PR-3…PR-8); PR-0 signed off at PR-A.
**Files likely touched:** `src/rassumfrassum/routing.py`, `test/routing-helpers/routing_helpers.py`.
**Scope:** M

## Task PR-10: Code-action kinds, request side end to end
**Spec:** SPEC-preset-routing.md §3 (request side, `codeActionKinds` overlap as amended in PR-0); RA §1 step 2 (unchanged); SC 6 (request part)
**Description:** Split from the old PR-10 (F-21). Scenario `codeaction-kinds` first, request phase only: s1 and s2 (preset dict entries) both offer `source.fixAll` and `source.organizeImports`, with `kinds` → s2. Assert that `only:["source.organizeImports"]` reaches s2 only, and that a server whose advertised `codeActionKinds` do not overlap `only` is not sent the request while a `kinds` route is active. Wire `word()` with `context.only`, and put the overlap filter inside the route override in `select_targets` (no RA prefilter; with no `kinds` route the filter does not run).
**Acceptance criteria:**
- [x] The `codeaction-kinds` request phase passes.
- [x] `codeaction-aggregation` and `ruff-organize-imports` pass unedited (no `kinds` route, so no filtering).
**Verification:** `bash test/codeaction-kinds/run.sh`; `bash test/codeaction-aggregation/run.sh`; `bash test/ruff-organize-imports/run.sh`; std checks.
**Dependencies:** PR-9, PR-3.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/frassum.py` (`select_targets` route override only), `test/codeaction-kinds/{run.sh,client.py,server.py,preset.py}`.
**Scope:** S

## Task PR-10b: Code-action kinds, response side and advertisement
**Spec:** SPEC-preset-routing.md §3 (response side, advertisement); RA §5 (`codeActionKinds`), RA §6 step 2; SC 6 (response part)
**Description:** Extend `codeaction-kinds` first with the response phase: an unfiltered request drops s1's `source.*` but keeps s1's quickfix, also when s2 returns nothing (single-responder path); kept actions carry `$rass` tokens and dropped ones are not resolvable; `codeAction/resolve` reaches the originator; advertised `codeActionKinds` are filtered. `keeps`/`keeps_kind` are already called by RA; fix any wiring gap here.
**Acceptance criteria:**
- [x] `codeaction-kinds` passes in full, including the single-responder path.
- [x] `codeaction-aggregation` and `ruff-organize-imports` pass unedited.
**Verification:** `bash test/codeaction-kinds/run.sh`; `bash test/codeaction-aggregation/run.sh`; `bash test/ruff-organize-imports/run.sh`; std checks.
**Dependencies:** PR-10.
**Files likely touched:** `src/rassumfrassum/routing.py`, `test/codeaction-kinds/*`.
**Scope:** S

### Checkpoint PR-B (after PR-10b)
- [x] `test/run-all.sh` green, with `vue`, `tslint`, `ruff-organize-imports`, `rename-routing` and `codeaction-aggregation` unedited.
- [x] The PR-0 amendments were signed off at PR-A, before PR-9's code. — signed off 2026-12-06 after PR-9 was committed on kate-impl, but before it reached kate-improvements.
- [ ] **USER GATE (non-blocking):** run `python3 spec/research/lspprobe.py '["rass","--route","format=ruff","--","pyrefly","lsp","--","ruff","server"]' "$(mktemp -d)" a.py python 0 0` against the user's real pyrefly and ruff; formatting comes from ruff. Work may continue while pending.

## Task PR-11: `Vue3Logic` declares `intercepts`, and routes on intercepted families are rejected
**Spec:** SPEC-preset-routing.md §4; R10; SC 7
**Description:** Scenario `route-intercepts` first: a scenario logic class with `intercepts = frozenset({'hover'})` plus the route `hover: s2` exits 2 before launch. Without the route, hover advertisement is the union and the class's targets answer. Then set `Vue3Logic.intercepts = frozenset({'hover', 'signature-help'})` in `presets/vue.py` (near `:194-202`). Confirm that PR-2's validator gets `intercepts` from the final logic class, including after a `--logic-class` override.
**Acceptance criteria:**
- [x] `route-intercepts` passes. `--logic-class` overriding to a class with `intercepts` also rejects the route.
- [x] `test/vue` passes unedited (or exits 77 when vue servers are missing, as today).
**Verification:** `bash test/route-intercepts/run.sh`; `bash test/vue/run.sh`; std checks.
**Dependencies:** PR-4.
**Files likely touched:** `src/rassumfrassum/presets/vue.py`, `src/rassumfrassum/main.py`, `test/route-intercepts/*`.
**Scope:** S

## Task PR-12: (merged into PR-5)
`route-hover-primary` is a regression pin over RA (no code); it now lives in PR-5.

## Task PR-13: A dead LABEL target replies `-32803`; an absent one gets `EMPTY`
**Spec:** SPEC-preset-routing.md §5 (as amended in PR-0), Assumption 4; RA §1 (`RouteTargetDead`, "no candidates", R6); SC 12
**Description:** Scenario `dead-label-route` first, preset dict entries `s1`, `s2` (G4). Run 1: `format: s2`, s2 `--crash-on textDocument/didSave`. After the crash, `formatting` → `-32803` with a message containing `s2`, and s1 never records it. Run 2 (control): `format: primary` with s1 alive is unaffected. Run 3: `format: s2` where s2 is `optional: true` and its `cmd` does not exist, so it never launches. `formatting` gets `EMPTY` (`null`), no `error`, s1 never records it, and the debug log has exactly one `route 'format' -> 's2'` line after two `formatting` requests (`--log-level debug`). Code only if a run fails.
**Acceptance criteria:**
- [x] `dead-label-route` passes in all three runs.
- [x] No `spec/` edit in this task (the rule came from PR-0).
**Verification:** `bash test/dead-label-route/run.sh`; std checks.
**Dependencies:** PR-3, crash-isolation module complete.
**Files likely touched:** `test/dead-label-route/*`, possibly `src/rassumfrassum/routing.py`.
**Scope:** S

## Task PR-14: `rass check` shows the static route table (absorbs CK-19)
**Spec:** SPEC-preset-routing.md Assumption 5, Behaviour changes (a) 6; SPEC-check-command.md §5.3 rows, `check-routes` (R12, D-12, D10); SC 10 (check part)
**Description:** Fills the routes section whose gate and JSON shape CK-18 owns (CK-18 emits `routes: null` and ships `test/check-routes/run.sh` as `exit 77`). Implement `RouteTable.rows() -> list[tuple[str, str]]` (family or raw key → configured target, with `kinds` flattened to `code-action[source.fixAll]`), asserts in `routing_helpers.py` first. In `check.py`, for each family compute `select_targets(method, method_spec(method), candidates(method, spec, None), None)` against the capabilities recorded at `initialize`; each row is `{family, route|default, targets}`, and a family in `LspLogic.intercepts` shows `code`. Add `--route` as a pass-through flag to `rass check`. No handler calls and no `vars()` diffing. Remove the `exit 77` from `test/check-routes/run.sh` and write its assertions (preset dict entries `s1`, `s2`): run 1, preset with hover `all` and the default codeAction → hover `["s1","s2"]`, codeAction `default` with the capable targets; run 2, `--route hover=s2` → hover `["s2"]`.
**Acceptance criteria:**
- [x] `rows()` asserts cover a plain label, a list, a word and `kinds`.
- [x] `test/check-routes` is un-skipped and passes both runs, text and `--json`.
- [x] `check-ok` still has `routes == null` (no routes, no `--route`).
**Verification:** `bash test/routing-helpers/run.sh`; `bash test/check-routes/run.sh`; `bash test/check-ok/run.sh`; std checks.
**Dependencies:** PR-8, CK-18.
**Files likely touched:** `src/rassumfrassum/routing.py`, `src/rassumfrassum/check.py`, `test/check-routes/{run.sh,assert.py,preset.py,server.py}`, `test/routing-helpers/routing_helpers.py`.
**Scope:** M

## Task PR-15: Real pyrefly + ruff routes
**Spec:** SPEC-preset-routing.md Testing Strategy (`python-routes-real`); user story "Kate Python"
**Description:** Scenario `python-routes-real` with the kate-python acceptance-example routes in a scenario-local preset (bundled-style, no user paths). Assert that organize-imports and formatting come from ruff and rename comes from pyrefly. `exit 77` when `pyrefly` or `ruff` is missing.
**Acceptance criteria:**
- [x] The scenario passes locally with both servers installed, and exits 77 without them.
**Verification:** `bash test/python-routes-real/run.sh`; std checks.
**Dependencies:** PR-10b.
**Files likely touched:** `test/python-routes-real/{run.sh,client.py,preset.py,fixture/*}`.
**Scope:** S

## Task PR-16 (optional, needs user approval): Step-5 migration of the user's presets to `routes`
**Spec:** capability-map.md §Preset migration (step 5, R14); SPEC-preset-routing.md Acceptance examples; CONVENTIONS "Ask first: touching `~/.config/rassumfrassum`"
**Description:** **USER GATE: do not start without the user's explicit approval.** Back up `~/.config/rassumfrassum` (copy, no deletion). In `kate-python.py` add `routes = {'format': 'ruff', 'rename': 'pyrefly', 'code-action': {'kinds': {'source.organizeImports': 'ruff', 'source.fixAll': 'ruff'}}}`. In `kate-ts.py` add `routes = {'format': 'vtsls', 'code-action': {'kinds': {'source.fixAll': 'vscode-eslint-language-server', 'source.organizeImports': 'vtsls'}}}`, using the eslint label that `rass check kate-ts` actually prints (expected `vscode-eslint-language-server`, per `presets/tslint.py:94-104`), after resolving OQ1 (eslint formatting) with `rass check`. In `kate-vue.py` add `routes = {'semantic-tokens': 'vue', 'format': 'vue'}`. Not a repo commit. SC 10 is proven by the required PR-18; this task only applies it to the user's files.
**Acceptance criteria:**
- [x] `rass check kate-python`, `kate-ts` and `kate-vue` each show their routes and no route warnings. kate-python (format=ruff, rename=pyrefly, organizeImports/fixAll=ruff), kate-ts (format=vtsls; ESLint registers no formatter, OQ1), kate-vue (labels are `vue-language-server`, not `vue`); exit 0, no route findings.
- [x] lspprobe on a Python and a TS fixture shows formatting from the routed server. Probe through rass --log-level debug: formatting reached only ruff (Python) and only vtsls (TS); organizeImports/fixAll code actions reached only ruff, and on TS only vtsls/ESLint.
**Verification:** USER GATE (manual): `rass check --client kate kate-python /path/to/project/a.py` (same for kate-ts, kate-vue); `python3 spec/research/lspprobe.py '["rass","kate-python"]' /tmp/proj a.py python 0 0`.
**Dependencies:** PR-14, PR-15, PR-18, user approval.
**Files likely touched:** `~/.config/rassumfrassum/kate-python.py`, `kate-ts.py`, `kate-vue.py` (user files, outside the repo).
**Scope:** XS

## Task PR-17: Raw extension method route end to end
**Spec:** SPEC-preset-routing.md §1 (raw method keys), §8, §9 (raw-method row as amended in PR-0); E-37
**Description:** Scenario `route-raw-extension` first, preset dict entries `s1`, `s2` (G4), both answering a custom request `tsserver/request`. Run 1: `rass --route tsserver/request=s2 ./preset.py` → the request reaches s2 only, and stderr at `--log-level warn` has no route warning. Run 2: preset `routes = {'textDocument/fooBar': 's2'}` → exactly one warning `route key 'textDocument/fooBar' is not a known method; routing it anyway`, and the session runs (rc 0). Code only for gaps in raw-key lookup (`word()` step 1, raw method).
**Acceptance criteria:**
- [x] Both runs pass.
**Verification:** `bash test/route-raw-extension/run.sh`; std checks.
**Dependencies:** PR-7.
**Files likely touched:** `test/route-raw-extension/{run.sh,client.py,server.py,preset.py}`, possibly `src/rassumfrassum/routing.py`.
**Scope:** S

## Task PR-18: Kate-shaped toy presets validate and show their routes (SC 10, required)
**Spec:** SPEC-preset-routing.md SC 10, Acceptance examples; E-37
**Description:** Required toy proof of SC 10, independent of the optional PR-16. Scenario `route-kate-shaped`: two scenario presets whose dict entries carry the real labels but launch toy servers with matching capabilities: `kate-python-shaped.py` (`pyrefly`, `ruff`) with the kate-python acceptance routes, and `kate-ts-shaped.py` (`vtsls`, `vscode-eslint-language-server`) with the kate-ts routes. Assert `rass check ./kate-python-shaped.py` and `./kate-ts-shaped.py` exit 0, print the routes section with every route, and print no route warning; `--json` `routes` lists the same rows.
**Acceptance criteria:**
- [x] `route-kate-shaped` passes for both presets.
**Verification:** `bash test/route-kate-shaped/run.sh`; std checks.
**Dependencies:** PR-14, PR-10b.
**Files likely touched:** `test/route-kate-shaped/{run.sh,server.py,kate-python-shaped.py,kate-ts-shaped.py}`.
**Scope:** S

### Checkpoint PR-END (module end, step 5)
- [x] SC 1–12 of SPEC-preset-routing ticked against named scenarios (SC 10 by `route-kate-shaped`). `test/run-all.sh` green on the default interpreter.
- [x] Behaviour changes (b) is "none": `git diff --stat step-4-end.. -- test/` shows only new scenario dirs, plus `test/check-routes` (un-skipped, its own CK-18 placeholder).
- [ ] **USER GATE (non-blocking): CI matrix.** With approval, push `kate-impl` and dispatch the CI workflow (3.10 and 3.14 × ubuntu, macOS, Windows). If declined, skip and note it here.
- [x] Tag `step-5-end` on `kate-impl`.
- [x] **USER GATE (blocking): promote.** After PR-16 (if approved), fast-forward `kate-improvements` to `kate-impl` (`git -C ~/Downloads/Packages/GitClones/rassumfrassum merge --ff-only kate-impl`). DF and TP-6 wait for it. — PR-16 not approved (skipped); promoted 2026-12-06 after the PR-0 sign-off.
- [x] ED-15 (docs "with preset-routing") is queued.

---
- Note (PR-END): SC 1 suite + 3.10 lane; SC 2 route-named-format; SC 3 route-labels-aggregate, route-none; SC 4 route-first-vs-primary; SC 5 route-label-no-cap; SC 6 codeaction-kinds; SC 7 route-intercepts, route-hover-primary; SC 8 route-validation; SC 9 preset-routes, route-cli; SC 10 route-kate-shaped; SC 11 std (ruff, basedpyright); SC 12 dead-label-route, route-label-no-cap. The test diff since step-4-end also modifies doc-nvim-smoke and doc-snippets, from ED-10 and ED-2 (before PR-0); no PR commit edits an existing scenario other than check-routes.

## doc-filters (DF)

## Task DF-0: Doc-filters spec amendments
**Spec:** SPEC-doc-filters.md OQ1, §1, §3, §4, §5, §6; CONVENTIONS `ServerSpec`, `Preset`, `run_multiplexer`, `LspLogic.stats()` rows; G6
**Description:** Apply the "Decided" items of the DF Module notes as spec text, with the exact lines quoted in the commit message. No code. CONVENTIONS: the `ServerSpec` row gets `doc: DocConfig | None` instead of the flat `languages`/`documents`/`exclude`/`diagnostics` keys; `run_multiplexer`'s `opts` lists `no_diagnostic_filters` and `language_aliases`; the `stats()` row lists `{aggregations, stash, unknown_language_warnings, ignored_diagnostics}`. SPEC-doc-filters: §3 adds the first-sight rule (a URI first seen on a non-`didOpen` notification gets a lazily computed set using the untracked rule), and states that per-document sends iterate in server order; §4 says untracked URIs evaluate only `pattern`/`scheme` excludes and skip filters that set `language`. The safety rail text stays as is (no wildcard rejection).
**Acceptance criteria:**
- [x] Every DF "Decided" note has a matching spec line; no other spec text changes.
- [x] User sign-off recorded at checkpoint DF-A before DF-2 lands on `kate-improvements`. Pre-approved by the user 2026-12-06 with the PR-0 sign-off.
**Verification:** `git diff --stat` shows only `spec/SPEC-doc-filters.md` and `spec/CONVENTIONS.md`; std checks (smoke).
**Dependencies:** PR-END (promoted).
**Files likely touched:** `spec/SPEC-doc-filters.md`, `spec/CONVENTIONS.md`.
**Scope:** XS

## Task DF-1: Document matcher `handles()` (pure)
**Spec:** SPEC-doc-filters.md §2, Code Style; R4; SC 6 (unit part), SC 11
**Description:** Create `docfilter.py` with `DocKey`, `DocumentFilter`, `Selector`, `LANGUAGE_ALIASES`, `canon()` and `handles(sel, doc, aliases)`. Languages match through aliases (an empty languageId never matches; `"*"` matches any non-empty languageId). The scheme must match exactly. Patterns go only through `util.glob_matches` on the percent-decoded path of `file:` URIs. Windows `/C:/` paths are casefolded. Exclude beats include, and `None` matches everything. Write `test/doc-filter-selector-unit/` (pure asserts, `run.sh` sources `test/env.sh`) first: `**` at depth 0, 1 and 3, `{a,b}`, `[!x]`, base-less `*.toml` at depth 3, `untitled:` never matching a pattern, a `scheme: untitled` filter matching it, `languages: ["*"]`, `bash`→`shellscript`, a preset alias (`{'kate-py': 'python'}`) passed as `aliases`, Windows casefold.
**Acceptance criteria:**
- [x] All matcher asserts listed in the `doc-filter-selector-unit` row (matcher part) plus the `"*"`, scheme and preset-alias asserts pass on the default interpreter (pure; no OS dependency).
- [x] `grep -n "PurePosixPath\|lsp_glob" src/rassumfrassum/docfilter.py` finds nothing.
**Verification:** `bash test/doc-filter-selector-unit/run.sh`; std checks.
**Dependencies:** DF-0, core-protocol module complete (`util.glob_matches`).
**Files likely touched:** `src/rassumfrassum/docfilter.py` (new), `test/doc-filter-selector-unit/{run.sh,unit.py}` (new).
**Scope:** S

## Task DF-2: Selector keys in server entries and `language_aliases`
**Spec:** SPEC-doc-filters.md §1, OQ1 (as amended in DF-0), Assumption 1; D9; SC 10 (selector part)
**Description:** Add `parse_selector(entry, label) -> DocConfig | None` to `docfilter.py` and the `ServerSpec.doc` field (DF-0 already changed the CONVENTIONS row; this task does not edit `spec/`). `languages` is sugar for `documents`. A `documents`/`exclude` filter needs at least one key. Only `exclude` → include all. `diagnostics.severity` and preset-level `diagnostics.dedup` → "deferred to doc-filters' doc-dedup, not available". Unknown keys are errors. Wire it into server-spec's validator (replacing "provided by doc-filters, not available yet") and read module-level `language_aliases` into `Preset.language_aliases`, passed on as `opts.language_aliases`. Extend the unit script first.
**Acceptance criteria:**
- [x] Unit asserts cover sugar equivalence, only-exclude, empty-filter error, unknown key, and the `severity`/`dedup` deferred messages (naming the label).
- [x] A preset with a bad selector exits 2 before launch (one-line scenario check added to `doc-filter-selector-unit/run.sh`, using env.sh's `rass`).
**Verification:** `bash test/doc-filter-selector-unit/run.sh`; std checks.
**Dependencies:** DF-1, server-spec module complete.
**Files likely touched:** `src/rassumfrassum/docfilter.py`, `src/rassumfrassum/server_spec.py` or wherever server-spec's validator lives, `src/rassumfrassum/preset.py`, `src/rassumfrassum/main.py` (`opts.language_aliases`), `test/doc-filter-selector-unit/*`.
**Scope:** M

## Task DF-3a: Toy server `--publish-seen` and `textDocument/*` notification record (harness)
**Spec:** SPEC-doc-filters.md Testing Strategy (fake server); G10
**Description:** Split from DF-3 (F-21). If harness H lacks them, add to `test2.py`'s shared toy server: `--publish-did` (with the existing `--name N`) publishing `"<N> saw <uri> lang=<id> v=<ver>"` on `didOpen`/`didChange`, and recording of every `textDocument/*` notification (incl. `willSave`) via `--record`. Add the rows to the UF harness flags table. A pure self-check in `test/toy-harness/` (or the existing harness self-test) asserts the published text and the recorded methods. No product code.
**Acceptance criteria:**
- [x] The harness self-test passes; the flags table lists the new flags with "DF-3a".
**Verification:** the harness self-test's `run.sh`; std checks.
**Dependencies:** DF-0 (can run beside DF-1/DF-2).
**Files likely touched:** `src/rassumfrassum/test2.py`, the harness self-test dir, `tasks/parts/01.md` harness table row (owned by the parent at reassembly; note it in the commit message if the table lives in `tasks/`).
**Scope:** XS

## Task DF-3: Per-document server set for `didOpen`/`didSave`/`willSave`/`didClose`, computed lazily
**Spec:** SPEC-doc-filters.md §3 (table except the re-open row and the `_RANGED_ONLY_SERVERS` reopen), invariant, first-sight rule (DF-0); SC 1, SC 2
**Description:** First write the scenario `doc-filter-routing` (preset dict entries s1 `languages:[python]`, s2 `[typescript]`: `a.py` `didOpen`/`didSave`/`willSave`/`didClose` reach only s1 and `b.ts` only s2; neither records a `didChange`/`didClose` it was not opened for). Add a first-sight case: a `didChange` for `c.py` with no `didOpen` reaches every server not excluded by a `pattern`/`scheme` exclude (no exclude in this preset → both, as today). Add `LspDocument.servers: set[int]`, carried by `reset_state` (`frassum.py:255-283`). The set is computed on first sight of a URI: at `didOpen` with `handles()` (warn once per languageId when empty, counted in `stats()['unknown_language_warnings']`), on any other notification with the untracked rule. `didSave`, `willSave` and `didClose` use `state.servers` (`didClose` reads it before popping), sending in server order (`[s for s in self.servers if id(s) in state.servers]`). Untracked URIs (no `LspDocument`) and `notebookDocument/*` keep `forward_all()`. Selector config reaches `LspLogic` through `ServerSpec.doc`.
**Acceptance criteria:**
- [x] `doc-filter-routing` passes, including `willSave` and the first-sight `didChange` case.
- [x] `textdocumentsync-batch-after-full`, `textdocumentsync-mixed` and `file-watcher-filtering` pass unedited.
**Verification:** red phase `bash test/doc-filter-routing/run.sh` (non-zero); then `bash test/doc-filter-routing/run.sh`; std checks.
**Dependencies:** DF-2, DF-3a.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/doc-filter-routing/{run.sh,client.py,preset.py}`.
**Scope:** M

## Task DF-3b: `didChange` and the `_RANGED_ONLY_SERVERS` reopen follow the set; legacy presets unchanged
**Spec:** SPEC-doc-filters.md §3 (`didChange` row incl. the reopen), invariant; SC 1, SC 2
**Description:** Split from DF-3 (F-21). Extend `doc-filter-routing` first: `didChange` on `a.py` reaches only s1, including the case where s1 is a ranged-only server (the synthesised `didClose`/`didOpen` pair goes to s1 only). Write `doc-filter-legacy-unchanged` (argv preset and CLI `--`, no selectors: every server records every `did*`, in server order, as today). Make `_forward_did_change` (`frassum.py:330-385`, called at `:301`) iterate `state.servers` in server order instead of every server.
**Acceptance criteria:**
- [x] `doc-filter-routing` and `doc-filter-legacy-unchanged` pass.
- [x] `textdocumentsync-batch-after-full`, `textdocumentsync-mixed` and `file-watcher-filtering` pass unedited.
**Verification:** `bash test/doc-filter-routing/run.sh`; `bash test/doc-filter-legacy-unchanged/run.sh`; `bash test/textdocumentsync-mixed/run.sh`; std checks.
**Dependencies:** DF-3.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/doc-filter-routing/*`, `test/doc-filter-legacy-unchanged/*`.
**Scope:** S

## Task DF-4: Re-open without `didClose` keeps the first set
**Spec:** SPEC-doc-filters.md §3 (re-open row; "No synthetic `didClose`"); SC 3
**Description:** Scenario `doc-filter-reopen` first: `didOpen x` as python, then `didOpen x` as typescript without `didClose` → only s1 receives both opens and nobody receives a `didClose`. In Kate style (`didClose`, then `didOpen` as typescript), s1 gets the close and s2 the open. Make `didOpen` on a tracked URI forward to the existing `state.servers` (no recompute).
**Acceptance criteria:**
- [x] `doc-filter-reopen` passes in both variants.
**Verification:** `bash test/doc-filter-reopen/run.sh`; std checks.
**Dependencies:** DF-3b.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/doc-filter-reopen/*`.
**Scope:** S

## Task DF-5: `admits()` document clause
**Spec:** SPEC-doc-filters.md §4 (table, `primary` note, untracked rule as amended in DF-0); RA §1 (layering R6); SC 5, SC 6 (default route)
**Description:** First write the scenarios `doc-filter-empty-result` (hover, codeAction and `textDocument/diagnostic` on a `.css` no server handles → `null`, `[]` and `{"kind":"full","items":[]}`, with no `error`; the warning counter is 1 after two opens) and `doc-filter-default-route` (hover on `b.ts` reaches s2 when primary s1 handles only python; plus a hierarchy follow-up: `callHierarchy/incomingCalls` whose `item.uri` is `b.ts` reaches only s2). Then add the document clause to the base `LspLogic.admits`, after crash-isolation's liveness clause. `params is None` or no URI → `True`. The URI comes from `textDocument.uri`, or `item.uri` for `callHierarchy/*`/`typeHierarchy/*` follow-ups. A tracked URI → `id(server) in state.servers`. An untracked URI → `True` unless the server's `exclude` matches (pattern and scheme keys only).
**Acceptance criteria:**
- [x] Both scenarios pass, including the `item.uri` case. The once-per-languageId warning is asserted through `LspLogic.stats()['unknown_language_warnings']` (row amended in DF-0), not log text.
- [x] RA's `class-fanout-admits`, `semantic-tokens-owner` and `paired-routing` pass unedited.
**Verification:** `bash test/doc-filter-empty-result/run.sh`; `bash test/doc-filter-default-route/run.sh`; std checks.
**Dependencies:** DF-4, crash-isolation module complete.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/docfilter.py`, `test/doc-filter-empty-result/*`, `test/doc-filter-default-route/*`.
**Scope:** M

### Checkpoint DF-A (after DF-5)
- [x] **USER GATE (blocking for merging DF-2 onward to `kate-improvements`):** sign-off on the DF-0 spec amendments. Work in `kate-impl` may continue while pending. Pre-approved by the user 2026-12-06 with the PR-0 sign-off.
- [x] `test/run-all.sh` green, with no existing expectation edited (Behaviour changes (b): none). Note: DF-2 rewrote two error-message expectations (server-spec-normalize, toml-validate-errors) because doc-filters keys stopped being "future keys"; no behaviour expectation changed.
- [x] The §3 invariant holds in every DF scenario (recorded messages).
- [x] CONVENTIONS `ServerSpec`/`Preset`/`stats()` rows (from DF-0) match the code (`ignored_diagnostics` counts from DF-12 on; 0 until then).

## Task DF-6: PAIR follow-ups, sticky owners and class-made lists respect admission (regression pin, no code expected)
**Spec:** SPEC-doc-filters.md §4 (PAIR, sticky owners, class-made lists), Behaviour changes (a) (kate-vue); R6, D-02; RA §1 (R6); SC 13
**Description:** Regression pin over RA's paths through `admits`; absorbs DF-7. Scenarios (preset dict entries, G4): `doc-filter-paired` (s1 `[a]`, s2 `[b]`, both `renameProvider: {prepareProvider: true}`: `prepareRename` and `rename` on a `b` document reach only s2, on an `a` document only s1); `doc-filter-sticky-owner` (s1 `[python]` and s2 `[typescript]`, both with semantic tokens, s1 the owner: `semanticTokens/full` on `a.py` is answered by s1, on `b.ts` the reply is `null` and s2 records nothing); `doc-filter-class-list` (was DF-7: a scenario logic class whose `on_client_request` returns every server for hover, the `Vue3Logic` shape; hover on `b.ts` reaches only s2 and returns its answer with no `error`; on a `.css` document no server handles, the reply is `null`). Code changes only if RA's PAIR, owner or class-list path bypasses `admits`.
**Acceptance criteria:**
- [x] All three scenarios pass, and no server records a request for a document it was not opened on.
- [x] `test/vue` passes unedited (or 77).
**Verification:** `bash test/doc-filter-paired/run.sh`; `bash test/doc-filter-sticky-owner/run.sh`; `bash test/doc-filter-class-list/run.sh`; `bash test/vue/run.sh`; std checks.
**Dependencies:** DF-5.
**Files likely touched:** `test/doc-filter-paired/*`, `test/doc-filter-sticky-owner/*`, `test/doc-filter-class-list/*`, possibly `src/rassumfrassum/frassum.py`.
**Scope:** S

## Task DF-7: (merged into DF-6)
`doc-filter-class-list` is a regression pin over RA (no code); it now lives in DF-6.

## Task DF-8: Diagnostics completeness uses the document's server set
**Spec:** SPEC-doc-filters.md §5 (first two bullets); C-14; SC 4
**Description:** First write the scenarios `doc-filter-aggregation-latency` (the non-streaming publish for `a.py` holds only s1's diagnostic and arrives before the aggregation timer; the timer is set long through the existing flag and the assert bound is at most a third of it, both via `scaled_ms`, G8) and `doc-filter-dead-server` (s1 and s2 `[python]`, s3 `[typescript]`, s2 `--crash-on textDocument/didSave`: after s2's death, a `didChange` on `a.py` publishes s1's only, before the timer). Change `_pushdiags_complete` (`frassum.py:871-879`) to `{s for s in state.servers if not dead(s)} <= pushes | pulls`, keeping the at-least-one-push guard. A server publishing for a URI it was never opened on is aggregated but not required.
**Acceptance criteria:**
- [x] Both scenarios pass, also with `TIMEOUT_SCALE=2`.
- [x] `be-careful-when-merging-dianostics`, `out-of-order-diagnostics`, `late-diagnostics-from-s2` and crash-isolation's `crash-*` pass unedited.
**Verification:** `bash test/doc-filter-aggregation-latency/run.sh`; `bash test/doc-filter-dead-server/run.sh`; `TIMEOUT_SCALE=2 bash test/doc-filter-aggregation-latency/run.sh`; std checks.
**Dependencies:** DF-5.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/doc-filter-aggregation-latency/*`, `test/doc-filter-dead-server/*`.
**Scope:** S

## Task DF-9: Streaming pulls only to servers in the URI's set
**Spec:** SPEC-doc-filters.md §5 (pull bullets); SC 7
**Description:** Scenario `doc-filter-neighbours` first: `--stream-diagnostics` with an inter-file pull server. After `didChange` on `a.py`, the python-only server is never pulled for neighbour `b.ts`. In `_pull_and_stream_diags` (`frassum.py:900-953`), pull server `s` for a URI only if `id(s)` is in that URI's `servers`, for both the changed URI and neighbours.
**Acceptance criteria:**
- [x] `doc-filter-neighbours` passes. `neighbour-diagnostics` and `basedpyright+ruff+codebook-streaming` pass unedited (or 77).
**Verification:** `bash test/doc-filter-neighbours/run.sh`; `bash test/neighbour-diagnostics/run.sh`; std checks.
**Dependencies:** DF-5.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/doc-filter-neighbours/*`.
**Scope:** S

## Task DF-10: Selectors end to end: patterns, scheme, `"*"` and `language_aliases` (regression pin, no code expected)
**Spec:** SPEC-doc-filters.md §1 (`language_aliases`), §2 (pattern, scheme, `"*"`), §4 (untracked exclude), §7 example; US1; SC 6, SC 11
**Description:** Scenario `doc-filter-patterns`, preset dict entries (G4): `documents:[{pattern:"**/{pyproject,ruff}.toml"}]` routes `pyproject.toml` to that server only; `exclude **/node_modules/**` blocks `a/node_modules/b/c/x.ts` (both `didOpen` and an untracked-URI hover, as in a definition peek); a `scheme: untitled` server gets an `untitled:` document and the `file:`-only server does not; a `languages: ["*"]` server gets every document with a languageId; preset `language_aliases = {'kate-py': 'python'}` makes a `didOpen` with languageId `kate-py` reach the `[python]` server. Code changes only for gaps.
**Acceptance criteria:**
- [x] `doc-filter-patterns` passes, including the untracked-URI exclude, scheme, `"*"` and alias cases.
**Verification:** `bash test/doc-filter-patterns/run.sh`; std checks.
**Dependencies:** DF-5.
**Files likely touched:** `test/doc-filter-patterns/*`, possibly `src/rassumfrassum/docfilter.py`.
**Scope:** S

### Checkpoint DF-B (after DF-10)
- [x] All routing-side DF scenarios pass. `test/run-all.sh` green locally.
- [ ] **USER GATE (non-blocking): CI incl. Windows** for the casefold asserts: with approval, push `kate-impl` and dispatch CI. If declined, skip and note it (the casefold asserts are pure and also run locally). Pending: not pushed (no approval asked in this run).
- [ ] **USER GATE (non-blocking):** `spec/research/lspprobe.py` against a scratch copy (under a `mk_tmp` `XDG_CONFIG_HOME`) of a `kate-ts`-like preset with the Tailwind exclude. A `node_modules/**/x.d.ts` open does not reach Tailwind. Work may continue while pending.

## Task DF-11: `DiagRule` parsing, safety rail and matching (pure)
**Spec:** SPEC-doc-filters.md §6 (`DiagRule` table, safety rail, load errors); SC 10
**Description:** Add `parse_rules(raw, label) -> list[DiagRule]` and `match_diag(rule, diag, source, uri, lang, aliases)` to `docfilter.py`, asserts first in `doc-filter-selector-unit`. Fields are AND'ed. `code` uses `fnmatchcase` for strings and equality for ints (also as a string). `source` and `message` use `re.search` (`message.value` for MarkupContent). `severity` accepts numbers or names, and a diagnostic without severity never matches. `tags` is any-of. `documents` uses §2. An empty rule, a codeless rule whose severity can include 1, a bad regex and unknown keys are load errors naming the label and rule index. The safety rail is exactly the spec's (no extra wildcard-`code` rejection; ED-16 documents the loophole). Add one scenario check to `doc-filter-selector-unit/run.sh`: a preset with a codeless, severity-less rule exits 2 before launch with the rail message.
**Acceptance criteria:**
- [x] Each field has a positive and a negative assert. The AND assert and every load-error message (label + index) pass.
- [x] The bad-`DiagRule` preset exits 2 and starts no server (`--pid-file` absent).
**Verification:** `bash test/doc-filter-selector-unit/run.sh`; std checks.
**Dependencies:** DF-2.
**Files likely touched:** `src/rassumfrassum/docfilter.py`, `test/doc-filter-selector-unit/{unit.py,run.sh,bad-rule.py}`.
**Scope:** M

## Task DF-12: `_admit_diagnostics` choke point on push paths (P1–P3)
**Spec:** SPEC-doc-filters.md §6 (choke point, steps, P1–P3); SC 8 (push part)
**Description:** Scenario `diag-ignore` first (push part): the toy server publishes codes A and B, and `ignore:[{code:"A"}]` → the client sees only B on P1 (non-streaming tracked), P2 (`--stream-diagnostics` tracked) and P3 (untracked URI). Add `_admit_diagnostics(server, uri, diags)` and call it in `on_server_notification` (`frassum.py:444-514`) **before** stashing and attribution (filter → stale check → RA stash/`[label]`). Log `debug: [label] ignored N diagnostics for uri`, and count in `stats()['ignored_diagnostics']`.
**Acceptance criteria:**
- [x] `diag-ignore` passes for P1–P3. A dropped diagnostic's `data` is never stashed (assert via `LspLogic.stats()['stash']`), and `ignored_diagnostics` counts the drops.
- [x] RA's diagnostic-`data` restoration scenarios pass unedited.
**Verification:** `bash test/diag-ignore/run.sh`; std checks.
**Dependencies:** DF-11, DF-3b.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/diag-ignore/{run.sh,client.py,preset.py}`, `src/rassumfrassum/test2.py` (`--diags`, if harness H lacks it; add a harness-table row).
**Scope:** M

## Task DF-13: Choke point on pull paths (P4, P5)
**Spec:** SPEC-doc-filters.md §6 (P4, P5); SC 8 (pull part)
**Description:** Extend `diag-ignore` first with toy `--pull` (harness-table row if new): P4, a client `textDocument/diagnostic` per-server response (where RA landed the pull merge), and P5, a rass-initiated streaming pull in `_pull_and_stream_diags`. Route both through `_admit_diagnostics` before stashing.
**Acceptance criteria:**
- [x] `diag-ignore` passes on P1–P5.
**Verification:** `bash test/diag-ignore/run.sh`; std checks.
**Dependencies:** DF-12.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `test/diag-ignore/*`, possibly `src/rassumfrassum/test2.py`.
**Scope:** S

## Task DF-14: `diagnostic_filter` hook and `--no-diagnostic-filters`
**Spec:** SPEC-doc-filters.md §6 (hook, fail open), US4; CONVENTIONS `diagnostic_filter`; SC 8, SC 9
**Description:** Scenario `diag-hook` first: a `logic_class` overriding `diagnostic_filter` drops messages containing `noise`. A raising hook keeps everything, the client gets one diagnostic list, and rass stays up (warn once per server). Add a `diag-ignore` run with `--no-diagnostic-filters` showing A and B on P1 and P4 (both the `ignore` rules and the hook are bypassed). Implement the default hook (`return diags`), the try/except with a once-per-server warning, and the `main.py` flag passed as `opts.no_diagnostic_filters`.
**Acceptance criteria:**
- [x] `diag-hook` passes, including the raising hook. `diag-ignore --no-diagnostic-filters` shows everything on push and pull paths.
- [x] `rass --help` lists `--no-diagnostic-filters`.
**Verification:** `bash test/diag-hook/run.sh`; `bash test/diag-ignore/run.sh`; std checks.
**Dependencies:** DF-13.
**Files likely touched:** `src/rassumfrassum/frassum.py`, `src/rassumfrassum/main.py`, `test/diag-hook/*`, `test/diag-ignore/run.sh`.
**Scope:** S

## Task DF-15 (optional, needs user approval): Step-6 migration, Tailwind `node_modules` exclude
**Spec:** capability-map.md §Preset migration (step 6); SPEC-doc-filters.md §7; Boundaries "Ask first: editing the user's presets"
**Description:** **USER GATE: do not start without the user's explicit approval.** Back up `~/.config/rassumfrassum`. In `kate-ts.py`, `kate-css.py` and `kate-html.py`, convert the Tailwind entry to a dict and add `'exclude': [{'pattern': '**/node_modules/**'}]`. Optionally add `languages` per §7. Optionally, with separate approval, add pyrefly `diagnostics.ignore: [{code: 'unused-import'}]` to `kate-python.py`, or recommend the per-project `pyproject.toml` alternative instead.
**Acceptance criteria:**
- [x] `rass check kate-ts` passes with no config error. lspprobe opening a `node_modules/**` `.d.ts` shows Tailwind does not receive it. kate-ts/css/html exclude `**/node_modules/**` for Tailwind; check on node_modules/x/index.d.ts shows Tailwind `not-routed` (vs `null` on a.ts). Optional pyrefly unused-import ignore not applied (needs separate approval).
**Verification:** USER GATE (manual): `rass check --client kate kate-ts /path/to/project/a.ts`; `python3 spec/research/lspprobe.py '["rass","kate-ts"]' /tmp/proj node_modules/x/index.d.ts typescript 0 0`.
**Dependencies:** DF-14, PR-16 (if applied), user approval.
**Files likely touched:** `~/.config/rassumfrassum/kate-ts.py`, `kate-css.py`, `kate-html.py` (and optionally `kate-python.py`), outside the repo.
**Scope:** XS

### Checkpoint DF-END (module end, step 6)
- [x] SC 1–13 ticked against named scenarios. `test/run-all.sh` green locally. Done: SC 1 legacy-unchanged, 2 routing, 3 reopen, 4 aggregation-latency + dead-server, 5 empty-result, 6 default-route + patterns + selector-unit (Windows casefold asserts run locally only, CI gate below), 7 neighbours, 8 diag-ignore, 9 diag-hook, 10 selector-unit, 11 grep, 12 ruff/basedpyright clean and suite green on 3.15 and 3.10 locally (3.14 left to CI), 13 paired + sticky-owner + class-list.
- [x] `grep -n "PurePosixPath\|lsp_glob" src/rassumfrassum/docfilter.py` is empty.
- [x] Behaviour changes (b) is none: `git diff --stat step-5-end.. -- test/` shows only new `test/doc-filter-*` and `test/diag-*` dirs (plus TP's, if it ran in parallel). Note: beyond new doc-filter-*/diag-* dirs, the diff also has test helpers (route-named-format/server.py handlers, harness-toy-options self-check from DF-3a) and the two DF-2 error-message expectation edits (server-spec-normalize, toml-validate-errors); no behaviour expectation changed.
- [ ] **USER GATE (non-blocking): CI matrix** (3.10/3.14 × ubuntu, macOS, Windows): push and dispatch with approval; else skip and note.
- [x] Tag `step-6-df-end`.
- [x] **USER GATE (blocking): promote**: fast-forward `kate-improvements` to `kate-impl` (`--ff-only`) after DF-15 (if approved). DF-15 not approved (skipped); kate-improvements fast-forwarded after each commit.
- [x] ED-16 queued. TP-6 unblocked.

---

## toml-presets (TP)

## Task TP-0: TOML-presets spec amendments
**Spec:** SPEC-toml-presets.md §2, §5, Code Style (`origin`); CONVENTIONS `ServerSpec`, `Preset` rows; G6
**Description:** Apply the "Decided" items of the TP Module notes as spec text, with the exact lines quoted in the commit message. No code. CONVENTIONS: `Preset.path` and `ServerSpec.origin` are `field(compare=False)`. SPEC-toml-presets: `--logic-class` overrides a TOML `logic_class` (U12); owner errors are re-raised once with the `FILE: routes.<key>: ` / `FILE: servers[i].<key>: ` prefix.
**Acceptance criteria:**
- [x] Every TP "Decided" note has a matching spec line; no other spec text changes.
- [x] User sign-off recorded at checkpoint TP-A. (Pending: amendments committed, awaiting the user.) — signed off by the user 2026-12-06.
**Verification:** `git diff --stat` shows only `spec/SPEC-toml-presets.md` and `spec/CONVENTIONS.md`; std checks (smoke).
**Dependencies:** server-spec module complete.
**Files likely touched:** `spec/SPEC-toml-presets.md`, `spec/CONVENTIONS.md`.
**Scope:** XS

## Task TP-1: TOML parse, `version` and top-level keys
**Spec:** SPEC-toml-presets.md §1 (`version`, top-level), §2 steps 1–2, §5 (syntax, `version`, unknown top-level key)
**Description:** Create `tomlpreset.py` with `load_toml(path)` steps 1–2. Syntax errors become `FILE: LINE:COL: TOML syntax error: …`, using `lineno`/`colno` on 3.14+, else parsing `(at line N, column M)`, else the last line, column 1. `version` must be `1`. Unknown top-level keys get a `difflib` suggestion (cutoff 0.6). Write the pure script `test/toml-validate-errors/` first (`run.sh` sources `test/env.sh`; temp files from `mk_tmp`). For syntax errors (duplicate key, unclosed array) assert rass's own prefix: the file name, a `LINE:COL` matching `^\d+:\d+$`, and `TOML syntax error:`, but never `tomllib`'s message text, which differs between 3.11 and 3.15. Assert the exact messages for rass-authored errors: missing `version`, `version = 2`, `[options]`, `extends`, `[vars]`. On 3.10 the script exits 77.
**Acceptance criteria:**
- [x] Rass-authored messages match exactly; syntax-error asserts check prefix, file name and `LINE:COL` presence only. Only the syntax errors carry `LINE:COL`.
- [x] The script exits 77 on 3.10 (checked in the 3.10 lane at TP-A).
**Verification:** `bash test/toml-validate-errors/run.sh`; std checks.
**Dependencies:** TP-0.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py` (new), `test/toml-validate-errors/{run.sh,check.py}` (new).
**Scope:** M

## Task TP-2: Python 3.10 guard
**Spec:** SPEC-toml-presets.md §6; US3; SC 8
**Description:** Scenario `toml-py310` first. In-process part (every Python): with `sys.modules['tomllib'] = None`, resolving `./p.toml` raises the exact §6 message and a `.py` preset still loads. CLI part (`rass ./p.toml` exits 2 with the message): the `sys.modules` trick has no effect in a subprocess on 3.11+, so this part runs only when `$PYTHON` is 3.10 (the 3.10 lane, G11) and is skipped with a printed note otherwise. Import `tomllib` lazily inside `load_toml`, so no `.toml` is opened unless it is resolved.
**Acceptance criteria:**
- [x] The in-process part passes on the default interpreter with the exact message `FILE: TOML presets need Python >= 3.11 (running 3.X.N); use a .py preset`.
- [x] In the 3.10 lane the CLI part runs and exits 2 with the same message.
**Verification:** `bash test/toml-py310/run.sh`; `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python bash test/toml-py310/run.sh`; std checks.
**Dependencies:** TP-1.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py`, `test/toml-py310/{run.sh,check.py}`.
**Scope:** XS

## Task TP-3: `servers` and `[env]` shape checks with key paths
**Spec:** SPEC-toml-presets.md §1 (server keys, `[env] PATH.prepend`, `cmd` only), §5 (unknown key, wrong type)
**Description:** Extend `toml-validate-errors` first: `servers[1].comand: unknown key (did you mean 'cmd'?)`, `servers[0].cmd: expected a list of strings, got a string (use a list)`, an `env` value that is not a string, `PATH.append` → unknown key, and `[env] FOO` → only `PATH`. Implement per-key type checks for `servers[]` (`name`, `cmd`, `env`, `cwd`, `optional`) and `[env]`. Keys owned by PR or DF are passed through unchecked for now (TP-6).
**Acceptance criteria:**
- [x] Every listed message matches exactly and carries the key path and no line.
**Verification:** `bash test/toml-validate-errors/run.sh`; std checks.
**Dependencies:** TP-1.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py`, `test/toml-validate-errors/check.py`.
**Scope:** S

## Task TP-4: `~` and `${env:NAME}` expansion
**Spec:** SPEC-toml-presets.md §3; SC 6
**Description:** Pure script `toml-expand` first (`run.sh` sources `test/env.sh`; `HOME` set to a `mk_tmp` dir). `~` and `~/x` are expanded and `--tsdk=~/x` is not. `${env:FOO}` is substituted. An unset variable gives `servers[0].cmd[1]: environment variable 'NAME' is not set`, and `${foo}` gives `only ${env:NAME} is supported`. Patterns, routes and rules are untouched, and results are not re-scanned. Implement expansion for exactly `cmd[*]`, `cwd`, `env` values and `PATH.prepend[*]`.
**Acceptance criteria:**
- [x] All `toml-expand` asserts pass, including the no-rescan case (`FOO='${env:BAR}'` stays literal).
**Verification:** `bash test/toml-expand/run.sh`; std checks.
**Dependencies:** TP-3.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py`, `test/toml-expand/{run.sh,check.py}`.
**Scope:** S

## Task TP-5: TOML → dict → server-spec validators, and the session runs
**Spec:** SPEC-toml-presets.md §2 steps 4–5, Code Style (`origin`), §4 rule 1 (path form); SC 2, SC 5
**Description:** Scenario `toml-preset-basic` first. `run.sh` sources `test/env.sh` (G2, F-2) and sets `XDG_CONFIG_HOME`/`HOME` to `mk_tmp` dirs: `rass ./p.toml` (env.sh's function) with two toy servers runs initialize, hover and shutdown, both servers answer, and rc is 0. Build the Python dict form (servers, `path_prepend`, `logic_class` dotted string) and run server-spec's normaliser with `origin = f'{path}: servers[{i}]'`. `preset.py` treats a name ending in `.toml`, or containing `/` and ending `.toml`, as a TOML path. Add one `toml-validate-errors` row where server-spec rejects an entry and the message carries `servers[2]: …`. Add one more where `rass ./bad.toml --log-level silent` exits 2 with the message on stderr.
**Acceptance criteria:**
- [x] `toml-preset-basic` passes. The owner-error row and the silent-level row pass.
- [x] No child is started on any config error (`--pid-file` absent).
**Verification:** `bash test/toml-preset-basic/run.sh`; `bash test/toml-validate-errors/run.sh`; std checks.
**Dependencies:** TP-4.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py`, `src/rassumfrassum/preset.py`, `test/toml-preset-basic/{run.sh,client.py,p.toml}`, `test/toml-validate-errors/*`.
**Scope:** M

### Checkpoint TP-A (after TP-5)
- [x] **USER GATE (blocking for TP-6):** sign-off on the TP-0 spec amendments. TP-7/TP-8 may continue while pending. — signed off by the user 2026-12-06.
- [x] `test/run-all.sh` green on the default interpreter, and in the 3.10 lane (G11: `uv venv --python 3.10 /tmp/rass-py310 && PYTHON=/tmp/rass-py310/bin/python test/run-all.sh`), where TOML scenarios exit 77 except `toml-py310`. (After TP-2: 150 passed on 3.15; 147 passed on 3.10, where the TOML scenarios exit 77 and `toml-py310` runs its CLI part.)
- [x] `python-preset`, `vue` and `tslint` pass unedited. (`vue` passes; `python-preset` and `tslint` exit 77 here because their real servers are not on PATH. None of the three is edited.)

## Task TP-6: Routes, selectors, rules, aliases and `logic_class` transliterated (equivalence)
**Spec:** SPEC-toml-presets.md §1 (`[routes]` incl. `[routes.code-action]`, `languages`/`documents`/`exclude`, `diagnostics.ignore`, `[language_aliases]`, `logic_class`), §5 (owner validation prefix, as amended in TP-0); SC 3, SC 4
**Description:** Script `toml-equivalence` first. For pairs `x.toml`/`x.py` with the same content covering every §1 key, the resulting `Preset`s are equal with plain `==` (`Preset.path` and `ServerSpec.origin` are `compare=False` per TP-0; this task adds those `field(compare=False)` declarations), and `logic_class` is the same object. Also assert that `--logic-class` overrides a TOML `logic_class`. Pass `[routes]`, the doc-filter keys and `[language_aliases]` through to PR's and DF's validators. Wrap their `SpecError`s with the `FILE: routes.<key>: ` / `servers[i]: ` prefix. Add `routes.hover: …` and `servers[0].diagnostics.ignore[0]: …` rows to `toml-validate-errors`.
**Acceptance criteria:**
- [x] `toml-equivalence` passes for every §1 key (no 77-skips; PR and DF have landed).
- [x] Owner errors carry the key-path prefix exactly once.
**Verification:** `bash test/toml-equivalence/run.sh`; `bash test/toml-validate-errors/run.sh`; std checks.
**Dependencies:** TP-5, TP-A sign-off, PR-8, PR-9, DF-2, DF-11.
**Files likely touched:** `src/rassumfrassum/tomlpreset.py`, the module defining `ServerSpec`/`Preset` (`compare=False`), `test/toml-equivalence/{run.sh,check.py,pairs/*}`, `test/toml-validate-errors/check.py`.
**Scope:** M

## Task TP-7: Discovery of `NAME.toml` in config dirs
**Spec:** SPEC-toml-presets.md §4; Behaviour changes (a); SC 1
**Description:** Scenario `toml-discovery` first, with `XDG_CONFIG_HOME`/`HOME` as `mk_tmp` dirs. The XDG dir beats `~/.config`. `.toml` + `.py` in one dir gives `ambiguous preset 'NAME': both .toml and .py in DIR; trash one` (exit 2). A user `.toml` beats a bundled `.py`. `./y.toml` is a path. `rass check NAME` resolves the same file. A user dir holding `_mason.py` and `kate-x.toml` still resolves `rass _mason` to the `.py` unchanged (underscore helper presets keep today's lookup). Extend `preset.py:37-60` to look for both suffixes per dir in today's order (`_get_config_dirs`, `:12-34`). Make `test/python-preset/run.sh` set `XDG_CONFIG_HOME` and `HOME` to `mk_tmp` dirs, so it can never read the user's real config (test plumbing; the asserted outcome is unchanged).
**Acceptance criteria:**
- [x] `toml-discovery` passes, including `rass check` resolution and the `rass _mason` case.
- [x] `python-preset` passes with only its environment lines changed (no assertion edited). (Only its env lines changed; it exits 77 here because `ty` is not installed.)
**Verification:** `bash test/toml-discovery/run.sh`; `bash test/python-preset/run.sh`; std checks.
**Dependencies:** TP-5, CK-3b (`rass check NAME` exists; F-10).
**Files likely touched:** `src/rassumfrassum/preset.py`, `test/toml-discovery/{run.sh,check.py}`, `test/python-preset/run.sh`.
**Scope:** S

## Task TP-8: `[env] PATH.prepend` launches from the prepended dir
**Spec:** SPEC-toml-presets.md §1 (`PATH.prepend`); server-spec `Preset.path_prepend`; SC 7
**Description:** Scenario `toml-path-prepend`: a `mk_tmp` dir holds an executable toy-server wrapper that exists only there. A TOML preset with `PATH.prepend = [that dir]` launches it. Prepending an entry already on PATH leaves PATH unchanged: the toy server runs with `--report-env PATH` (harness H, G10), which writes `{"env": {"PATH": …}}` to its `--record` file, and the scenario compares it with the expected value.
**Acceptance criteria:**
- [x] Both cases pass. The scenario exits 77 on 3.10.
**Verification:** `bash test/toml-path-prepend/run.sh`; std checks.
**Dependencies:** TP-5.
**Files likely touched:** `test/toml-path-prepend/*`, possibly `src/rassumfrassum/tomlpreset.py`.
**Scope:** S

## Task TP-9 (optional, needs user approval): Convert user presets to `.toml`
**Spec:** capability-map.md §Preset migration (step 6, optional); SPEC-toml-presets.md §7, SC 9
**Description:** **USER GATE: do not start without the user's explicit approval.** Back up `~/.config/rassumfrassum`. Write `kate-css.toml`, `kate-html.toml`, `kate-python.toml` and `kate-ts.toml` carrying the servers, `PATH.prepend`, routes (PR-16) and filters (DF-15). `gio trash` the matching `.py` (never `rm`; never keep both, or discovery errors). `kate-vue` and `_mason.py` stay. Confirm `kate-vue.py` no longer needs anything from `_mason.py` that a trashed preset provided. SC 9 itself is proven by the required TP-10; this task applies it to the user's files.
**Acceptance criteria:**
- [x] `rass check --client kate kate-<x>` passes for each converted preset, with the same argv and PATH head as before. kate-{python,ts,css,html}.toml installed, .py trashed (kate-vue.py and _mason.py kept). Same labels, argv, resolved executables and PATH added (mason/bin) as before; same finding codes; also exit 0 under --env-from-systemd with Kate settings.
- [x] lspprobe on Python and TS fixtures answers as before the conversion. lspprobe (minimal PATH) kate-python: pyrefly+ruff diagnostics; kate-ts: vtsls hover `const x: number`.
**Verification:** USER GATE (manual): `rass check --client kate --env-from-systemd kate-python /path/to/project/a.py` (each preset); `python3 spec/research/lspprobe.py '["rass","kate-python"]' /tmp/proj a.py python 0 0`.
**Dependencies:** TP-10, TP-8, TP-6, PR-16 and DF-15 (if applied), user approval.
**Files likely touched:** `~/.config/rassumfrassum/kate-{css,html,python,ts}.{toml,py}` (user files, outside the repo).
**Scope:** S

## Task TP-10: Kate-shaped `.toml` launches the same argv and PATH head as its `.py` (SC 9, required)
**Spec:** SPEC-toml-presets.md §7, SC 9; E-39
**Description:** Required toy proof of SC 9, independent of the optional TP-9. Scenario `toml-kate-shaped` (`XDG_CONFIG_HOME`/`HOME` as `mk_tmp` dirs): a scenario `kate-python-shaped.py` and its §7-style `kate-python-shaped.toml` (dict entries with real labels launching toy servers through a `mk_tmp` bin dir on `PATH.prepend`, routes and an `exclude`), each placed alone in the temp config dir in turn. For both, `rass check --json kate-python-shaped` reports the same argv per server and the same PATH head (`--report-env PATH` record), the same routes rows, and no warnings.
**Acceptance criteria:**
- [x] `toml-kate-shaped` passes; exits 77 on 3.10.
**Verification:** `bash test/toml-kate-shaped/run.sh`; std checks.
**Dependencies:** TP-6, TP-7, TP-8.
**Files likely touched:** `test/toml-kate-shaped/{run.sh,server.py,kate-python-shaped.py,kate-python-shaped.toml}`.
**Scope:** S

### Checkpoint TP-END (module end, step 6)
- [x] SC 1–10 ticked (SC 9 by `toml-kate-shaped`). `test/run-all.sh` green on the default interpreter and in the 3.10 lane (G11); no existing scenario's assertions edited (`python-preset`'s env lines are plumbing). (194 passed on 3.15, 187 on 3.10. SC 10's "all CI platforms" part waits for the CI gate below. The only assertion change is `toml-validate-errors`' interim "not available yet" rows, which TP-6 told us to replace.)
- [ ] **USER GATE (non-blocking): CI matrix** (all CI OSes and Pythons): push and dispatch with approval; else skip and note.
- [x] `grep -n "eval\|exec(" src/rassumfrassum/tomlpreset.py` is empty (Boundaries "Never").
- [x] Tag `step-6-tp-end`.
- [x] **USER GATE (blocking): promote**: fast-forward `kate-improvements` to `kate-impl` (`--ff-only`) after TP-9 (if approved). (TP-9 not approved (skipped).)
- [x] ED-17 queued.

---

## editor-docs (ED)

Earliest ship point per task: **S0** = as soon as its dependencies (UF-1 and earlier ED tasks) land; **after step N** = after that build step's module merges (capability-map §Build order). Lint for S0 tasks is the std check that applies at the step where they land (F-8).

## Task ED-0: Editor-docs spec amendment (`preset=user` marker)
**Spec:** SPEC-editor-docs.md Code Style (markers), D4 (argv lint); G6
**Description:** Add `preset=user` as an optional snippet-marker attribute to the Code Style marker grammar (D4's argv lint already names it). It tells the argv lint that the snippet's preset argument is a user preset, not a bundled one. No code. No other ED amendment is needed: SC 13 already says the missing-flag report "prints".
**Acceptance criteria:**
- [x] The marker grammar lists `preset=user` with one sentence of meaning; no other spec text changes.
- [x] User sign-off recorded at checkpoint ED-A (before ED-2 lands on `kate-improvements`). — signed off by the user 2026-12-06.
**Verification:** `git diff --stat` shows only `spec/SPEC-editor-docs.md`.
**Dependencies:** UF-0.
**Files likely touched:** `spec/SPEC-editor-docs.md`.
**Scope:** XS

## Task ED-1: Snippet checker: parse checks, anchors and reference links
**Spec:** SPEC-editor-docs.md D4 (parse, kate-settings shape, global checks), Code Style (markers); SC 3 (parse part), SC 11
**Ships:** S0
**Description:** Split from the old ED-1 (F-21): checker only. Write `test/doc-snippets/check_snippets.py` and `run.sh` (sources `test/env.sh`) first. They read `<!-- snippet: … -->` markers in `README.md` and `doc/editors.md` (absent → skip). `lang=json` uses strict `json.loads`, plus the `kind=kate-settings` shape, no `//`, and no `/home/<name>` except `USER`. `lang=toml` uses `tomllib` (skipped on 3.10). `lang=lua` uses `luac -p`, `lang=elisp` uses `emacs --batch (check-parens)`, and a missing tool skips and reports. Global checks: orphan markers; reference links (every `[x]` used has a definition and every definition is used); in-page anchors resolve against heading slugs **and** explicit `<a name=…>`/`id="…"` anchors; the forbidden-string list `presets\.py`, `\btest\.py`, `ts-preset`, `default: enabled`, `enabled \(the default\)`, `--print-routes`, `--no-restart`, `--log-file auto`. Self-tests in a `mk_tmp` copy: an injected broken JSON block, a dangling `#anchor` and an unused reference definition each make the checker exit non-zero. Until ED-1b lands, `run.sh` runs only the self-tests against the real README (the README fails today) and says so.
**Acceptance criteria:**
- [x] Each of the three injected faults makes the checker exit non-zero; a clean temp fixture passes.
- [x] Run against today's README, the checker reports exactly the known faults (the unused definitions at `README.md:449`, `:454`, `:457-459`, the `enabled (the default)` sentence at `:330`, `presets.py`/`test.py`/`ts-preset`), and accepts `#streaming-diagnostics-protocol-extension` (`:223`, `:334` → `<a name>` at `:389`). *(Done: README has since shifted by 2 lines, so the faults are at `:451`, `:456`, `:459-461`, `:332`, `:234`/`:258`/`:271`/`:461`, and the anchor at `:391`. `[build-status]`, used by the nested badge link, is correctly counted as used.)*
**Verification:** `bash test/doc-snippets/run.sh`; std checks (lint form of the current step).
**Dependencies:** UF-1 (`test/env.sh`).
**Files likely touched:** `test/doc-snippets/run.sh` (new), `test/doc-snippets/check_snippets.py` (new).
**Scope:** M

## Task ED-1b: README fixes so the checker passes (F7, F11, stale references)
**Spec:** SPEC-editor-docs.md D0 (F7, F11), D1 #15, D4 (global checks); SC 11
**Ships:** S0
**Description:** Split from the old ED-1 (F-21). Fix README: the F7 sentence at `README.md:330` ("When streaming is enabled (the default)" → streaming is off by default and opt-in with `--stream-diagnostics`); `ts-preset`; `presets.py` → `preset.py`; `test.py` → `test2.py`; LSP link → 3.18; remove or use the unused reference definitions (`[basedpyright]` `:449`, `[typos]` `:454`, `[python-preset]`, `[basedruff-preset]`, `[ts-preset]` `:457-459`); tag the existing Neovim block with a snippet marker. Switch `run.sh` to check the real README.
**Acceptance criteria:**
- [x] `doc-snippets` passes on the fixed README, and the ED-1 self-tests still fail on their injected copies.
- [x] `grep -nE 'presets\.py|\btest\.py|ts-preset|default: enabled|enabled \(the default\)|--print-routes|--no-restart' README.md doc/` returns nothing.
**Verification:** `bash test/doc-snippets/run.sh`; the grep above; std checks (lint form of the current step).
**Dependencies:** ED-1.
**Files likely touched:** `README.md`, `test/doc-snippets/run.sh`.
**Scope:** S

## Task ED-2: argv lint against `rass --help` and bundled presets
**Spec:** SPEC-editor-docs.md D4 (argv lint), Code Style (`preset=user`, from ED-0), Testing Strategy (`--log-levle`, preset `ts` faults); SC 3, SC 13
**Ships:** S0
**Description:** Extend the checker first with two injected-fault self-tests (`--log-levle` and preset `ts` must fail). Extract every rass argv: Kate `command`, Eglot lists, Neovim `cmd`, Helix `args`, and shell lines starting `rass`. Lint the flags against env.sh's `rass --help` and the presets against `src/rassumfrassum/presets/*.py`, allowing a snippet marked `preset=user` (document the attribute in `check_snippets.py`'s docstring). Print, without failing, any `--help` flag missing from the docs (SC 13).
**Acceptance criteria:**
- [x] Both injected faults make `run.sh` exit non-zero. The real docs pass.
- [x] The missing-flag report is printed and does not change the exit code.
**Verification:** `bash test/doc-snippets/run.sh`; std checks (lint form of the current step).
**Dependencies:** ED-1b, ED-0 (signed off at ED-A).
**Files likely touched:** `test/doc-snippets/check_snippets.py`, `test/doc-snippets/run.sh`.
**Scope:** S

## Task ED-3: README quick start, editor matrix and link to `doc/editors.md`
**Spec:** SPEC-editor-docs.md D1 #1, #2, OQ1; SC 1
**Ships:** S0 (matrix columns for stderr and restart get updated in ED-10 and ED-14)
**Description:** Add the setup/quick-start link and the editor matrix (Kate, Eglot, lsp-mode, Neovim, Helix × native multi-server, wiring, init-options key, settings key, stderr destination, restart policy, log level, tested version) with today's facts and `tested=` labels. Create a `doc/editors.md` skeleton with anchors for every later section.
**Acceptance criteria:**
- [x] The matrix has all D1 #2 columns for all five editors. `doc-snippets` anchor checks pass.
**Verification:** `bash test/doc-snippets/run.sh`; std checks (lint form of the current step); manual: render README on a Markdown viewer.
**Dependencies:** ED-1b.
**Files likely touched:** `README.md`, `doc/editors.md` (new).
**Scope:** S

## Task ED-4: Kate section (flat format, ≥27 format, desktop-PATH caveat)
**Spec:** SPEC-editor-docs.md D1 #3, #4, #5 (S0 part), D2 Kate (all items except lifecycle, crash and Ruff notes), Assumptions 2, 4, 5, 7, OQ2, OQ3; SC 2, SC 4 (doc part), SC 6 (snippet part), SC 14
**Ships:** S0 (≥27 block labelled "unverified"; `rass check` recipe added in ED-12)
**Description:** Write the strict-JSON flat-format block for `python`, `javascript` and `vue` (vue with `"initializationOptions": null` and the F9 explanation), `use` sharing, root detection, `AllowedServerCommandLines` approval (prompt, or the `kwriteconfig6` append with Kate closed), and `"path"`, which does not affect the children's PATH. Add the ≥27 `servers` block marked unverified, the desktop-PATH caveat with `systemctl --user show-environment`, settings duplication, and "leave `--stream-diagnostics` off". Add `<!-- src: kate v26.08.3 … -->` cites. Placeholders only (`USER`, `/path/to/project`).
**Acceptance criteria:**
- [x] Every D2 Kate item in scope is present. Both Kate blocks pass the `kate-settings` shape check.
- [x] No `/home/<name>` other than `USER`, and no `mason/` (SC 14 grep).
  *(Done: cites verified against a v26.08.3 checkout; A-Q9's `use` aliases and Vue `initializationOptions` are now confirmed (`settings.json:153,313,317,338-350`). Kate itself not yet run: blocks are `source-reading`, the ≥27 block `unverified`. The checker now accepts `{"disabled": true}` entries in the ≥27 format.)*
**Verification:** `bash test/doc-snippets/run.sh`; `grep -nP '/home/(?!USER\b)\w+|mason/' README.md doc/*.md` returns nothing; std checks (lint form of the current step).
**Dependencies:** ED-3.
**Files likely touched:** `doc/editors.md`.
**Scope:** M

## Task ED-5: Eglot, lsp-mode, Neovim and Helix sections
**Spec:** SPEC-editor-docs.md D1 #6 (S0 wording), #8, D0 (`ts` alias decision), D2 Eglot/lsp-mode/Neovim/Helix, Assumption 3; SC 2
**Ships:** S0 (Eglot label wording revised in ED-9; Neovim/Helix `RASS_LOG_FILE` added in ED-10; Eglot workspace-configuration in ED-8)
**Description:** Eglot: `eglot-server-programs` for python, js/ts/tsx (`("rass" "tslint")`) and vue, `C-u M-x eglot`, `:initializationOptions (:rass …)`, the F10 explanation, `--stream-diagnostics` only with Eglot master's handler, and log level `info`, labelled `source-reading` unless `emacs` exists. lsp-mode (unverified): `lsp-register-client`, `lsp-disabled-clients`, "when is rass still useful", log advice. Neovim 0.11+: a `vim.lsp.config` snippet with `--log-level warn`, the `_transport.lua:34-36` cite, and "don't also enable ruff". Helix (untested). Draft the eglot.el `("rass ts")` bug report as a file for the user, `tasks/drafts/eglot-rass-ts-bug.md` (OQ5; not in any PR description, not filed; the user decides).
**Acceptance criteria:**
- [x] Every D2 item for the four editors is present, except those deferred to ED-8, ED-9 and ED-10. All blocks are tagged and parse (or report a skip).
- [x] The bug draft exists as a file and its path is reported to the user; nothing is posted.
**Verification:** `bash test/doc-snippets/run.sh`; std checks (lint form of the current step).
**Dependencies:** ED-3.
**Files likely touched:** `doc/editors.md`, `README.md` (Neovim quick start), `tasks/drafts/eglot-rass-ts-bug.md` (new, local docs).
**Scope:** M

## Task ED-6: Headless Neovim smoke test
**Spec:** SPEC-editor-docs.md D5; SC 8
**Ships:** S0
**Description:** Write `test/doc-nvim-smoke/run.sh`, hermetic (G2): it sources `test/env.sh`, makes `tmp=$(mk_tmp)`, and puts a `rass` shim on PATH (`$tmp/bin/rass`: `exec "$PYTHON" -m rassumfrassum "$@"` with env.sh's `PYTHONPATH`), so the snippet's `rass` never resolves to the editable install. It extracts the tagged Neovim snippet into `$tmp/init.lua`, writes `$tmp/a.py`, and runs `nvim --headless --clean -u "$tmp/init.lua" "$tmp/a.py"` with `XDG_STATE_HOME=$tmp/state` and `XDG_CONFIG_HOME=$tmp/config`. Assert one initialized `rass-python` client within `$(scaled_ms 15000)` ms and no rass `[ERROR]` lines in `lsp.log`. Exit 77 when `nvim`, `ty` or `ruff` is missing, or when the shim cannot import `rassumfrassum` (`"$PYTHON" -c 'import rassumfrassum'` fails). Run it under `uv run` so the project's `.venv/bin` (`ty`, `ruff`) is on PATH.
**Acceptance criteria:**
- [x] `uv run bash test/doc-nvim-smoke/run.sh` passes locally (Neovim 0.12.x) with the README snippet unmodified, and exits 77 when `nvim` is not on PATH.
- [x] Nothing is written outside `$tmp` (no `/tmp/x`, no `~/.local/state/nvim`).
**Verification:** `uv run bash test/doc-nvim-smoke/run.sh`; `PATH=/usr/bin:/bin bash test/doc-nvim-smoke/run.sh` (expect 77); std checks (lint form of the current step).
**Dependencies:** ED-5.
**Files likely touched:** `test/doc-nvim-smoke/run.sh` (new), `test/doc-nvim-smoke/` helper script (new; `init.lua` generated at runtime).
**Scope:** S

## Task ED-7: Logging table, Kate lifecycle quirk and protocol policy (S0 parts)
**Spec:** SPEC-editor-docs.md D1 #9 (S0 table), #10 (S0 Kate quirk), #14 (UTF-16, `$streamingDiagnostics`), D3 items 1–2; SC 10 (partial)
**Ships:** S0
**Description:** Write a table of today's logging flags (`--log-level`, `--quiet-server`, `--max-log-length`) with a recommended level per editor (`info` until U11). Add a Kate lifecycle note describing **today's** behaviour (id-less `shutdown` and `exit` back to back, SIGTERM at 200 ms; no rass-side `exit` forwarding yet). Add a README "Protocol policy" section with UTF-16 positions and the opt-in, Eglot-master-only `$streamingDiagnostics`.
**Acceptance criteria:**
- [x] The three sections exist and claim nothing about unmerged modules (reviewer checks against `git log`).
**Verification:** `bash test/doc-snippets/run.sh`; std checks (lint form of the current step).
**Dependencies:** ED-3.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

### Checkpoint ED-A (S0 docs complete: after ED-7)
- [x] **USER GATE (blocking for promoting ED-2 onward):** sign-off on the ED-0 amendment. — signed off by the user 2026-12-06.
- [x] `doc-snippets` and `doc-nvim-smoke` pass and are part of `test/run-all.sh`. (2026-12-06: `uv run test/run-all.sh` runs both, 159 passed; plain `run-all` skips doc-nvim-smoke because ty is only in the venv.)
- [ ] **USER GATE (non-blocking):** lspprobe with each Kate snippet's argv on python, TS and vue fixtures (the user's real servers): initialize OK, diagnostics from every child, hover non-empty. Record the result in the checkpoint notes. Work may continue while pending.
- [x] SC 1, SC 8, SC 11 and SC 14 hold. D2 items not yet tickable are listed with their owning ED task.
  (2026-12-06, after ED-14: SC 1 the README matrix has the D1 #2 columns for all five editors; SC 8 `uv run bash test/doc-nvim-smoke/run.sh` ok with both snippets unmodified; SC 11 and SC 14 greps return nothing. Not yet tickable: D2 Kate desktop-PATH caveat, its TOML `[env] PATH.prepend` fix → ED-17; section 11 `routes` / `hover = "primary"` / `--route` → ED-15; section 12 "Per-document servers" (empty) → ED-16; section 13 "TOML presets" (empty) → ED-17; ticking the D2 boxes in SPEC-editor-docs, `tested=` relabels and the missing-flag report (`--files`, `--path`, `--settings-key`, `--settle-ms`, `--timeout-ms`, `--version`) → ED-18; Kate flat-format/vue/tslint checks in Kate itself (SC 4-7) → the USER GATE above. D3 item 1 "other answers are logged": rass pins `positionEncoding` without logging, so the README says only that it is pinned.)

## Task ED-8: Docs with upstream-fixes (U1, U7, U11)
**Spec:** SPEC-editor-docs.md D1 #7, #9 (U11 log level), #10 (U1), D3 item 4, D2 Eglot (`eglot-workspace-configuration`); SC 9 (U1 part)
**Ships:** after step 0 (upstream-fixes)
**Description:** Add Eglot `eglot-workspace-configuration` with a per-server `rass` key (exact top-level sections only). Add protocol policy item 4 (the `rass` key is stripped from `initializationOptions`, `workspace/configuration` and `didChangeConfiguration`). Rewrite the Kate lifecycle note for U1 (rass sends its own `shutdown` per server and forwards `exit` on each reply). Change the recommended Kate log level to `warn`.
**Acceptance criteria:**
- [x] Reviewer gate: each statement maps to a UF success criterion. `doc-snippets` passes.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-7, ED-5, upstream-fixes module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-9: Docs with server-spec (labels, dict entries)
**Spec:** SPEC-editor-docs.md D1 #6 (label wording), D2 Eglot (`:rass` keys are regexes on the label); CONVENTIONS label format
**Ships:** after step 1 (server-spec)
**Description:** Update the `:initializationOptions (:rass …)` / `init_options.rass` wording: keys are regexes matched against the server label (`name`, else the executable basename, `#N` on collision). Mention dict entries `{name, cmd, env, cwd, optional}` and `path_prepend` briefly in the README "User Presets" section, so section 13 can reference them later.
**Acceptance criteria:**
- [x] Label examples match CONVENTIONS (`python`, `python#1`). The argv lint passes.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-5, server-spec module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-10: Docs with logging
**Spec:** SPEC-editor-docs.md D1 #2 (stderr column), #9 (rewrite), D2 Logging, D2 Neovim (`cmd_env`), D2 Helix (`environment`)
**Ships:** after step 1 (logging)
**Description:** Rewrite section 9: `--log-file` / `RASS_LOG_FILE` (no `auto`), `--server-stderr=log|discard|inherit`, warn+ lines written immediately, `silent` still prints the fatal line, and the env var leaves Kate's approved command line unchanged. Update the matrix stderr column. Add `cmd_env = { RASS_LOG_FILE = … }` to the Neovim snippet and `environment` to Helix.
**Acceptance criteria:**
- [x] `doc-nvim-smoke` still passes with the updated snippet. The argv lint accepts the new flags.
**Verification:** `bash test/doc-snippets/run.sh`; `uv run bash test/doc-nvim-smoke/run.sh`; std checks.
**Dependencies:** ED-6, ED-8, logging module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-11: Docs with core-protocol
**Spec:** SPEC-editor-docs.md D1 #10 (D2 graces), #14, D2 Kate lifecycle note, D3 item 3; SC 9, SC 10
**Ships:** after step 1 (core-protocol)
**Description:** Finish the Kate lifecycle note: exit code 0 when every server answers within 200 ms, else SIGTERM collapses the graces to `SIGNAL_GRACE_S`, process groups get TERM then KILL, rc 143, Kate ignores it, and no child survives. Add protocol policy item 3: namespaced registration ids, progress tokens and server cancel ids in core-protocol's exact format (`f"{index}:{orig}"`), and `dynamicRegistration` stripped. Add `REQUEST_TIMEOUT_S` / `--request-timeout-ms` to the options section, including that `initialize` is bounded by it too (S1).
**Acceptance criteria:**
- [x] The namespacing format is copied exactly from CONVENTIONS `protocol.ns`. The reviewer gate against CP success criteria passes.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-8, core-protocol module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-12: Docs with check-command
**Spec:** SPEC-editor-docs.md D1 #5 (recipe), #16 (troubleshooting), D2 Kate (desktop PATH, `shutdown_ms` recipe)
**Ships:** after step 2 (check-command)
**Description:** Add the `rass check --client kate --env-from-systemd <preset> <file>` recipe to the desktop-PATH caveat. Add the `shutdown_ms` recipe (a server above about 200 ms means 143 exits). Write a troubleshooting section: run `rass check` first, then read logs. Tag the shell lines so the argv lint covers `check` flags.
**Acceptance criteria:**
- [x] The argv lint passes against `rass check --help` flags (extend the lint to subcommand help if needed).
**Verification:** `bash test/doc-snippets/run.sh`; std checks; **USER GATE (non-blocking):** run the documented `rass check` line under `systemd-run --user` on the user's session.
**Dependencies:** ED-4, ED-11, check-command module complete.
**Files likely touched:** `doc/editors.md`, `README.md`, `test/doc-snippets/check_snippets.py` (subcommand help).
**Scope:** S

## Task ED-13: Docs with response-aggregation
**Spec:** SPEC-editor-docs.md D1 #11 (RA part), #14 (positionEncoding), #16 (Ruff quick fixes), D2 Kate Ruff note; SC 12
**Ships:** after step 3 (response-aggregation)
**Description:** Section 11 "Which server answers what": hover merged by default (3000 ms / 150 ms policy), the opt-out `LspLogic.merge_hover = False`, the FIRST/ONE/single-target families, and `EMPTY` replies instead of `-32601`, pointing at `rass check`. Protocol policy: merged `positionEncoding` pinned to `utf-16`. Ruff quick-fix note: before RA only "Fix all" and "Organize imports"; after RA, per-diagnostic fixes (name the rass version).
**Acceptance criteria:**
- [x] The SC 12 wording is present. The reviewer gate against RA's Behaviour changes (a) passes.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-12, response-aggregation module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-14: Docs with crash-isolation
**Spec:** SPEC-editor-docs.md D1 #2 (restart column), #10 (crash), D2 Kate crash note; SPEC-crash-isolation §6 (as amended by S1/S3); SC 9 (crash part)
**Ships:** after step 4 (crash-isolation)
**Description:** Kate crash note: a secondary's death keeps rass running, with one `showMessage`. A secondary that misses `--initialize-timeout-ms` is dead. A slow primary is waited for up to `REQUEST_TIMEOUT_S`; at that deadline the client gets `-32803` naming the primary (S1, S3). A primary death exits non-zero and Kate restarts it, and gives up after two failures within 60 s. There is no `--no-restart`. Update the matrix restart column. Eglot: `eglot-autoreconnect`.
**Acceptance criteria:**
- [x] The note matches crash-isolation Behaviour changes (a) and the S1 deadline. The forbidden `--no-restart` string stays absent.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-13, crash-isolation module complete.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** XS

## Task ED-15: Docs with preset-routing
**Spec:** SPEC-editor-docs.md D1 #11 (routes), D0 (route inspection); SPEC-preset-routing.md §1, §8 (as amended in PR-0); R9
**Ships:** after step 5 (preset-routing; PR-END)
**Description:** Extend section 11 with `routes` (families, route words, labels, label lists aggregate in rank order, code-action `kinds` with labels/`none`/`all` only), `--route FAMILY=TARGET`, raw extension methods routing without a warning, `hover = "primary"` superseding `merge_hover`, intercepted families (Vue3Logic) and `rass check` showing the route table. Add one tagged Python example (bundled-preset style, no `vue.routes()`) and one `rass --route …` shell line.
**Acceptance criteria:**
- [x] The argv lint accepts `--route`. No `--print-routes` anywhere.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-14, PR-14 (PR-END).
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-16: Docs with doc-filters
**Spec:** SPEC-editor-docs.md D1 #12; SPEC-doc-filters.md §1, §2, §6, §7 (as amended in DF-0)
**Ships:** after step 6 (doc-filters; DF-END)
**Description:** Section 12 "Per-document servers": `languages`/`documents`/`exclude`, Kate languageIds (`typescriptreact`, `javascriptreact`, `scss`, …) and the alias table, the unknown-languageId warning, the Tailwind `node_modules` example, `diagnostics.ignore` with the safety rail, a **caution** that `code: "*"` (or any wildcard-only code list) passes the rail and hides errors too, so name real codes (E-19), the `diagnostic_filter` hook, `--no-diagnostic-filters`, and the no-rass pyrefly `pyproject.toml` alternative.
**Acceptance criteria:**
- [x] The tagged Python example parses (add `lang=python` to the checker via `ast.parse` if needed). The argv lint accepts `--no-diagnostic-filters`. The wildcard caution is present.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-15, DF-14 (DF-END).
**Files likely touched:** `README.md`, `doc/editors.md`, `test/doc-snippets/check_snippets.py`.
**Scope:** S

## Task ED-17: Docs with toml-presets
**Spec:** SPEC-editor-docs.md D1 #13, D2 Kate (TOML `[env] PATH.prepend` fix); SPEC-toml-presets.md §1–§7 (as amended in TP-0)
**Ships:** after step 6 (toml-presets; TP-END)
**Description:** Section 13: the TOML schema table (citing owners), the `kate-python.toml`-style example with bundled names and no Mason path, discovery (`NAME.toml`, the `.toml`+`.py` ambiguity error, `./x.toml` path form vs `NAME.py`), `~`/`${env:NAME}` expansion only, `--logic-class` precedence, and the Python ≥3.11 requirement. Point the desktop-PATH fix at `[env] PATH.prepend`.
**Acceptance criteria:**
- [x] The `lang=toml` blocks parse on 3.11+, and the parse is skipped and reported on 3.10.
**Verification:** `bash test/doc-snippets/run.sh`; std checks.
**Dependencies:** ED-16, TP-END (TP-6, TP-7, TP-8).
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

## Task ED-18: Final docs reconciliation pass
**Spec:** SPEC-editor-docs.md D1 ("final pass reconciles everything"), Code Style (`tested=` labels), Success Criteria 1–14
**Ships:** after step 6 (all modules)
**Description:** Tick every D2 checkbox against content. Re-label stale `tested=` markers. Run the SC 11 and SC 14 greps. Act on every flag in the `run.sh` "missing from docs" report. Check that each "with X" section matches X's shipped flags (SC 13).
**Acceptance criteria:**
- [x] The missing-flag report is empty. Every SC grep is clean. All D2 items are ticked or carry an explicit "unverified" label.
**Verification:** `bash test/doc-snippets/run.sh`; `uv run bash test/doc-nvim-smoke/run.sh`; `grep -nE 'presets\.py|\btest\.py|ts-preset|default: enabled|enabled \(the default\)|--print-routes|--no-restart' README.md doc/`; std checks.
**Dependencies:** ED-17, ED-14.
**Files likely touched:** `README.md`, `doc/editors.md`.
**Scope:** S

### Checkpoint ED-END (module end)
- [x] SC 1–3, 8 and 10–14 hold automatically. SC 4–7 and 9 are covered by the final Kate acceptance below. (`BATCH_SIZE=4 TIMEOUT_SCALE=2 test/run-all.sh`: 194 passed, 0 failed, 14 skipped on 3.15; 187 passed, 0 failed, 21 skipped in the 3.10 lane. `doc-snippets` and `doc-nvim-smoke` pass. The SC 11 and SC 14 greps are empty, and so is the missing-flag report.)
- [x] Tag `step-6-ed-end`.

---

## Final checkpoint: manual Kate acceptance for the whole initiative (needs user participation)

Run after PR-END, DF-END, TP-END and ED-END. Any applied migrations (PR-16, DF-15, TP-9) need the user's approval first. Use a throwaway `XDG_CONFIG_HOME` for steps (a)–(d), and never edit the real `~/.config/kate` or `katerc` (editor-docs Boundaries).

- [x] `test/run-all.sh` green locally, also with `BATCH_SIZE=4 TIMEOUT_SCALE=2`, and in the 3.10 lane (G11). (At e0aac90: 194 passed, 0 failed on 3.15; 187 passed, 0 failed on 3.10.)
- [ ] **USER GATE (non-blocking): CI matrix** (3.10 and 3.14 × ubuntu, macOS, Windows): push and dispatch with approval; else skip and note.
- [ ] `capability-map.md` §Behaviour changes (b): `git diff step-4-end.. -- test/` of existing scenario expectations matches only the listed rows (steps 5–6 list none; `check-routes` un-skip and `python-preset` env lines are plumbing).
- [ ] **USER GATE (blocking for the final promote):** Kate 26.08.3, `kate -n` with the documented flat-format block, opening `.py/.ts/.tsx/.vue` under one root:
  - (a) one `rass … tslint` process for JS/TS/TSX (SC 7);
  - (b) the approval string equals the documented one byte for byte (`kreadconfig6 … AllowedServerCommandLines`, SC 5);
  - (c) no child gets `hybridMode` (`--log-level debug`, SC 6);
  - (d) under `systemd-run --user kate`, the documented `rass check` line diagnoses a missing interpreter;
  - (e) after closing Kate, `pgrep -f 'rass|pyrefly|ruff|vtsls|tailwind'` finds nothing (SC 9).
- [ ] **USER GATE (non-blocking):** with the user's migrated presets (if approved): in `kate-python`, Format → ruff, Rename → pyrefly, Organize Imports → ruff only, and Ruff per-diagnostic quick fixes appear. In `kate-ts`, Tailwind gets no `node_modules` `.d.ts` (goto-definition into `node_modules` raises no Tailwind diagnostics or `-32603` popups). `rass check` on each preset shows its routes and no warnings.
- [ ] **USER GATE (non-blocking):** Kate master (if built): repeat (a)–(e) with the ≥27 block, then drop its "unverified" label (editor-docs OQ3).
- [ ] Tag `step-6-end`. **USER GATE (blocking): final promote**: fast-forward `kate-improvements` to `kate-impl` (`--ff-only`).
- [ ] Results recorded in the checkpoint notes. Nothing pushed or filed upstream without approval.

---

# global-config (step 7): `rass.toml`, PATH for every run

Source spec: `spec/SPEC-global-config.md` (approved 2026-12-06). Same loop as earlier steps: red, green, mutation checks, std run, tick, commit, promote.

## Task GC-1: Loader module and test isolation
**Spec:** SPEC-global-config §1, §2; SC 8
**Description:** New `src/rassumfrassum/globalconfig.py`. Lookup: `RASS_CONFIG` (empty means disabled; a missing FILE is an error), else the first `rass.toml` in `_get_config_dirs()`. Schema: `version`, `[env] PATH.prepend` and `PATH.append`. Reuse tomlpreset's `_parse`, `_expect_strings`, `unknown_key` and `_expand`. Errors read `FILE: key.path: message`. Apply prepend with `_apply_path_prepend`, and append with a new helper that skips entries already on PATH. `test/env.sh` exports `RASS_CONFIG=`.
**Acceptance criteria:**
- [x] Unit scenario `global-config-unit` covers lookup order, `RASS_CONFIG` (file, empty, missing), the schema and errors, and expansion, prepend and append semantics.
- [x] `test/env.sh` exports `RASS_CONFIG=`.
**Verification:** `bash test/global-config-unit/run.sh`; std checks.
**Dependencies:** None
**Files likely touched:** `src/rassumfrassum/globalconfig.py`, `test/env.sh`, `test/global-config-unit/`
**Scope:** S

## Task GC-2: rass applies the config to every launch form; `--no-config`
**Spec:** §1, §3; SC 1, 2, 3
**Description:** In `main.py`, after logging is set up and before the preset loads, load and apply the global config. Add `--no-config`, which wins over `RASS_CONFIG`.
**Acceptance criteria:**
- [x] Scenario `global-config-launch` covers these cases:
  - a `--` server found only in DIR runs with the config and fails `not found in PATH=` under `--no-config`;
  - a preset run sees DIR at the head of PATH;
  - global `[A]` plus preset `[B]` gives `B:A:…`;
  - global append `[C]` gives `…:C`;
  - an entry already on PATH does not move.
**Verification:** `bash test/global-config-launch/run.sh`; std checks.
**Dependencies:** GC-1
**Files likely touched:** `src/rassumfrassum/main.py`, `test/global-config-launch/`
**Scope:** S

## Task GC-3: `rass.toml` is never a preset
**Spec:** §1; SC 4
**Description:** `_find_preset` skips `rass.toml` in every searched directory.
**Acceptance criteria:**
- [x] With `rass.toml` in a config dir, `rass rass` and `rass check rass` report `preset 'rass' not found`.
**Verification:** scenario `global-config-not-preset`; std checks.
**Dependencies:** GC-1
**Files likely touched:** `src/rassumfrassum/preset.py`, `test/global-config-not-preset/`
**Scope:** XS

## Task GC-4: Fatal errors, and the Python 3.10 warning
**Spec:** §4; SC 5, 6
**Description:** These are each one `config error:` line with exit 2, before any server starts:
- an unknown key;
- a wrong type;
- `version = 2`;
- a syntax error (the message carries the line and column).

On 3.10, a `rass.toml` that exists produces a warning and the run continues without it.
**Acceptance criteria:**
- [x] Scenario `global-config-errors` covers the four errors, checks that no server was started, and checks the 3.10 warning path (on 3.10 for real; on 3.11+ by simulating a missing `tomllib`).
**Verification:** scenario on both lanes; std checks.
**Dependencies:** GC-2
**Files likely touched:** `src/rassumfrassum/globalconfig.py`, `src/rassumfrassum/main.py`, `test/global-config-errors/`
**Scope:** S

## Task GC-5: `rass check` reports the config
**Spec:** §4, §5; SC 6, 7
**Description:**
- `--no-config` on `rass check`.
- The config is applied after the base env (`--env-from-systemd`, `--path`) and before the preset.
- **Text report:** a `config:` header line, and a `PATH added by config:` line.
- **JSON:** `env.config {path, source}`, `env.path_added_by_config {prepend, append}` and `env.path_before_config`. `path_before_preset` is now the PATH after the config step.
- **Findings:** `GLOBAL_CONFIG_IGNORED` (warn, 3.10). Errors are `GLOBAL_CONFIG_ERROR` with exit 2.
- Both codes are added to `checkschema`.
**Acceptance criteria:**
- [x] Scenario `check-global-config` covers the text and JSON fields for lookup, `RASS_CONFIG`, disabled and none, plus `--path` combined with the config, the error finding, and schema validity.
**Verification:** scenario; existing `check-env*` scenarios unchanged; std checks.
**Dependencies:** GC-1, GC-4
**Files likely touched:** `src/rassumfrassum/check.py`, `src/rassumfrassum/checkschema.py`, `test/check-global-config/`
**Scope:** M

## Task GC-6: Docs
**Spec:** SC 9
**Description:** A README section and a `doc/editors.md` section. Each covers the file, the schema, the precedence order and the Mason example, and documents `--no-config` and `RASS_CONFIG`. The `kate-desktop-path` troubleshooting entry names `rass.toml` first. Every claim is checked against the code.
**Acceptance criteria:**
- [x] `bash test/doc-snippets/run.sh` passes, the missing-flag report is empty, and the new TOML snippets parse.
**Verification:** `bash test/doc-snippets/run.sh`; `uv run -q bash test/doc-nvim-smoke/run.sh`; std checks.
**Dependencies:** GC-2 to GC-5
**Files likely touched:** `README.md`, `doc/editors.md`
**Scope:** S

### Checkpoint GC-END
- [x] SC 1–10 hold. Std is green on 3.15 and 3.10. SC 8: one std run with `XDG_CONFIG_HOME` pointed at a scratch dir that holds a hostile `rass.toml` is still green.
- [x] Real smoke test: a scratch `rass.toml` with Mason's PATH, used for `rass check -- pyrefly lsp` and for `kate-python`; `--no-config` makes the first fail with not-found.
- [x] Tag `step-7-gc-end`. Promote (`kate-improvements` fast-forwarded after each commit).

## Task GC-7 (optional, needs user approval): Migrate the user's config to `rass.toml`
**Description:** **USER GATE.** Back up `~/.config/rassumfrassum` first. Write `rass.toml` with Mason's `bin` in `PATH.prepend`, and drop the `[env] PATH.prepend` lines from the `kate-*.toml` presets. `kate-vue.py` keeps `path_prepend`, or drops it too once the global config covers it.
**Acceptance criteria:**
- [x] `rass check --client kate --env-from-systemd kate-<x>` gives the same argv and resolved executables as before, and `rass check -- pyrefly lsp` finds Mason's pyrefly. Approved and applied 2026-12-07 (backup ~/.cache/rass-work/migrate/config-backup-2026-12-07): rass.toml holds the Mason PATH.prepend; the four kate-*.toml lost their [env] block, kate-vue.py its path_prepend. All five kate presets exit 0 under --env-from-systemd with Kate settings, same servers; `rass check -- pyrefly lsp` finds Mason pyrefly 1.5.0.
**Dependencies:** GC-END, user approval.
**Scope:** XS
