# Spec: response-aggregation — V1

Status: approved 2026-12-04 (round 3: `revision-decisions.md` R0–R13 applied; round 2 kept where not superseded). Module id `response-aggregation`. Build step 3 (`revision-decisions.md` D14): after `upstream-fixes`, `server-spec`, `logging`, `core-protocol`, `check-command`.
**Owner of the routing model** (D8): the pipeline, the strategy table and every method's default, route-word semantics, reply construction, `EMPTY`, payload wrap/stash, resolve tokens, diagnostic `data` restoration, the executeCommand map. Names and signatures are CONVENTIONS §Interfaces; this spec cites them.
Research: `spec/research/02-response-aggregation.md` (primary), 07 P4/P7/P9/P10, 03 §4–§6, 04 §2.3. Line numbers: `kate-improvements` @ e503f74.

## Assumptions

1. `upstream-fixes` landed: U8 (generic list merge = concatenate) and U9 (resolve `data` crash) are the **minimal** fixes; §5 `generic` and §7 `ResolveStash` replace them. U5's `supported()` is now `Server.supports` (server-spec).
2. `server-spec` landed: immutable `Server.label`, `Server.supports(cap)`, logic class as object. Nothing here routes on `server.name`.
3. `core-protocol` landed: ordered dispatch, per-server queues, `protocol.pick_error(items, order)`, `protocol.cancel_stragglers(agg)`, cancellation policy (D6), `dynamicRegistration` stripped from client caps (decided), and the per-request deadline `REQUEST_TIMEOUT_S`, armed **at dispatch** for one target as well as many (R1). So static `Server.caps` is the whole truth for `supports()`.
4. **Rank = launch order.** `LspLogic.__init__` gets `servers` primary first and stores `self._rank`. Every merge sorts by rank, never by arrival.
5. Kate 26.08.3 is the acceptance client, Eglot secondary, lsp-mode documentation-only. Client caps from `initialize` are kept in `self.client_caps`.
6. `crash-isolation` and `doc-filters` land later and only add clauses to the base `LspLogic.admits` (R6); `preset-routing` lands later and only fills `self.routes` and validates `self.intercepts`, which this spec defines (R10).

## Objective

One routing model, written once. Every request goes through one pipeline; every method has one default strategy; what rass advertises is exactly what it routes; merges never crash; resolves always reach the item's origin; and Ruff's per-diagnostic quick fixes work in Kate.

User stories:

1. **Tailwind + vtsls hover (kate-ts/css/html/vue).** Hovering a Tailwind class shows Tailwind's CSS, a TS symbol shows vtsls's type, a symbol both know shows both, vtsls first. Today hover goes to the primary only (`frassum.py:233-234`); `_mason.hover_to_all` falls into `dmerge` where the first arrival wins (02 §1.4). **Acceptance:** works with `hover_to_all` deleted, and Tailwind's latency does not stall vtsls hovers (grace, §10).
2. **Kate completion resolve never hangs.** `_stash_data` (`frassum.py:858-869`) puts a bare int in `data`. Kate stores `data` with `rapidJsonStringify` (`lspclientserver.cpp:881-885`) and re-parses it with `QJsonDocument::fromJson` on resolve (`:1997-2013`); anything that is not an object or array comes back as `[]`. `stash.get([])` raises `TypeError` in the request task (`frassum.py:127`) and no reply is sent. Second cause: `didChange` clears the stash (`frassum.py:264-266`), so lazy resolves miss.
3. **Ruff quick fixes in Kate.** Kate's `Diagnostic` has no `data` field (`diagnostic_types.h:31-38`; parser `lspclientserver.cpp:1044-1087`, serializer `:213-237`). Ruff returns per-diagnostic fixes only when `data` is present (`crates/ruff_server/src/lint.rs:305-331`; review A, E2). So "Ruff (F401): Remove unused import" never appears in Kate today. §8 fixes this.
4. **Multi-server correctness.** `prepareRename` and `rename` hit the same server; the semantic-token legend belongs to the answering server; `false` caps are never advertised; list results never wedge a reader.

## Tech Stack

No delta: standard library only (`enum`, `dataclasses`, `itertools.count`, `copy`).

## Commands

As CONVENTIONS, plus:

```bash
bash test/merge-unit/run.sh          # pure asserts over strategy.py, merge.py, stash.py
bash test/hover-aggregation/run.sh   # any scenario, one at a time
```

## Project Structure

```
src/rassumfrassum/
  strategy.py  NEW  Strategy, MethodSpec, METHODS, CAP_METHODS, EMPTY view,
                    Routes protocol + NO_ROUTES, route-word → targets (§2)
  merge.py     NEW  MERGES (hover, locations, references, completion, inlay,
                    first, per_pos, workspace_symbols, concat, pull_diagnostics,
                    generic),
                    CAP_MERGES / merge_capabilities()
  stash.py     NEW  ResolveStash (tokens, scopes, generations), DiagIndex (§8)
  frassum.py   on_client_request = the pipeline (+ admits() over class-made
               lists); LspLogic.intercepts / merge_hover; RouteTargetDead;
               process_responses = filter,
               normalise, merge, wrap; process_request (async, amended
               2026-12-05 RA-0 b) = param hygiene + §8 + pull bookkeeping;
               _merge_initialize_payloads, _merge_locations, _stash_data and
               the int lean-id path removed; on_server_response stashes nothing
  rassum.py    single responder sends process_responses' result; ready()/grace
               hook; per-method timeout; the inflight `Req` always popped
test/merge-unit/  run.sh + check.py (plain asserts, no processes)
```

Three files because they are pure and testable without processes, and each has one consumer boundary: preset-routing imports `strategy.py`, crash-isolation imports `ResolveStash.drop_server`.

## Code Style

CONVENTIONS, plus: registry entries are data, not `elif` chains; every `MERGES`/`CAP_MERGES` function is total (any JSON in, never raises). `Server.dead: bool = False` is added at step 3 so `admits()` and `RouteTargetDead` type-check; crash-isolation owns setting it (amended 2026-12-05, RA-0 d).

```python
def merge_first(items: list[PayloadItem], ctx: MergeCtx) -> JSON:
    """First non-empty result by rank (items pre-sorted)."""
    for it in items:
        if not is_empty(it.payload):   # None, [], {}, "", Hover/SigHelp shells
            return it.payload
    return copy.deepcopy(ctx.spec.empty)   # EMPTY[method], never the shared object (C-23)
```

## Design

### 1. The pipeline (one place)

`LspLogic.on_client_request(method, params, servers)` is, for every method:

```python
spec = self.method_spec(method)
cands = self.candidates(method, spec, params)         # step 1
try:
    targets = self.select_targets(method, spec, cands, params)   # step 2
except RouteTargetDead as e:                          # LABEL route to a dead server
    return DirectResponse(error={'code': -32803, 'message': f'[rass] {e.label} exited'})
return targets or DirectResponse(payload=copy.deepcopy(spec.empty))  # step 3, no targets
```

1. **Candidates** — `candidates(method, spec, params)`: servers in launch order with `admits(server, method, params)` and `supports(spec.cap[/sub])` (no cap → admission only). `admits()` here returns `True`. **Layering (R6, D-11):** crash-isolation's liveness clause and doc-filters' document clause both live in the base `LspLogic.admits` in `frassum.py`; `super()` chaining is the rule for preset subclasses only. With `params=None` (advertisement) the document clause returns `True`.
2. **Targets** — `select_targets(method, spec, cands, params)`: if `self.routes.word(method, params)` is not `None`, apply that word (§2); else the default strategy of `spec` (§3). Then the per-method prefilter for fan-out targets: completion `triggerCharacter` (existing, `frassum.py:185-197`) and signatureHelp trigger routing (§3). Both filters are `MethodSpec.prefilter` data (a key into a prefilter registry), not method branches, so SC 2's grep holds (amended 2026-12-05, RA-0 a).
3. **Dispatch** — none: reply `EMPTY[method]` (§4). One: forward; the reply goes through `process_responses` (§6). Several: aggregate, then `process_responses`.

