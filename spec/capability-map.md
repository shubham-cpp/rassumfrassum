# Capability Map: rass improvements for Kate / Eglot / lsp-mode

Status: **approved (round 3, 2026-12-04)**; **amended 2026-12-05 (S1–S6, plan review E/F, see `tasks/reviews/resolutions.md`), pending sign-off**. Round 1 was approved, then reviewed twice (`spec/reviews/review-A.md`, `review-B.md`; then `review-C.md`, `review-D.md`) and revised under `spec/revision-decisions.md` (D0–D15, then R0–R14). Module specs: `spec/SPEC-<id>.md`. Shared sections, ownership and the normative interface table: `spec/CONVENTIONS.md`.

Branch: `kate-improvements` (local fork of joaotavora/rassumfrassum @ e503f74).
Research backing each module: `spec/research/0N-*.md` (7 reports, ~4.6k lines).

## Why the map differs from the original 6 items

Research showed the six items share foundations that none of them owns, and that item #6 bundles three independent capabilities:

- **Shared foundations.** Items #2, #3, #4 and #5 all need stable server names (today `server.name` is overwritten by `serverInfo.name` at initialize), one "is this capability supported" predicate (today `false` counts as supported, `frassum.py:207`), and the logic class passed as an object (today it is re-imported by dotted name). These become `server-spec`.
- **Protocol bugs found by the LSP 3.18 audit (07)** sit underneath everything:
  - Client message order is not preserved: requests are dispatched in spawned tasks, so a `didChange` overtakes an earlier hover. This also breaks Kate's back-to-back `shutdown`/`exit`.
  - `shutdown` returns `{}`, and `exit` is never forwarded.
  - Cancelled requests are never answered.
  - Registration ids and progress tokens from different servers collide.
  - Pull diagnostics: a `textDocument/diagnostics` typo at `frassum.py:552`, plus upstream #66.

  Crash isolation and aggregation can't be made correct on top of these. They become `core-protocol`.
- **Item #6** (editor integration + logging + TOML presets) is split into `logging`, `toml-presets` and `editor-docs`. They ship and test separately and have different dependencies.

## Modules

| Module id | Responsibility (V1) | Depends on | Research |
|---|---|---|---|
| `upstream-fixes` | Confirmed bugs in two tiers (R11). **Tier 1**, upstream-shaped commits (no U-ids in messages): U3–U12. **Tier 2**, local commits: U1, U2, harness H. Items: lifecycle incl. Kate's id-less `shutdown` (U1), cancel replies (U2), `:552` typo (U3), #66 via PR #67's change (U4), `false` caps (U5), `--quiet-server` drain (U6), `rass` key in didChangeConfiguration (U7), list-merge crash (U8), completion-resolve `data` (U9), help text (U10), errors at `warn` (U11), `--logic-class=` (U12); plus the test-harness extension | — | 07, 06, reviews |
| `server-spec` | `{name, cmd, env, cwd, optional}` entries; immutable labels; `Server.supports`/`matches`; logic class as object; `Preset.path_prepend`; process-group launch (+ Linux PDEATHSIG); launch-failure policy; exception set; `run_multiplexer` without `sys.exit` | upstream-fixes | 03, 05, 06 |
| `logging` | `fatal()` line; `--log-file` / `RASS_LOG_FILE` (sync, warn+ flushed); `--server-stderr=log\|discard\|inherit`, always drained; crash ring buffer; stdout protection; `[label]` attribution | server-spec | 06 |
| `core-protocol` | Ordered dispatcher + per-server writer queues; hung-server detection; client-agnostic shutdown/reap constants, `killpg`, signals; cancellation policy; error precedence; namespacing; watched-files filtering via `util.lsp_glob`; `dynamicRegistration` strip; bounded pull-diagnostic retrigger; `ParseError`; per-request deadline at dispatch (`REQUEST_TIMEOUT_S`); exit path never waits on a stalled pipe; `util.glob_matches`. Eglot/lsp-mode-only items tagged [emacs] | server-spec, logging | 07 |
| `check-command` | Slim `rass check`: pre-flight (binary + shebang under `--path`/`--env-from-systemd`), live `initialize` per server, config sections + null hint, one hover sample per targeted server, per-server `shutdown_ms`, `generic`/`kate` profiles, `--json`, routes section when the preset declares routes | server-spec, logging, core-protocol, harness H | 05 |
| `response-aggregation` | **Single routing model**: pipeline (`admits` → `candidates` → `select_targets`), method defaults, strategies, merges, `EMPTY`, wrap/stash and resolve tokens, diagnostic `data` restoration (Ruff quick fixes in Kate), executeCommand map; `admits` also filters class-made lists, PAIR and sticky owners; `intercepts`, `merge_hover` | core-protocol | 02, 07 |
| `crash-isolation` | Isolation only: death detection (EOF, exit, write error, hung queue), cleanup checklist, `admits()` liveness, signalling; secondary death keeps the session, primary death exits; late secondary at initialize = dead, late primary waited for up to `REQUEST_TIMEOUT_S` then `-32803` (amended 2026-12-05, S1) | core-protocol, response-aggregation | 01 |
| `preset-routing` | Override layer: `routes` (route words, labels, code-action `kinds`), `--route`, `intercepts` validation | response-aggregation | 03 |
| `doc-filters` | Part A selectors, per-document server sets, alias table, `admits()` document clause, `diagnostics.ignore`, `diagnostic_filter` | response-aggregation | 04 |
| `toml-presets` | TOML as a strict transliteration of the owners' dict schemas | server-spec, preset-routing, doc-filters | 06 |
| `editor-docs` | README / `doc/editors.md` for Kate, Eglot, lsp-mode, Neovim, Helix; S0 sections can ship now | the module whose behaviour each section documents | 06, 07 |

