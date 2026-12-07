# Spec: doc-filters — V1

Status: approved 2026-12-04 (round 3: targeted amendments per `spec/revision-decisions.md` R0–R14; round 2 revision per D12)

Module id: `doc-filters`, build step 6 (D14). Inherits `spec/CONVENTIONS.md`; names and signatures are cited from its §Interfaces, not restated.
Research: `spec/research/04-language-and-diagnostic-filters.md` (primary); `07-lsp-spec-audit.md` §9 "#4".
Line numbers refer to `kate-improvements` @ `e503f74` (`src/rassumfrassum/frassum.py` unless another file is named). Earlier modules will have moved them; they locate the code, they do not pin it.

## Assumptions

1. `server-spec` has landed. Server entries may be dicts; the label format is the one in CONVENTIONS §Interfaces ("Label format"). Unknown keys are an error (D9). Until this module lands, `languages` etc. fail with "provided by doc-filters, not available yet"; this module adds its keys to the validator.
2. `response-aggregation` has landed and owns the routing pipeline (D8): `candidates()` calls `admits()`, then the route or default strategy picks targets, and "no targets" replies `EMPTY[method]`. This module only adds the document clause to `admits()`.
3. `core-protocol` provides `util.glob_matches(pattern, path, base=None)` (one glob semantics for every caller, R4) and strips `dynamicRegistration` from client capabilities (decided: strip), so servers use static capabilities that rass can route on. `upstream-fixes` U3 fixes the `textDocument/diagnostics` typo.
4. `crash-isolation` adds the liveness clause to `admits()`. Both clauses live in the base `LspLogic.admits` in `frassum.py`, liveness first, then this module's document clause (R6, D-11). `super()` chaining is the rule for preset subclasses only. `response-aggregation` filters server lists returned by an `on_client_request` override through `admits()` before dispatch (R6), so this clause also applies to `Vue3Logic` (kate-vue).
5. No restart exists in V1 (D5), so a `Server` object lives for the whole session. Keying the per-document set by `id(Server)` is therefore safe (recorded for `crash-restart`).
6. Selectors are fixed at startup; no hot reload.

## Objective

Each server sees only the documents it understands, and a preset can drop diagnostics a server gets wrong.

- **US1.** In a shared web instance (vtsls, css, tailwind), the CSS server never sees `.ts` and Tailwind never sees `node_modules/**`, so no bogus diagnostics or `-32603` hover popups.
- **US2.** Existing list-of-argv presets and `rass -- a -- b` behave exactly as today.
- **US3.** A preset author drops a class of diagnostics from one server (by code, source, severity, tags, message or document) without touching that server's own config.
- **US4.** `--no-diagnostic-filters` shows everything the servers sent, for debugging.
- **US5.** An editor languageId (`bash`, `c-sharp`) that differs from the preset's (`shellscript`, `csharp`) still matches. A document no server handles produces one warning, not silence.

Real users today (B-Q3): `kate-ts`/`kate-css`/`kate-html` exclude `node_modules/**` from Tailwind (goto-definition opens `.d.ts` files there); `kate-python` can drop pyrefly's `unused-import`, which duplicates Ruff's F401.

## Tech Stack (delta)

No new dependencies. `re`, `fnmatch.fnmatchcase` (diagnostic codes), `urllib.parse`, and core-protocol's `util.glob_matches`.

## Commands (delta)

```bash
bash test/doc-filter-selector-unit/run.sh      # pure matcher asserts
for t in test/doc-filter-* test/diag-*; do bash "$t/run.sh" || echo "FAIL $t"; done
rass kate-python --no-diagnostic-filters --log-level debug
```

## Project Structure (delta)

```
src/rassumfrassum/docfilter.py   NEW, pure: Selector, DiagRule, parse/validate,
                                 handles(), match_diag(), LANGUAGE_ALIASES
src/rassumfrassum/frassum.py     LspDocument.servers; did* routing by set; admits()
                                 document clause; _admit_diagnostics choke point
src/rassumfrassum/preset.py      read per-server keys and `language_aliases`
src/rassumfrassum/main.py        --no-diagnostic-filters
```

## Code Style (delta)

Matching is pure functions in `docfilter.py`, testable without the harness. `LspLogic` only calls them.

