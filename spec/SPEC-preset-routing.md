# Spec: preset-routing — V1

Status: approved 2026-12-04 (round 3: `revision-decisions.md` R0, R6, R9, R10, R12 (C-17), R14 applied). Module id `preset-routing`. Build step 5 (`revision-decisions.md` D14), after `response-aggregation` and `crash-isolation`.
**An override layer on top of response-aggregation** (D8, B-C1). This module owns the `routes` schema, route keys, validation, `--route` and `intercepts` validation (the attribute itself is RA's, R10). It does **not** own strategies, defaults, the pipeline, merges, advertisement or replies: those are `SPEC-response-aggregation` (RA). Names and signatures are CONVENTIONS §Interfaces.
Research: `spec/research/03-preset-routing.md` (§3, §4.4, §7). Line numbers: `kate-improvements` @ e503f74.

## Assumptions

1. **RA has landed.** It provides the pipeline (RA §1), the `Routes` protocol and `NO_ROUTES` default (RA §2), the single meaning of every route word (RA §2 table), `MethodSpec.family` and `.single` (RA §3), `EMPTY` (RA §4), advertisement through `select_targets` (RA §5), the `process_responses` order (RA §6), `LspLogic.intercepts` with its empty default (RA §1, R10), `LspLogic.merge_hover` (RA §2, R9) and `RouteTargetDead` (RA §1). This module fills `self.routes` and validates `intercepts`; it adds no branch to `on_client_request`.
2. **server-spec owns `Preset`** (A-n7, D9) and the label format; this module adds the `routes` key to server-spec's validator when it lands (D9: unknown keys are errors until then). `SpecError` (exit 2) is the config-error type.
3. **core-protocol strips `dynamicRegistration`** (decided). Routing sees static capabilities only.
4. **crash-isolation** supplies the `admits()` liveness clause; `select_targets` raises `RouteTargetDead(label)` for a LABEL route to a dead server and RA's pipeline replies `-32803` (RA §1, R6). `primary` never yields `-32803`.
5. `toml-presets` transliterates `[routes]` from the Python dict defined here (D13). `rass check` prints the static route table from `RouteTable.rows()` (D11).

## Objective

Let a preset author or CLI user override, per feature family, which servers answer, without subclassing `LspLogic`, and fail at startup on a typo instead of misrouting silently. With no routes, behaviour is exactly RA's defaults.

User stories:

- **Kate Python:** formatting and organize-imports from ruff, rename from pyrefly, without fix-all edits from both servers competing. A dict in `kate-python.py`.
- **kate-ts:** `source.fixAll` from ESLint, `source.organizeImports` from vtsls, formatting pinned to vtsls.
- **CLI:** `rass --route format=ruff -- pyrefly lsp -- ruff server`.
- **Preset author:** `'formating'` or `'rufff'` fails at startup with a did-you-mean message.
- **Vue3Logic author:** a class that handles hover itself says so (`intercepts`), and a route that would be ignored is rejected instead of silently losing.

Hover for kate-ts/css/html needs no routes: RA makes hover MERGE by default, so `_mason.hover_to_all` goes away with RA at step 3, not here (R14: the kate-* examples below already have no `hover_to_all`). A preset that wants the old primary-only hover writes `hover = "primary"`; that route **supersedes** RA's class attribute `LspLogic.merge_hover` (R9), which remains the opt-out for logic classes and for steps 3–4.

## Tech Stack

No delta. Standard library only (`difflib` for suggestions).

## Commands

```bash
rass --route format=ruff --route rename=pyrefly -- pyrefly lsp -- ruff server
rass check kate-python          # shows the static route table (check-command)
bash test/route-validation/run.sh
```

## Project Structure

```
src/rassumfrassum/
  routing.py   NEW  RouteTable (implements RA's Routes protocol), parse +
                    validate, code-action kind matching, rows() for rass check
  frassum.py   no new attribute: LspLogic.intercepts is RA's (R10); RouteTable
               is installed as self.routes
  main.py      --route FAMILY=TARGET (repeatable)
  preset.py    read `routes` (dict or routes()) into Preset.routes
  presets/vue.py   Vue3Logic.intercepts = frozenset({'hover', 'signature-help'})
test/<scenario>/   see Testing Strategy
```

## Code Style

No delta. The route table is data; the only code paths are `RouteTable.word()`, `RouteTable.keeps()` and `RouteTable.keeps_kind()`.

```python
class RouteTable:                         # implements strategy.Routes (RA §2)
    def word(self, method, params):       # None → RA default strategy
        fam = method_spec(method).family or (method if method in self.raw else None)
        ...
```

## Design

### 1. Schema

A preset defines a module-level `routes` dict, or `routes()` returning one (for routes that depend on runtime facts, 03 §9.11). Labels are server-spec's (`name`, else executable basename, `#<index>` on collision).

```python
def servers():
    return [{'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp']},
            {'name': 'ruff', 'cmd': ['ruff', 'server']}]

routes = {
    'format': 'ruff',                       # family -> one label
    'rename': 'pyrefly',
    'inlay-hints': 'none',                  # not routed, not advertised
    'tsserver/request': 'primary',          # raw extension method
    'code-action': {'kinds': {'source.organizeImports': 'ruff',
                              'source.fixAll': 'ruff'}},   # '*' and 'to' default to the RA default
}
```

- **Keys:**
  - a **family** name: any `METHODS[m].family` in RA §3 (`hover`, `signature-help`, `document-highlight`, `selection-range`, `inlay-hints`, `definition`, `declaration`, `type-definition`, `implementation`, `references`, `completion`, `code-action`, `workspace-symbols`, `document-symbols`, `rename`, `format`, `format-on-type`, `semantic-tokens`, `will-save`, `code-lens`, `document-links`, `folding`, `linked-editing`, `call-hierarchy`, `type-hierarchy`, `inline-completion`). This list is derived from RA's table, not maintained here.
  - a **raw method** containing `/` that is **not** in `METHODS` (extension methods such as `tsserver/request`).
- **Values:** a route word `primary | first | all | none`, a label, or a list of labels. For `code-action` only, also `{'to'?: VALUE, 'kinds': {KIND_PREFIX | '*': KVALUE}}`, where `KVALUE` is restricted to a label, a list of labels, `none` or `all` (`all` = every label in launch order); `primary` and `first` are not allowed inside `kinds`, because `RouteTable.word()` returns an RA word and has no candidate list to rank.
- The meaning of every value is RA §2. In particular a label list targets **all** named candidates in rank order (not an ordered fallback), and on a single-target family (RA §2) only the highest-ranked one.
- **Precedence:** RA default < preset `routes` < CLI `--route`, merged per key. A CLI `code-action=X` replaces `to` and keeps the preset's `kinds`.

### 2. Applying routes

`RouteTable.word(method, params)`:

1. Find the key: `method_spec(method).family`, or the raw method. No entry → `None` (RA default strategy).
2. Plain entries return their word or label tuple.
3. `code-action` with `kinds` returns the label tuple of §3's request side; with no `context.only` (and for advertisement, `params=None`) it returns the union of all kind targets.

Follow-ups route with their family through RA: `prepareRename` (PAIR) follows `rename`, `rangesFormatting` follows `rangeFormatting`, `semanticTokens/*` share one owner, `*/resolve` keep ORIGIN. Routes never touch ORIGIN, CMD or ALL methods.

### 3. Code-action kinds (A cross-spec 3)

`T(kind)` = targets of the longest matching `kinds` prefix, matched on dot-separated hierarchy (LSP `CodeActionKind`); no match → `'*'`; no `'*'` → `to`; no `to` → RA's default (all candidates). Values inside `kinds` are labels, `none` or `all` only (§1); `all` is every label in launch order.

- **Request side** (`word`): with `context.only` (Eglot's organize-imports sends `["source.organizeImports"]`), for each entry `o` take the union of `T(k)` over keys `k` that are a prefix of `o` or have `o` as prefix, plus `T('*')` if no key is a prefix of `o`. Keep servers whose advertised `codeActionKinds` overlap `o` hierarchically, or that advertise no kinds. This overlap filter is part of the route override in `select_targets` and applies only while a `kinds` route is active; without one, RA's default selection is unchanged.
- **Response side** (`keeps(method, server, action)`, a result element): `False` when `server ∉ T(action.kind)`; kind-less actions and bare `Command`s use `T('*')`. RA calls it in `process_responses` step 2, **before wrapping and command recording** (RA §6), for single and multiple responders alike. Nothing happens in `on_server_response`.
- **Advertisement** (`keeps_kind(server, kind)`, a bare kind string, C-17): `server ∈ T(kind)`. RA applies it to each server's `codeActionKinds` before merging them (RA §5).
- `codeAction/resolve` stays ORIGIN.

### 4. Logic classes that intercept (A-m10, B-Q5)

- `LspLogic.intercepts` (CONVENTIONS; **defined by RA at step 3** with default `frozenset()`, R10) is a `frozenset` of family names that the class handles itself in `on_client_request`. This module adds only the validation below and the `Vue3Logic` declaration.
- **A route key naming an intercepted family is a validation error** (preset or CLI). This replaces round 1's "code beats data": the conflict can no longer exist silently.
- Advertisement for intercepted families is the union of server caps (RA §5, "code wins").
- `Vue3Logic` declares `{'hover', 'signature-help'}` (`presets/vue.py:194-202`). Its own server selection (`caps.get(cap) is not None`) is unchanged. Migrating it onto routes is deferred (A-m12): it needs `all` on signature-help, which RA now defines, but it changes which servers answer.
- The servers such a class returns are filtered through `admits()` and merged by RA's one rule (RA §1, R6/R7), declared or not.
- A class that overrides `on_client_request` without declaring `intercepts` still works (RA §1); the route table cannot detect it. `rass check` shows the route table, not that override.

### 5. No-target replies

Not owned here. An empty target set (route `none`, a live label that is not a candidate because it lacks the capability or is filtered out for the document, a `kinds` request with no owner) replies `EMPTY[method]` (RA §4, B-M12). A LABEL route to a server that is **not in the server list** (for example an optional server that failed to launch) replies `EMPTY[method]` and logs one debug line per (route, label). A LABEL route naming a **dead** server (launched, then exited) is different: `select_targets` raises `RouteTargetDead(label)` and RA's pipeline replies `-32803` `[rass] <label> exited` (RA §1, R6, C-13). For a label list this happens only when its live candidates come out empty. `primary` never yields `-32803`. There is no `-32601` route policy.

### 6. Primary-default families (A-Q6, decided)

Keep `primary`, advertise per pipeline. RA §2 defines `primary` as `cands[:1]`, and candidates already require the capability. So a family whose primary lacks the capability is advertised from, and routed to, the first capable server: the feature works instead of being hidden (round-1 risk) or failing at the primary (today). Switching those defaults to `first` would not fix more: `first` now means fan-out with first non-empty by rank (D8), which adds traffic for no gain on single-answer features.

### 7. Labels without the static capability (B-M7)

The round-1 rationale for "forced" label routes (dynamically registered formatting for ESLint and vscode-css) is deleted. With `dynamicRegistration` stripped, a label route needs the static capability like any other: a server without it is not a candidate, so the request gets `EMPTY` and the capability is not advertised. rass warns once per such route at advertisement (the `initialize` step that calls `select_targets(…, params=None)`), not from `LspLogic.ready()`. The capability checked is the one routing reads: every row of a family, or a raw method key's own row, written or derived from `lspspec` (`textDocument/moniker` → `monikerProvider`, `workspace/willRenameFiles` → `workspace.fileOperations.willRename`); an extension method has none and is not checked (`routes-missing-caps-derived`). Whether vscode-eslint then answers formatting at all is Open Question 1.

### 8. CLI

`--route FAMILY=TARGET`, repeatable, split on the first `=`. `TARGET` is a route word, a label, or comma-separated labels (`hover=pyrefly,ruff`). Code-action `kinds` are preset-only in V1. Labels follow server-spec (`python`, `python#1` for two toy servers). `@label`, Helix synonyms, `default_routes` and `--print-routes` are cut (D8).

### 9. Validation

At startup, after routes are loaded and before servers launch (except the last row). Errors raise `SpecError` (exit 2, message format owned by server-spec).

| Condition | Level | Example |
|---|---|---|
| Unknown family (no `/`) | error | `unknown route key 'formating'; did you mean 'format'?` |
| Raw method that is in `METHODS` (has a family, or is ORIGIN/CMD/ALL/pull diagnostic) | error | `route the 'rename' family instead of textDocument/prepareRename` / `'workspace/executeCommand' cannot be routed` |
| Key names an intercepted family | error | `'hover' is handled by Vue3Logic (intercepts); remove the route` |
| `all` on a single-target family (RA §2) | error | `'format' cannot fan out; choose one server` |
| Unknown single label | error | `route 'format' -> 'rufff': no such server; servers: pyrefly, ruff` |
| Unknown label inside a list | warning, skipped | supports conditional presets (`vue.py:258,261`) |
| Every label in a list unknown, or the list empty | error | `route 'hover': no known server in [a, b]` |
| `kinds` on another family, empty kind key, unknown long-form key, value not str/list/dict | error | `'kinds' is only valid for code-action` |
| `primary` or `first` inside `kinds` | error | `route 'code-action' kinds 'K' -> 'primary': only labels, 'none' or 'all' are allowed inside kinds` |
| `routes` not a dict / `routes()` not returning one | error | `preset kate-python: routes must be a dict` |
| `--route` without `=` or with an empty side | error | `--route expects FAMILY=TARGET` |
| Raw method unknown to LSP: a key in a standard LSP namespace (`textDocument/`, `workspace/`, `window/`, `callHierarchy/`, `typeHierarchy/`, `notebookDocument/`, `$/`) that is not in `METHODS`; other namespaces (`tsserver/request`) route silently; a key with no `/` is the unknown-family error. A key in `lspspec.KNOWN` (any method of the LSP metaModel, e.g. `textDocument/moniker` or a server-to-client method) is known and not warned about (amended 2026-12-07, F-5) | warning | `route key 'textDocument/fooBar' is not a known method; routing it anyway` |
| Label route to a server without the static capability | warning once, at advertisement | §7 |

## Acceptance examples (user presets, spec only)

Editing `~/.config/rassumfrassum` is the user's step ("Ask first"). PATH setup moves to server-spec's `Preset.path_prepend`.

```python
# kate-python.py
def servers():
    return [{'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp']},
            {'name': 'ruff', 'cmd': ['ruff', 'server']}]
routes = {'format': 'ruff', 'rename': 'pyrefly',
          'code-action': {'kinds': {'source.organizeImports': 'ruff',
                                    'source.fixAll': 'ruff'}}}

# kate-ts.py   (hover_to_all already removed at step 3, R14: RA merges hover)
routes = {'format': 'vtsls',
          'code-action': {'kinds': {'source.fixAll': 'eslint',
                                    'source.organizeImports': 'vtsls'}}}
def logic_class():
    return tslint.TypeScriptLogic        # ESLint workspace/configuration only

# kate-css.py / kate-html.py: no routes, no logic_class (hover_to_all gone since step 3).
# kate-vue.py: routes = {'semantic-tokens': 'vue', 'format': 'vue'};
#   logic_class() -> vue.Vue3Logic (intercepts hover, signature-help).
```

## Testing Strategy

New scenarios use toy servers via preset files in the test directory (path load) with dict entries named `s1`…`s3`; the CLI scenario uses server-spec labels (`python`, `python#1`). Assertions are on recorded requests and replies, never on log text; no wall-clock bounds.

| Scenario | Setup | Asserts |
|---|---|---|
| `route-named-format` | s1–s3 all format; `format: s3` | `formatting`, `rangeFormatting` reach only s3; advertised `documentFormattingProvider` is s3's object |
| `route-labels-aggregate` | `hover: [s2, s1]` | both receive hover; reply has s1's block first (rank, not list order) |
| `route-none` | `inlay-hints: none` | `inlayHintProvider` absent; a request gets `EMPTY` (`[]`) and no server sees it |
| `route-first-vs-primary` | primary lacks `codeLensProvider` | default and `primary`: codeLens reaches s2, cap is s2's; `first` on document-highlight fans out |
| `route-label-no-cap` | `format: s2`, s2 has no static `documentFormattingProvider` | cap not advertised; `formatting` gets `null`; no server sees it |
| `codeaction-kinds` | s1, s2 both offer `source.fixAll` and `source.organizeImports`; kinds → s2 | `only:["source.organizeImports"]` reaches s2 only; unfiltered request drops s1's `source.*` but keeps s1's quickfix, also when s2 returns nothing (single-responder path); kept actions carry tokens, dropped ones are not resolvable; `codeAction/resolve` reaches the originator; advertised kinds filtered |
| `route-intercepts` | logic with `intercepts={'hover'}` + `hover: s2` | exit 2 before launch; without the route, hover advertisement is the union and the class's targets answer |
| `route-validation` | one run per §9 error row, `</dev/null` | exit 2; the error names the key (asserted on the stable key/label substring) |
| `preset-routes` | preset `routes()` + CLI `--route rename=s1` | CLI wins its key, preset others, RA defaults elsewhere |
| `route-cli` | `rass --route format=python#1 -- python s1.py -- python s2.py` | formatting reaches the second server only |
| `dead-label-route` | `format: s2`, s2 dies (after crash-isolation) | `formatting` → `-32803` naming `s2` (`RouteTargetDead`); s1 never sees it; `format: primary` with s1 alive is unaffected |
| `route-hover-primary` | `hover: primary`, logic class with `merge_hover = True` | hover reaches s1 only (route supersedes `merge_hover`) |
| `python-routes-real` | real pyrefly + ruff; exit 77 if missing | organize-imports and formatting from ruff, rename from pyrefly |

- `test/routing-helpers/`: plain asserts (pure-function script, R13) for kind prefix matching, `keeps`/`keeps_kind`, CLI parsing, did-you-mean and every §9 validator's message; `route-validation` asserts exit 2 before launch per row.
- Regression: `test/run-all.sh` green with no edits to existing expectations (Behaviour changes (b)), including `vue`, `tslint`, `ruff-organize-imports`, `rename-routing`, `codeaction-aggregation`.
- Manual: `rass check` and `spec/research/lspprobe.py` on the rewritten presets, then Kate.

## Behaviour changes

Built into `capability-map.md` §Behaviour changes, the single sign-off list (R0).

**(a) User-visible changes at step 5**

1. New opt-in preset key `routes` and CLI flag `--route FAMILY=TARGET`. Without them nothing routes differently (RA defaults).
2. New startup errors (exit 2): a preset with an invalid `routes` value, a route naming an intercepted family, `all` on a single-target family, unknown labels or keys. A preset that today defines a module-level `routes` name for its own purposes now fails validation (server-spec's D9 rule already rejected unknown keys).
3. New warnings: unknown labels inside a list, raw methods unknown to LSP, and once after `initialize` a label route to a server without the static capability.
4. `Vue3Logic` declares `intercepts = {'hover', 'signature-help'}`: routes on those families in a `kate-vue` preset are rejected; its advertisement for them stays the union of server caps.
5. `hover = "primary"` routes supersede `LspLogic.merge_hover` (R9).
6. `rass check` shows the static route table for presets that declare `routes` or get `--route` (check-command, R12).

**(b) Existing scenarios whose expectations change at this step**

None. With no `routes` and no `--route`, every existing scenario and every earlier module's scenario keeps its expectation (SC 1). RA's `merge-unit` route-word asserts already use `NO_ROUTES`. The user presets change only when the user applies the migration (`capability-map.md` §Preset migration, R14): `kate-python` and `kate-ts` gain `routes` at step 5; `hover_to_all` was already removed at step 3.

## Boundaries

- **Always:** route keys come from RA's `METHODS`; every route goes through RA's `select_targets`/`process_responses`; validate before launching servers.
- **Ask first:** new route words or keys; rewriting the user's presets for real; adding kinds to the CLI.
- **Never:** define a default table, strategy, merge, empty reply or advertisement rule here; route by `serverInfo.name`; route ORIGIN/CMD/ALL methods; filter code actions outside `process_responses`.

## Success Criteria

1. With no `routes` and no `--route`, every existing scenario and every RA scenario passes unchanged (Behaviour changes (b): none).
2. A label route sends the family's methods only to that server, and advertises its value verbatim (`route-named-format`).
3. Label lists aggregate in rank order (`route-labels-aggregate`); `none` removes the capability and replies `EMPTY` (`route-none`).
4. A family whose primary lacks the capability is answered and advertised by the first capable server (`route-first-vs-primary`).
5. A label route without the static capability is neither advertised nor forwarded (`route-label-no-cap`).
6. Code-action `kinds` restrict request targets (with `only`) and response contents (without), on single- and multi-responder paths, before wrapping (`codeaction-kinds`).
7. A route on an intercepted family fails validation; intercepted families advertise the union (`route-intercepts`). A `hover: primary` route supersedes `merge_hover` (`route-hover-primary`).
8. Every §9 error exits 2 before any server launches (`route-validation`).
9. Precedence is CLI > preset > RA default (`preset-routes`, `route-cli`).
10. The rewritten Kate presets validate with no warnings and `rass check` shows their routes.
11. ruff and basedpyright `standard` pass.
12. A LABEL route to a dead server replies `-32803` via `RouteTargetDead`; a non-candidate live label replies `EMPTY` (`dead-label-route`, `route-label-no-cap`).

## Out of Scope (Deferred)

- `color` family and documentColor/colorPresentation merging — Kate 26.08.3 has no documentColor client (B-B2); RA keeps the `colorProvider` advertisement fix.
- Helix synonyms — no stated user (B-m13).
- `@label` CLI syntax — dict `name` covers it (B-m13).
- `LogicClass.default_routes` — `intercepts` covers the conflict (B-m13).
- `--print-routes` — `rass check` shows routes (A-m11, B-M8, B-C4).
- Vue3Logic migration onto routes — changes answering servers (A-m12).
- CLI `:KIND` suffix — presets cover the user stories.
- Per-server `only`/`except` — a subset of routes (03 §4.5).
- Per-languageId and per-route `merge` overrides — need doc-filters; no user story.
- Runtime fallback chains (try L2 when L1 is empty) — RA's `first` covers it by fan-out.
- `all` for call/type hierarchy — needs ORIGIN items.
- Routes from `initializationOptions` — needs an editor-side story.

## Open Questions

1. **Does vscode-eslint answer `textDocument/formatting` when the client has no `dynamicRegistration`?** It normally registers formatting dynamically (`eslint.format.enable`); with registration stripped it may advertise nothing, so `format: eslint` would yield `EMPTY`. Recommended: check with `rass check` / lspprobe against the user's eslint before any preset routes formatting to it; until then kate-ts pins `format: vtsls`.
2. **Label lists: aggregate (D8) vs ordered fallback (round 1).** Recommended: aggregate, per D8; `first` already gives "first useful answer".
3. ~~Kinds in TOML.~~ **Resolved (round 2):** toml-presets accepts the `code-action` `to`/`kinds` table (D13 amended).
4. **Upstream split.** Recommended: RA's bug fixes upstream first; routes as a separate PR.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| B-B1, B-C1, B-C5 | fixed: override layer; no own defaults, strategies or `DEFAULT_ROUTES` | Assumption 1, §1, §2 |
| B-B2 | fixed: `color` removed; `colorProvider` fix lives in RA | Out of Scope |
| B-M7, A-m18 | fixed: forced-label rationale deleted; labels need the static cap | §7, OQ1 |
| B-M8, A-m11, B-C4 | fixed: `--print-routes` cut; `rass check` shows routes | §8, Out of Scope |
| B-M12, A cross-spec 2, B §5 OQ1 | fixed: no-target reply cites `EMPTY` | §5 |
| A cross-spec 3 | fixed: `kinds` filter in `process_responses` before wrapping | §3 |
| A-m10, B-Q5 | fixed: `intercepts` validation replaces "code beats data" | §4 |
| A-m12 | fixed: `all` defined once in RA; Vue3Logic migration deferred | §4, Out of Scope |
| B-m13 | fixed: Helix synonyms, `@label`, `default_routes` cut | §8, Out of Scope |
| A-n7 | fixed: `Preset` owned by server-spec | Assumption 2 |
| A-Q6 | decided: keep `primary`, advertise per pipeline | §6 |
| A-M5 (routes part) | fixed: no `{to, merge}`, no reserved keys; kinds flagged | §1, OQ3 |
| B §5 OQ3 | agreed: drop `color: all` | Out of Scope |
| A-Q9 (eslint formatting) | open | OQ1 |
| B-m1 (prepareRename, willSave) | moved to RA | RA §3 |
| C-13 (R6) | fixed: dead label → `RouteTargetDead(label)` → `-32803`; non-candidate live label → `EMPTY`; `primary` never `-32803` | Assumption 4, §5, `dead-label-route` |
| C-17 (R12) | fixed: `keeps` for result elements, `keeps_kind(server, kind)` for advertised kinds | §3, Code Style |
| D-05, D-26 (R0) | fixed: Behaviour changes section added (visible changes; no changed scenarios) | Behaviour changes |
| D-07 (R6) | moved: class-made lists filtered through `admits()` in RA §1; noted for intercepting classes | §4 |
| D-08 (R10) | fixed: `LspLogic.intercepts` defined by RA at step 3; this module keeps validation and the `Vue3Logic` declaration | Assumption 1, Project Structure, §4 |
| D §4 missing 2 (R9) | fixed: `hover = "primary"` documented as superseding RA's `merge_hover` | Objective, `route-hover-primary` |
| D §4 missing 1 (R14) | fixed: kate-* examples assume `hover_to_all` removed at step 3; migration lives in capability-map | Acceptance examples, Behaviour changes (b) |
| D §3.4 (preset-routing row) | fixed: new visible output (errors, warnings) listed | Behaviour changes (a) |
| D §4 tests (R13) | fixed: validators and matchers in the pure `routing-helpers` script | Testing |