### Deferred modules (no spec this round)

| Module id | What | Why deferred |
|---|---|---|
| `crash-restart` | Restart with backoff/budget, replay, generations, `--max-restarts` | Kate already restarts the whole rass; isolation alone removes the user-visible failure. Notes from A-M2, A-M4, A-Q4, B-M11, B-Q7 are kept in `SPEC-crash-isolation.md` Deferred. |
| `doc-dedup` | Cross-server diagnostic dedup, streaming re-send, re-injection, `diagnostics.severity`, version-less staleness | One user story, already covered outside rass (pyrefly config). Notes kept in `SPEC-doc-filters.md` Deferred. |

## Dependency graph

```
upstream-fixes ──► server-spec ──► logging ──► core-protocol ──► response-aggregation ──┬──► crash-isolation
                        │             │                                 │                ├──► preset-routing ──┐
                        └─────────────┴──► check-command (soft: routes) │   (check-command also needs core-protocol)                └──► doc-filters ─────┴──► toml-presets
everything ──► editor-docs (per section)
```

No cycles.

## Build order

0. `upstream-fixes` (each fix a separate commit; tier 1 upstream-shaped, tier 2 local)
1. `server-spec` → `logging` → `core-protocol` (sequential: they touch the same launch and exit lines)
2. `check-command` (slim; verifies everything after it)
3. `response-aggregation`
4. `crash-isolation`
5. `preset-routing`
6. `doc-filters`, `toml-presets`, `editor-docs`

## Behaviour changes (explicit sign-off, separate from spec approval)

The single sign-off list (R0, R5). Each row is copied from the module spec's own `## Behaviour changes` section. Approving a spec does not approve these (D0). Column (b) lists every existing scenario whose expectation changes at that step; a scenario not named here must keep passing unchanged.