The only exception to "no targets → EMPTY" in the pipeline: **`RouteTargetDead(label)`** (R6, C-13). `select_targets` raises it when a LABEL route (one label, or a list whose live candidates come out empty) names a dead server; the pipeline above turns it into `-32803` `[rass] <label> exited`. Owner: this spec (the exception and the reply); crash-isolation supplies liveness. Before crash-isolation lands no server is ever dead, so it never fires. **`primary` never yields `-32803`:** it is `cands[:1]` over live candidates, and primary death exits rass (D5). A label that is merely not a candidate (no capability, filtered by document) is `[]` → `EMPTY`. The dead command owner is a separate rule (§9).

Hooks, exactly as CONVENTIONS §Interfaces: `method_spec(method)`, `admits(server, method, params)`, `candidates(method, spec, params)`, `select_targets(method, spec, cands, params)`, `choose_server(method, params=None)` = `select_targets(method, spec, candidates(method, spec, params), params)[:1]`. `language_ok`, `doc_candidates` and `candidates(method, params, servers)` do not exist.

**Logic classes that intercept** (A-m10, R6, R7, R10). A subclass may still override `on_client_request` for some families and return a server list.
- **Admission (R6, D-07):** rass filters any server list returned by an `on_client_request` override through `admits(server, method, params)` before dispatch; an empty result → `EMPTY[method]`. This is the only rule for class-made lists (it replaces crash-isolation's row-3 special case) and gives `Vue3Logic` (kate-vue) document filtering once doc-filters lands.
- **Merge (R7, D-01), the one rule:** *a fan-out made by a logic class is merged with the method's `merge`; if the method has none, with `generic`.* Every ONE, FIRST and PAIR row of §3 has `merge='first'` (first non-empty by rank); methods with no `METHODS` row (extension methods) and ORIGIN/CMD rows have none and use `generic`. The result goes through `process_responses` like any other.
- **`LspLogic.intercepts: frozenset[str] = frozenset()`** (R10, D-08): defined here, read at step 3. A class lists the families it handles itself; for those, advertisement is the union of server caps (§5). preset-routing (step 5) adds validation (a route may not name an intercepted family) and the `Vue3Logic` declaration.
- Undeclared overrides (`_mason.hover_to_all`, test logic) keep working; their advertisement follows the pipeline.

**[emacs] Fan-out param hygiene (07 P9)** in `process_request` (Kate sends neither token), more than one target only: drop `partialResultToken`; keep `workDoneToken` for the highest-ranked target only (also on `initialize`).

### 2. Route words → targets (hook point for preset-routing)

`self.routes` implements this protocol; the default `NO_ROUTES` returns `None` / `True`. preset-routing fills it; nothing else branches on routes.

```python
class Routes(Protocol):
    def word(self, method: str, params: JSON | None) -> Word | None
    def keeps(self, method: str, server: Server, item: JSON) -> bool  # result element, §6 step 2
    def keeps_kind(self, server: Server, kind: str) -> bool          # advertised kind, §5 (C-17)
Word = Literal['primary', 'first', 'all', 'none'] | tuple[str, ...]  # labels
```

The single definition of each word, applied to `cands`:

| Word | Targets | Reply built by |
|---|---|---|
| `primary` | `cands[:1]`. Candidates are in launch order, so this is `servers[0]` when it is a candidate, else the first candidate. | single responder |
| `first` | all `cands` (single-target families: `cands[:1]`) | FIRST: first non-empty by rank, early dispatch (§10) |
| `all` | all `cands` | `spec.merge` for MERGE/PER_POS methods. **For a FIRST or ONE family, `all` means "all candidates, first non-empty by rank wins"**, i.e. the FIRST rule (A-m12). Invalid on single-target families. |
| `none` | `[]` | `EMPTY[method]` |
| labels | the named servers that are candidates, **in rank order** (not list order); single-target families keep `[:1]` | as `all` |

**Hover-merge opt-out (R9):** `LspLogic.merge_hover: bool = True`. When `False` and no route word applies, `hover` and `signature-help` use the word `primary` (§2 table). From step 5 a route `hover = "primary"` / `signature-help = "primary"` says the same per preset and **supersedes** `merge_hover` (a route word always wins over the class attribute). Bundled presets keep the default.

A label still requires the capability: it is chosen from `cands`. With `dynamicRegistration` stripped, a server without the static capability is not a candidate, so the route yields `[]` → `EMPTY` (and the cap is not advertised).

**Single-target families** (`MethodSpec.single`): `rename`, `format`, `format-on-type`, `semantic-tokens`, `will-save`, `call-hierarchy`, `type-hierarchy`. Their results are edits, legends or items with follow-ups, so they never fan out; `first` there equals `primary`.

### 3. Strategies and the V1 method table

```python
class Strategy(enum.Enum):
    ONE = 'one'          # cands[:1]; sticky owner if owner_key set (owner not in cands → [])
    PAIR = 'pair'        # choose_server(spec.pair, params) if it also supports spec.sub
    MERGE = 'merge'      # all cands; spec.merge
    FIRST = 'first'      # all cands; first non-empty by rank
    PER_POS = 'per-pos'  # all cands; per-index first non-null
    ORIGIN = 'origin'    # resolve: the item's origin (§7)
    CMD = 'cmd'          # executeCommand via commands_map (§9)
    ALL = 'all'          # initialize, shutdown; not routable

@dataclass(frozen=True)
class MethodSpec:
    strategy: Strategy
    family: str | None = None    # route key; None = not routable
    single: bool = False         # §2 single-target family
    cap: str | None = None       # checked with Server.supports
    sub: tuple[str, ...] = ()
    merge: str | None = None     # key into MERGES
    empty: JSON = None           # EMPTY[method] (§4)
    echo: bool = False           # EMPTY is the request's params (amended 2026-12-07, B-5)
    pair: str | None = None
    owner_key: str | None = None
    wrap: Literal['doc', 'global'] | None = None
    timeout_ms: int = 3000
    prefilter: str | None = None  # key into the prefilter registry (amended 2026-12-05, RA-0 a)
```

**LSP requests without a row** get one derived from the LSP metaModel (`strategy.DERIVED`; amended 2026-12-07, B-1): `lspspec.REQUESTS` (written by `tools/gen_lspspec.py`) gives each client-to-server request its `serverCapability` as `cap` and its result shape. An array result → MERGE `concat`, `EMPTY` `[]` (moniker, inlineValue); a `WorkspaceEdit` → MERGE `workspace_edit` (`will*Files`); anything else → ONE (textDocumentContent, `workspace/diagnostic`). They have no family: routes name them by method. `workspace_edit` concatenates `changes` per URI by rank; once any answer has `documentChanges`, every answer's edits go there (`changes` become `TextDocumentEdit`s with `version: null`); `changeAnnotations` merge, the higher rank winning. Before, these went to the first server whether or not it advertised them.

**File operations** (amended 2026-12-07, F-4): a `workspace/will{Create,Rename,Delete}Files` request reaches only the servers whose `workspace.fileOperations.willX.filters` match at least one of its files (a rename's `oldUri`, as VS Code does); none matching → `EMPTY`. A `FileOperationFilter` matches a URI when its `scheme` (if set) is the URI's and its `pattern.glob` matches the URI's decoded path (`util.glob_matches`, casefolded on both sides with `options.ignoreCase`); `pattern.matches` `file`/`folder` is checked only for a `file:` URI that exists (`willCreate` is before the file does). A server whose `filters` is not a list, a request without a `files` list, and a malformed filter or glob all fail open (the server stays a candidate). The files are not narrowed per server, and `did*Files` notifications still reach every server.

Other unknown methods get `MethodSpec(ONE)`: no cap, so `cands[:1]` is `servers[0]` when admitted — today's behaviour. It has no `merge`, so a class-made fan-out of an extension method uses `generic` (§1). Routes may name such a method by its raw name (preset-routing).

**PAIR with params (R6, C-8):** a PAIR target is `select_targets(spec.pair, METHODS[spec.pair], candidates(spec.pair, …, params), params)[:1]` with **this request's** params, so `prepareRename`, `rangesFormatting` and follow-ups pass document admission exactly as their parent does. `params=None` means advertisement only.

**Sticky owners (R6, D-02):** `owners[owner_key]` is fixed at initialize (semantic tokens). If the owner is not in `cands` for this request (dead, or filtered out for this document), there is **no target** → `EMPTY`. It never falls through to another server: that server's legend was never sent to the client. crash-isolation (owner dies) and doc-filters (owner filtered out) each add one scenario.

| Method (`textDocument/` omitted) | Family | Default | Merge / rule | Adv. (§5) |
|---|---|---|---|---|
| hover | hover | MERGE `hover`, 3000 ms, grace §10 | Drop null/error/empty (`{}`, `""`, `[]`, whitespace). One left, or one block left after dedup → the first contributor's payload unchanged. Else normalise each to markdown (MarkupContent markdown as is; plaintext escaped; MarkedString string as is; `{language,value}` fenced; arrays joined), dedup on stripped text, join with `\n\n---\n\n`, one `MarkupContent` (`plaintext` if `hover.contentFormat` lacks markdown). `range` from the first contributor with one. Never `MarkedString[]` (Kate renders by the last element's kind, 02 §2.3). | any-of |
| signatureHelp | signature-help | FIRST, 3000 ms §10 | Non-empty = `signatures` non-empty. With `context.triggerCharacter`, targets are those whose `triggerCharacters ∪ retriggerCharacters` contain it; an empty filter falls back to all. | union |
| documentHighlight | document-highlight | FIRST, 3000 ms §10 | never union | any-of |
| selectionRange | selection-range | PER_POS, 3000 ms §10 | Length = `len(positions)`; index *i* = first non-null `result[i]` by rank; short arrays count as null; all null → `EMPTY`. | any-of |
| inlayHint | inlay-hints | MERGE `inlay`, 2000 ms, wrap doc | Concatenate; dedup on (position, label text, kind); sort by position (Kate glues same-position labels). | per-field |
| definition, declaration, typeDefinition, implementation | same names | MERGE `locations` | Concatenate; dedup on (uri, range). Shape follows client `<m>.linkSupport`: links if true (**[emacs]** up-conversion; Kate does not declare `linkSupport`), else `Location[]`. | any-of |
| references | references | MERGE `references` | Always `Location[]`; dedup on (uri, range). | any-of |
| completion | completion | MERGE `completion`, wrap doc | §6.1. `isIncomplete` = OR. No dedup. `completionProvider: {}` counts. | per-field |
| codeAction | code-action | MERGE `concat`, wrap doc | Concatenate by rank. §8 restores diagnostic `data`. Removes the dead branch (`frassum.py:544-550`) and truthy routing (`:167-168`). | per-field |
| `workspace/symbol` | workspace-symbols | MERGE `workspace_symbols`, wrap global | Concatenate; dedup on (name, kind, containerName, uri, range); mixed shapes allowed. | per-field |
| documentSymbol | document-symbols | ONE | MERGE deferred (shape conversion). | chosen verbatim |
| rename | rename (single) | ONE | Never merge edits. | chosen verbatim |
| prepareRename | rename | PAIR → rename, sub `prepareProvider` | | from rename server |
| formatting, rangeFormatting, onTypeFormatting | format / format / format-on-type (single) | ONE each on its own cap | Fixes `is not None` counting `false` (`frassum.py:199-209`). | chosen verbatim |
| rangesFormatting (3.18) | format | PAIR → rangeFormatting, sub `rangesSupport` | | from that server |
| semanticTokens/full, /full/delta, /range | semantic-tokens (single) | ONE, `owner_key='semanticTokens'` | Owner fixed at initialize; missing `range`/`delta` not advertised. | owner verbatim |
| willSaveWaitUntil | will-save (single) | ONE, cap `textDocumentSync.willSaveWaitUntil` | Today it goes to the primary even if only a secondary has it. | iff owner exists |
| codeLens, documentLink, foldingRange, linkedEditingRange, inlineCompletion | code-lens, document-links, folding, linked-editing, inline-completion | ONE | Merges are V1.1 (Out of Scope). | chosen verbatim |
| prepareCallHierarchy, prepareTypeHierarchy | call-hierarchy, type-hierarchy (single) | ONE | | chosen verbatim |
| `codeLens/resolve`, `documentLink/resolve` | — | PAIR → parent, sub `resolveProvider`, `echo` | The parent's server, if it can resolve; no target, an empty answer, the request deadline or a logic override routing it to nobody → the item as sent, never `null` (amended 2026-12-07, B-5; rassum's own EMPTY replies too, F-2). | — |
| `callHierarchy/*Calls`, `typeHierarchy/super|subtypes`, colorPresentation | — | PAIR → parent | Follow-ups reach the server that produced the item. | — |
| documentColor | — (not routable, B-B2) | ONE | `EMPTY` `[]`, as for colorPresentation: their results are arrays, never null (amended 2026-12-07, B-4) | chosen verbatim (`colorProvider` fix) |
| `completionItem/resolve`, `codeAction/resolve`, `inlayHint/resolve`, `workspaceSymbol/resolve` | — | ORIGIN | §7 | — |
| `workspace/executeCommand` | — | CMD | §9 | union |
| initialize, shutdown | — | ALL | §5 caps merge; shutdown reply is core-protocol's | — |
| diagnostic (pull) | — (not routable) | MERGE `pull_diagnostics`, cap `diagnosticProvider` (D-19) | Concatenate `items` by rank with source attribution, `kind: "full"`, `resultId` elided (today's `frassum.py:652-662`). With more than one candidate the reply is merged even when only one server answered, so no server's `resultId` reaches the client, and `previousResultId` is stripped from the fan-out; an `unchanged` report counts as its server's last full items for the document (amended 2026-12-07, B-2). A single candidate's report passes through, `resultId` included. Its bookkeeping (register `inflight_pulls`, `_pushdiags_complete` check, `frassum.py:212-230`) runs in `process_request` for this method, not in a branch of `on_client_request`; `process_request` is `async` so this bookkeeping can await `_publish_pushdiags` (amended 2026-12-05, RA-0 b). No open document or no candidate → `EMPTY`. | existing |

Rows not marked otherwise (ONE, FIRST, PAIR) carry `merge='first'` (R7). `generic` merge (fallback for class-made fan-outs of methods without a merge, §1; replaces U8): all lists → concatenate, dedup by canonical JSON; all dicts → `dmerge` by rank; mixed or scalar → first non-empty by rank. `process_responses` wraps every named merge in `try/except`: on failure `warn(...)` and use the first non-empty payload by rank.

### 4. Replies: `EMPTY`, errors

- **`EMPTY`** is the table in CONVENTIONS §Interfaces (D8); `MethodSpec.empty` holds the JSON value (`[]`, `{"isIncomplete": false, "items": []}`, `{"kind": "full", "items": []}`, else `null`). It is the reply for **no targets**, for **all successes empty**, and for a read-only request whose `REQUEST_TIMEOUT_S` deadline expired with nothing arrived (R1; the deadline is core-protocol's). Every use returns `copy.deepcopy(spec.empty)`, never the shared object (C-23). It replaces `Literal['null','list']`, today's `{}` default branch and rassum's `-32601` for an empty target list (`rassum.py:458-468`).
- **All targets errored:** `protocol.pick_error(items, order)` with `order` = rank (A-n4, B-M6). Never `{"error": {}}` (`frassum.py:630-632`).
- **Mixed:** merge the successes, log errors at debug; core-protocol's `-32801` rule applies.
- **`{}` is empty** for Hover and SignatureHelp (02 §7.14).
- **Single responder:** errors are forwarded verbatim; successes go through `process_responses`.

### 5. Capability merge and advertisement (replaces `_merge_initialize_payloads`, `frassum.py:771-824`)

`merge_capabilities(payloads_by_rank, logic)` runs once over all `initialize` results sorted by rank (fixes the legend race, 02 §1.2). For each capability `K` with a routed method, `targets_K = select_targets(CAP_METHODS[K], spec, candidates(..., params=None), None)` — the same function routing uses (07 P4) — so a route override changes routing and advertisement together. `CAP_METHODS` is derived from §3's rows: each top-level capability maps to the first row (written, then derived) that has it as `cap` and no `pair`; a capability whose method is ONE gets the chosen-verbatim rule, any other the any-of rule, unless the table below gives it its own (amended 2026-12-07, B-13). A LABEL route to a server that is dead at initialize cannot occur (death before initialize is crash-isolation's), so `RouteTargetDead` is not caught here. If `K`'s family is in `self.intercepts` (§1, default empty), `targets_K` = every server that supports `K` ("code wins", D8). The value is `K`'s rule over `targets_K`; empty `targets_K` → key omitted.

Principles: values failing `supports()` are omitted, never sent as `false`; `workDoneProgress` stripped (all `{}` → `true`); static-registration `id`/`documentSelector` dropped; unknown keys `dmerge`d by rank.

| Rule | Capabilities | Value |
|---|---|---|
| any-of | hover, documentHighlight, selectionRange, definition-likes, references, moniker, inlineValue | `true` if `targets_K` non-empty |
| per-field | `completionProvider` | `triggerCharacters` ordered union; `resolveProvider` any; `allCommitCharacters` highest-ranked only (others copied into their items when `commitCharactersSupport`); `completionItem.labelDetailsSupport` any |
| per-field | `codeActionProvider` | `resolveProvider` any; `codeActionKinds` union of kinds for which `routes.keeps_kind(server, kind)` is true (C-17), omitted if any target is `true` or kind-less; `documentation` union |
| per-field | `inlayHintProvider`, `workspaceSymbolProvider` | `resolveProvider` any |
| union | `signatureHelpProvider` | trigger and retrigger characters, ordered union |
| union | `executeCommandProvider.commands` | ordered dedup union; seeds `commands_map` (§9) |
| chosen verbatim | every ONE/single-family cap (rename, formatting family, onType, documentSymbol, semanticTokens, codeLens, documentLink, foldingRange, colorProvider, linkedEditing, hierarchies, inlineCompletion) | `choose_server(CAP_METHODS[K])`'s value minus `workDoneProgress`. A secondary-only `colorProvider` is now advertised and routed to that secondary (03 §1.4 bug 1). |
| existing | `textDocumentSync` | #55 change-kind logic (`frassum.py:701-715`); `save.includeText`, `willSave` any; `willSaveWaitUntil` iff an owner |
| fixed | `positionEncoding` | `"utf-16"` |
| per-field | `diagnosticProvider` | `interFileDependencies` any; `identifier` only if every target has the same one; `workspaceDiagnostics` false; streaming mode still pops it (`frassum.py:597-598`) (amended 2026-12-07, B-7) |
| any / union | `workspace.workspaceFolders`, `workspace.fileOperations.*` | any; union of `filters` |
| rank-dmerge | `experimental` | primary wins |

`serverInfo` merging stays byte-identical (`test/serverinfo-merge`).

### 6. `process_responses`: the only place payloads are shaped

For every dispatched request (one or several responders), in this order:

1. Sort items by rank; set errors and empties aside (§4).
2. **Route filter:** for list results, drop each element where `self.routes.keeps(method, server, element)` is false. preset-routing's code-action `kinds` filter is this hook; it runs here, before wrapping, and nowhere else (D8, A cross-spec 3).
3. **Normalise** per method (Location shape, hover passthrough, §6.1 completion).
4. **Merge** with `spec.merge` (single responder: identity).
5. **Wrap and record:** replace `data` with tokens (§7) and record emitted commands (§9), on the final items only.
6. All empty → `EMPTY[method]`.

`on_server_response` does no stashing or recording, so tardy, dropped and cancelled replies leave no state (02 §1.3). `rassum.py:676-681` sends `process_responses`' result instead of the raw message.

**6.1 Completion `itemDefaults` (A-Q7, decided).** The **[emacs]** tag covers only the single-responder pass-through (Kate does not declare `itemDefaults`, so a Kate single responder gets none). Materialisation with several responders, or for a client without `itemDefaults` support, is untagged (SC 14) (amended 2026-12-05, RA-0 e).
- **Single responder: pass through.** Servers only send `itemDefaults` when the client declared `completionList.itemDefaults`, and Eglot/lsp-mode do; materialising would multiply payload size. Wrapping: each item with its own `data` gets a token; `itemDefaults.data`, if present, gets one token, and items without `data` stay unwrapped so the client applies the default token.
- **Several responders, or a client that did not declare `itemDefaults` support: materialise** per source list before merging: `commitCharacters`, `insertTextFormat`, `insertTextMode`, `data`; `editRange` → `textEdit` (`InsertReplaceEdit` if insert/replace) with `newText = textEditText ?? label`. 3.18 `applyKind` is numeric and per field (`CompletionList.applyKind: {commitCharacters?, data?}`, `ApplyKind.Replace = 1`, `Merge = 2`): Replace (or absent) → the item's value wins; Merge → union for `commitCharacters`, shallow `{**default, **item}` for `data`. Then drop `itemDefaults` and `applyKind` (A-n3).

### 7. Resolve tokens (replaces U9's minimal fix)

- **Token:** `item.data` becomes `{"$rass": n}`, `n` from a per-process `itertools.count(1)`. An object, because Kate round-trips only objects and arrays (story 2), and Eglot keeps a one-key non-empty object. `id(payload)` is gone (addresses are reused).
- **`ResolveStash`** (`stash.py`): `wrap(item, server, scope) -> token`; `lookup(data) -> StashEntry | None`, total: `None` unless `data` is a dict whose `$rass` is an `int`. Entry = (item snapshot, original `data` or `MISSING`, server, scope, generation). Scopes: `('doc', uri, method)` for completion/codeAction/inlayHint, `('global', method)` for workspace/symbol, `('diag', uri, label)` for diagnostics (§8).
- **Lifetime:** wrapping happens only in §6 step 5 (and for pushed diagnostics, §8). Each dispatched response opens a generation; each scope keeps the newest K (completion 5, diag 2, others 3). `didChange` clears nothing (fixes the lazy-resolve miss); `didClose` drops that URI's `doc` and `diag` scopes; `drop_server(server)` is crash-isolation's purge.
- **Routing a resolve** (parent method `P`, `R(s)` = `s.supports(P.cap + '.resolveProvider')`):
  1. Hit and `R(origin)`: params = `{**snapshot, **params}` (Kate sends only 7 fields), original `data` restored or deleted if `MISSING`, target `[origin]`.
  2. Hit, origin cannot resolve: reply `DirectResponse(params)` (echo, token intact).
  3. Miss (evicted, foreign, `[]`): if exactly one candidate has `R`, send there with `$rass`-shaped `data` removed; else echo. A token never reaches a server.
  4. Response: `data` re-wrapped under the **same** token, entry updated; `command.command` recorded for the origin.

### 8. Diagnostic `data` restoration (A-M1; moved from doc-filters, D8)

Kate drops `data` from every diagnostic it echoes in `codeAction` `context.diagnostics` (story 3). rass already has the server's original.

- **Index (`DiagIndex`):** on every diagnostic list a server publishes (push `publishDiagnostics`, or a full pull report; an `unchanged` report keeps the previous list), store per `(server, uri)` the list of `(fingerprint, original data)`, replacing the previous list. Fingerprint = (`range`, `str(code)` or `None`, `message`, `source` with rass's attribution stripped — the attribution added by `_add_source_attribution`, `frassum.py:1011-1014`, is treated as absent on both sides). Kate normalises `code` to a string and drops `tags`, so neither is compared strictly; `severity` is ignored.
- **Rule**, in `process_request` for `textDocument/codeAction`, on a per-target copy of `params` (never mutate the shared params), for each `context.diagnostics[i]`:
  1. **[emacs]** `data` is a `$rass` token (Eglot, lsp-mode): if the stash entry's server is this target, restore the original; otherwise delete `data`. **This lean-id path is Eglot/lsp-mode only; Kate never echoes `data`.**
  2. `data` absent: look up this target's index for the URI by fingerprint; on a match whose original had `data`, restore it. First match wins.
  3. Otherwise leave the diagnostic unchanged.
- **Empty context:** nothing is injected (dedup and injection are deferred with doc-filters Part B).
- **Default on.** It is the only way Ruff per-diagnostic fixes work in Kate, and it changes nothing for clients that echo `data`.
- Pushed diagnostics are wrapped (`('diag', uri, label)` scope) and indexed at the publish point; this is the one wrap outside `process_responses`, because publishes are notifications.

### 9. executeCommand map

Seeded at initialize from `executeCommandProvider.commands` **first by rank**; on collision the first server keeps it and rass warns `command X: A wins over B` (today the last arrival wins, `frassum.py:589-593`). Commands emitted in dispatched results (code actions, completion items, resolved items) map to their emitter, last emitter wins (`frassum.py:538-543`). An unmapped command has no target → `EMPTY` (`null`).

**Dead command owner → `-32803`** (its own rule, D-23; not `RouteTargetDead`). When a server dies, crash-isolation moves its `commands_map` entries to a **tombstone map** `command → label`. `workspace/executeCommand` for a tombstoned command replies `-32803` `[rass] command '<cmd>' belonged to <label>, which exited` and reaches no other server. Before crash-isolation lands the tombstone map is always empty.

### 10. Aggregation timing and hygiene (`rassum.py`)

- `Session.inflight[req_id]`, the request's `Req` record, is popped on every path: complete, timeout, early dispatch, cancel. (Amended 2026-12-07, F-5: this was the separate `response_aggregations` table of `AggregationState`s, which was never popped; the client's, rass's own and a server's requests are now `Req` records in `Session.inflight`, `rass_reqs` and `server_reqs`.)
- **Hook `logic.ready(method, items, outstanding) -> bool | float`**, called after each arrival. `True` = dispatch now; a float = shorten the remaining wait to that many seconds; `False` = keep waiting.
  - FIRST (and `all`/labels on FIRST/ONE families): `True` once some item is non-empty and every higher-ranked target has answered.
  - **hover, signatureHelp, documentHighlight, selectionRange (R8, D-03):** while the top-ranked target is outstanding the timeout is **3000 ms** (today's `hover_to_all` value; no 1000 ms value exists). Once the top-ranked target has answered non-empty, the others get `HOVER_GRACE_MS` (`ready()` returns `HOVER_GRACE_MS / 1000`; FIRST methods dispatch at once by the rule above). If it answered empty, the 3000 ms bound stands, so a slower secondary (Tailwind) can still supply the only result.
  - Stragglers at early dispatch, grace expiry or timeout get `protocol.cancel_stragglers(agg)`; their late replies are tardy and dropped.
- **Timeouts:** `get_aggregation_timeout_ms` returns `method_spec(method).timeout_ms`, except initialize, publishDiagnostics and the existing CLI values. This **aggregation timer starts at the first arrival** and bounds stragglers after it (unchanged in kind, R1).
- **Nothing arrives (R1, C-1):** core-protocol arms `REQUEST_TIMEOUT_S` at dispatch, for one target and for many; that deadline is core-protocol's, not this spec's. At expiry a read-only request is answered with what arrived merged, or `copy.deepcopy(EMPTY[method])` if nothing; non-idempotent requests (D6 list) get core-protocol's `-32803`. This spec only supplies `EMPTY`.
- **`ready()` is an interface** (D-24): called from `rassum.py`, so it has a CONVENTIONS row; `Strategy`, `MethodSpec` fields and `DiagIndex` stay internal.
- **Test hook:** `LspLogic.stats() -> {'aggregations': int, 'stash': int}` (rassum passes a callable for the first). Read only by scenario-local logic classes; not a client-visible method.

## Behaviour changes

Built into `capability-map.md` §Behaviour changes, the single sign-off list (R0). Each needs explicit sign-off; approving this spec is not that sign-off (D0, B-m8).

**(a) User-visible changes at step 3**

1. hover fans out to every server advertising `hoverProvider` and merges into one `MarkupContent` in rank order; signatureHelp and documentHighlight go to every capable server, first non-empty by rank. Opt-out: `LspLogic.merge_hover = False` (R9), later `hover = "primary"` routes.
2. Timer policy for hover, signatureHelp, documentHighlight, selectionRange: 3000 ms while the top-ranked target is outstanding, then `HOVER_GRACE_MS` (150 ms) for the others once it has answered non-empty (R8). Today: no timer without `hover_to_all`, 3000 ms with it.
3. selectionRange merges per position.
4. Capability-gated routing: a method goes only to servers that advertise its capability. A primary without `hoverProvider` no longer receives hover (today it always does); ONE methods (codeLens, documentLink, foldingRange, documentColor, linkedEditingRange, hierarchies, inlineCompletion, rename, formatting, willSaveWaitUntil) go to the first **capable** server and advertise its value.
5. No target → `EMPTY[method]` success instead of `-32601` (includes an unmapped executeCommand → `null`, a pull for an unopened document, a sticky owner not admitted for this request, and a class-made list that `admits()` empties).
6. A read-only request that times out with nothing arrived (core-protocol's `REQUEST_TIMEOUT_S`) gets `EMPTY[method]` instead of `null` (differs for completion, codeAction, references, inlayHint, workspace symbols, pull diagnostics).
7. `references` is always `Location[]`; definition-likes dedup on (uri, range) (today the URI is ignored, so same-range results from different files collapsed) and follow client `linkSupport` (**[emacs]** up-conversion).
8. `false` capabilities and `workDoneProgress` are no longer advertised.
9. `data` on completion/codeAction/inlayHint/workspace-symbol items and diagnostics is `{"$rass": n}` instead of an int.
10. codeAction targets receive only their own diagnostics' `data`; Kate's data-less diagnostics get their `data` restored (Ruff quick fixes appear).
11. **[emacs]** Completion replies from several servers never carry `itemDefaults`/`applyKind` (materialised).
12. **[emacs]** On fan-out, `partialResultToken` is dropped and `workDoneToken` is kept for the highest-ranked target only.
13. executeCommand collision: the first server by rank keeps the command (warning logged); today the last `initialize` reply to arrive wins.
14. Class-made fan-outs (`hover_to_all`, `Vue3Logic`, test logic) are filtered through `admits()` and merged with the method's merge, else `generic` (R6, R7): e.g. a class fanning out documentHighlight now gets the first non-empty result, not a union.
15. A LABEL route to a dead server replies `-32803` (`RouteTargetDead`); a dead command owner replies `-32803`. Both observable only after crash-isolation (and preset-routing for labels).

**(b) Existing scenarios whose expectations change at this step**

| Scenario (origin) | New expectation |
|---|---|
| `definition-aggregation` (upstream test) | Edited (sign-off: CONVENTIONS "Ask first"): it passes today only because dedup ignores the URI and it asserts `targetUri` without `linkSupport`. `--const` servers return `file:///const.py`, the client declares `definition.linkSupport`, and both servers' links appear. |
| `generic-list-merge` (upstream-fixes U8) | **Unchanged if authored on `workspace/symbol`** (R5): that row merges with `workspace_symbols`, which concatenates; two distinct `SymbolInformation` without `data` both reach the client, deduped on (name, kind, containerName, uri, range). If it still fans out `documentHighlight` (FIRST, `merge='first'`), it changes: the client gets only s1's `[h1]`. |
| `resolve-garbage-data` (upstream-fixes U9) | Unchanged as long as it asserts "both answered" (R11): `data: []` and `{"a":1}` are stash misses; each gets exactly one reply (sent to the only resolver, or echoed). |
| `check-hover-sample` (check-command) | Not changed; the two-server case is added at this step (R12). |
| Earlier-module scenarios that send hover to toy servers (`harness-inbox`, `logic-class-object` with `--logic-class=LspLogic`, `optional-server-missing`, `hung-server-does-not-block`, `pipelined-hover-didchange`, `server-handler-exception`, `client-parse-error`, `client-malformed-params`, `streaming-pull-retrigger-bounded`, `preset-print-stdout`) | Unchanged **only if** their toy servers advertise `hoverProvider` (the `test2` default capabilities are `{}`); otherwise hover gets `null` (change 4). Two servers answering the same text give one block, the first contributor's payload unchanged (§3 hover row). |

Unchanged and green: `slow-initialize`, `serverinfo-merge`, `rename-routing`, `codeaction-aggregation`, `initialize-minimal-capabilities`, `basedpyright+ty-completion-aggregation`, `vue`, `tslint`, `cancel-request` (as on the fork after U2), `basic` (accepts result or error), `drop-tardy-response`, `parallel-server-requests`, `duplicate-response`.

## Testing Strategy

Toy servers (`test2.run_toy_server` plus the `upstream-fixes` harness: inbox, `send_raw`, `--record`). Assertions are on recorded messages and replies, never on log text (A-m14). **Pure first (R13):** merges, selectors, route words and the `EMPTY` table are asserted in the pure-function script `merge-unit` (no processes); a `run.sh` scenario exists only where dispatch, timing, cancellation or a resolve round trip is the behaviour. Scenarios whose subject is an **[emacs]** behaviour are tagged so they can be dropped with it. At most one `TIMEOUT_SCALE`'d bound per test; most have none. Delayed-primary variants prove arrival order is irrelevant.

| Scenario | Asserts |
|---|---|
| `merge-unit` | Every MERGES fn on a shape matrix (null, `{}`, list, dict, string, garbage) never raises; hover table (incl. dedup-to-one → first payload unchanged); `generic` rules; `per_pos`: `[r,null]` + `[x,y]` → `[r,y]`, short array keeps length; `pull_diagnostics` concatenation; every ONE/FIRST/PAIR row has `merge='first'`; one assert per §5 row incl. `keeps_kind`; `lookup([])`, `lookup(5)`, `lookup({"$rass":"x"})` → None; eviction at K; `didChange` evicts nothing; every `METHODS[m].empty` equals the CONVENTIONS `EMPTY` row and two `EMPTY` replies are distinct objects; route-word table §2 incl. `all` on a FIRST family; `merge_hover=False` → hover/signature-help targets `cands[:1]`, and a route word overrides it; `LspLogic.intercepts == frozenset()`; pipeline over fake servers: `RouteTargetDead('s2')` → `-32803` naming `s2`, `primary` with the primary not a candidate → next candidate, never `-32803`; sticky owner not in `cands` → `EMPTY`; PAIR target computed with the request's params. |
| `hover-aggregation` | s1 (delayed) + s2: one markdown, s1's block first, `---`; identical blocks → one; MarkedString + `{language,value}` merged; null+null → `null`; error+error → one error with int `code`; one non-null → byte-identical; `contentFormat:['plaintext']` → plaintext. |
| `hover-grace` | s1 answers non-empty after 100 ms, s2 immediately → both blocks. s1 immediate, s2 after 600 ms → only s1's block, and s2's record shows `$/cancelRequest`. s1 answers after 1500 ms, s2 immediately `null` → s1's block (no 1000 ms cut, R8). s1 immediately `null`, s2 after 600 ms → s2's block (empty top answer opens no grace). |
| `caps-merge-semantics` | `false`+`true` → `true`; `false` only → absent; resolveProvider any; no `workDoneProgress`; trigger chars unioned in order; `prepareProvider` from the rename server; `codeActionKinds` omitted when one is `true`; secondary-only `colorProvider` advertised as s2's and `documentColor` reaches s2. Repeated with s1 delayed: identical. |
| `semantic-tokens-owner` | s1 delayed 500 ms: legend is s1's; `full`, `full/delta`, `range` answered by s1. Primary lacks the cap → owner and legend s2. Scenario logic's `admits` refuses s1 for `b.py` → `semanticTokens/full` on `b.py` gets `null` and s2 never sees it (no fall-through). |
| `list-fanout-no-crash` | Scenario logic fans out `foldingRange` (ONE, `merge='first'`) to both: the reply is s1's list only (R7); it fans out extension method `x/list` (no row → `generic`): deduped concatenation; a later hover is answered. |
| `class-fanout-admits` | Scenario logic returns `[s1, s2]` for hover and its `admits` refuses s2 for `b.py`: on `b.py` only s1's record has the hover; returning `[s2]` alone on `b.py` → `null`, no record has it (R6). |
| `inlayhint-aggregation` | Concatenated, deduped, sorted; `data` is a token; resolve reaches the origin with its original dict `data`; non-resolving origin → echo. |
| `resolve-routing-generalized` | completion/codeAction/inlayHint/workspaceSymbol resolve: origin gets its original `data` (int, string, dict, absent); after `didChange` still the origin; `data: []` and `"junk"` each get exactly one reply; the resolve reply's `data` is a token and a second resolve reaches the origin. |
| `resolve-echo-on-empty` | A silent server advertising codeLens/documentLink `resolveProvider`: both resolves, unanswered by the request deadline, get their params back; a logic override returning `[]` for them does too (F-2). |
| `file-ops-filters` | Two servers with different `fileOperations` filters (scheme, `ignoreCase`, `matches` file/folder): each `will*Files` request reaches only the servers whose filters match one of its files; one matching nobody gets `null` (F-4). |
| `completion-merge-fixes` ([emacs] for the single-responder `itemDefaults` case) | Two servers: `isIncomplete` OR; s1's `itemDefaults.editRange`/`data` on s1's items only; no `itemDefaults`/`applyKind` in the reply; `applyKind.commitCharacters = 2` unions. One server, client declares `itemDefaults`: `itemDefaults` passed through with a tokenised `data`, and resolving a defaulted item reaches the server with the default's original `data`. |
| `first-nonnull-shortcircuit` | documentHighlight and signatureHelp: s1 null + s2 non-null → s2; s1 slow non-null + s2 fast → s1; s1 fast non-null → reply is s1's and s2's record shows `$/cancelRequest`; a trigger char known only to s2 reaches only s2. |
| `workspace-symbol-aggregation` | Rank order, deduped, mixed shapes; `workspaceSymbol/resolve` reaches the origin with no document open. |
| `paired-routing` | Primary lacks rename → `prepareRename` and `rename` reach s2; no `prepareProvider` on s2 → none advertised; `rangesFormatting` follows `rangeFormatting`; `willSaveWaitUntil` reaches its only owner; `codeLens/resolve` reaches the codeLens server. Both have rename + prepare and scenario `admits` refuses s1 for `b.py`: `prepareRename` and `rename` on `b.py` both reach s2 (PAIR uses params, C-8). |
| `location-shape` ([emacs] for the `linkSupport` case) | references → `Location[]`; definition without/with `linkSupport`; single and fan-out paths; same range, different URIs kept. |
| `empty-replies` | No capable server for completion, codeAction, references, `textDocument/diagnostic`, hover → exactly the `EMPTY` rows; all-empty successes → the same values. |
| `executecommand-seeding` | Both list `shared.cmd`, s2 answers initialize first → command reaches s1; advertised list deduped; a command from s2's resolved item reaches s2. |
| `fanout-token-stripping` [emacs] | Fanned hover: no `partialResultToken` anywhere, `workDoneToken` only at s1; single-target rename keeps both. |
| `codeaction-data-restore` | s1 publishes `{code: 401, data: {"fix": 1}}`, s2 publishes an equal-text diagnostic with its own `data`. Client echoes only `range/severity/code:"401"/source/message` (Kate shape): s1's record has `data {"fix":1}` on that diagnostic, s2's has s2's own. Eglot shape (token echoed): owner gets the original, the other target gets no `data`. Unmatched diagnostic forwarded unchanged; empty context forwarded empty. |
| `aggregation-hygiene` | Scenario logic subclass answers a custom request from `stats()`: after 20 fanned hovers incl. timeouts, early dispatches and cancels, `aggregations == 0`; a tardy s2 completion leaves `stash` unchanged. |
| `ruff-codeaction-kate-shape` | Real `ruff server` (exit 77 if missing): `import os`, codeAction echoing F401 in Kate shape → `Ruff (F401): Remove unused import` offered. |

**Existing scenarios:** see Behaviour changes (b); that table is the only list of edits.

**Manual:** `spec/research/lspprobe.py` on copies of `kate-ts`/`kate-css`/`kate-html` with `hover_to_all` removed (the user edits `~/.config`), then Kate: Tailwind hover, TS hover, completion docs while typing, kate-vue colouring, Ruff F401 quick fix from the diagnostics panel.

## Boundaries

- **Always:** merges total and covered in `merge-unit`; rank order, never arrival; routing and advertisement through `select_targets`; new methods as `METHODS` rows; payload shaping only in `process_responses`.
- **Ask first:** changing a `METHODS` default after sign-off; promoting a deferred family; editing `definition-aggregation` beyond the edit above.
- **Never:** fall through from a sticky owner that is not a candidate to another server; let `primary` produce `-32803`; dispatch a class-made list without `admits()`; merge TextEdits/WorkspaceEdits; merge semantic-token legends; send a `$rass` token to a server; let a merge exception escape into `handle_server_messages`; branch on routes outside `select_targets`/`process_responses`.

## Success Criteria

1. `test/run-all.sh` green with the 20 new scenarios and the edits listed in Behaviour changes (b); ruff and basedpyright clean.
2. Every request, pull diagnostics included, passes through `candidates → select_targets → dispatch`. Checked by grep: `grep -nE "method (==|!=|in) " src/rassumfrassum/frassum.py` finds no hit inside `LspLogic.on_client_request`, `candidates` or `select_targets` (per-method behaviour lives in `METHODS` rows, `process_request` and `process_responses`); plus the `merge-unit` pipeline asserts.
3. No-target and all-empty replies equal `EMPTY[method]` (`empty-replies`).
4. Hover over two capable servers is one `MarkupContent` in rank order; a single non-empty result passes through unchanged (`hover-aggregation`).
5. A hover whose top-ranked server answered non-empty is not held for a slow server beyond the grace; a top-ranked server is given 3000 ms (`hover-grace`).
6. Any resolve `data` gets exactly one reply; `[]` and junk never raise (`resolve-routing-generalized`, `merge-unit`).
7. Resolves after `didChange` reach the origin with original `data`; the client only ever sees `{"$rass": n}` tokens.
8. No `false` or `workDoneProgress` in advertised caps; for every V1 method the cap is advertised iff `select_targets(method, …, None)` is non-empty (`caps-merge-semantics`).
9. Legend and `semanticTokens/*` belong to one server regardless of arrival order (`semantic-tokens-owner`).
10. Paired and follow-up methods reach the server whose options were advertised (`paired-routing`).
11. FIRST methods return the highest-ranked non-empty result and cancel stragglers (`first-nonnull-shortcircuit`).
12. `selectionRange` length equals `len(positions)` (`merge-unit`).
13. List fan-out never stops a reader, and class-made fan-outs follow the one merge rule (`list-fanout-no-crash`); class-made lists pass `admits()` (`class-fanout-admits`).
14. Completion from several servers carries no `itemDefaults`; a single responder's `itemDefaults` pass through and resolve (`completion-merge-fixes`).
15. A Kate-shaped code-action context gets the owner's original `data` restored per target (`codeaction-data-restore`), and real Ruff offers the F401 fix (`ruff-codeaction-kate-shape`).
16. `Session.inflight` is empty after requests settle; tardy replies add no stash entries (`aggregation-hygiene`).
17. With `hover_to_all` removed, lspprobe and Kate show merged vtsls+Tailwind hovers, and Kate shows Ruff's per-diagnostic fixes.
18. A sticky owner that is not a candidate gives `EMPTY`, PAIR targets use the request's params, and a dead LABEL target gives `-32803` while `primary` never does (`merge-unit`, `semantic-tokens-owner`, `paired-routing`; `dead-label-route` at preset-routing).

## Out of Scope (Deferred)

- codeLens/documentLink/foldingRange/linkedEditingRange merges — Kate 26.08 sends none (02 §2.2); ONE keeps them correct.
- documentColor/colorPresentation merging — Kate 26.08.3 has no documentColor client (B-B2).
- onTypeFormatting routed by `ch` — ONE owner is consistent.
- Call/type hierarchy fan-out — needs ORIGIN items; Eglot only.
- documentSymbol MERGE — needs shape conversion.
- Dynamic-registration tracking — core-protocol strips `dynamicRegistration`.
- Partial results (#31) — V1 only strips `partialResultToken`.
- Tardy recovery via `*/refresh` — no client need.
- Semantic-token multi-server merge — large; VS Code does not do it.
- Completion/codeAction dedup — same label, different edits.
- Injecting diagnostics into an empty code-action context — with doc-filters' dedup (`doc-dedup`).
- Per-preset timeout knobs — no user story yet.
- `workspace/diagnostic` merging (it is ONE; `workspaceDiagnostics` is never advertised).
- Per-server narrowing of a `will*Files` request's `files`, and `did*Files` filtering — no user yet.

## Open Questions

1. **Opt-out for §8 restoration?** Recommended: no flag in V1; add `--no-restore-diagnostic-data` only if a server misbehaves on restored `data`.
2. **Plaintext hover mixed with markdown.** Recommended: escape metacharacters; no `*label*` attribution (Kate's hover space is small).
3. **Overlay of the stashed item on resolve.** Recommended: yes (Kate sends 7 fields; some servers need `labelDetails`).
4. **Origin cannot resolve: echo or error?** Recommended: echo with the token intact.
5. **Location down-conversion without `linkSupport`.** Recommended: yes (spec-correct; Kate parses both).
6. **Hover MERGE as the default upstream.** In #35 the owner says primary is the default only because he "didn't bother to exhaustively go through all request methods", asks to be told of gaps, and says aggregating across servers is the point of rass (B-m9). Recommended: MERGE by default; propose it upstream as a gap fix. Review D's conditions (3000 ms while the top-ranked target is outstanding, an opt-out from step 3) are met by R8 and `merge_hover` (R9).
7. **Generation sizes K** (completion 5, others 3, diag 2). Recommended: keep; tune only on evidence.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| B-B1, B-C1 | fixed: one pipeline, one table, hooks per CONVENTIONS | §1, §2, §3 |
| B-M6, A-n4 | fixed: `protocol.pick_error`, `protocol.cancel_stragglers` | §4, §10 |
| B-M7, A-m18 | fixed: stripped `dynamicRegistration`; labels need the static cap | Assumption 3, §2 |
| B-M12, A cross-spec 2 | fixed: one `EMPTY` table for no-target and all-empty | §4 |
| A cross-spec 3 | fixed: wrap/stash/kinds filter only in `process_responses` | §6 |
| A-M1, A-Q3 | fixed: fingerprint restoration, default on, Kate-shape scenario; lean-id path Eglot/lsp-mode only | §8, OQ1 |
| A-m10 | fixed: `intercepts` advertisement = union of server caps | §1, §5 |
| A-m12 | fixed: single definition of `all` on FIRST/ONE families | §2 |
| A-m13 | fixed: `HOVER_GRACE_MS` | §10, `hover-grace` |
| A-m14 | fixed: `stats()` hook, no log-text asserts | §10, Testing |
| A-n3 | fixed: numeric per-field `applyKind`, dropped after materialising | §6.1 |
| A-n5 | fixed: `rapidJsonStringify` / `fromJson` cite | Story 2 |
| A-Q6 | fixed: `primary` = `cands[:1]`, so capable secondaries answer and advertise | §2, Behaviour change 4 |
| A-Q7 | decided: pass through for a single responder, materialise when merging | §6.1 |
| B-m1 | fixed: leak, dead codeAction branch, prepareRename, willSaveWaitUntil, semantic-tokens owner owned here | §3, §10 |
| B-m8 | fixed: behaviour-change list for separate sign-off | Behaviour changes |
| B-m9 | fixed: #35 position corrected | OQ6 |
| B-B2 | fixed: documentColor not routable, no merge; `colorProvider` advertisement fix kept | §3, §5 |
| B §5 (hover OQ6) | agreed | OQ6 |
| U8, U9 (D1) | replaced by `generic` and `ResolveStash` | Assumption 1, §3, §7 |
| A-m1 (timing asserts) | fixed: behaviour asserts, ≤ 1 scaled bound | Testing |
| C-1, C-27a (R1) | fixed: the aggregation timer still starts at the first arrival; the dispatch deadline `REQUEST_TIMEOUT_S` is core-protocol's; this spec supplies `EMPTY` as the expiry reply | Assumption 3, §4, §10 |
| C-8 (R6) | fixed: `choose_server(method, params=None)`; PAIR uses the request's params; sticky owner not in `cands` → `EMPTY` | §1, §3, `paired-routing`, `semantic-tokens-owner` |
| C-13, D-10 (R6) | fixed: `select_targets` raises `RouteTargetDead(label)`, the pipeline replies `-32803`; `primary` never does | §1, `merge-unit` |
| C-17 (R12) | fixed: `Routes.keeps_kind(server, kind)` for advertisement; `keeps` only for result elements | §2, §5 |
| C-23 (R12) | fixed: `EMPTY` returned through `copy.deepcopy` | Code Style, §1, §4 |
| D-01 (R7, R5) | fixed: one merge rule in §1; ONE/FIRST/PAIR rows carry `merge='first'`; `list-fanout-no-crash` expects s1's list; U8 `generic-list-merge` survives on `workspace/symbol`, changes if left on documentHighlight | §1, §3, Behaviour changes (b) |
| D-02 (R6) | fixed: sticky owner not a candidate → no target → `EMPTY`, never fall through | §3, Boundaries |
| D-03 (R8) | fixed: 1000 ms removed; 3000 ms while the top-ranked target is outstanding, then `HOVER_GRACE_MS`; listed for sign-off | §3, §10, Behaviour changes (a) 2 |
| D-05, D-26 (R0, R5) | fixed: Behaviour changes split into (a) visible changes incl. review D §3.4 items and (b) changed scenarios incl. earlier modules' | Behaviour changes |
| D-07 (R6) | fixed: lists from `on_client_request` overrides filtered through `admits()`; empty → `EMPTY` | §1, `class-fanout-admits` |
| D-08 (R10) | fixed: `LspLogic.intercepts` defined here with default `frozenset()`; preset-routing keeps validation and `Vue3Logic` | Assumption 6, §1 |
| D-11 (R6) | fixed: both `admits` clauses live in the base method; `super()` for preset subclasses only | §1 |
| D-12 | moved: check-command gates on the preset's `routes` (R12) | check-command |
| D-16 | moved: upstream-fixes U9 asserts "answered" (R11); consistent with §7's miss rule | Behaviour changes (b) |
| D-19 (R6) | fixed: pull diagnostics are a `MethodSpec` row (`pull_diagnostics` merge, bookkeeping in `process_request`); grep-style SC 2 | §3, SC 2 |
| D-20 | moved: stream-diagnostic token from `label` (core-protocol) | core-protocol |
| D-23 (R6) | fixed: "dead command owner → `-32803`" named as its own rule with the tombstone map | §9 |
| D-24 (R12) | fixed: `ready()` is an interface with a CONVENTIONS row | §10 |
| D §4 missing 2 (R9) | fixed: `LspLogic.merge_hover` opt-out from step 3; routes supersede it at step 5 | §2 |
| D §4 scope, D Q1 (R13) | fixed: Eglot/lsp-mode-only items tagged **[emacs]** (token stripping, `linkSupport` up-conversion, `itemDefaults`/`applyKind` materialisation, lean-id path); merges and selectors tested in the pure `merge-unit` script (`selectionrange-perpos` folded into it) | §1, §3, §6.1, §8, Testing |
