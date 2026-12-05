# 02 — Aggregate more request types (response aggregation)

Research for improvement #2. **No code was changed.** I ran experiments with toy servers through `test/yoyo.py` in `/tmp/rass02-exp`. I dumped real-server capabilities in `/tmp/rass02-caps`. I read client sources in `/tmp/rass02-src`:

- Kate `addons/lspclient` at tag v26.08.3
- Eglot 1.26 (`eglot.el`)
- lsp-mode (master, shallow clone)

Line numbers refer to branch `kate-improvements` at the time of writing.

Legend used throughout:

- **K** = Kate, **E** = Eglot, **L** = lsp-mode.
- "Primary" = `servers[0]`.
- "Priority order" = the server order given on the command line or in the preset (primary first).
- **[exp]** = observed in a /tmp experiment.
- **[src]** = read in source.
- **[mem]** = recalled from memory and not verified. VS Code behaviour is only ever [mem].

---

## 1. Current behavior (file:line)

### 1.1 Request routing — `LspLogic.on_client_request` (`src/rassumfrassum/frassum.py:110-234`)

| Lines | Method(s) | Routing | Notes |
|---|---|---|---|
| 126-139 | `*resolve` (any method ending in `resolve`) | `self.stash.get(params['data'])`. On a hit with original data: restore it and route to the original server. On a hit with data None: `DirectResponse(stashed payload)` (echo, the server is never asked). Otherwise `[]`, which gives a "no servers" error. | Key is `cast(int, …)`. Dict or list `data` → `TypeError: unhashable` **[exp]**. The exception kills the `handle_client_request` task and the client never gets a response (hang). |
| 142-160 | `initialize` | all servers | Forces `positionEncodings=['utf-16']`. Handles `$streamingDiagnostics`. |
| 163 | `shutdown` | all | |
| 167-168 | `codeAction` | servers with **truthy** `codeActionProvider` | `{}` is falsy, so a server that declares `codeActionProvider: {}` is excluded. |
| 171-178 | definition/typeDefinition/implementation/declaration/references | servers with `caps.get(cap) is not None` | `False` counts as supported. |
| 180-182 | `workspace/executeCommand` | `commands_map[command]`, else primary | |
| 185-197 | `completion` | **truthy** `completionProvider`, filtered by `triggerCharacter` | `completionProvider: {}` is excluded **[exp]**: only s2's items came back. |
| 200-209 | rename/formatting/rangeFormatting/documentSymbol | first server with `is not None` | Does not cover `prepareRename`, which falls to the default (primary). So prepareRename and rename can hit **different servers**. |
| 212-231 | `textDocument/diagnostic` | servers with diagnosticProvider | Out of scope here. |
| 233-234 | everything else | `[servers[0]]` (primary only) | Safe default. Presets that widen it (Vue3Logic hover/signatureHelp, `_mason.hover_to_all`) fall into the generic dmerge below. |

The truthy checks and the `is not None` checks are inconsistent. Neither treats `false` as unsupported while treating `{}` as supported. PR #45 ("treat capability {} as supported") is related upstream.

### 1.2 Response side

- **`on_server_response`** (`frassum.py:516-598`):
  - Returns early on an empty payload or an error (527).
  - Stashes codeAction items and fills `commands_map` (531-543). There is a dead duplicate `elif codeAction` branch (544-550).
  - The pull-diagnostic branch tests `'textDocument/diagnostics'`, plural (552). It never matches, so non-streaming pull responses are never stashed and `resultId` is never recorded. This is a bug outside #2's scope, but it is noted here.
  - Stashes completion items (562-573). `initialize` bookkeeping is at 576-598.
- **`process_responses`** (`frassum.py:612-727`):
  - **All responses are errors (630-632):** `res = items[0].payload; is_error = True`. Execution then *falls through*. Items are filtered (635), so every branch except `initialize` (693) recomputes `res` from an empty list. The client gets `{"error": {}}` or `{"error": []}`, which is malformed and has no `code` **[exp]**.
  - Null or empty payloads are filtered out (635). For the default branch, all-null becomes `{"result": {}}` instead of `null` **[exp]**. For completion, all-null becomes `{}`, a CompletionList without `items`.
  - Locations (637-649) go through `_merge_locations` (826-856):
    - Every result is converted to `LocationLink`, **including `references`** (spec: `Location[]` only) and including clients that did not declare `linkSupport`. Kate declares none, but `parseDocumentLocation` falls back to parsing links (lspclientserver.cpp 820-833).
    - Dedup is by `targetSelectionRange`.
  - Diagnostics (651-664) are concatenated with a forced `kind: full`. `resultId` is elided (FIXME 659).
  - codeAction (665-670) is concatenated.
  - Completion (672-682) uses `dmerge` (FIXME 677):
    - `isIncomplete` takes d1's value instead of an OR.
    - `itemDefaults` are dict-merged across servers, so server A's `editRange`/`insertTextFormat`/`data` defaults are applied to B's items.
  - initialize (684-715) uses `_merge_initialize_payloads` and then text-sync logic.
  - **Default (720-725):** `reduce(dmerge, items, {})`.
    - Hover-like dict results get a nondeterministic winner (below).
    - **List results crash.** `dmerge({}, [..])` raises `AttributeError: 'list' object has no attribute 'items'` inside `handle_server_messages`. The generic handler at rassum.py:699-701 logs it and *exits that server's read loop*, so rass is wedged for that server **[exp: foldingRange fan-out]**.
- **`_merge_initialize_payloads`** (`frassum.py:771-824`):
  - Iterates `new.items()` in **response arrival order** (`ag.aggregate` is an arrival-ordered dict). `primary_payload` is used only for serverInfo ordering.
  - Rule: replace if the current value `is None`, or if the current value is scalar and the new one is not. Otherwise, if both are dicts and the cap is not `semanticTokensProvider`, dmerge (which keeps d1 on a scalar conflict).
  - Consequences **[exp]**:
    - `renameProvider:false` on the first responder shadows `true` from the second.
    - `codeLensProvider {resolveProvider:false}` + `{resolveProvider:true}` gives `false`. Resolve is lost.
    - `inlayHintProvider: true` + `{resolveProvider:true}` gives `{resolveProvider:true}`. Resolve is falsely advertised for the server that cannot resolve.
    - `hoverProvider: true` + `{workDoneProgress:true}` gives `{workDoneProgress:true}` (the FIXME at 793-800).
    - **semanticTokens legend race:** with the primary delayed 0.5s, the advertised legend was s2's (`['type-of-s2']`), but `semanticTokens/full` is routed to the primary (default). The client decodes s1's token ints with s2's legend. This matters for **kate-vue**, where vue-ls and vtsls both provide semanticTokens.
    - `executeCommandProvider.commands` are concatenated by dmerge without dedup.