| Module (step) | (a) User-visible changes | (b) Scenarios that change |
|---|---|---|
| upstream-fixes (0) | `shutdown` reply is `null` and bypasses logic hooks; rass exits on `exit` (rc 0 after `shutdown`, else 1); Kate's id-less `shutdown` is sent to each server with an id, then `exit`; survivors killed after a bounded reap; *(tier 2, fork only)* a cancelled request gets exactly one reply: `-32800` at once for read-only requests, the server's own reply for the D6 list; `false` caps get no requests; no `rass` key in `didChangeConfiguration`; list-valued fan-outs and resolve with list/dict `data` get answers instead of hanging; `--help` says stream diagnostics "(default: disabled)"; errors visible at `warn`; `--logic-class=X` overrides a preset's class | `test/cancel-request` (fork only): one `-32800` and the two `$/yeahGotIt`, in any order, then silence (amended 2026-12-05, S4) |
| server-spec (1) | Non-colliding labels lose `#N` (`ruff#1` → `ruff`); `false` caps not routed, `{}` caps routed; overlays match label/basename after `initialize`; `Server.name` read-only; config errors and bare-string server entries exit 2 (`rass: fatal: config error:`); nothing is spawned if a non-optional binary or cwd is missing; own process group per server (terminal Ctrl-C reaches only rass); Linux PDEATHSIG; launch errors print `rass: fatal: …`; unknown `--logic-class` name exits 2; for servers without `serverInfo`, the diagnostic `source` fallback and progress/stream token text follow the label (`ruff`, not `ruff#1`) (SS-0, pending sign-off) | none |
| logging (1) | One `rass: fatal:` line per failure, even at `silent`; `[label]` prefix on forwarded log/show messages **only with two or more servers**; preset `print()` goes to stderr; `--log-file` / `RASS_LOG_FILE`; `--server-stderr`; `--quiet-server` becomes a silent alias; crash report at `warn`; minimal SIGTERM handler (143); stderr lines over 64 KiB logged truncated | none |
| core-protocol (1) | `exit` held per server until its `shutdown` reply; a stalled server gets no `exit` and is killed after `EXIT_GRACE_S + TERM_GRACE_S`; with Kate rc is 0 or 143 (Kate ignores it); requests after `shutdown` get `-32600`; **every forwarded request ends within `REQUEST_TIMEOUT_S` = 30 s** (`--request-timeout-ms`), with `null`/`EMPTY` or `-32803` for non-idempotent requests; `$/cancelRequest` to stragglers; error precedence and `[label]` prefix on error messages; rc 1 for a hung server, 143/130 on signals; Ctrl-C reaps process groups; hooks may not await `request_server` inline. `processId` = rass pid (not [emacs]; amended 2026-12-05, S5). [emacs]: watched-files filtering, `dynamicRegistration: false`, namespaced registration ids, `-32700`/`-32600`/`-32603` replies instead of ending the session, `rass-<nonce>-N` request ids. Namespaced progress tokens (`0:w`) | `test/rass-originated-request`: `custom_logic.py` spawns a task (client side unchanged) |
| check-command (2) | New `rass check` subcommand (shadows a preset named `check`); normal sessions unchanged | none |
| response-aggregation (3) | Hover merges by default (opt-out: `merge_hover = False`); signatureHelp / documentHighlight first non-empty over all capable; **hover policy: 3000 ms while the top-ranked server is outstanding, then 150 ms grace after its first non-empty answer** (replaces `hover_to_all`'s 3000 ms; no 1000 ms cut-off); hover only to servers advertising `hoverProvider`; single-target methods go to the first **capable** server, not the primary; no target or deadline expiry → `EMPTY[method]` instead of `-32601`; `references` always `Location[]`, URI-aware dedup; `false` caps and `workDoneProgress` not advertised; item `data` becomes `{"$rass": n}`; diagnostic `data` restored for Kate (Ruff quick fixes); executeCommand collisions: first server by rank wins (was last arrival); class-made fan-outs are filtered by `admits` and merged with the method's merge; dead LABEL route or dead command owner → `-32803`. [emacs]: merged completion has no `itemDefaults`/`applyKind`; `partialResultToken` dropped and `workDoneToken` kept for one target on fan-out | `test/definition-aggregation` (edited, see RA). U8's `generic-list-merge` is authored on `workspace/symbol` and survives |
| crash-isolation (4) | A secondary's death (crash, rc 0 exit, write failure, hang, stdout framing error) no longer ends the session: one Warning `showMessage`; primary death exits 1 with an Error message and crash report; **a secondary that misses the initialize timeout is dead; a late primary gets a WARN and is waited for up to `REQUEST_TIMEOUT_S`, then `-32803` (today both are answered without and ignored for the session)** (amended 2026-12-05, S1/S3); in-flight requests and commands of a dead server get `-32803`; a missing optional server gives one Warning | `test/server-crash`: Warning naming s2, hover answered by s1, rc 0. `hung-server-fatal` (core-protocol): moves its stall to s1 (primary): rc 1, stderr names `s1` and 'stopped reading', no pid alive; the hung secondary is `crash-hung-secondary` (amended 2026-12-05, CI-0 (b)). *(Added at planning, after approval:)* `drop-tardy-response`: s2 misses `--initialize-timeout-ms $(scaled_ms 500)` (s2 `--initialize-delay $(scaled_ms 2000)`; amended 2026-12-05, CI-0 (d)), so it is now dead: the client must read one Warning `showMessage` and one Warning `logMessage` naming s2 (any order) before `assert_no_message_pending`; a second phase keeps a tardy non-`initialize` response so `--drop-tardy` stays covered (amended 2026-12-05, S2) |
| preset-routing (5) | Opt-in `routes` / `--route`; new exit-2 config errors and warnings; `Vue3Logic` declares `intercepts`; a `hover` route overrides `merge_hover`; `rass check` shows routes | none |
| doc-filters (6) | Opt-in selectors: `EMPTY` for documents a server does not handle, also for class-made lists (Vue3Logic) and sticky owners; unknown-languageId warning; bad filter config exits 2 | none |
| toml-presets (6) | `NAME.toml` presets discovered; `.toml` and `.py` of the same name in one dir is an error (exit 2); a user `.toml` shadows a bundled `.py` | none |
| editor-docs (6) | Documentation only | none |

## Preset migration (R14)

What happens to `~/.config/rassumfrassum/{_mason.py, kate-*.py}` at each step. Every step keeps the old files working; the edits are optional clean-ups the user makes (CONVENTIONS: touching `~/.config/rassumfrassum` needs approval).

| Step | Lands | Edit to the user's presets |
|---|---|---|
| 0 | U12 (logic class re-import fixed) | `_mason.hover_to_all`: delete the `globals()[name] = …` publishing and the `__name__` rename. |
| 1 | server-spec `Preset.path_prepend` | Each `kate-*.py`: replace `_mason.setup_path()` with `path_prepend = [_mason.MASON_BIN]`; `setup_path` goes. |
| 3 | response-aggregation (hover merge) | `kate-css`, `kate-html`: drop `logic_class()` entirely. `kate-ts`: `logic_class()` returns `tslint.TypeScriptLogic`. `hover_to_all` goes, leaving `_mason.py` with `MASON_BIN` and `MASON_TSDK` only. `kate-vue` and `kate-python` unchanged. |
| 5 | preset-routing | `kate-python`: `format` → ruff, `rename` → pyrefly, code-action kinds `source.organizeImports` and `source.fixAll` → ruff (SPEC-preset-routing examples). `kate-ts`: `source.fixAll` → eslint, `source.organizeImports` → vtsls, `format: vtsls`. `kate-vue`: `routes = {'semantic-tokens': 'vue', 'format': 'vue'}`. |
| 6 | doc-filters, toml-presets | `kate-ts`/`kate-css`/`kate-html`: exclude `node_modules/**` from Tailwind. Optionally convert `kate-css`, `kate-html`, `kate-python`, `kate-ts` to `.toml` (the `.py` must then be trashed, not kept beside it); `kate-vue` stays Python. |

## Cross-cutting decisions this map assumes

1. **Fork-first, upstream-friendly.** Work lands on the local `kate-improvements` branch and is used via the editable install. `upstream-fixes` is the slice meant for upstream; feature modules may become separate PRs later. Nothing is pushed or proposed upstream without asking.
2. **Python 3.10 stays supported.** TOML presets use `tomllib` on 3.11+ and give a clear error on 3.10 rather than adding a dependency (decided in `toml-presets`). *Superseded 2026-12-07: rass requires Python ≥ 3.11, so `tomllib` is always available and the 3.10 error path is gone.*
3. **Backward compatibility is a hard requirement.** Existing list-of-argv presets, `--` CLI syntax, bundled presets and all 33 existing `test/` scenarios keep working. Expectation changes are allowed only where they appear in §Behaviour changes below, by name.
4. **Testing** uses the existing harness: `test/<scenario>/run.sh` with the `test2.py` fake server, plus `test/run-all.sh`. No new test framework.
5. **Kate is the primary acceptance target.** Eglot/lsp-mode items stay in V1 (the original request names emacs-lsp) but are tagged [emacs] in their specs, so they can land last or be dropped without touching the rest (R13). lsp-mode is documentation-only.

## Outside rass (no module needed)

The research found two fixes for the user's current setup that need no rass change:

- **Duplicate unused-import diagnostic:** add `[tool.pyrefly.errors] unused-import = "ignore"` per project (verified in 04).
- **Vue entry:** add `"initializationOptions": null` to the Kate vue entry so Kate's built-in `hybridMode:false` defaults are not merged in (06, F9).
