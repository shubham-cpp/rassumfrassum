# Review F: executability, ordering and test design

Scope: `tasks/plan.md` (145 lines) and `tasks/todo.md` (3361 lines, 198 task headings, read in full), checked against `src/rassumfrassum/{test2.py,rassum.py,frassum.py,main.py}`, `test/yoyo.py`, `test/run-all.sh`, the existing scenarios, `.github/workflows/test.yml`, `pyproject.toml` and the specs under `spec/`.

What I ran (read-only): `.venv/bin/ruff check src test --statistics --no-cache`, `.venv/bin/ruff format --check src test`, `.venv/bin/basedpyright src`, five existing scenarios through their `run.sh`, and `python -m rassumfrassum` with the PATH interpreter. I did not run `test/run-all.sh` (it still uses `rm -rf` until UF-1) and I did not run anything under `uv run` (it can re-sync `.venv`).

## Summary verdict

**Not executable as written past part 01. Fixable without redesign.**

The task decomposition is careful, and most tasks have a real red phase. The problems are in the plumbing around the tasks:

- From part 02 onwards the per-task verification demands raw `ruff`/`basedpyright` cleanliness, which the repo does not have and which UF-2 deliberately does not create (F-1).
- New scenarios that start rass directly cannot import the package on this machine or on CI (F-2).
- The harness cannot tell "rass exited 1 as expected" from "the test client failed", and several planned tests depend on exactly that exit code (F-3).
- Several ordering and parallelism claims contradict the tasks' own Dependencies lines (F-5, F-7, F-8, F-10).
- The largest unlisted risk: the user's live `rass` is an editable install of this working tree, so every intermediate commit is deployed to the running editor (F-9).

Counts: 1 blocker, 11 major, 11 minor, 3 nit.

---

## Blocker

### F-1 (blocker): verification commands in parts 02–04 cannot pass

**Location:** `tasks/todo.md:947` (part 02 "std"), `:2570-2571` (part 04 default verification), 116 lines containing the literal `uv run ruff check src test`, checkpoints at `:1070, 1126, 1325, 1553, 1656, 1767` ("ruff and basedpyright clean") and `:1986, 2045, 2193, 2242, 2287, 2559` ("ruff + basedpyright clean"); `:1234` (CP checkpoint C).

**Problem:** Part 01 defines the lint check correctly as the ratchet (`todo.md:21-28`, `plan.md:53-60`). Parts 02–04 redefine the standard block as the raw commands and require them clean at every task and checkpoint. UF-2 only freezes the counts; no task brings them to zero. An implementer who follows the text literally is red on the first CP task and at every later one.

**Evidence (measured at HEAD `e503f74`):**

| Command | Result |
|---|---|
| `ruff check src test` | 91 errors |
| `ruff format --check src test` | 55 files would be reformatted, 22 already formatted |
| `basedpyright src` | 14 errors |

These match the baseline numbers the plan itself quotes for UF-2.

A second impossible check: checkpoint C requires `grep -rn "_exit" src/` to be empty (`todo.md:1234`). `src/rassumfrassum/test2.py:226` has `os._exit(0)` and UF-4 adds `--crash-on` with `os._exit(3)` (`todo.md:60`). LG-3 already states the correct form (`todo.md:807`, `:926`: only harness code in `test2.py`).

**Suggested fix:** Replace the raw commands with `bash test/lint-ratchet.sh` in the part 02 and part 04 headers and in every task line, and reword the twelve checkpoints to "ratchet green". Change `todo.md:1234` to the LG form: `grep -n 'os._exit' src/rassumfrassum/*.py | grep -v test2.py` is empty.

---

## Major

### F-2 (major): scenarios that start rass or import the package outside yoyo need `PYTHONPATH=src`

**Location:** UF-14(a) (`todo.md:331-347`, `python -m rassumfrassum --log-level warn -- does-not-exist-lsp </dev/null`), UF-4 `check.py` importing `test2`, SS-1/SS-3/SS-6 pure `check.py` scripts, SS-2, SS-10, SS-11, LG-1/LG-2/LG-3 drivers, every `check-*` scenario (CK-3 onwards), PR-4 (`rass ./bad-N.py`), TP-5 (`rass ./p.toml`), the TP and DF unit scripts.

