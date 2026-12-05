# Review E: spec traceability and correctness

Scope: `tasks/plan.md` and `tasks/todo.md` (198 tasks) against `spec/capability-map.md`,
`spec/CONVENTIONS.md`, `spec/revision-decisions.md` and the 11 `spec/SPEC-*.md`, plus the
source at HEAD `e503f74`. Lens: coverage, fidelity, implementation defaults, claims about
today's code, and unlisted behaviour changes.

Evidence tags used below:

- **[V]** I checked the cited source/spec/todo lines myself.
- **[D]** Found by a delegated read of the module (SS+LG, CK+PR, DF+TP+ED); I spot-checked
  the ones marked "spot-checked", the rest carry the delegate's citations only.
- **[I]** Inferred from reading; nothing was executed to confirm it.

No scenario was run for this review. Every "would fail / would hang" statement is a reading
of the code, not an observed failure.

## Summary verdict

Do not start executing the plan as written. Coverage is broadly good (every RA and CI
scenario and every CI cleanup row has an owning task, and almost all line citations into
the source hold), but:

1. One design hole spans three modules: `initialize` is exempted from the request deadline
   by a plan default that contradicts the approved CP spec, is not implemented in the task
   the plan assigns it to, and leaves rass able to never answer `initialize`. `rass check`
   (CK-10) cannot meet its own spec because of it. (E-1, blocker.)
2. Several tasks cannot pass as written (UF-11, SS-5, LG-2, ED-1, TP-6) or are likely to
   leave an intermediate commit red (UF-16).
3. Several "implementation defaults" are not defaults: they add or change approved
   behaviour (PR never-launched `-32803`, PR `codeActionKinds` prefilter, DF wildcard-only
   `code` rejection, RA `itemDefaults` fully droppable, the `initialize` exemption).
4. Approved artifacts were edited after approval (capability-map row, CI §6 row, late-primary
   text). The edits are incomplete and one of them is wrong (E-4, E-5).

Counts: 1 blocker, 20 major, 22 minor, 6 nit.

---

## Blocker

### E-1 (blocker) `initialize` has no bound: the exemption contradicts the approved spec, is not implemented where the plan puts it, and makes CK-10 unsatisfiable

**Location:** `tasks/plan.md:92`; CP-6 (`tasks/todo.md:1089-1109`); CP-7 (`:1111-1123`);
CK-10 (`:1639-1653`); CI notes ambiguity 2 (`:1910`); CI-21 (`:2524-2534`).

**Problem.**