- **`_stash_data`** (`frassum.py:858-869`):
  - `lean_id = id(payload)` (a CPython address int). `stash[lean_id] = (payload, original_data, server)` and `payload['data'] = lean_id`, so the stashed payload is mutated too.
  - Tracked in `LspDocument.stashed_items`.
  - Cleared on **didClose and on didChange** via `close_state`/`reset_state` (`frassum.py:245-266`). Consequence **[exp]**: a completion/codeAction resolve sent after any keystroke misses the stash. It is routed to the primary with the raw int as `data` (`resolved-by-s1 data=139856562542464`).
  - Only completion and codeAction (and diagnostics data, 955-957) are stashed. codeLens/inlayHint/documentLink/workspaceSymbol `data` passes through raw, so their resolves always go to the primary.

### 1.3 Transport and aggregation (`src/rassumfrassum/rassum.py`)

- `AggregationState` is at 63-72. `response_aggregations` (156) entries are **never popped**, so they leak every aggregated payload for the life of the process. `inflight_requests` is at 159.
- `_start_aggregation` (349-375) arms `send_whatever_is_there`. It sleeps `get_aggregation_timeout_ms(method)` and then `_respond_to_client`s. The timeouts (`frassum.py:600-610`) are 3000 ms by default, 1000 ms for diagnostics, and 20000 ms for initialize (`--initialize-timeout-ms`).
- `_continue_aggregation` (377-404) drops tardy responses once dispatched. Their `on_server_response` side effects (stashing) have *already* run (rassum.py:663-669), which leaks stash entries.
- `$/cancelRequest` (487-500) pops `inflight_requests` and forwards the cancel to target servers. Later responses are dropped at 655-658, so **no response is ever sent for a cancelled request**, and `test/cancel-request` asserts exactly that. If the cancel arrives *after* the first fan-out response, the timeout task is not cancelled. It still fires at 3 s and sends a response for a cancelled id **[exp]**.
- **Single-responder fast path** (676-681): `logic.process_responses(method, [item])` is called but its result is **discarded**, and the raw server message is forwarded. Any normalization (LocationLink→Location, hover normalization, completion fixes) is therefore skipped whenever only one server was targeted. Stashing still works because `on_server_response` mutates `msg` in place.
- `handle_client_request` (406-468) runs as a task (520-522). An exception in `on_client_request` (e.g. the unhashable stash key) kills it silently, and the client never gets a reply.
- Server notifications (including `$/progress`) are forwarded verbatim. Server progress tokens from different servers can collide. `window/workDoneProgress/create` and `client/registerCapability` are forwarded. Only `didChangeWatchedFiles` registrations are tracked (`frassum.py:415-442`); other dynamic registrations never reach `Server.caps`.
- `--drop-tardy` (main.py) only affects diagnostics. README 308-313 suggests more.

### 1.4 Hover fan-out today (Vue3Logic `presets/vue.py:198-202`, `_mason.hover_to_all`) [exp]

| Server responses | Client receives |
|---|---|
| null + null | `{"result": {}}` (should be `null`) |
| `"str"` (MarkedString) + MarkupContent | MarkupContent only (the string is dropped) |
| MarkupContent + MarkupContent | **first to arrive** wins. The other is silently lost, and which one wins is nondeterministic. |
| MarkedString[] + MarkedString[] | concatenated in arrival order |
| error + error | `{"error": {}}` (malformed) |

kate-css, kate-html, kate-ts and kate-vue are affected today.

### 1.5 Kate + rass completion resolve is broken by the int lean id [src]

1. Kate stores each item's `data` as `QJsonDocument(data).toJson()` bytes (lspclientserver.cpp 880-896).
2. On resolve it does `QJsonDocument::fromJson(c.data)` and sends `.object()` if that is an object, else `.array()` (1997-2013).
3. A bare integer is not a valid JSON *document* for QJsonDocument. I verified this with PyQt6 6.11.2: `QJsonDocument.fromJson(b'139856562542464')` is null, and `.array()` is `[]`.
4. So Kate sends `data: []`, and `self.stash.get([])` raises `TypeError` (unhashable). The resolve request never gets a response.

This is inferred from source plus the Qt check; I did not run it inside Kate. Kate's resolve request also only carries `label/detail/insertText/sortText/textEdit/kind/data` (1997-2013).

**Design consequence:** rass's lean token must be a JSON **object**.

---

## 2. Method classification

### 2.1 Strategies

| Code | Meaning |
|---|---|
| **ONE** | Send to a single server: the first *supporting* server in priority order (a preset may override). There is no fan-out. |
| **MERGE** | Fan out to all supporting servers. Wait for all of them, or for the timeout. Merge in **priority order**, not arrival order. |
| **FIRST** | Fan out to all supporting servers. Answer with the first non-empty result in priority order. **Short-circuit:** respond as soon as server *i* has a non-empty answer and every server before *i* has answered empty, errored, or been dropped. A non-empty answer from a lower-priority server alone does not trigger the response, because a higher-priority server could still answer. |
| **PER-POS** | Like FIRST, but applied per element of a positional array (`selectionRange`). |
| **ORIGIN** | Route to the server that produced the item, found via the stash token in `data`. |
| **PAIR** | Route to the server that the paired request would use (`prepareRename` → rename server). |
| **CMD** | Route via `commands_map`. |
| **ALL** | Broadcast and synthesize a result (`shutdown`). |

"Supporting" means `supported(server, capKey)`:

- The static or dynamic capability value is present, not `None`, and not `False`.
- `{}` and `true` both count as supported.
- Dynamic registrations count too (section 3.4).

Priority levels:

- **P0**: a bug the user hits now, or infrastructure that V1 depends on.
- **P1**: V1 method.
- **P2**: deferred, or V1-stretch where the infrastructure makes it cheap.
- **P3**: not planned or no known client.

Client support is the request actually being *sent* by the client **[src]**: Kate v26.08.3, Eglot 1.26, lsp-mode master.

### 2.2 Table (LSP 3.17 + 3.18 client→server requests)