```python
def handles(sel: Selector | None, doc: DocKey) -> bool:
    """True if a server with selector SEL should see DOC (SPEC-doc-filters §2)."""
    if sel is None:                       # legacy/CLI server: everything
        return True
    if any(_filter_matches(f, doc) for f in sel.exclude):
        return False
    return any(_filter_matches(f, doc) for f in sel.include)
```

## Design

### 1. Keys

Per server (added to server-spec's dict validator):

| Key | Type | Meaning |
|---|---|---|
| `languages` | `list[str]` | Sugar for `documents: [{"language": id}, …]`. `"*"` matches any non-empty languageId. |
| `documents` | `list[DocumentFilter]` | LSP `TextDocumentFilter` `{language?, scheme?, pattern?}`, at least one key. OR'ed with `languages`. |
| `exclude` | `list[DocumentFilter]` | Evaluated after include; any match removes the document. |
| `diagnostics` | `{"ignore": [DiagRule]}` | §6. `ignore` is the only V1 sub-key. |

Per preset: module-level `language_aliases = {"mylang": "python"}`.

- None of `languages`/`documents`/`exclude` present → selector `None` → the server handles every document (argv entries, CLI `--` servers; US2).
- Only `exclude` present → include everything.
- `pattern` is a string glob. RelativePattern is deferred.
- Unknown keys are errors (D9). Keys that belong to deferred work say so: `diagnostics.severity` and preset-level `diagnostics.dedup` → "deferred to doc-dedup, not available".

### 2. Matching (`docfilter.py`)

- A document is `DocKey(uri, language_id)`. Every key a `DocumentFilter` sets must match.
- **language:** `canon(f.language) == canon(doc.language_id)`, `canon(x) = aliases.get(x, x)`, `aliases = LANGUAGE_ALIASES | preset.language_aliases`. An empty languageId never matches a language filter. Aliases affect matching only; the forwarded `languageId` is never rewritten.
- **scheme:** exact match on the URI scheme.
- **pattern:** `util.glob_matches(pattern, path)` on the percent-decoded path of `file:` URIs only; never matches `untitled:` etc. Anchoring (base-less, leading `/`, leading `**`) is core-protocol's rule (R4); this module states none of its own. `PurePosixPath.match` is not used: `**` is one segment in `match()` on every Python (A-m5, E4).
  - Windows drive-letter paths (`/C:/…`): path and pattern are casefolded before matching.
- **Built-in `LANGUAGE_ALIASES`** (matching only): `sh`/`bash`/`zsh` → `shellscript`; `c-sharp` → `csharp`; `js` → `javascript`; `jsx`/`js-jsx` → `javascriptreact`; `ts` → `typescript`; `tsx` → `typescriptreact`; `py` → `python`.

### 3. Per-document server set

`LspDocument` gains `servers: set[int]` (`id(Server)`s sent `didOpen` for the URI). `reset_state` (`:274-276`) carries it forward like `text` and `language_id`.

| Client message | Today | V1 |
|---|---|---|
| `didOpen`, URI not tracked | all servers | `targets = [s for s in servers if handles(sel(s), key)]`; record `state.servers`; send to `targets`. If empty, still track the document and `warn` once per languageId: `no server handles languageId 'X' (uri …)`. |
| `didOpen`, URI already tracked (Eglot mode change without `didClose`) | all servers | Forward to the existing `state.servers`, unchanged. The set is fixed by the languageId at first open (B §5). **No synthetic `didClose`.** |
| `didChange` (incl. the `_RANGED_ONLY_SERVERS` reopen) | all servers | `state.servers` only. |
| `didSave`, `willSave` | all servers | `state.servers` only. (`willSaveWaitUntil` is a request: §4.) |
| `didClose` | all servers | `state.servers` only, read before the document is popped. |
| any of the above for an untracked URI | all servers | Unchanged (fail open). |
| `notebookDocument/*` | all servers | Unchanged (notebooks deferred). |

Kate's mode change sends `didClose` then `didOpen`, so it gets a fresh set naturally.

- **First sight.** A URI first seen on a notification other than `didOpen` (e.g. a `didChange` with no prior `didOpen`, which creates an `LspDocument`) gets its set computed lazily with the untracked rule of §4: every server whose `exclude` does not match. With no `exclude` this is every server, so legacy presets do not change.
- **Order.** Per-document sends iterate servers in server (launch) order, filtered by `state.servers` (`[s for s in servers if id(s) in state.servers]`), never in set order.

Invariant: a server never receives `didChange`, `didSave`, `willSave` or `didClose` for a URI unless its latest message for that URI was a `didOpen`.

### 4. `admits()` document clause

Adds the document clause to the base `LspLogic.admits(server, method, params)` (CONVENTIONS §Interfaces), after crash-isolation's liveness clause, in the same method (R6). The clause:

| Case | Result |
|---|---|
| `params is None` (advertisement) or no URI in params (`workspace/*`) | `True` |
| URI from `params.textDocument.uri`, or `params.item.uri` for `callHierarchy/*`/`typeHierarchy/*` follow-ups; URI tracked | `id(server) in state.servers` |
| URI untracked (never opened: peek, definition preview) | `True` unless the server's `exclude` matches the URI. Only `pattern`/`scheme` excludes are evaluated; an exclude filter that sets `language` is skipped (there is no languageId). Language-only selectors cannot be evaluated, so fail open. |

- Resolve requests routed by stash origin are unaffected (response-aggregation).
- With no candidates, response-aggregation replies `EMPTY[method]` (CONVENTIONS §Interfaces). This module defines no empty table and never yields `-32601`.
- `primary` routes and defaults: D8 defines `primary` as `servers[0]` if it is a candidate, else the first candidate. So a `.ts` hover in a preset whose primary handles only Python reaches the first server that handles `.ts`.
- **Class-made lists.** A server list returned by a logic class's `on_client_request` override is filtered through `admits()` before dispatch; an empty result replies `EMPTY[method]` (RA §1, R6). `Vue3Logic`'s hover/signatureHelp to every capable server therefore reaches only servers that were given the document (US1 for kate-vue).
- **PAIR.** PAIR targets are `select_targets(pair_method, spec, cands, params)[:1]` with the request's own `params` (`choose_server(method, params=None)`, R6). So `prepareRename`, `rangesFormatting` and item follow-ups go to an admitted server, the same one the parent method would pick for that document.
- **Sticky owners.** If `owners[owner_key]` (the semantic-tokens owner fixed at `initialize`) is not admitted for this document, there is **no target**: `EMPTY[method]`. rass never falls through to another server, because the client holds only the owner's legend (R6, D-02).

### 5. Diagnostics completeness and pulls

- `_pushdiags_complete` (`:871-879`) changes to `{s for s in state.servers if not dead(s)} <= (pushes | pulls)`, keeping the "at least one push" guard and crash-isolation's liveness clause (C-14): `state.servers` is fixed at first open and can hold a server that has since died, which must not stall the publish. Legacy documents have `state.servers == all`, so nothing changes for them; a filtered document stops waiting for the aggregation timer.
- A server that publishes for a tracked URI it was never opened on (pyrefly project-wide, vtsls `tsconfig.json`) is aggregated as today, but is not a required responder.
- `textDocument/diagnostic` pull targets go through `candidates()`, so `admits()` applies.
- `_pull_and_stream_diags` (`:941-953`) pulls server `s` for a URI only if `id(s)` is in that URI's `servers` (both the changed URI and neighbours).

### 6. Diagnostic filters

**Choke point.** `_admit_diagnostics(server, uri, diags) -> list` is the single entry for server diagnostics on every path:

| Path | Today |
|---|---|
| P1 push, non-streaming, tracked | `:451-504` |
| P2 push, streaming, tracked | `:465-471` |
| P3 push, untracked URI | `:505-514` |
| P4 client pull, per server response | `on_server_response` diagnostic branch (fixed by U3) |
| P5 rass-initiated pull (streaming) | `_pull_and_stream_diags` |

Steps: (1) drop by the server's `diagnostics.ignore`; (2) `self.diagnostic_filter(server, uri, kept)`; (3) hand the result to the existing stale-version check, then response-aggregation's stash and `[label]` attribution. With `--no-diagnostic-filters`, steps 1–2 are skipped.

- Filters run **before** stashing, so a dropped diagnostic is never published and never restorable by response-aggregation's `data` restoration.
- Rules read the effective source (`d.get("source") or server.label`) without writing it. Filtering never rewrites a kept diagnostic.
- **Hook.** `diagnostic_filter(server, uri, diags) -> list[Diagnostic]` (CONVENTIONS §Interfaces); the default returns `diags`. Presets override it via `logic_class`. If it raises, rass logs `warn` once per server and keeps the input list (fail open).
- Each publish with drops logs `debug: [label] ignored N diagnostics for uri`.

**`DiagRule`** (all present fields AND'ed):

| Field | Type | Matches when |
|---|---|---|
| `code` | `str \| int \| list` | `str(d.code)` matches any item: `fnmatchcase` for strings (`"F4*"`), equality for ints (also against the string form) |
| `source` | regex | `re.search` on the effective source |
| `severity` | list of `1..4` or `"error"`/`"warning"`/`"information"`/`"hint"` | `d.severity` is listed; a diagnostic without severity never matches |
| `tags` | `list[1\|2]` | any-of |
| `message` | regex | `re.search` on `message` (`.value` if `MarkupContent`) |
| `documents` | `list[DocumentFilter]` | §2 rules |

- An empty rule is a load error.
- **Safety rail:** a rule without `code` must have a `severity` that excludes `1`/`"error"`, else load fails: `refusing a rule that can hide errors without naming a code; add severity: ['warning','information','hint']`.
- Bad regexes and unknown rule keys are load errors naming the server label and rule index.

### 7. Example (user presets are not edited by this module)

```python
# kate-ts.py — keep Tailwind out of node_modules
JS_TS = ['javascript', 'javascriptreact', 'typescript', 'typescriptreact']
def servers():
    return [
        {'name': 'vtsls', 'cmd': ['vtsls', '--stdio'], 'languages': JS_TS},
        {'name': 'eslint', 'cmd': ['vscode-eslint-language-server', '--stdio'],
         'languages': JS_TS},
        {'name': 'tailwind', 'cmd': ['tailwindcss-language-server', '--stdio'],
         'languages': JS_TS, 'exclude': [{'pattern': '**/node_modules/**'}]},
    ]

# kate-python.py — Ruff owns unused-import
#   {'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp'],
#    'diagnostics': {'ignore': [{'code': 'unused-import'}]}}
# No-rass alternative (research 04 §2.4), in pyproject.toml:
#   [tool.pyrefly.errors]
#   unused-import = "ignore"
```

If Tailwind's `tailwindCSS.includeLanguages` maps an extra id, list that id in Tailwind's `languages` too.

## Behaviour changes

(R0) `capability-map.md` §Behaviour changes is built from this section and is the single sign-off list.

**(a) User-visible changes**

- All new keys (`languages`, `documents`, `exclude`, `diagnostics.ignore`, `language_aliases`) and `--no-diagnostic-filters` are opt-in. A preset with none of them behaves as today.
- **New warning:** when selectors are in use and a `didOpen` matches no server, rass logs `warn` once per languageId: `no server handles languageId 'X' (uri …)`. Requests on that document reply `EMPTY[method]` instead of reaching servers that never saw it.
- With selectors, server lists returned by a logic class (`Vue3Logic`) are filtered by document too (R6), so kate-vue stops sending hover to a server that was not given the document.
- With selectors, a sticky owner (semantic tokens) that does not handle a document gives `EMPTY` for it; no other server answers.
- Config errors for these keys (unknown key, bad regex, empty rule, codeless error-hiding rule, deferred `severity`/`dedup`) exit 2 at startup.

**(b) Existing scenarios whose expectations change at this step**

None. Every existing scenario, including those added by earlier modules (crash-isolation's `crash-*`, response-aggregation's, preset-routing's `dead-label-route`), keeps its expectations: none of them sets a selector key, and `_pushdiags_complete` keeps the liveness clause.

## Testing Strategy

Fake server on `test2.run_toy_server`, `--name N`: publishes `"<N> saw <uri> lang=<id> v=<ver>"` on `didOpen`/`didChange`, records every `textDocument/*` notification (`--record`, harness from upstream-fixes), answers `hover` with `N`. Option `--diags CODE@L:C-C,…`, `--pull`. Selectors come from a `preset.py` in the scenario directory.

| Scenario | Asserts |
|---|---|
| `doc-filter-selector-unit` | Pure: `**` at depth 0, 1 and 3, `{a,b}`, `[!x]`, base-less `*.toml` at depth 3 (core-protocol's rule, reached through `glob_matches`), `untitled:` never matches a pattern, `bash`→`shellscript`, empty languageId, exclude beats include, `None` matches all, Windows casefold, DiagRule AND, safety-rail error, empty-rule error, unknown-key and `severity`/`dedup` "deferred" errors. |
| `doc-filter-routing` | s1 `languages:[python]`, s2 `[typescript]`. `a.py` events reach only s1, `b.ts` only s2; neither records a `didChange`/`didClose` for a URI it never opened. |
| `doc-filter-reopen` | `didOpen x` as python, then `didOpen x` as typescript without `didClose`: only s1 receives both opens; nobody receives a `didClose`. Kate style (`didClose`, `didOpen`): s1 gets the close, s2 the open. |
| `doc-filter-aggregation-latency` | Non-streaming publish for `a.py` contains only s1's diagnostic and arrives before the aggregation timer (one bound, `× TIMEOUT_SCALE`). |
| `doc-filter-empty-result` | Hover, codeAction, `textDocument/diagnostic` on a `.css` document no server handles return `EMPTY[method]` (`null`, `[]`, `{"kind":"full","items":[]}`), no `error`. The warning appears once after two opens. |
| `doc-filter-default-route` | Hover on `b.ts` reaches s2 when primary s1 handles only python. |
| `doc-filter-patterns` | `documents:[{pattern:"**/{pyproject,ruff}.toml"}]` routes `pyproject.toml` to that server only; `exclude **/node_modules/**` blocks `a/node_modules/b/c/x.ts`. |
| `doc-filter-neighbours` | `--stream-diagnostics`, inter-file pull server: after `didChange` on `a.py`, the python-only server is never pulled for neighbour `b.ts`. |
| `doc-filter-paired` | s1 `languages:[a]`, s2 `languages:[b]`, both with `renameProvider: {prepareProvider: true}`. | `prepareRename` and `rename` on a `b` document reach only s2; on an `a` document only s1. Neither records a request for a document it was not opened on. |
| `doc-filter-sticky-owner` | s1 `languages:[python]` and s2 `languages:[typescript]`, both with `semanticTokensProvider`; s1 is the owner. | `semanticTokens/full` on `a.py` is answered by s1; on `b.ts` the reply is `EMPTY` (`null`) and s2 records no semantic-tokens request. |
| `doc-filter-class-list` | A logic class whose `on_client_request` returns every server for hover (the `Vue3Logic` shape); s1 `[python]`, s2 `[typescript]`. | Hover on `b.ts` reaches only s2 and returns its answer, with no `error`; on a `.css` document no server handles, `EMPTY` (`null`). |
| `doc-filter-dead-server` | s1 and s2 `languages:[python]`, s3 `[typescript]`; s2 `--crash-on textDocument/didSave` (after crash-isolation). | After s2's death, a `didChange` on `a.py` gives a non-streaming publish with s1's diagnostic only, before the aggregation timer (one scaled bound). |
| `doc-filter-legacy-unchanged` | Argv preset and CLI `--` with two servers: every server records every `did*`; the publish equals today's. |
| `diag-ignore` | `ignore:[{code:"A"}]`: the client sees only B on P1–P5. With `--no-diagnostic-filters`, A and B. |
| `diag-hook` | `logic_class` overrides `diagnostic_filter` to drop messages containing `noise`. A raising hook keeps everything; the client gets one diagnostic list and rass stays up. |

Regression (see Behaviour changes): `test/run-all.sh` green with no expectation changes, in particular `be-careful-when-merging-dianostics`, `out-of-order-diagnostics`, `late-diagnostics-from-s2`, `neighbour-diagnostics`, `textdocumentsync-*`, `file-watcher-filtering`.
Manual: `spec/research/lspprobe.py` against a `kate-ts` variant with the Tailwind exclude.

## Boundaries

- **Always:** default to the no-selector path; fail open (unknown language, untracked URI, raising hook); filter before stashing; keep the document clause in the base `admits()` after the liveness clause (preset subclasses chain through `super()`); keep crash-isolation's liveness clause in `_pushdiags_complete`.
- **Ask first:** rewriting the forwarded `languageId`; shipping ignore rules in bundled presets; editing the user's presets or `pyproject.toml`.
- **Never:** synthesise client messages (`didClose`/`didOpen`); define an empty-result table (response-aggregation owns `EMPTY`); branch in `on_client_request`; drop severity-1 diagnostics through a rule that names no code; rewrite a kept diagnostic.

## Success Criteria

1. With no selector keys anywhere, all existing scenarios pass unchanged and `doc-filter-legacy-unchanged` passes.
2. `doc-filter-routing`: no server receives a `did*`/`willSave` for a document its selector rejects, nor `didChange`/`didClose` without a prior `didOpen`.
3. `doc-filter-reopen`: no synthetic `didClose`; the set is fixed at first open.
4. `doc-filter-aggregation-latency`: the non-streaming publish for a filtered document holds only the admitted server's diagnostics and arrives before the aggregation timer (one scaled bound). With an admitted server dead, the same holds (`doc-filter-dead-server`).
5. `doc-filter-empty-result`: zero-candidate requests return `EMPTY[method]`, never `-32601`; the warning is once per languageId.
6. Hover on `b.ts` is answered by s2 when primary s1 handles only python (`doc-filter-default-route`). `pyproject.toml` reaches only the server whose pattern names it, and `a/node_modules/b/c/x.ts` never reaches the server that excludes `**/node_modules/**` (`doc-filter-patterns`). Every `doc-filter-selector-unit` assert holds, including `**` at depths 0–3 on every CI Python and the Windows casefold rule on Windows CI.
7. `doc-filter-neighbours`: no pull to a server for a URI outside its set.
8. `diag-ignore` passes on P1–P5; `--no-diagnostic-filters` disables ignore rules and the hook.
9. `diag-hook` passes, including fail-open on a raising hook.
10. Invalid configs fail at startup naming the server label and rule index: unknown key, bad regex, empty rule, codeless error-hiding rule, deferred `severity`/`dedup` keys.
11. `grep -n "PurePosixPath\|lsp_glob" src/rassumfrassum/docfilter.py` finds nothing; pattern matching goes through `util.glob_matches`.
12. ruff and basedpyright (`standard`) clean; `test/run-all.sh` green on 3.10 and 3.14.
13. PAIR follow-ups, sticky owners and class-made lists respect document admission: `prepareRename` follows the document (`doc-filter-paired`); an owner not admitted gives `EMPTY`, never another server (`doc-filter-sticky-owner`); a class-made hover list reaches only admitted servers (`doc-filter-class-list`).

## Out of Scope (Deferred)

Deferred module **`doc-dedup`** (no spec this round). Notes kept for it:
- Cross-server dedup (`prefer`/`drop`/`when`/`range` rules, emit-time shadowing): one user story, and the capability map records a no-rass fix (`[tool.pyrefly.errors] unused-import = "ignore"`) (B-m5).
- Streaming re-send of a loser's token when only the winner changed, and the non-streaming tardy re-send it relies on (`--drop-tardy` disables it): only needed for dedup.
- Code-action re-injection of shadowed diagnostics for their owner: only needed for dedup. Fingerprint `data` restoration (A-M1) is **not** deferred: it moved to response-aggregation (D8) and works without dedup.
- Version-less staleness (A-m6): a list without `version` must be attributed to the docver current at arrival and invalidated on the next `didChange`, else a stale winner shadows a fresh loser. Test with a toy server that omits `version`. Only matters for dedup.
- `diagnostics.severity` overrides: not requested.
- Notebooks (`notebookDocument/*` routing by `notebookDocumentSync`, per-notebook server set): neither Kate nor Eglot sends them.

Other deferrals:
- Recomputing the set when an already-open URI is re-opened with another languageId: needs synthetic `didClose` (rejected, B §5).
- Dynamic `registerCapability` `documentSelector` as routing input, and RelativePattern: `dynamicRegistration` is stripped.
- Embedded static `documentSelector` in capabilities: no observed server sends one.
- Routing `workspace/will*Files` by `fileOperations` filters: done in routing (SPEC-response-aggregation §3, F-4).
- An opt-in per-server `language_map` that rewrites the forwarded languageId, and an extension → languageId fallback: no user yet.
- Filter config via `initializationOptions.rass`, and hot reload: no user yet.
- `workspace/diagnostic` filtering, and per-URI merge for untracked-URI publishes (P3): not observed as a problem.

## Open Questions

1. **Where do `Preset.language_aliases` and the per-server selector/ignore fields live?** CONVENTIONS' `Preset` and `ServerSpec` rows do not list them. *Recommended:* server-spec adds `Preset.language_aliases: dict[str, str]` and a `ServerSpec.doc: DocConfig | None` field (selector + ignore rules) when this module lands; CONVENTIONS is updated first. **Resolved (round 2): CONVENTIONS §Interfaces updated accordingly.**
2. **Expose dropped diagnostics?** *Recommended:* `debug` counts only in V1; a later `rass check` column can list active rules.
3. **Safety rail opt-out (`"allow_errors": true`)?** *Recommended:* no in V1; require a `code`.
4. **Untracked-URI requests: apply `documents` patterns too?** *Recommended:* no, fail open (exclude only). It matches today and avoids empty results in peek/definition previews.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-M1 | Moved: fingerprint `data` restoration to response-aggregation (D8); lean-id path and US3 removed here | Deferred note |
| A-m5 / E4 | Fixed: one matcher, `util.glob_matches` (core-protocol, R4), every Python; `PurePosixPath` banned. The round-2 claim was partial: base-less patterns had no owner rule (C-26) | §2, SC 11 |
| A-m6 | Deferred with dedup, rule recorded | Deferred (`doc-dedup`) |
| A-m18 | Fixed: cite core-protocol's decision (strip) | Assumption 3 |
| A cross-spec 2 | Fixed: no local empty table; cite `EMPTY` | §4 |
| A cross-spec 3 | Fixed: stash/wrap is response-aggregation's; filters run before it | §6 |
| A cross-spec 5 | Fixed: `id(Server)` safe without restart; noted for crash-restart | Assumption 5 |
| A-n7 | Fixed: `Preset` owned by server-spec | Assumption 1, OQ 1 |
| B-B1 / C1 | Fixed: `admits()` clause only; `language_ok`/`doc_candidates` gone | §4 |
| B-M7 | Fixed: dynamic registration stripped; dynamic selectors deferred | Assumption 3, Deferred |
| B-M12 | Fixed: `EMPTY` from response-aggregation | §4, `doc-filter-empty-result` |
| B-m5 | Fixed: dedup, re-send, re-injection, notebooks deferred | Deferred |
| B-m6 | Fixed: unknown keys error; deferred keys say so | §1, SC 10 |
| B-m7 | Fixed: label format cited from CONVENTIONS | Assumption 1 |
| B §5 OQ9 | Fixed: no synthetic `didClose`; set fixed at first open | §3, SC 3 |
| B-C5 | Fixed: revised against D8/D12 and CONVENTIONS | whole spec |
| B-Q2 | Kept streaming paths P2/P5: same choke point, no extra code | §6 |
| B-Q3 | Answered: Tailwind `node_modules` exclude, pyrefly `unused-import` ignore | Objective |
| C-4, C-26 (two glob semantics) | Fixed: `util.glob_matches` is the only matcher; this spec's own `**/` prefix rule removed (R4) | §2, SC 11 |
| C-8, C cross-spec 3 (PAIR and owners ignore admission) | Fixed: PAIR uses the request's `params`; owner not admitted → `EMPTY` (R6) | §4, `doc-filter-paired`, `doc-filter-sticky-owner` |
| C-14, C cross-spec 2 (`_pushdiags_complete` drops liveness) | Fixed: liveness clause kept; crashed-server case added | §5, `doc-filter-dead-server`, SC 4 |
| D-02 (sticky owner filtered out) | Fixed: no target → `EMPTY`, never fall-through | §4, `doc-filter-sticky-owner` |
| D-07 (intercepting classes bypass `admits`) | Fixed: RA filters class-made lists through `admits()`; kate-vue gets document filtering | Assumption 4, §4, `doc-filter-class-list` |
| D-11 (`admits` layering) | Fixed: both clauses in the base `LspLogic.admits`; `super()` for preset subclasses only | Assumption 4, §4, Boundaries |
| D-05, D §3.4 (no behaviour-change rows) | Fixed: Behaviour changes section (R0), incl. the unknown-languageId warning | Behaviour changes |
| D §7 (SC 4 and 6 say only "passes") | Fixed: both state the asserted outcome | SC 4, SC 6 |