- `plan.md:92` lists "`initialize` is exempt from `REQUEST_TIMEOUT_S`" as a **CP** default.
  CP-6, the task that adds the deadline, neither implements nor mentions it. The only tasks
  that do are CI-21 (`todo.md:2526`) and CI ambiguity 2 (`:1910`, "record in CI §1 and
  core-protocol §1.7"). So from CP-6 (step 1) to CI-21 (step 4) `initialize` is under the
  deadline.
- In that window, `silent-targets` (`todo.md:1101`) and `request-server-deadline` (`:1118`)
  run rass with `--request-timeout-ms 300`. CP-6 answers a read-only method at the deadline
  with "what has arrived … or `null`". Toy Python servers then have 300 ms, unscaled by
  `TIMEOUT_SCALE`, to answer `initialize`; under the batched runner that is a flaky merged
  `initialize` result. [I]
- The exemption itself contradicts approved text: SPEC-core-protocol §1.7 arms the deadline
  at dispatch "one target or many" (`spec/SPEC-core-protocol.md:112`); SC 16 "Every
  forwarded client request gets exactly one reply within `REQUEST_TIMEOUT_S` even when no
  target answers" (`:377`); Behaviour change (`:288`); and the matching capability-map row.
- Combined with the other defaults ("the initialize timer counts from the first arrival",
  late primary "warned and waited for"), nothing bounds `initialize` when a single server,
  the primary, or every server stays silent. Today's code already behaves that way
  (`rassum.py:349-375`, `:678-681`), so this is the plan choosing to keep an unbounded wait
  that the approved spec removed. [V for the spec lines and plan/todo text; D for the
  `rassum.py` lines]
- CK-10 requires `INIT_TIMEOUT` within `--timeout-ms` (SPEC-check-command §6). With a
  single silent server rass never replies to `initialize`, so `rass check` hangs unless
  check has its own timer; the task does not say it does. [D]
- No scenario anywhere covers a never-answered `initialize`.

**Suggested fix.** Decide once, before CP-6: either (a) `initialize` is under the deadline
with its own, longer constant and an error reply (`-32803`-style) at expiry, or (b) it is
exempt and the spec says so. Then: amend CP §1.7, SC 16, the Behaviour-changes row and the
capability-map row with sign-off; implement and test it **in CP-6**; add a scenario
`initialize-never-answered` (single silent server, silent primary, all silent); make CK-10
state which timer produces `INIT_TIMEOUT`.

---

## Major

### E-2 (major) UF-11 uses an overlay key that cannot match after `initialize`

**Location:** UF-11 (`tasks/todo.md:283-299`).

**Problem.** The task uses overlay key `#1` "as `rass-workspace-config` does". That is
false, and the test cannot pass with the fix applied at step 0.

**Evidence [V].** `test/rass-workspace-config/client.py:29` uses `'s2'`; `#1` comes from
`test/rass-init-opts` (pre-`initialize`). After `initialize`, `server.name` is overwritten
with `serverInfo.name` (`frassum.py:577-578`), overlays match by
`re.search(pattern, server.name)` (`frassum.py:408`), and toy servers always send
`serverInfo` (`test2.py:384-387`). SPEC-upstream-fixes U7 uses `{"rass": {"s2": {"x": 2}}}`.
`#1` only starts matching post-`initialize` once server-spec lands
(`spec/SPEC-server-spec.md:104`), which is after UF.

**Suggested fix.** Use `s2` as the spec does; correct the "as … does" sentence.

### E-3 (major) UF-16/UF-17 split of U1 probably leaves UF-16 red

**Location:** UF-16, UF-17 (`tasks/todo.md` ~370-410; criterion at `:385`).

**Problem.** UF-16 starts writing `exit` to servers but keeps
`await p.stdin.wait_closed()` in the `finally` (`rassum.py:573-577`) until UF-17. Default
toy servers exit on `shutdown` (`test2.py:312-315`), so the `exit` write hits a dead pipe;
`wait_closed()` can then raise `BrokenPipeError`, which reaches the catch-all at
`main.py:170-172` and yields rc 1. UF-16's own acceptance says the existing suite stays
green.

**Evidence [V for the lines; I for the failure, not run].**

**Suggested fix.** Move the `wait_closed` removal into UF-16, or merge the two tasks. This
also removes one of the undisclosed splits in E-23.

### E-4 (major) The post-approval `drop-tardy-response` row is wrong, and CI-21 still treats the decision as open

**Location:** `spec/SPEC-crash-isolation.md:167`; capability-map Behaviour-changes row for
CI; `plan.md` OQ4; CI notes ambiguity 1 (`todo.md:1909`); CI-21 (`:2524-2534`); CI-23
(`:2547-2556`).

**Problem.**

- The row says the client "first reads one Warning `showMessage` naming s2, then
  `assert_no_message_pending` holds". CI §5 (`SPEC-crash-isolation.md:151-152`) sends
  **both** `window/showMessage` and `window/logMessage` on a secondary death, and
  `assert_no_message_pending` (`test2.py:230-240`) fails on any message. The scenario as
  specified fails on the `logMessage`. [V]
- CI-21 still words the outcome as a choice ("either Warning written before the
  `initialize` response, or the scenario added to the sign-off list"; "green per the
  decision taken"), though `plan.md` OQ4 says the row was already added. Its Files list
  omits `test/drop-tardy-response/client.py`, the file that must change. [V]
- After the change the scenario no longer exercises `--drop-tardy` for a tardy `initialize`
  at all: s2 is declared dead at the initialize timeout, so its late reply is dropped
  because it is dead, not because of the flag. Coverage of an upstream feature is lost
  silently. [I]

**Suggested fix.** Rewrite the row to "reads one Warning `showMessage` and one Warning
`logMessage` naming s2, then silence"; make CI-21 definite and add `client.py` to its
Files; keep a `--drop-tardy` case that still tests the flag (a tardy non-`initialize`
response).

### E-5 (major) Approved artifacts were edited after approval, incompletely, with no re-sign-off step in the plan

**Location:** `plan.md` OQ4, OQ5; `spec/SPEC-crash-isolation.md:168` vs `:181`;
`spec/revision-decisions.md:468`; `spec/capability-map.md:79`.

**Problem [V].** OQ5 says the late-primary text "has been corrected". It has been corrected
in §6 row 168 and capability-map:79 only. `SPEC-crash-isolation.md:181` still says "A late
primary is unchanged: rass warns on stderr and keeps waiting", and
`revision-decisions.md:468` still says "(today's behaviour, `slow-initialize`)". The three
documents now disagree about what today's behaviour is and what changes. The capability-map
status still reads "approved (round 3)" although its signed-off list gained a row
(`drop-tardy-response`) afterwards. No task or checkpoint asks for that row to be signed.

**Suggested fix.** Add a step-0 task "spec amendments for sign-off" listing every
post-approval edit (this one, E-1, E-4, and those in E-22); finish the late-primary
correction in all three files; bump the capability-map status only after sign-off.

### E-6 (major) CK tasks assert labels `s1`/`s2` for ad-hoc servers

**Location:** CK-3 (`todo.md:1500-1504`), CK-6 (`:1569-1571`), CK-12 (`:1694`), CK-19
(`:1836-1838`).

**Problem [D, spot-checked CK-3; I].** CK-3 runs `check --json -- … -- …` and asserts
"labels `s1` and `s2`". Under server-spec label rule 6 (`spec/SPEC-server-spec.md:65`) an
ad-hoc `python server.py --name s1` gets label `python`, the second `python#1`
(capability-map itself notes "`rass-init-opts` keeps `python#1`"). `--name` is a toy-server
flag that sets `serverInfo.name`, i.e. `display_name`, not the label
(`spec/CONVENTIONS.md:125`).

**Suggested fix.** Either launch through a preset with explicit `name`s, or assert
`python`/`python#1` for `label` and `s1`/`s2` for `server_info.name`.

### E-7 (major) SS-5 has no failing test

**Location:** SS-5 (`todo.md:571-580`).

**Problem [D].** UF-9 already switches all six `frassum.py` sites; the only new code in
SS-5 is `presets/vue.py:202`, which no scenario exercises. The "test first" cannot be red.

**Suggested fix.** Fold the `vue.py` change into UF-9 or SS-3, or add a unit test that
drives the `vue` logic path.

### E-8 (major) LG-2 `log-file` asserts an empty stderr that the harness cannot produce

**Location:** LG-2 (`todo.md:776-783`).

**Problem [D].** "stderr is empty" cannot hold when the scenario runs through `yoyo.py`,
which writes its own lines to stderr.

**Suggested fix.** Assert on rass's stderr only (redirect it to a file in `run.sh`) or
assert "no line with the rass prefix".

### E-9 (major) Server-spec §5 item 4 (launch failure of a non-optional server) has no acceptance

**Location:** SS-10 (`todo.md:680-697`); `spec/SPEC-server-spec.md:137`.

**Problem [D].** "Terminates already-started children and raises `LaunchFailed`" is
asserted nowhere; `reason` values `os-error` and `not-executable` (`CONVENTIONS.md:157`)
are untested.

**Suggested fix.** Add a scenario: s1 launches, s2 does not exist; assert s1's pid is gone
and the exception/exit line. Add a non-executable file case.

### E-10 (major) SS-8 leaves the EOF path and the catch-all undefined

**Location:** SS-8 (`todo.md:639-658`).

**Problem [D].** `returncode` can be `None` at the EOF site (`rassum.py:586-589`), so
`ServerCrashed(label, returncode)` has an unspecified value there; the task drops the
`_fatal(str(e))` call without saying what prints the line; the fate of the catch-all at
`main.py:168-172` is not stated.

**Suggested fix.** State: wait briefly for the process, then `returncode: int | None`;
name the single place that prints the fatal line; say whether the catch-all stays.

### E-11 (major) PR default "a route to an optional server that never launched gives -32803" extends the spec

**Location:** `plan.md:108`; PR notes (`todo.md:2586`); PR-13 (`:2797-2806`).

**Problem [D; I].** Nothing in SPEC-preset-routing asks for this. `RouteTargetDead`
(`CONVENTIONS.md:142, :161`) is defined for a LABEL route to a **dead** server; a server
that never launched is not in the server list at all under server-spec's optional-server
rule, and RA §1/R6 answer "no candidates" with `EMPTY[method]`. The default picks an error
reply where the approved pipeline gives an empty result.

**Suggested fix.** Take it to sign-off as a behaviour, or drop it and follow RA (`EMPTY`).

### E-12 (major) PR default "the `codeActionKinds` overlap check is an RA prefilter" edits RA from PR

**Location:** `plan.md` PR defaults; PR notes (`todo.md:2583`); PR-10 (`:2760-2769`).

**Problem [D; I].** SPEC-preset-routing lists "(b) none" for changed scenarios and its
Boundaries keep RA's pipeline untouched; RA §1 step 2 defines `candidates` by capability
only. A kinds prefilter changes which servers receive `textDocument/codeAction` for users
with no routes.

**Suggested fix.** Keep it inside the route override in `select_targets`, or raise it as an
RA spec change with a scenario.

### E-13 (major) PR-14 and CK-19 own the same output in a circle, with a placeholder path

**Location:** PR-14 (`todo.md:2808-2817`), CK-19 (`:1827-1842`).

**Problem [D].** Each task says the other supplies the `routes` section of the check
report; the shapes they describe differ; PR-14's verification names
`test/<check-command routes scenario>/run.sh` (`:2814`), which is not a path.

**Suggested fix.** CK-19 owns the JSON shape and emits `routes: null`; PR-14 fills it and
owns a named scenario.

### E-14 (major) `ready()` has two incompatible definitions and PR-6 uses the wrong one

**Location:** `spec/CONVENTIONS.md:149`; RA §10; RA notes ambiguity 1 (`todo.md:1869-1892`);
RA-12 (`:2049-2058`); PR-6 (`:2716-2725`).

**Problem.** CONVENTIONS:149 says `LspLogic.ready()` is "called from `rassum.py` once
`initialize` has been answered". RA §10 defines `ready(method, items, outstanding) ->
bool | float`, called after each arrival. RA-12 resolves it by editing CONVENTIONS inside a
code commit. PR-6 emits a one-time warning from `ready()`, which under RA's definition
fires on every arrival. [V for the two definitions and RA-12; D for PR-6]

**Suggested fix.** Fix the CONVENTIONS row before implementation starts (E-5's amendment
task). Give PR-6 a real post-`initialize` hook, or have it warn from where routes are
resolved.

### E-15 (major) DF-3 drops documents that were never opened

**Location:** DF-3 (`todo.md:2871-2880`).

**Problem [D, spot-checked].** `frassum.py:281-283` creates an `LspDocument` on `didChange`
with no prior `didOpen`. DF-3 computes the per-document server set at `didOpen`, so such a
document has no set and its events reach nobody. SPEC-doc-filters §3 is fail-open for
untracked documents. `doc-filter-legacy-unchanged` does not cover it.

**Suggested fix.** Compute the set lazily on first sight of a URI; add a
`didChange`-without-`didOpen` case.

### E-16 (major) ED-1's forbidden-string check does not catch the stale README claim

**Location:** ED-1 (`todo.md:3138-3141`), ED-final (`:3336`).

**Problem [D, spot-checked].** The grep forbids `default: enabled` in `README.md`/`doc/`.
That string is not in the README; it is the `main.py:104-109` help text that UF-6 fixes
(`todo.md:204`). The README's stale claim is "When streaming is enabled (the default)"
(`README.md:330`), which the grep passes.

**Suggested fix.** Forbid `enabled \(the default\)` as well, and make ED-1 edit
`README.md:330`.

### E-17 (major) The plan's parallelism claims contradict the task dependencies

**Location:** `plan.md:65`, `:66`; `todo.md:510, :613, :2631, :3048, :3068, :3094-3096`.

**Problem [D].**

- `plan.md:65` "SS-1 and SS-6 [in parallel]": the todo makes SS-6 depend on the SS-1 chain
  (`:510, :613`), and SS-2 and SS-6 both rewrite `main.py:148-149`.
- `plan.md:66` "TP-1…5, TP-7 and TP-8 can run beside CP, CK, RA and CI": TP-7 asserts
  `rass check NAME` (needs CK), TP-5 needs RA's `METHODS`, TP-3 leaves owner keys
  "unchecked" until PR.

**Suggested fix.** Correct the Parallelism section from the Dependencies lines; do not hand
those tasks to parallel workers.

### E-18 (major) TP-6 `toml-equivalence` cannot hold as an equality

**Location:** TP-6 (`todo.md:3083-3089`); `plan.md:117`; TP notes (`todo.md:2626`).

**Problem [D, spot-checked].** The task asserts the `Preset` from `x.toml` equals the one
from `x.py`, excluding only `origin`. `Preset` also has `path` (`CONVENTIONS.md:128`),
which differs by construction.

**Suggested fix.** Compare a named field list, or declare `Preset.path` `compare=False` and
record it in CONVENTIONS.

### E-19 (major) DF default "a wildcard-only `code` list is rejected unless `severity` excludes errors" is new behaviour

**Location:** `plan.md:114`; DF notes (`todo.md:2608`); DF-11 (`:2965`).

**Problem [D].** SPEC-doc-filters does not reject any `DiagRule`; this adds an exit-2 path
for configs the spec accepts.

**Suggested fix.** Remove it, or add it to the spec's validation table with sign-off and an
exit-2 scenario.

### E-20 (major) ED-17 documents features its dependencies do not include

**Location:** ED-17 (`todo.md:3326`).

**Problem [D].** It depends only on TP-8 but documents TP-6 and TP-7 behaviour.

**Suggested fix.** Depend on TP-6 and TP-7 (or TP-END).

### E-21 (major) Plan defaults that are really spec changes are scattered through code commits, some with no owning task

**Location:** `plan.md:76`; CP-8, RA-2, RA-12, CI-21, PR-9, DF-2, LG module notes.

**Problem [V for plan.md:76 and RA-2/RA-12/CI-21; D for LG, PR].** `plan.md:76` says
"Where a default needs a spec text change, that change is made inside the task that needs
it, before its code." Result: approved specs change piecemeal inside code commits with no
review gate, and several promised edits have no task or Files entry:

- LG: the spec-text edit for `s1`/`s2` dict entries has no task.
- RA-2: "Record the decision in the RA spec" is not in its Files list.
- PR: the `kinds` value restriction is to be amended "before PR-9" but its validator lands
  in PR-1.
- DF-2: `ServerSpec.doc` replaces the flat keys of `CONVENTIONS.md:127`; the row is "fixed
  to match" by no named task.
- LG: `create_stdout_writer(proto=None)` deviates from SPEC-logging §6 (callers
  `test2.py:47, :256`, `test/rass-workspace-config/server.py:23`).

**Suggested fix.** One spec-amendment task per module, first in the module, listing every
default with the exact spec lines it changes; sign-off at the module's first checkpoint.

---

## Minor

### E-22 (minor) UF commit count and deviations from the UF spec are only partly disclosed

**Location:** UF module notes (`todo.md:53-55, :62`); UF-9; UF-14; `plan.md` OQ2.

**Problem [V].** SPEC-upstream-fixes SC 1/Boundaries: 13 commits, "Never … bundle two fixes
in one commit". The plan splits H into three, U1 into two and U2 into two; only U1 is
raised (OQ2). UF-9 replaces the spec's "s1's record has neither" with `os._exit(3)`
handlers. UF-14 replaces `--crash-on initialized` with a scenario-local
`--crash-after-init` and a `./s1` wrapper, which conflicts with spec Assumption 1 ("H lands
first").

**Suggested fix.** List all three splits and both test deviations in OQ2.

### E-23 (minor) CP edits earlier-module scenarios that its spec says are unchanged

**Location:** CP-9 (`todo.md:1145-1164`), CP-13 (`:1226`), CP-final (`:1441`);
`spec/SPEC-core-protocol.md:302`.

**Problem [V].** CP (b): "No other existing or earlier-module scenario changes." CP-9 adds
a `Server.shutdown_ms` assert to server-spec's `test/multiplexer-in-process`; CP-13 adds
mode `eof-while-held` to `lifecycle-shutdown-exit`. CP-final's allowed diff lists
`custom_logic.py` "plus additive modes in `lifecycle-shutdown-exit`" and omits
`multiplexer-in-process`, so its own check would flag CP-9.

**Suggested fix.** Put the `shutdown_ms` assert in a new CP scenario, or add the file to
CP-final's allow-list and say "additive only".

### E-24 (minor) CP requirements with no acceptance that proves them

**Location:** CP-6, CP-14, CP-16, CP-19, CP-22; UF-5 (`todo.md:179-195`).

**Problem [V].**

- D6: non-idempotent method at the deadline gets `-32803 "[rass] no reply from <label>"`.
  `silent-targets` tests read-only methods only.
- §1.6: a server's response to an inflight request it does not own gets `-32603`. CP-14
  tests a notification only.
- §8.2: object with neither `method` nor `id`, and non-str/int `id`. CP-19 tests `[1]`
  only.
- §8.3: framing errors stay fatal. No test.
- §4.1/§4.2: a client error reply drops the registration/progress mapping; unregister
  answers `null` "if none remain". Not asserted.
- §3.3: non-idempotent fallback via the `method_spec` timeout. No task (RA-12 covers part).
- UF-5 asserts `--silent` for hover only, while SPEC-upstream-fixes:53 says "answers no
  request except `shutdown`" and `silent-targets` needs definition silence too.

**Suggested fix.** One acceptance bullet per item in the named tasks.

### E-25 (minor) Hooks awaiting `request_client` stay unbounded

**Location:** `plan.md` CP default "the deadline backstop arms on `request_server` only";
`todo.md:967`; `spec/SPEC-core-protocol.md:103`.

**Problem [V].** §1.5 forbids both `request_server` and `request_client` blocking the
dispatcher. The gap is acknowledged in the module notes but has no spec amendment and no
test.

**Suggested fix.** Arm the same backstop on `request_client`, or record the exception in
§1.5.

### E-26 (minor) RA default "`itemDefaults` materialisation is entirely [emacs]" drops untagged requirements

**Location:** `plan.md` RA defaults; RA notes ambiguity 8; RA-21 (`todo.md:2149-2157`);
RA-31 (`:2265-2274`).

**Problem [V].** RA §6.1: with several responders the branch "still runs"; the Testing
table tags only the single-responder case [emacs]; SC 14 is untagged. If RA-31 is dropped,
SC 14 and the two-server rows of `completion-merge-fixes` cannot be proven and RA-21's
behaviour for lists that carry `itemDefaults` is undefined. Not a regression: there is no
`itemDefaults` handling in `src/rassumfrassum/*.py` today.

**Suggested fix.** Move the multi-responder half into RA-21; leave only the
single-responder half droppable.

### E-27 (minor) RA-4 has no acceptance for "single-responder errors are forwarded verbatim"

**Location:** RA-4 (`todo.md:1953-1962`).

**Problem [V].** RA §4 and CP §3.5 require byte-identical errors on the single-target path.
RA-4 moves that path through `process_responses`; a `[label]` prefix from `pick_error`
could leak, and nothing asserts it does not.

**Suggested fix.** Add a single-server error case to `list-fanout-no-crash`.

### E-28 (minor) RA-14 retrofits `hoverProvider` into up to ten earlier-module scenarios

**Location:** RA-14 (`todo.md:2070-2080`); RA notes ambiguity 7.

**Problem [V].** The RA (b) row sanctions "unchanged only if their toy servers advertise
`hoverProvider`", but the plan then edits them at RA-14 ("split into a separate XS commit
if more than two").

**Suggested fix.** Require `hoverProvider` in the tasks that create those scenarios (CP-1,
CP-4, CP-14, CP-18, CP-19 and the UF/SS/LG ones) so RA-14 edits none.

### E-29 (minor) `generic-list-merge` survives RA only if it is written for RA's pipeline

**Location:** UF-12 (`todo.md:300-311`); RA-4 (`:1958`); RA-24 (`:2186`).

**Problem [I].** UF-12 does use `workspace/symbol` (good, per R5). It does not say the toy
servers advertise `workspaceSymbolProvider`, and its `ListLogic` routes by overriding a
hook that RA replaces with `method_spec → candidates → select_targets`. Under RA,
unadvertised servers give `EMPTY`, and RA-24 adds dedup plus a `data` wrap. "Unchanged and
green" is not guaranteed.

**Suggested fix.** UF-12: advertise the provider, assert on names only, and name the hook
`ListLogic` overrides; RA-4: say whether that hook survives.

### E-30 (minor) RA-17 duplicates CK-20

**Location:** RA-17 (`todo.md:2103-2111`), CK-20 (`:1844-1855`).

**Problem [V].** Same deliverable in two tasks; "one task = one commit" cannot hold for
both.

**Suggested fix.** Delete one and point the other's Dependencies at it.

### E-31 (minor) "`--initialize-delay` moved into the harness" has no task

**Location:** `spec/SPEC-crash-isolation.md:193`; CK-5 (`todo.md:1544`), CK-10 (`:1648`),
CI-21 Files.

**Problem [V].** The flag exists only in `test/drop-tardy-response/server.py:14` and
`test/slow-initialize/server.py:14`. CK-5 and CK-10 use a scenario-local copy; CI-21 does
not list `test2.py`. CK-5 also uses a temporary `--initialize-delay 60000` whose
switch-back is not asserted. [D for the last sentence]

**Suggested fix.** Add the option to `run_toy_server` in a harness task before CK-5.

### E-32 (minor) CI §5 message texts are mostly unasserted

**Location:** CI-3 (`todo.md:2327-2336`), CI-18, CI-20.

**Problem [V].** The `window/logMessage` text (uptime, `Last stderr:` tail ≤ 200 chars,
clause omitted when there is no line) is asserted nowhere; SC 7 "texts and types match §5"
is proven by substrings only.

**Suggested fix.** Exact-text asserts in `crash-notify` with the uptime masked.

### E-33 (minor) "Hung primary stays fatal" loses its scenario

**Location:** CI-6; CI §6; CP SC 3.

**Problem [V].** After CI-6 rewrites `hung-server-fatal` for a secondary, nothing asserts
rc 1 for a hung primary, and `hung-server-fatal` then duplicates `crash-hung-secondary`.

**Suggested fix.** Keep `hung-server-fatal` on the primary; put the secondary case in the
new scenario only.

### E-34 (minor) Server-spec task claims and scope

**Location:** SS-1 (`todo.md:503`), SS-2 (`:522`), SS-4 (`:563`); label rule 6.

**Problem [D].**

- SS-4 "both tests fail before" is false for tslint (`presets/tslint.py:67`).
- SS-2 "`InferiorProcess.name` returns the label" cannot be implemented before SS-3
  (`rassum.py:58-60`).
- SS-1 re-exports `supported`, which no spec asks for.
- Label rule 6 also changes the diagnostic `source` fallback (`frassum.py:1014`) and stream
  tokens (`:467, :510, :934`); neither is in the Behaviour-changes list.

**Suggested fix.** Correct the two claims; drop the re-export; add the two side effects to
the SS Behaviour changes or pin them with asserts.

### E-35 (minor) Logging success criteria with no proof

**Location:** LG-1, LG-7; `todo.md:803`.

**Problem [D].** Unproven: usage error through `fatal` at `--silent`; `fatal` with fd 1
closed; SC 6 "signal exits print no fatal line"; SC 10 one line per failing server;
`argv[0]` in the line; file sink at debug level.

**Suggested fix.** Add each as an acceptance bullet or a `log-*` scenario mode.

### E-36 (minor) Check-command coverage gaps

**Location:** CK-1…CK-19.

**Problem [D].** No acceptance for `--root`, `--verbose`, `--position`, `--files`,
`--settings` → exit 2, and findings `FILE_SKIPPED`, `NO_SERVER_INFO`, `REQUEST_TIMEOUT`,
`SERVER_NOT_EXECUTABLE`, `LAUNCH_ERROR`; SC 9 unproven.

**Suggested fix.** Extend `check-*` scenarios; one finding code per assert.

### E-37 (minor) Preset-routing defaults and gaps

**Location:** `plan.md:109-110`; PR-1, PR-16, PR-END (`todo.md:2829, :2841`).

**Problem [D].**

- Restricting `kinds` values narrows PR §1/§3.
- SC 10 is proven only by optional PR-16, which names label `eslint`, while
  `presets/tslint.py:94-104` launches `vscode-eslint-language-server`.
- "No bundled routes ship" contradicts the PR §1 example `vue.routes()` (`vue.py` has only
  `servers()` at 239 and `logic_class()` at 264).
- "The unknown-method warning applies only to the standard LSP namespaces" contradicts the
  §9 example `'foo/bar'`.
- `--route` exit 2 is unit-tested only; a raw extension route has no end-to-end scenario.

**Suggested fix.** Resolve each against the spec text in the PR amendment task (E-21); make
SC 10 a required task.

### E-38 (minor) Doc-filters gaps and interface drift

**Location:** DF-2, DF-3, DF-5 (`todo.md:2896`), DF-12 (`:2977`).

**Problem [D].**

- Unproven: `languages: ["*"]`, scheme filter, `language_aliases` end to end, `willSave`,
  hierarchy `item.uri`, `--no-diagnostic-filters`, exit 2 for a bad `DiagRule`.
- DF-5 and DF-12 extend `LspLogic.stats()` beyond its CONVENTIONS row.
- DF-3's iteration over a `set[int]` leaves send order unspecified.
- `todo.md:2599` claims every `did*` uses `forward_all()`; `didChange` uses
  `_forward_did_change` (`frassum.py:301, :362`).

**Suggested fix.** Add the cases; update the `stats()` row; iterate in server order.

### E-39 (minor) TOML-presets gaps

**Location:** TP-6 (`todo.md:3088` vs notes `:2633`), TP-7, TP-9.

**Problem [D].** TP-6's Dependencies contradict the module note; TP-7 has no "`rass _mason`
unchanged" criterion; TP SC 9 is proven only by optional TP-9; after TP-7,
`test/python-preset/run.sh` reads the user's real config directory because the scenario
sets no `XDG_CONFIG_HOME`/`HOME`.

**Suggested fix.** Align the dependency; add the criterion; make the scenario set
`XDG_CONFIG_HOME` to a temp dir.

### E-40 (minor) Editor-docs gaps

**Location:** ED-1, ED-5, ED-15/ED-16 (`todo.md:3313`).

**Problem [D].** Existing README anchors are already broken (`README.md:223, :334` vs
`:390`) and reference links unused (`:449, :454, :457-459`), and ED-1's checker does not
look for either; ED-15 is ordered before ED-16, which it documents; ED-5 puts the eglot bug
draft in a PR description, against `plan.md` OQ5.

**Suggested fix.** Add an anchor/reference check to `check_snippets.py`; swap the order.

### E-41 (minor) capability-map (b) wording for `cancel-request` is stricter than the spec

**Location:** capability-map Behaviour-changes (UF row); UF-18.

**Problem [V].** The map says "one `-32800`, then the two `$/yeahGotIt`, then silence"; the
UF spec and UF-18 say "in any order". An implementer following the map writes an
order-dependent test.

**Suggested fix.** Make the map say "in any order".

### E-42 (minor) CP-23 `dynamicRegistration` strip is untested against real-server scenarios

**Location:** CP-23 (`todo.md:1409-1421`).

**Problem [I, not run].** `test/tsbiome/client.py` and `test/file-watcher-filtering` set
`workspace.didChangeWatchedFiles.dynamicRegistration: True` and run real servers (ty, ruff,
biome). Stripping `dynamicRegistration` from other capability groups may change what those
servers register. The clients look tolerant (generic register/unregister handler, id only
logged), but the task's verification does not name these scenarios and they are skipped
when the servers are not installed.

**Suggested fix.** Name them in CP-23's verification and require one run with the real
servers installed.

### E-43 (minor) CI-B checkpoint and CI-7's dependency disagree

**Location:** CI-7 (`todo.md:2373-2381`); checkpoint CI-B (`:2394`); CI notes (`:1906`).

**Problem [V].** CI-7 depends on CI-8, but the checkpoint and the module note say
"CI-4 … CI-7 may land in any order around it".

**Suggested fix.** Move CI-7 after CI-8 in both places.

---

## Nit

### E-44 (nit) CP-23 bundles two separately droppable [emacs] items

**Location:** CP-23. Nonce ids and the `dynamicRegistration` strip are tagged separately in
the spec. Split into two tasks.

### E-45 (nit) `processId` is tagged [emacs] in one place and not in another

**Location:** `spec/SPEC-core-protocol.md:294` vs §2.7; CP-11 (`todo.md:1185-1196`). CP-11
is needed by CP-12/CP-13, so it cannot be droppable. Fix the tag at `:294`.

### E-46 (nit) CP-1 uses a constant that does not exist yet; CP-3's manual step is not actionable

**Location:** CP-1 acceptance uses `TERM_GRACE_S`, added in CP-10 (`todo.md:1172`). CP-3's
manual verification "task dump on SIGQUIT-free exit" names no command.

### E-47 (nit) RA small items

**Location:** RA-8/RA-10, RA-19, RA-28. `caps-merge-semantics` positive "`prepareProvider`
from the rename server" has no acceptance (only the negative in `paired-routing`); the spec
`merge-unit` row "`didChange` evicts nothing" became "opening a generation evicts nothing
else"; `process_request` possibly turning async (RA-28) has no CONVENTIONS note.

### E-48 (nit) SS/LG small items

**Location [D].** SS-7 (`todo.md:631`) "`Nope` failed before (traceback, rc 1)" is wrong;
SS-9 ships `new_process_group=False` until SS-11; LG-3: a shell reports 143 even with no
handler, so the assert proves nothing; `_WindowsStdoutWriter` is `stdio.py:53-88`, not
`:60-100`.

### E-49 (nit) CK/TP small items

**Location [D].** CK-17 adds a `RASS_CHECK_TEST_RAISE` env hook to product code (scope
creep; use a test logic class); CK-4 cleanup bound omits `EXIT_GRACE_S`; CK-3 asserts
`shutdown_ms` "ints" while the field is `float | None`; TP-1 asserts exact `tomllib`
syntax-error messages, which vary by Python version.

---

## Checked and found fine

- All 20 RA scenarios and all 24 CI scenarios named in the specs have an owning task.
- CI cleanup rows #1–#13 each map to a task (CI-2, 3, 8–17); CI-16 fills a real gap
  (row #11).
- Source citations in my slice hold at HEAD `e503f74`: `frassum.py:128-152`, `:208-236`,
  `:534-556` (duplicate `codeAction` branch, the `'textDocument/diagnostics'` typo at 552),
  `:584-612`, `:626-640`; `rassum.py:458-468` (RA-6); `main.py:93-97`
  (`--initialize-timeout-ms` default 20000); `test2.py:230-240`.
- Lens 5: besides `drop-tardy-response` (E-4) and the additive edits in E-23, I found no
  existing `test/` scenario that a task changes outside the signed-off list. Checked
  `basic`, `cancel-request`, `rename-routing`, `duplicate-response`, `slow-initialize`
  (4000 ms delay < 20000 ms default), `codeaction-aggregation`, `server-crash`,
  `basedpyright+ty-completion-aggregation` (its `'data' in item` check survives
  `{"$rass": n}`), `vue`. No existing client asserts `-32601`.
- `server-crash`, `hung-server-fatal`, `definition-aggregation`, `cancel-request` and
  `rass-originated-request/custom_logic.py` edits are all in the signed-off list.
- UF-12 authors `generic-list-merge` on `workspace/symbol`, as R5 requires (see E-29 for
  the remaining caveat).
- Module build order in `plan.md` matches capability-map (UF → SS/LG/CP → CK → RA → CI → PR
  → DF/TP/ED), and R-decisions are applied over D-decisions wherever I compared them.

## Not checked

- No scenario or test was run.
- SS, LG, CK, PR, DF, TP and ED were read by delegates; of their findings I re-checked only
  E-6, E-15, E-16 and E-18 against the files.
- The real-server scenarios (`tsbiome`, `file-watcher-filtering`, `vue`, basedpyright/ruff)
  were read, not executed.