| Method | Strategy | Merge details | Resolve / follow-up routing | K / E / L | Prio |
|---|---|---|---|---|---|
| `initialize` | ALL + caps merge | See §3. Iterate in **priority order**, not arrival order. | — | Y/Y/Y | P0 |
| `shutdown` | ALL | Result `null`. Currently `{}`, which clients tolerate. | — | Y/Y/Y | P3 |
| `textDocument/willSaveWaitUntil` | FIRST (servers with `textDocumentSync.willSaveWaitUntil`) | Never merge TextEdits from different servers. | — | N/Y/Y | P2 |
| `textDocument/declaration` | MERGE (existing) | Concatenate. Shape per client `declaration.linkSupport`: emit `Location[]` if unsupported, otherwise LocationLinks. Convert `Location`→link with target=selection=range. Dedup §6. | — | Y/Y/Y | P1 (shape) |
| `textDocument/definition` | MERGE (existing) | Same as above, with `definition.linkSupport`. | — | Y/Y/Y | P1 (shape) |
| `textDocument/typeDefinition` | MERGE (existing, #15) | Same, with `typeDefinition.linkSupport`. | — | Y/Y/Y | P1 (shape) |
| `textDocument/implementation` | MERGE (existing) | Same, with `implementation.linkSupport`. | — | Y/Y/Y | P1 (shape) |
| `textDocument/references` | MERGE (existing) | **Always `Location[]`.** Fix the current link conversion. Dedup by (uri, range). | — | Y/Y/Y | P1 (bug) |
| `textDocument/prepareCallHierarchy` | MERGE | Concatenate items. Dedup by (uri, selectionRange, name). Stash each item's `data` with an origin token. | `callHierarchy/incomingCalls`/`outgoingCalls`: ORIGIN via `item.data` | N/Y/Y | P2 (V1.5) |
| `callHierarchy/incomingCalls`, `callHierarchy/outgoingCalls` | ORIGIN | Single server. Stash the returned `from`/`to` items (they can be expanded further). | ORIGIN | N/Y/Y | P2 |
| `textDocument/prepareTypeHierarchy` | MERGE | As for call hierarchy. | `typeHierarchy/supertypes`/`subtypes`: ORIGIN | N/Y/N¹ | P2 |
| `typeHierarchy/supertypes`, `typeHierarchy/subtypes` | ORIGIN | Stash results. | ORIGIN | N/Y/N¹ | P2 |
| `textDocument/documentHighlight` | FIRST | Never union. Two engines give overlapping highlights. VS Code [mem] uses the first provider that returns non-empty. | — | Y/Y/Y | P1 |
| `textDocument/documentLink` | MERGE | Concatenate. Dedup by (range, target). Stash `data` when the origin server has `resolveProvider`. | `documentLink/resolve`: ORIGIN | N/N/Y | P2 (stretch) |
| `documentLink/resolve` | ORIGIN | — | — | N/N/Y | P2 |
| `textDocument/hover` | MERGE (hover-specific, §2.3) | One MarkupContent, joined in priority order. Dedup identical blocks. `range` from the first contributor. | — | Y/Y/Y | **P1 (top)** |
| `textDocument/codeLens` | MERGE | Concatenate. Dedup by (range, command.title, command.command). Stash `data`. Map `command.command` → origin in `commands_map`. | `codeLens/resolve`: ORIGIN | N/N/Y | P2 (stretch) |
| `codeLens/resolve` | ORIGIN | After resolve, map the returned `command.command` → server. | — | N/N/Y | P2 (the dict-data crash fix is P0) |
| `textDocument/foldingRange` | MERGE | Union. For the same `startLine`, keep the first by priority (VS Code [mem] does likewise). Dedup by (startLine, endLine, kind). Sort by startLine. | — | N/N/Y | P2 (stretch) |
| `textDocument/selectionRange` | PER-POS | The result is parallel to `params.positions`. For each index, take the first non-null by priority. **Never concatenate** (that breaks the index contract). | — | Y/N/Y | P1 |
| `textDocument/documentSymbol` | ONE (existing; fix `supported`) | Deferred MERGE: if both are `DocumentSymbol[]`, concatenate and sort by range. Mixed shapes: convert `SymbolInformation` to flat `DocumentSymbol` when the client has `hierarchicalDocumentSymbolSupport` (K/E/L all do), otherwise the reverse. | — | Y/Y/Y | P2 |
| `textDocument/semanticTokens/full` | ONE, **sticky** | Served by the server whose legend was advertised (§3.3). | — | Y/Y/Y | **P1 (bug)** |
| `textDocument/semanticTokens/full/delta` | ONE, sticky | Same server. `previousResultId` belongs to it. | — | Y/Y/Y | P1 |
| `textDocument/semanticTokens/range` | ONE, sticky | Same server. | — | Y/N/Y | P1 |
| `textDocument/inlayHint` | MERGE | Concatenate. Dedup by (position, label text, kind). Stash `data` when the origin has `resolveProvider`. Sort by position. **#30**. | `inlayHint/resolve`: ORIGIN | Y/Y/Y | P1 |
| `inlayHint/resolve` | ORIGIN | Echo the item if the origin cannot resolve. | — | N/N/Y | P1 (generic) |
| `textDocument/inlineValue` | MERGE | Concatenate. Dedup by range. | — | N/N/N | P3 |
| `textDocument/moniker` | MERGE | Concatenate. Dedup by (scheme, identifier). | — | N/N/N | P3 |
| `textDocument/completion` | MERGE (existing) | Fix (§2.4): `isIncomplete` = OR. **Materialize `itemDefaults` per item** and drop them from the merged list. Normalize arrays to `{isIncomplete:false, items}`. All-null gives `null`. Stash every item, even those with `data` None. | `completionItem/resolve`: ORIGIN | Y/Y/Y | P0 (Kate token) / P1 |
| `completionItem/resolve` | ORIGIN | Object token. Echo when the origin lacks `resolveProvider`. | — | Y/Y/Y | **P0** |
| `textDocument/diagnostic` | existing (other spec item) | Fix the `'diagnostics'` typo at 552. `resultId` is per server. | — | N/Y/Y | (out of scope) |
| `workspace/diagnostic` | — (no aggregation) | Advertise `workspaceDiagnostics:false` in merged caps until implemented. lsp-mode only handles `workspace/diagnostic/refresh`. | — | N/N/N | P3 |
| `textDocument/signatureHelp` | FIRST, routed by `context.triggerCharacter` | A trigger char goes to servers whose `triggerCharacters ∪ retriggerCharacters` contain it. Invoked/ContentChange goes to all supporting servers. A result counts as non-empty if `signatures` is non-empty. Today's dmerge in the Vue preset concatenates `signatures`; that is tolerable but noisy. | — | Y/Y/Y | P1 |
| `textDocument/codeAction` | MERGE (existing) | Concatenate in priority order. Fix routing to `supported` so `{}` is included. Stash and `commands_map` (existing). Remove the dead duplicate branch. | `codeAction/resolve`: ORIGIN | Y/Y/Y (K no resolve) | existing; token P0 |
| `codeAction/resolve` | ORIGIN (existing) | Object token. | — | N/Y/Y | P0 (token) |
| `textDocument/documentColor` | MERGE | Concatenate. Dedup by range, first by priority. Record (uri, range) → server. | `colorPresentation`: ORIGIN by (uri, range), fallback FIRST | N/N/Y | P2 (stretch) |
| `textDocument/colorPresentation` | ORIGIN-by-range | See above. | — | N/N/Y | P2 |
| `textDocument/formatting` | ONE (existing; fix `supported`) | Never merge edits. Preset override (e.g. "formatter = ruff"). vscode-css reports `documentFormattingProvider:false` and is currently still routable. | — | Y/Y/Y | P1 (supported fix) |
| `textDocument/rangeFormatting` | ONE | Same. | — | Y/Y/Y | P1 (supported fix) |
| `textDocument/rangesFormatting` (3.18) | ONE | Same server as rangeFormatting. | — | N/N/N | P3 |
| `textDocument/onTypeFormatting` | ONE routed by `ch` | First server whose `firstTriggerCharacter ∪ moreTriggerCharacter` contains `ch`. | — | Y/Y/Y | P2 |
| `textDocument/rename` | ONE (existing; fix `supported`) | — | — | Y/Y/Y | existing |
| `textDocument/prepareRename` | PAIR (→ rename server) | If the rename server lacks `prepareProvider`, the merged caps do not advertise it (§3). | — | N/Y/Y | P1 (cheap bug fix) |
| `textDocument/linkedEditingRange` | FIRST | Never merge. | — | N/N/Y | P2 |
| `textDocument/inlineCompletion` (3.18) | FIRST (or MERGE items) | — | — | N/N/Y | P3 |
| `workspace/symbol` | MERGE | Concatenate in priority order. Dedup §6. `SymbolInformation` and `WorkspaceSymbol` may be mixed in one array (client must accept both). Stash `data` in a **global** (non-document) stash. Results may be capped by size. | `workspaceSymbol/resolve`: ORIGIN | Y/Y/Y | P1 |
| `workspaceSymbol/resolve` | ORIGIN (global stash) | — | — | N/N/N | P2 |
| `workspace/executeCommand` | CMD (existing) | Fix last-writer-wins. Seed from each server's `executeCommandProvider.commands` at initialize, first by priority. Map commands from codeLens/completion/codeAction responses. | — | Y/Y/Y | P1 |
| `workspace/willCreateFiles`, `willRenameFiles`, `willDeleteFiles` | FIRST (filtered by `fileOperations` filters) → deferred MERGE of WorkspaceEdits | Merge only when edits are disjoint. | — | N/N/Y² | P3 |
| `workspace/textDocumentContent` (3.18) | ORIGIN by scheme registration | — | — | N/N/N | P3 |
| Non-standard (`textDocument/switchSourceHeader` (K, clangd), `tsserver/request` (vue preset), `$/…`) | ONE (primary default, unchanged) | Unknown methods must **never** go through the generic fan-out dmerge. | — | — | P0 (safe default) |

¹ lsp-mode uses the legacy `textDocument/typeHierarchy` (lsp-mode.el:1124), not the 3.17 methods.

² lsp-mode only sends `willRenameFiles`. Create and delete are only mentioned in docs.

Server→client requests are **not** aggregated, but they interact with this item:

- `window/workDoneProgress/create`, together with `$/progress`: namespace the tokens (§5).
- `client/registerCapability` and `unregisterCapability`: track them and namespace their ids (§3.4).
- `workspace/{semanticTokens,inlayHint,inlineValue,codeLens,diagnostic,foldingRange}/refresh`: forward as-is. These could later be used to recover tardy results (§5).
- `workspace/applyEdit`, `workspace/configuration`, `window/showMessageRequest` and `window/showDocument`: unchanged.

### 2.3 Hover merge (detailed)

Input per server: `null`, or `Hover{contents, range?}` where `contents` is a `MarkedString`, a `MarkedString[]`, or `MarkupContent`.

1. Drop null, error and empty (`""`, `[]`, whitespace-only) results.
2. If exactly **one** non-empty result remains, pass it through **unchanged**.
3. Otherwise, normalize each result to a markdown block:
   - `MarkupContent{markdown}` → its value.
   - `MarkupContent{plaintext}` → escape markdown metacharacters, or a fenced block (open question).
   - A `MarkedString` string is markdown by spec, so use it as-is.
   - `{language, value}` → ```` ```language\nvalue\n``` ````.
   - A `MarkedString[]` → its elements joined with `\n\n`.
4. Dedup blocks with identical text, after `strip()`. vue-ls in hybrid mode and vtsls can both surface the same TS hover.
5. Join the blocks in **priority order** with `\n\n---\n\n`.
6. Emit a single `MarkupContent`:
   - `kind: markdown` if the client's `textDocument.hover.contentFormat` contains `markdown`. K, E and L all do.
   - Otherwise `plaintext`, with blocks joined by `\n\n` and no fences.
   - **Do not emit a mixed `MarkedString[]`.** Kate joins the elements with `\n` and uses the **last** element's kind for all of them (lspclienthover.cpp 76-86). Eglot also joins with `\n` (eglot.el 4118-4120).
7. `range`: from the first contributor, in priority order, that has one.

Prior art: lsp-mode's own multi-server merge (lsp-mode.el ~1513-1585) concatenates contents into a MarkedString list.

### 2.4 Completion merge fixes (scope overlap with #1)

- `isIncomplete` = OR across servers. If any server says incomplete, the client re-queries on every keystroke, and it re-queries **all** servers. That is acceptable; the alternative of per-server caching is out of scope.
- **`itemDefaults`:** for each server's list, copy each default into items that lack it before merging. For `editRange`, convert to `textEdit` (an `InsertReplaceEdit` when the default has insert/replace), using the item's `textEditText` or else its label. Copy `commitCharacters`, `insertTextFormat`, `insertTextMode` and `data`. Then drop `itemDefaults` from the merged list.
- `data` from itemDefaults must be materialized **before** stashing. Otherwise rass stashes `None` and echoes the resolve without asking the server (frassum.py:134-136).
- Stash every item. When `data` is absent, store the origin anyway so resolve reaches the origin if it has `resolveProvider`. Servers may resolve by label.
- When only one server is targeted (fast path), the same normalization should run.

---

## 3. Capability merging rules

### 3.1 General principles

1. **Iterate in priority order**, not initialize-response arrival order. Collect all responses first; the initialize aggregation already waits up to 20 s.
2. **`supported(v)` := `v is not None and v is not False`.** `{}` and `true` are supported. Use this helper everywhere, for routing as well as merging.
3. **Drop unsupported caps** from the merged result. Do not forward `false`. **Kate treats any *present* member as supported** (`HasMember`, lspclientserver.cpp 522-541). vtsls's `colorProvider:false`, `declarationProvider:false`, `typeHierarchyProvider:false` and vscode-css's `documentFormattingProvider:false` would make Kate believe the feature exists. Eglot treats `:json-false` correctly (eglot.el 1314-1326).
4. **Fan-out capabilities** (MERGE, FIRST or PER-POS strategies): the merged cap is supported if *any* server supports it.
   - If every supporting server says `true`, emit `true`.
   - Otherwise emit an options object built per field: `resolveProvider` = any; trigger-character lists = union with order kept and dedup applied; `workDoneProgress` = **false** (§5).
5. **ONE/PAIR capabilities** (rename, formatting, rangeFormatting, documentSymbol, semanticTokens, linkedEditing, onTypeFormatting): emit the **chosen server's** options verbatim, minus `workDoneProgress`. The routing function and the caps merge must share one `choose_server(method)` so they cannot diverge.
6. `experimental`: dmerge in priority order, primary wins on conflict.

### 3.2 Per-capability

| Capability | Rule |
|---|---|
| `positionEncoding` | Forced `utf-16` (existing). |
| `textDocumentSync` | Existing (#55) logic. `willSaveWaitUntil` = any. `save.includeText` = any. |
| `hoverProvider`, `documentHighlightProvider`, `selectionRangeProvider`, `foldingRangeProvider`, `inlineValueProvider`, `monikerProvider`, `colorProvider`, `declarationProvider`, `definitionProvider`, `typeDefinitionProvider`, `implementationProvider`, `referencesProvider`, `callHierarchyProvider`, `typeHierarchyProvider`, `linkedEditingRangeProvider` | Any-supported → `true` or `{}`. Strip `workDoneProgress`. Drop static registration `id`/`documentSelector` (they are meaningless when merged). |
| `completionProvider` | `triggerCharacters` = union. `resolveProvider` = any; rass echoes for servers that cannot resolve. `allCommitCharacters`: **do not union**. Emit the primary's or none, and materialize per-item `commitCharacters` for the others if the client declares `commitCharactersSupport`. `completionItem.labelDetailsSupport` = any. |
| `signatureHelpProvider` | `triggerCharacters` and `retriggerCharacters` = unions. |
| `codeActionProvider` | `resolveProvider` = any. `codeActionKinds` = union, **unless** some supporting server is `true` or lacks kinds; then omit `codeActionKinds`. |
| `codeLensProvider`, `documentLinkProvider`, `inlayHintProvider` | `resolveProvider` = any. **Not** "first wins": `{false}` + `{true}` currently gives `false` [exp]. |
| `workspaceSymbolProvider` | `resolveProvider` = any (needs the global stash). |
| `renameProvider` | From the rename server (ONE). `prepareProvider` comes only from that server. Fixes `false` shadowing `true` [exp]. |
| `documentFormattingProvider`, `documentRangeFormattingProvider` (incl. 3.18 `rangesSupport`) | From the chosen formatter. |
| `documentOnTypeFormattingProvider` | `firstTriggerCharacter` = the primary-most server's. `moreTriggerCharacter` = union of every other first/more character. |
| `semanticTokensProvider` | **Entirely from the chosen server**: the first supporting server in priority order, or a preset override. That covers legend, `full` (delta) and `range`. Fixes the legend race [exp]. Merging legends and token streams is deferred (P3; VS Code [mem] also uses a single provider). |
| `diagnosticProvider` | Existing streaming logic. `interFileDependencies` = any. `workspaceDiagnostics` = false until `workspace/diagnostic` is aggregated. |
| `executeCommandProvider.commands` | Union with dedup. Also seeds `commands_map` (first by priority). |
| `workspace.workspaceFolders` | `supported` = any; `changeNotifications` = any. |
| `workspace.fileOperations.*` | Union of `filters` per operation. |
| `notebookDocumentSync`, `inlineCompletionProvider`, `textDocumentContent` | Any. |

### 3.3 Semantic tokens stickiness

- Compute `semantic_server` at initialize as the first server in priority order whose semanticTokensProvider is supported. A preset can override it, e.g. kate-vue may prefer vue-ls or vtsls.
- Route `semanticTokens/full`, `/full/delta` and `/range` to it.
- If it later dies (crash isolation, item 01), stop advertising. Clients cannot un-advertise, so return `null`.

### 3.4 `client/registerCapability` and `unregisterCapability`

Currently only `didChangeWatchedFiles` is tracked (`frassum.py:415-442`).

- **Track per server.** On a request from server S, record `S.dyn_caps[registration.id] = (method, registerOptions)`. `supported()` consults static ∪ dynamic. Unregister removes the entry.
- **Namespace ids** before forwarding: `"<server-index>:<id>"`. Map them back on unregister. Two servers both using id `"1"` would otherwise collide in the client.
- If the *client* lacks `dynamicRegistration` for that capability, a well-behaved server will not register. If one does anyway, still track the registration for routing. The forward can be swallowed (reply `null` to the server).
- Client behaviour:
  - Kate replies void and ignores registrations (lspclientserver.cpp 2285-2290). It declares `inlayHint.dynamicRegistration:false`.
  - lsp-mode declares dynamicRegistration for documentLink, foldingRange, typeHierarchy and linkedEditingRange, among others.
  - tailwind registers dynamically when the client allows it.
- Priority: P2. The registry design should still reserve `dyn_caps`.

---

## 4. Resolve-routing generalization

### 4.1 Token

- Replace `data = id(payload)` with an **object** token: `data = {"$rass": <n>}`.
  - `n` comes from a monotonic counter. CPython `id()` values are reused after GC, so a stale token from an earlier list could alias a new item.
  - Kate only round-trips JSON objects or arrays (§1.5), so an int or string token becomes `[]`.
  - Eglot converts JSON objects to plists, and `{}` becomes `nil`. A one-key object with a non-empty value survives.
  - Keeping the original `data` inside rass (not inline) avoids client round-trip corruption of server data. Kate would also mangle *scalar* server data, so rass fixes that by accident.
- Lookup: `tok = params.get('data')`. Accept a key only if `isinstance(tok, dict)` and `isinstance(tok.get('$rass'), int)`. This guards against unhashable or garbage tokens, so the `TypeError` hang disappears.
- **Wrap every resolvable item**, even when `data` is None. The origin may still resolve by other fields, and the token is what carries routing.

### 4.2 Stash structure and lifetime

- `stash: dict[int, StashEntry(item_snapshot, original_data, server, scope)]`.
  - `scope` = `(uri, method, generation)` for document-scoped results: completion, codeAction, codeLens, inlayHint, documentLink, documentColor, prepareCallHierarchy/prepareTypeHierarchy.
  - `scope` = `('$global', method, generation)` for workspace/symbol and hierarchy follow-ups.
- **Generation LRU:**
  - Each response to (uri, method) creates a new generation.
  - Keep the last *K* generations per (uri, method). K=3 is suggested; completion may need ~5 because of re-queries while typing.
  - Evict older generations.
  - **Do not clear on didChange.** Clients resolve items from the current list after typing, and Kate resolves lazily while the user scrolls the popup. Clear on didClose.
  - Global scope: keep the last K generations per method.
  - This bounds memory without the didChange misroute [exp].
- Skip stashing for **tardy, dropped or cancelled** responses: only stash when the response will actually reach the client. Alternatively, stash at merge time in `process_responses`.

### 4.3 Routing a `*/resolve` (and hierarchy follow-ups)

Resolve methods: `completionItem/resolve`, `codeAction/resolve`, `codeLens/resolve`, `documentLink/resolve`, `inlayHint/resolve`, `workspaceSymbol/resolve`. Hierarchy follow-ups take the item from `params.item`.

1. Token hit, and the origin supports `<feature>.resolveProvider` → restore the original `data` (delete the key if it was None) and route to the origin only.
   - *Optional:* overlay the client's params onto the stashed original item snapshot. Kate sends only seven fields of a completion item, and some servers need `labelDetails` and similar.
2. Token hit, but the origin cannot resolve → `DirectResponse(params with data restored)`, i.e. echo. The merged caps advertised resolve because another server can.
3. Token miss (evicted, foreign, or a client that mangled it):
   - If exactly one server supports resolve for that feature, route there with `data` removed.
   - Otherwise echo `params` back.
   - Never send the raw token to a server.
4. Exceptions inside `on_client_request` must not kill the request task. Catch them and answer with JSON-RPC error `-32603` (generic hardening, overlaps item 01).

### 4.4 Commands

- `commands_map` entries come from codeAction commands (existing), plus codeLens commands (at both list and resolve time), plus completion item `command`s. Also seed each server's `executeCommandProvider.commands` at initialize, keeping the first by priority.
- On a conflict, prefer the server that most recently *emitted* the command. That is the current last-writer behaviour, and it is acceptable for commands emitted in responses.
- For the static lists, keep the first by priority.

---

## 5. Partial results, workDoneProgress, cancellation, timeouts

### 5.1 Partial results (#31)

- **No target client sends `partialResultToken`.** K, E and L all have zero occurrences [src].
- **V1:**
  - On fan-out, **strip `partialResultToken`** from per-server params in `process_request`. Two servers streaming list chunks under one token would bypass rass's dedup and shape normalization, and the "final response must be empty" rule cannot hold for a merged reply.
  - Pass it through untouched for ONE/ORIGIN routes.
- **Deferred (#31, nemethf's proposal):**
  - Forward the token to all servers and relay their `$/progress` partials after dedup.
  - Repackage each non-empty final reply as one more progress chunk.
  - Answer the client with an empty final result.
  - Only list-shaped results qualify: references, workspace/symbol, documentSymbol, inlayHint, codeLens, foldingRange, documentLink, documentColor, semantic tokens (not mergeable).

### 5.2 workDoneProgress

- Merged caps strip `workDoneProgress` (§3), so clients should not send `workDoneToken` on requests.
- If one arrives anyway, forward it to **one** server only (the first by priority) and strip it for the others. Otherwise multiple servers emit `begin`/`end` on a single token, which the spec forbids.
- lsp-mode sends `workDoneToken "1"` in `initialize` (lsp-mode.el:8417). That request goes to all servers. Strip it for all but the primary.
- Server-initiated tokens (`window/workDoneProgress/create`) from different servers can collide (both may use `1`). Namespace them as `"<idx>:<token>"` in create and `$/progress`. This is the same pattern as registration ids. Kate replies void to create and still shows progress; Eglot and lsp-mode track tokens. **P2**, but cheap.

### 5.3 Cancellation

- **Before any response:** forward the cancel to the targets (existing), pop the aggregation, and cancel the timeout task.
- **After a partial aggregation:** the same, *plus* cancel `ag.timeout_task`. Today it still fires and sends a response for the cancelled id [exp].
- **Spec:** "a request that got canceled still needs to return … a response". The recommendation is to reply `-32800 RequestCancelled` immediately.
  - Kate removes its handler before sending the cancel (lspclientserver.cpp 1492-1497), so it ignores the reply.
  - Emacs jsonrpc tolerates replies to removed continuations.
  - This **changes `test/cancel-request`**, which asserts silence. Decision needed (§11).
- Eglot cancels hover, signatureHelp, documentHighlight and codeAction aggressively on input (`eglot-advertise-cancellation`, eglot.el 2019-2034). The fan-out paths for exactly those methods must not leak.

### 5.4 Timeouts and tardy responses

- **Per-method timeouts** (suggested defaults, overridable in presets or CLI):

  | Methods | Timeout |
  |---|---|
  | hover, signatureHelp, documentHighlight | 1000 ms (interactive; Eglot cancels on typing anyway) |
  | completion | 1500 ms |
  | inlayHint, codeLens, foldingRange, documentColor, documentLink | 2000 ms |
  | references, workspace/symbol, hierarchies | 3000 ms+ (user-initiated) |
  | initialize | 20000 ms (existing) |

- **FIRST short-circuit** (§2.1) makes the timeout matter only when a higher-priority server is slow.
- **On timeout:** merge whatever arrived. Pop `response_aggregations` (fixes the leak). Skip side effects for tardy responses.
- **Tardy recovery (deferred, P3):**
  - For inlayHint, semanticTokens and codeLens, if the client declares `workspace.*.refreshSupport`, a tardy non-empty response could trigger `workspace/inlayHint/refresh` and so on, then be merged into the next answer.
  - Kate accepts `semanticTokens/refresh`.
  - This is complex. Defer it.
- **Always pop** `response_aggregations[req_id]` on completion, timeout or cancel.

### 5.5 Errors

- **All errors:** return the first error *in priority order*. If any error is `-32801 ContentModified` or `-32800 RequestCancelled`, prefer it, because clients handle those silently.
- **Mixed errors and results:** ignore the errors (existing). Log them.
- **All null or empty:**
  - Return `null` for hover/signatureHelp/documentHighlight/selectionRange/semanticTokens/definition-likes/rename-likes.
  - Return `[]` for codeAction/inlayHint/codeLens/foldingRange/documentLink/documentColor/workspace/symbol/references. Either is legal; matching what a single server would send is least surprising.
  - Completion returns `null`.

---

## 6. Dedup rules

Dedup runs after normalization and in priority order: keep the first occurrence and drop later ones.

| Method | Key | Notes |
|---|---|---|
| Location-likes (def/decl/typeDef/impl) | (targetUri, targetSelectionRange) for links; (uri, range) for Locations | Existing (`_merge_locations`). When both servers return the same target with different `targetRange`, keep the first. |
| references | (uri, range) | — |
| hover | normalized block text after `strip()` | Exact match only. |
| inlayHint | (position, label text, kind) | The label text is `label` or the join of `InlayHintLabelPart.value`. Kate **concatenates labels of adjacent same-position hints** (lspclientserver.cpp 1175-1215), so a duplicate renders as `x: x:`. |
| codeLens | (range, command.title, command.command) | Unresolved lenses lack `command`: key on (range, origin server), i.e. no cross-server dedup. |
| documentLink | (range, target) | — |
| documentColor | range | First by priority wins. |
| foldingRange | startLine (first by priority), then (startLine, endLine, kind) | — |
| workspace/symbol | (name, kind, containerName, location.uri, location.range-if-present) | WorkspaceSymbol may omit range. |
| call/type hierarchy items | (uri, selectionRange, name, kind) | — |
| completion | **no dedup** | The same label from two servers can carry different edits or docs. lsp-mode does not dedup either. Optional later: dedup on (label, kind, textEdit) equality. |
| codeAction | **no dedup** (existing) | Optional: (title, kind, edit-equality). |
| diagnostics | existing logic | Out of scope. |
| executeCommand commands | string | Union. |

---

## 7. Edge cases

1. **Result shape unions:**
   - `Location | Location[] | LocationLink[] | null`
   - `CompletionItem[] | CompletionList | null`
   - `SymbolInformation[] | DocumentSymbol[] | WorkspaceSymbol[]`
   - Hover `contents` in three forms
   - A `string` vs `InlayHintLabelPart[]` label

   Every merger must accept every shape. The current dmerge crashes on lists [exp].
2. **Client capability gating:**
   - `linkSupport` is per method (K: none; E: t).
   - `hover.contentFormat`.
   - `hierarchicalDocumentSymbolSupport`.
   - `completionList.itemDefaults`. Servers only emit itemDefaults if the client declared support, and rass forwards client caps verbatim.
   - `resolveSupport.properties`, `refreshSupport` and `dynamicRegistration`.

   Stash the client caps at initialize; they are already in `process_request`'s reach.
3. **The single-responder fast path skips `process_responses`** (rassum.py 676-681). Shape normalization (Location vs Link, `references`) must run there too, otherwise behaviour depends on how many servers are capable.
4. **A server crash mid-fan-out** leaves `outstanding` non-empty until the timeout. Crash isolation (item 01) should drop the dead proc from outstanding and finish early.
5. **Duplicate responses** (`test/duplicate-response`): the aggregation dict keyed by proc already handles them. Keep that.
6. **Arrival order vs priority order:** all mergers must sort by server index, including initialize.
7. **Eglot plists:** `{}` → nil and `false` → `:json-false`. Object tokens with a non-empty value survive. Never rely on an empty-object `data`.
8. **Kate:**
   - `HasMember` capability checks, so drop `false`.
   - Resolve sends a subset of fields.
   - `data` must be an object or array.
   - Workspace symbols are sorted by a non-standard `score`.
   - Hover uses the last element's kind.
9. **Preset overrides:**
   - `Vue3Logic` (vue.py:198-202) and `_mason.hover_to_all` widen hover and signatureHelp. With a strategy registry, those overrides become unnecessary, but they must keep working: route lists that a preset returns must still be merged by the method strategy.
   - Presets should also be able to override `choose_server(method)` (formatter or semantic tokens choice).
10. **Resolve items from other contexts:**
    - Completion items resolved after `isIncomplete` re-queries.
    - codeActions resolved after the diagnostics changed.
    - Inlay hints resolved after a scroll.

    The generation LRU covers these.
11. **Hierarchy follow-ups on files the client never opened:** there is no `LspDocument`, which is why the global scope is needed.
12. **`codeAction` context diagnostics** (lean ids restored at frassum.py 729-769): keep that, and use the same object-token format if diagnostics data stashing is changed.
13. **Identical capability from all servers but different routing** (e.g. both have `renameProvider: {prepareProvider:true}`): ONE picks the primary-most, so caps and routing stay consistent via the shared `choose_server`.
14. **Servers that return `{}` for null.** Some servers send `{}` instead of `null` (tolerated today by the filter at 635). Treat an empty dict as empty for Hover and SignatureHelp.

---

## 8. Risks & gotchas

- **Latency:**
  - MERGE waits for the slowest supporting server, up to the timeout. In kate-ts and kate-vue, tailwind's hover can delay vtsls's hover.
  - Mitigations: per-method timeouts, FIRST short-circuiting where semantics allow, and a hover-specific cap.
  - Consider an optional "primary + grace" mode: once the primary answers, wait at most N ms (e.g. 150) for the others.
- **Behavior change surfacing new features:**
  - Merged caps advertising secondary-only features (#30: inlay hints from pytest-language-server) means new requests reach servers that previously never saw them.
  - Correct overall, but it exposes server bugs.
  - The upstream owner prefers informed per-method merging (#15) and primary-only defaults (#35). The design matches: an unknown method stays primary-only.
- **Silent resolve echo:** advertising `resolveProvider:true` because *one* server resolves means rass echoes for the others. That is cheap and correct, but must be implemented or clients get errors.
- **Object token compatibility:** a client that inspects `data` is not known. The token is opaque per spec.
- **Shape normalization changes output** (references → Location[], links → Locations for Kate). The tests `definition-aggregation` and possibly `basedpyright+ty-completion-aggregation` need updates.
- **Cancel semantics change** breaks `test/cancel-request` if `-32800` replies are adopted.
- **Text edits can't be merged** (formatting, rename, willSaveWaitUntil, file ops). Keep them ONE. A wrong merge corrupts buffers.
- **Semantic tokens:**
  - Any multi-server merge (decoding, re-legending, interleaving) is a big project and stays deferred.
  - Even single-server stickiness changes which server colours kate-vue files. It is deterministic now instead of racy.
- **Memory:** the generation LRU bounds the stash. Fixing the `response_aggregations` leak is a must, because long Kate sessions accumulate payloads today.
- **Upstream conflicts:** PR #45 touches the same `{}`-vs-truthy logic, PR #67 touches the diagnostics area, and #31 covers partial results. Coordinate.
- **Exceptions inside merge code kill server read loops** (rassum.py 699-701). Every new merger must be total, or be wrapped so that a merge failure returns the primary's result instead of crashing.

---

## 9. Test plan (existing harness)

Each test is a new directory under `test/` with `run.sh`, `client.py` and `server.py`:

- It runs `python ../yoyo.py ./client.py --rass-- -- python ./server.py --name s1 -- python ./server.py --name s2`.
- `server.py` uses `test2.run_toy_server(name, capabilities=…, request_handlers=…)`. Async handlers allow delays.
- `client.py` uses `LspTestEndpoint` (`initialize`, `request`, `read_response`, `assert_no_message_pending`, `byebye`), logs to **stderr**, and uses `scaled_timeout`.
- Register each test in `test/run-all.sh`.

| Test dir (proposed) | Asserts |
|---|---|
| `hover-aggregation` | Mixed `null`/string/MarkedString[]/MarkupContent combos give one markdown MarkupContent in **priority order**. Uses a delayed primary to prove arrival order is irrelevant. Also covers: identical blocks deduped; all-null gives `result: null`; all-error gives a proper error with `code`; one non-null passes through unchanged; a plaintext-only client capability gives plaintext. |
| `caps-merge-semantics` | `false`+`true` gives supported; `false`-only is omitted; `{resolveProvider:false}`+`{true}` gives `true`; `true`+`{resolveProvider:true}` gives `{resolveProvider:true}`; workDoneProgress is stripped; triggerCharacters are unioned; `prepareProvider` comes from the rename server. Run with a delayed-primary variant. |
| `semantic-tokens-legend` | Primary initialize delayed 0.5 s. Advertised legend = s1's, and `semanticTokens/full` and delta are served by s1. |
| `list-fanout-no-crash` | A preset or logic class routes foldingRange/documentLink to both servers. Expect the union result and a server reader that stays alive (a follow-up request still works). |
| `inlayhint-aggregation` | Concatenation, dedup of identical (pos,label,kind), sort, and resolve routed to the origin. A resolve for a non-resolving origin is echoed. |
| `resolve-routing-generalized` | For each of completionItem/codeAction/codeLens/documentLink/inlayHint resolve, the origin gets its original data back, including dict data. Cases: resolve after didChange still routes correctly; an evicted token gives echo or the single resolver; `data: []` (Kate's mangled form) and garbage data give a reply, not a hang; tokens are objects. |
| `completion-merge-fixes` | `isIncomplete` OR; `itemDefaults` materialized per server (`editRange`→`textEdit`, `data`); `completionProvider: {}` included in routing. |
| `first-nonnull-shortcircuit` | documentHighlight/signatureHelp: s1 returns null fast and s2 non-null gives s2's result. s1 slow with a non-null result gives s1's result even though s2 answered first. Response time stays under the timeout when s1 answers first. |
| `selectionrange-perpos` | Two positions, where s1 is null for one: the merged array keeps index alignment. |
| `workspace-symbol-aggregation` | Concatenation and dedup, plus SymbolInformation and WorkspaceSymbol mixed. |
| `prepare-rename-routing` | prepareRename and rename hit the same server when the primary lacks renameProvider. |
| `references-shape` | Always `Location[]`. definition gives `Location[]` when the client lacks linkSupport and links when it has it, on both the single-responder and the fan-out path. |
| `cancel-during-fanout` | Cancel after the s1 response, before s2: no late reply at timeout (or exactly one `-32800`, per decision); `response_aggregations` is empty afterwards (needs a debug hook or log assertion). Update `cancel-request` if semantics change. |
| `timeout-per-method` | A slow s2 hover returns s1's hover at about 1 s. A tardy s2 reply is dropped and creates no stash entry. |
| `colorpresentation-routing` (stretch) | colorPresentation goes to the server that produced that range's color. |
| `executecommand-codelens` (stretch) | A command from s2's codeLens executes on s2. |

Also extract pure merge functions (`merge_hover(items, client_caps)`, `merge_caps(payloads, client_caps)`, etc.) so they can be unit-tested directly, if upstream accepts a pytest-style test. The repo currently only has scenario tests.

---

## 10. V1 scope vs deferred

### V1: infrastructure (P0)

1. A per-method **strategy registry** (`ONE`/`MERGE`/`FIRST`/`PER-POS`/`ORIGIN`/`PAIR`/`CMD`) with preset override. A shared `choose_server(method)` serves both routing and caps. Unknown methods stay primary-only.
2. The **`supported()` helper** everywhere (`{}` = yes, `false` = no). Drop `false` caps from the merged initialize result.
3. **Priority-ordered merging** for requests and initialize.
4. **Error and null handling:** first error in priority order, proper `null`/`[]` results, and no malformed `{"error": {}}`.
5. **Safe generic fallback:** a list-aware merge that never raises. Wrap mergers so a failure returns the primary's payload.
6. **Resolve generalization:**
   - Object token `{"$rass": n}` from a monotonic counter.
   - Generation-LRU lifetime that survives didChange.
   - Global scope for workspace items.
   - Echo or single-resolver fallback.
   - Hashability guard.
   - Fixes the Kate completion-resolve hang and the dict-data hang.
7. **Caps merge rewrite** (§3), including the semanticTokens sticky server and stripping workDoneProgress.
8. **Aggregation hygiene:** pop `response_aggregations`; cancel the timeout on `$/cancelRequest`; no side effects for tardy responses; normalization on the single-responder path; strip `partialResultToken` on fan-out.

### V1: methods (P1)

hover (MERGE), inlayHint + resolve (MERGE/ORIGIN), documentHighlight (FIRST), signatureHelp (FIRST, trigger-routed), selectionRange (PER-POS), workspace/symbol (MERGE), prepareRename (PAIR), semanticTokens (sticky ONE), references and definition shape normalization, completion list fixes (isIncomplete, itemDefaults), executeCommand map seeding, and formatting/rangeFormatting/rename/documentSymbol routed through `supported()`.

### V1-stretch (P2, cheap once the infrastructure exists; lsp-mode users benefit, Kate does not)

codeLens + resolve, documentLink + resolve, foldingRange, documentColor + colorPresentation, linkedEditingRange (FIRST), onTypeFormatting trigger routing.

### Deferred

- Call and type hierarchy (ORIGIN; Eglot uses them, so V1.5).
- documentSymbol MERGE.
- Dynamic registration tracking (§3.4).
- Progress token namespacing.
- Partial results (#31).
- `workDoneToken` single-server forwarding.
- Tardy recovery via `*/refresh`.
- workspaceSymbol/resolve.
- willSaveWaitUntil.
- File-operation WorkspaceEdit merging.
- workspace/diagnostic.
- inlineValue, moniker, inlineCompletion, rangesFormatting, textDocumentContent.
- Semantic-token multi-server merging.
- Completion item dedup.

### Priority for this user (Kate, presets kate-python/ts/vue/css/html)

1. Completion-resolve token fix (Kate hang).
2. Hover MERGE, which replaces `hover_to_all`'s lossy dmerge.
3. Caps: drop `false`, and the semanticTokens legend fix (kate-vue).
4. inlayHint MERGE (vue-ls + vtsls).
5. documentHighlight, selectionRange and signatureHelp FIRST.
6. workspace/symbol.
7. Location shape.

For Eglot users, prepareRename PAIR and the hierarchies come next. For lsp-mode users, codeLens, color, folding and documentLink.

---

## 11. Open questions

1. **Cancel reply:** keep silence (current test) or reply `-32800` per spec? The upstream owner's preference is unknown.
2. **Hover formatting:**
   - Separator: `---` or a blank line?
   - Plaintext from one server when another is markdown: escape it or fence it?
   - Should blocks be attributed by server name (e.g. `*ruff*`)? The diagnostics merge already adds source attribution.
3. **Per-method timeout defaults** and how to configure them. Options are a CLI flag, preset attributes, or the `initializationOptions.rass` overlay.
4. **FIRST semantics:** must a FIRST method always wait for the primary? Or could a "primary + grace" policy be the default for MERGE methods too, to bound hover latency?
5. **Resolve overlay:** should rass overlay the client's partial resolve params onto the stashed full item? This helps Kate, but deviates from pure forwarding.
6. **Echo vs error** when the origin cannot resolve. Echo is recommended; confirm.
7. **Preset API shape** for strategy overrides: a class-level `METHOD_STRATEGIES` dict, or overriding `choose_server`? The answer decides how `_mason.hover_to_all` and `Vue3Logic` migrate.
8. **Location shape:** should rass down-convert links to `Location` for clients without `linkSupport`? Spec-correct, but lossy, and Kate already handles links.
9. **Semantic tokens in kate-vue:** which server should own them, vue-ls or vtsls? Should the preset decide?
10. **Ownership with other spec items:** does fixing the `textDocument/diagnostics` typo, `resultId` and #66/#67 belong here or in a diagnostics item? Does making mergers total (§8) belong with crash isolation (item 01)?
11. Should completion and codeAction gain optional **dedup**? Unclear with real server pairs (pyrefly + ruff overlap little; vue-ls + vtsls may overlap).