**Problem:** Only `test/yoyo.py:105-110` puts `<repo>/src` on `PYTHONPATH`. Every scenario that runs `python -m rassumfrassum …`, `rass …`, or a pure-Python check directly has no way to find the package. The plan mentions this once, for the ED argv lint (`todo.md:2639`), and nowhere else.

**Evidence:**
- `python` on PATH here is CPython 3.15.2 and `python -c "import rassumfrassum"` raises `ModuleNotFoundError`.
- `.github/workflows/test.yml` never installs the package; it only runs `BATCH_SIZE=4 test/run-all.sh`.
- A scenario written as `rass …` resolves locally to `~/.local/bin/rass` (the user's editable install, see F-9) and to nothing on CI.

**Suggested fix:** Add to UF-4 or UF-5 a shared `test/env.sh` that exports `PYTHONPATH="$repo/src"` and defines `rass() { "${PYTHON:-python}" -m rassumfrassum "$@"; }`. State in the std checks that every new `run.sh` sources it and never calls a bare `rass`.

### F-3 (major): through yoyo, an expected non-zero rass rc is indistinguishable from a failed client

**Location:** `test/yoyo.py:78-80`; UF-14(b); UF-16 no-shutdown mode (`todo.md:376`, "rass rc is 0, 0 and 1"); CP-2 (`todo.md:1018-1034`); CI-6; CI-18 `crash-primary-exits`; existing `test/server-crash/run.sh`.

**Problem:** yoyo returns `rrc or crc`. A client that dies on an `AssertionError` or calls `sys.exit(1)` yields rc 1, which is exactly what these scenarios accept as a pass. Such a test cannot fail on a broken assertion. `test/server-crash/client.py` already does `sys.exit(1)` on an unexpected message, so the existing scenario has this hole today and the plan builds five more on it.

**Evidence:** `test/yoyo.py:78` prints `[yoyo.py] client rc={crc} rass rc={rrc}` to stderr and `:80` returns `rrc or crc`.

**Suggested fix:** In harness H, give yoyo an `--expect-rass-rc N` option (exit 0 only when client rc is 0 and rass rc is N), or have `run.sh` parse the line at `yoyo.py:78`. Convert `server-crash` in the same task.

### F-4 (major): server labels `s1`/`s2` are asserted where the servers are launched from the command line

**Location:** CP-2 (`todo.md:1028`, "stderr contains `s2`"), CP-15 (`[s1]` prefix), CK-3 (`todo.md:1504`, "labels `s1` and `s2`"), CI-2 (`todo.md:2331`, "Warning naming `s2`"), CI-7, CI-8, CI-12, CI-21.

**Problem:** After server-spec, a CLI server's label is the basename of its executable with `#N` for duplicates, so two toy servers are `python` and `python#1`. The specs say messages name servers by `Server.label` (`spec/SPEC-crash-isolation.md:142`). The plan resolves this for two places only: UF-14 (a `./s1` wrapper, UF ambiguity 4) and the logging scenarios (preset dict entries, LG ambiguity 1). Everything else inherits the conflict from the specs: `spec/SPEC-check-command.md:41` launches `-- python server.py --name s1 -- ruff server` while `:228` expects labels `s1`, `s2`. The existing `test/server-crash/run.sh` launches CLI servers, so CI-2's new assertion also needs its launch line changed, which the task does not list.

**Suggested fix:** Decide one convention in harness H, for example a shared toy preset whose dict entries carry `name`, and use it in every scenario that asserts a label. Shebang wrappers do not work on Windows; scenarios that use them need `exit 77` there.

### F-5 (major): CP-5 needs state that CP-6 creates; `cancel-request` goes red in between

**Location:** CP-5 (`todo.md:1074-1088`), CP-6 (`todo.md:1089-1108`).

**Problem:** CP-5 forwards a client cancel through `cancel_stragglers(agg)`, which reads `agg.outstanding`, and claims `cancel-request` and `cancel-replies-once` stay unchanged. CP-6 is the task that says "at dispatch, create the per-request state with `outstanding` = targets". At CP-5 no such state exists when the cancel arrives early.

**Evidence:**
- `src/rassumfrassum/rassum.py:349-368`: `AggregationState` is created only when the first response arrives.
- `rassum.py:678-681`: the single-target path never creates one.
- `rassum.py:487-500`: today's cancel forwards to all `target_procs` from the inflight table, with no aggregation needed.
- `test/cancel-request/client.py`: the cancel is sent after 0.1 s; both servers delay 2 s. No server has answered, so no aggregation exists, yet the test expects two `$/yeahGotIt` (`client.py:39`, `:46`).

Implemented as written, CP-5 forwards zero cancels in that scenario, or the implementer has to invent a fallback the task does not describe.

**Suggested fix:** Move "per-request state at dispatch" out of CP-6 into CP-5 or a small task before it. Otherwise say in CP-5 that the inflight-targets path stays for requests with no aggregation.

### F-6 (major): `hung-server-fatal` (CP-2) can deadlock the client through yoyo

**Location:** CP-2 (`todo.md:1018-1034`); same class in CI-6.

**Problem:** The plan's only concern is wall time for 17 MiB (`todo.md:1031`). The real hazard is after rass exits at the 16 MiB threshold. yoyo's client→rass relay hits a write error, logs it, and returns, which stops it reading the client's stdout (`test/yoyo.py:21-39`). A client still writing the remaining megabyte with `drain()` then blocks on a full pipe, and `await client.wait()` (`yoyo.py:72`) never returns. The scenario ends as a 30 s run-all timeout (rc 124), not as rc 1. I reached this by reading the code; I did not run it.

**Suggested fix:** Specify in CP-2 that the client writes from a background task and the main flow waits for EOF, or make yoyo keep draining the client after a write error, or add a test-only override for `HUNG_QUEUE_BYTES` so the payload is small.

### F-7 (major): CK-19 and PR-14 implement the same thing in an impossible order; CK-20 and RA-17 are one commit listed twice

**Location:** CK-18 (`todo.md:1804-1816`), CK-19 (`:1827-1841`), PR-14 (`:2808-2817`), CK-20 (`:1844-1855`), RA-17 (`:2103-2111`), `plan.md:36-48`.

**Problem:**
- PR-14 feeds `RouteTable.rows()` into check's routes section and verifies with `bash test/<check-command routes scenario>/run.sh` (`todo.md:2814`). That scenario is `check-routes`, which CK-18 creates as an `exit 77` placeholder and only CK-19 un-skips. CK-19 depends on "preset-routing done", which includes PR-14. So PR-14's verification always skips, and it is unclear which task writes the rows. The two tasks also describe different row sources for the same JSON key.
- CK-19 has no slot in PR-END or in the final checkpoint, so nothing forces it to happen.
- CK-20 and RA-17 describe the same change (`check-hover-sample` case 2). The real task count is 197, and the phases table lists the pair under both modules.

**Suggested fix:** Fold CK-19 into PR-14 (one task, depends on PR-8 and CK-18, un-skips `check-routes`). Delete RA-17 or CK-20 and keep one. Replace the placeholder scenario name at `todo.md:2814` with `check-routes`.

### F-8 (major): parallelism claims contradict the tasks' own dependencies and file sets

**Location:** `plan.md:65-66`; `todo.md:510`, `:2592`, `:2612`; CI module notes; ED-1 (`todo.md:3135-3145`).

| Claim | Contradiction |
|---|---|
| "SS-1 and SS-6 can run now" (`plan.md:65`) | SS-1 declares "Dependencies: UF checkpoint (end of module)" (`todo.md:510`) and moves `supported`, which UF-9 adds. SS-6 depends on SS-1 and edits `main.py` and `util.py`, which half of UF edits. |
| "tier-1 fixes UF-6…UF-15 once harness H exists" (`plan.md:65`) | The UF notes keep tier-1 independent of H on purpose (upstream-shaped), and the tier-1 tasks declare "Dependencies: none". One of the two statements is wrong. |
| "PR-1, PR-2 and PR-9 … in parallel with each other" (`todo.md:2592`) | PR-2 and PR-9 both declare a dependency on PR-1, and all three edit `routing.py` and `test/routing-helpers/`. PR-1 itself says "RA module complete" while the note says it needs "only RA's `METHODS`". |
| "DF-1, DF-2 and DF-11 are pure and parallel" (`todo.md:2612`) | DF-2 depends on DF-1 and DF-11 on DF-2, in the same two files. |
| CI-4…CI-7 "independent" | Each adds a toy flag to `test2.py` (`--exit-after`, `--close-stdin-on`, `--bad-frame-on`); the notes admit "rebase". |
| "ED-1…ED-7 can run now" (`plan.md:65`), ED-1 "Dependencies: none" | ED-1's verification runs `test/run-all.sh`, which uses `rm -rf` until UF-1 and is therefore forbidden by std check 1, and raw `ruff`, which is red (F-1). |

A smaller point in the same area: UF-9 and UF-14 both append a function to `util.py`, and the "disjoint hunks" list in the UF notes omits it. I checked the other tier-1 hunks (`main.py:151-161`, `rassum.py:712-719`) and they are far enough apart for a three-way merge.

**Suggested fix:** Rewrite `plan.md:62-72` from the Dependencies lines. State "sequential, same file" for PR-1→2→9 and DF-1→2→11. Make ED-1 depend on UF-1 and UF-2. Pick one statement for tier-1 versus H.

### F-9 (major, missing risk): the user's live `rass` is an editable install of this working tree

**Location:** `plan.md:125-136` (risk table, no entry); `spec/CONVENTIONS.md:21`; optional migration tasks UF-20, SS-12, RA-33, PR-16, DF-15, TP-9.

**Problem:** `~/.local/bin/rass` is a uv tool install whose `.pth` points at this repo's `src`. Every commit, every half-finished edit and every branch switch in this directory is immediately what the user's editor runs. Several tasks change the preset contract (UF-15 logic-class loading, SS-3 `Server`, SS-6 removal of `load_preset`/`PresetResult`, RA hover merging). The matching migrations of the user's presets are marked optional and scheduled at module ends, so between the breaking commit and the migration the live LSP setup is broken. With 198 commits this window opens many times.

**Suggested fix:** Add a risk row and a step-0 decision: do the work in a separate git worktree, or re-install the user's `rass` as a non-editable snapshot and promote it at checkpoints. If neither, schedule each migration task directly after the commit that breaks the presets and make it a required user gate.

### F-10 (major): TP-7 uses `rass check` but depends only on TP-5, and the plan schedules it before check-command exists

**Location:** TP-7 (`todo.md:3092-3101`, acceptance at `:3096`), `plan.md:66`.

**Problem:** `toml-discovery` asserts that `rass check NAME` resolves the same file. The `check` subcommand arrives in step 2 (CK). TP-7 declares only TP-5, and `plan.md:66` lists TP-7 among the tasks that can start right after step 1.

**Suggested fix:** Add CK-3 (or the CK task that resolves presets) to TP-7's dependencies and remove TP-7 from the "after step 1" list, or move the `rass check` assertion to a later task.

### F-11 (major): the CI and Python 3.10 gates cannot be reached by the steps given

**Location:** PR-END (`todo.md:2840-2843`), DF and TP end checkpoints, final checkpoint (`todo.md:3346-3360`), CI-23; `todo.md:710-712`, `:1365`, `:2045`, `:2242`; `.github/workflows/test.yml`; `pyproject.toml`.

**Problem:**
- The workflow triggers on push or PR to `master` and on `workflow_dispatch`. The work is on `kate-improvements` and no task pushes. Checkpoints that require "CI matrix green incl. macOS and Windows" have no described way to become true. Pushing is outside what an agent may do unasked.
- Windows and macOS behaviour (LG-7, CP-10's Windows branch, every `exit 77` path) is therefore unverified until the very end.
- Local 3.10: `uv run --python 3.10 bash test/…` may rebuild `.venv` for 3.10, and the scenarios then call a bare `python`, which is the PATH interpreter (3.15.2 here), not 3.10. The command does not test what it claims. A 3.10 interpreter is available (`uv python list` shows `cpython-3.10.22`), so this is fixable.
- Static checks cannot stand in: `pyproject.toml` sets basedpyright `pythonVersion = "3.13"` and ruff `target-version = "py313"`, so 3.10-only breakage (`tomllib`, `process_group=`) is invisible to them.

**Suggested fix:** Add a harness task: `run.sh` and yoyo honour a `PYTHON` variable; document one 3.10 lane command that uses a dedicated venv outside `.venv`. Add an explicit user gate ("push the branch and dispatch the workflow") at the UF, CP and final checkpoints and say what happens if the user declines.

### F-12 (major): spec and task files are untracked, so "one task = one commit" does not work for tasks that edit them

**Location:** PR-3, PR-9 (`todo.md:2749-2758`), PR-13, DF-2, ED-2, CP-8, CK-10, RA-12; PR-END (`todo.md:2842`).

**Problem:** `git status` shows `spec/`, `tasks/`, `.agents/`, `.claude/`, `.hermes/` and `skills-lock.json` as untracked. Tasks that amend a spec file as part of their commit cannot commit that part. A careless `git add -A` would pull agent directories into commits, including the tier-1 commits that are meant to be upstream-shaped. Separately, PR-END runs `git diff --stat <step-4 tag>..` and no task creates tags.

**Suggested fix:** Decide in step 0 whether `spec/` and `tasks/` are committed on the fork (and add the agent directories to `.git/info/exclude`). Require `git add <listed files>` in the std checks. Add "tag `step-N`" to each module-end checkpoint or change PR-END to name a commit.

---

## Minor

### F-13 (minor): product timers are not scaled, test waits are

**Location:** UF-16 (record ends with `{"exit":0}`), UF-18 ("old timer deadline plus margin"), CP-6/CP-7 (`--request-timeout-ms 300`), CP-13 (`todo.md:1225`, "SIGTERMs rass 200 ms later"), RA-15 (sleeps of 100/600/1500 ms against `HOVER_GRACE_MS` 150); `spec/CONVENTIONS.md:167-175`.

**Problem:** `TIMEOUT_SCALE` stretches only the test side. `EXIT_GRACE_S` 1.0, `TERM_GRACE_S` 0.5, `SIGNAL_GRACE_S` 0.05 and `HOVER_GRACE_MS` 150 are fixed. On a loaded Windows or macOS runner with `BATCH_SIZE=4`, a toy server that takes more than 1 s to exit is killed and its record lacks the last line; a 100 ms sleep lands on the wrong side of a 150 ms grace.

**Suggested fix:** Keep at least a 3× gap between a test sleep and the product timer it is compared with, or give tests an environment override for the constants and say so in harness H.

### F-14 (minor): tests that cannot fail, or have no red phase

**Location and problem:**
- CP-13 accepts "rc is 0 or 143" (`todo.md:1225`). The outcome depends on a 200 ms race, so the rc assertion checks nothing. Split into two deterministic runs.
- RA-5, CI-22, PR-5, PR-12, DF-6, DF-7, DF-10 are scenario-only ("no code expected"). They are regression pins, not red/green tasks; label them so, or merge each into the task whose behaviour it pins.
- UF-6 has no test.
- TP-2 (`todo.md:3036-3044`): `sys.modules['tomllib'] = None` works in-process, but "the CLI form exits 2" runs a subprocess, where the trick has no effect on 3.11+. That criterion is testable only on a real 3.10 (see F-11).
- TP-1 asserts exact `tomllib` error messages; these differ between 3.11 and 3.15. Assert on rass's own prefix and the file name instead.

### F-15 (minor): red phases that are hangs have no timeout in the listed command

**Location:** UF-3, UF-10, UF-12, UF-13, UF-17, CP-1.

**Problem:** "Fails before this task" means "hangs". The verification is `bash test/<x>/run.sh`, which has no timeout of its own; only `run-all.sh` adds 30 s × `TIMEOUT_SCALE`. An agent confirming the red phase waits forever.

**Suggested fix:** Write the red-phase command as `timeout 30 bash test/<x>/run.sh` (expect 124), or give each client a scaled overall bound.

### F-16 (minor): UF-3's inbox changes behaviour for two kinds of existing caller

**Location:** UF-3 (`todo.md:136-152`, claim at `:147`); `src/rassumfrassum/test2.py:72-149`, `:230-240`.

**Problem:** The claim "existing callers are unaffected" holds for the five toy scenarios that use `read_message` or `assert_no_message_pending` (`cancel-request`, `drop-tardy-response`, `duplicate-response`, `neighbour-diagnostics`, `out-of-order-diagnostics`): I ran them, all rc 0, zero "Skipping" lines. It is not shown for the real-server clients: `test/tsbiome/client.py:97` and `test/vue/client.py:28` loop on `read_message` after skip-style reads, so messages that used to be dropped would be replayed. Those servers are not installed here, so the scenarios exit 77 locally and nobody would notice. Also, `assert_no_message_pending` changes meaning to "nothing was ever skipped", which later scenarios will trip over.

**Suggested fix:** Add `drain_inbox()` and document that `assert_no_message_pending` checks the wire only, or audit the two real-server clients in UF-3 and say what was done.

### F-17 (minor): harness H is not "complete" at UF-5, and helpers are re-invented

**Location:** UF-5 checkpoint (`todo.md:199`); CP-24 (`todo.md:1428`, `send_frame`); CI-4, CI-5, CI-7 (`todo.md:2344-2377`); DF-3, DF-12 (`todo.md:2981`), DF-13; TP-8 (`todo.md:3103`); SS-11, LG-2/LG-3, CP-11.

**Problem:**
- Seven later tasks add to `test2.py`, some conditionally ("if missing", "if the harness lacks it"), so the implementer cannot know the file set in advance.
- The check `grep -c "add_argument('--" … gives 8` breaks on the first of them and on any quote-style change by the formatter.
- Three different ways to learn rass's pid: SS-11's `driver.py`, the LG drivers, and CP-11's `processId` from a record. CP-12 lists `--spawn-grandchild --pid-file` for s1 but needs `--record` on some server to read `processId`.
- TP-8 wants the server's `PATH` "via `--record`"; `--record` logs messages, not the environment.
- `LspLogic.stats()` appears ad hoc in DF-5 and DF-12.

**Suggested fix:** List all planned toy flags and helpers in one table in the UF notes with the task that adds each; drop the grep count; settle on one rass-pid helper in harness H.

### F-18 (minor): RA-14 underestimates the `hoverProvider` audit

**Location:** RA-14 (`todo.md:2070-2080`); `spec/SPEC-response-aggregation.md:321`.

**Problem:** The spec lists ten earlier-module scenarios that stay green only if their toy servers advertise `hoverProvider`. RA-14 says "split into a separate XS commit if more than two". The toy server's default capabilities are `{}` (`test2.py:379-380`) while its default hover handler answers (`:389-395`), so every earlier scenario that uses hover with defaults is affected.

**Suggested fix:** Require `hoverProvider: True` at creation in the tasks that write those scenarios (UF-3, UF-15, SS-10, CP-1, CP-4, CP-14, CP-19, CP-22 and the others in the spec list), or make the toy default advertise it in UF-4. Then RA-14 has nothing to audit.

### F-19 (minor): ED-6 as written is not hermetic and will usually skip

**Location:** ED-6 (`todo.md:3193-3202`).

**Problem:** It opens the hard-coded `/tmp/x/a.py`, which is not a temp dir and collides under `BATCH_SIZE=4`. It needs `rass` on PATH: absent on CI (the skip list names only `nvim`, `ty`, `ruff`), and locally it is the editable install. `ty` and `ruff` are in `.venv/bin` only, so on this machine the scenario exits 77 unless run under `uv run`, which contradicts "passes locally".

**Suggested fix:** Use `mktemp -d`, put a `rass` shim (from F-2) on PATH inside the scenario, add `rass` to the skip conditions, and state the exact command that makes it run rather than skip.

### F-20 (minor): manual checks that an agent cannot perform are mixed into verification

**Location:** UF-16 verification, UF checkpoint, CP checkpoints A and C (`todo.md:1235`), RA, PR, DF, ED checkpoints, final checkpoint; CP-3 ("task dump on SIGQUIT-free exit"); CP-10 and CP-12 manual `pgrep` lines.

**Problem:** Kate GUI steps and `lspprobe` runs against the user's presets need the user, real servers and the user's config directory. They are written as ordinary checkbox items, so an agent either skips them silently or blocks. CP-3's manual line is not a runnable procedure.

**Suggested fix:** Mark each as "USER GATE" with the exact steps, and say whether work may continue while it is pending.

### F-21 (minor): sizing

**Too large for one commit (split):** CI-2 (new death path plus rewrite of `server-crash`), CP-6 (deadline, per-request state and exactly-once response), SS-8, CK-3 (session, shutdown and JSON report), CK-11, RA-20, RA-28, CP-16, CP-23, DF-3 (two scenarios, harness flag and routing), ED-1 (checker plus README fixes).

**Too small to stand alone (merge):** RA-16, RA-17/CK-20 (see F-7), CI-1, CK-2, CK-18, UF-6, PR-12, DF-7.

### F-22 (minor): the UF-2 ratchet is weak and not wired in

**Location:** UF-2 (`todo.md:120-134`).

**Problem:** A count-based ratchet passes when one finding is fixed and another added. "Files added since `e503f74`" needs git history, which breaks in a shallow CI clone (`actions/checkout` default depth 1). The ratchet is not called from `run-all.sh` or the workflow, so it only runs when someone remembers.

**Suggested fix:** Store the baseline as a per-file list (or `ruff --output-format json` fingerprint), keep the new-file list in a checked-in text file, and call the ratchet from CI.

### F-23 (minor): small CP inconsistencies

- CP-1's time bound (`todo.md:1011`) is written with `TERM_GRACE_S`, a constant that CP-10 introduces. The task notes that the U1 reaper satisfies the pid check, but the test cannot import the constant yet; give a literal.
- CP-4 (`todo.md:1061`): "20 iterations … hover always reports 0" is ambiguous, because the `didChange` count accumulates across iterations in one session. Say whether each iteration is a new session or the expected value is the iteration index.
- CP-12 lists `logsetup.py` under "remove the minimal handler", but LG-3 installs that handler in `main.py` (`todo.md:805`, `:811`).
- UF-8 needs a network fetch (PR #67) and `tsc`, which is missing here, so `test/tsc` exits 77 and the fix has no local red/green.

---

## Nit

### F-24 (nit): task count
`plan.md:5` says 198 tasks. With CK-20 and RA-17 being one commit (F-7) the number is 197, and the phases table (`plan.md:36-48`) lists the pair under both CK and RA.

### F-25 (nit): label wording differs between documents
`spec/CONVENTIONS.md:125` describes the name shown after `initialize` one way and SS-3 another (`name == serverInfo.name`). Pick one sentence; F-4 depends on it.

### F-26 (nit): interpreter name
Existing clients mix `python` and `python3` shebangs, and new tasks do not say which to use. With F-11's `PYTHON` variable this should be settled once.

---

## Checked and found fine

- The baseline numbers in UF-2 (91 / 55 / 14) match what the tools report today.
- 198 task headings and 39 checkpoint headings, as `plan.md:5` says; 33 existing scenario directories, as the plan counts.
- UF-1 removes `rm` from `run-all.sh` before any other task needs the full loop (apart from ED-1, see F-8).
- Red phases for UF-9, UF-18 and CP-4 are real: verified against `frassum.py:168/178/207` (truthiness versus `is not None`) and `rassum.py:487-522` (requests in tasks, notifications inline).
- `wait_eof` is workable: yoyo closes the client's stdin when rass's stdout reaches EOF.
- The tier-1 hunks in `main.py` and `rassum.py` do not overlap textually (only `util.py` does, F-8).
- DF-3→4→5 and DF-12→13→14 are sequenced consistently; CP-8→13 (exit path) is a clean chain.
- TOML scenarios state the `exit 77` rule for Python 3.10; POSIX-only scenarios state it for Windows.
- The optional migration tasks require user approval and use `gio trash`, never `rm`.
- `spec/research/lspprobe.py` exists, so the manual probe steps are runnable by the user.
- The five existing scenarios that use `read_message`/`assert_no_message_pending` pass today (rc 0).
