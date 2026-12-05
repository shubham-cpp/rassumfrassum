# 07 — LSP specification audit (3.18 current, 3.19 in progress)

Research for the spec-driven work on branch `kate-improvements`. Scope:
protocol-level correctness of rass as an N-server multiplexer, and the
new 3.18 features. No code under `src/` or `test/` was changed.

Line numbers refer to `src/rassumfrassum/rassum.py` (723 lines) and
`src/rassumfrassum/frassum.py` (1068 lines) as of `e503f74`.

---

## 1. Latest spec status (as of 2026-12-04)

| Item | Status | Source |
|---|---|---|
| **LSP 3.18** | **Current.** Released **2026-06-04**: changelog entry "3.18.0 (06/04/2026)", commit "Switch to version 3.18 of LSP (#2264)" on 2026-06-03, date fix #2268 on 2026-06-09. The site menu lists "3.18 (Current)". | https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/ |
| **LSP 3.19** | **Upcoming.** Spec docs added 2026-09-10 (#2315). Changelog entry is still "3.19.0 (mm/dd/yyyy)" with nothing in it. Its metaModel still says `version: 3.18.0` and has exactly the same requests, notifications and structures as 3.18. The only text changes from 3.18 are an editorial fix in a didChange example and an example HoverParams. **Nothing new for a multiplexer yet.** | https://microsoft.github.io/language-server-protocol/specifications/lsp/3.19/specification/ |
| LSP 3.17 | Previous (2022-05-10). | https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/ |
| Base protocol 0.9 | "Upcoming", a separate spec that pulls the JSON-RPC framing, cancellation and progress out of LSP. Since 3.18, JSON-RPC **batch messages are disallowed** (#1651). | https://microsoft.github.io/language-server-protocol/specifications/base/0.9/specification/ |
| metaModel | `_specifications/lsp/3.18/metaModel/metaModel.json` (version 3.18.0) | github.com/microsoft/language-server-protocol |
| Reference impl | vscode-languageserver-node: `release/protocol/3.18.7` (2026-11-26), `types/3.18.6`, `client/12.0.0`, `server/11.0.2` | github.com/microsoft/vscode-languageserver-node/releases |
| lsprotocol (Python/Rust types) | Last release `2025.0.0` (2025-06-17). It predates the final 3.18. Don't rely on it for 3.18 shapes; use the metaModel directly. | github.com/microsoft/lsprotocol |

Target editors (sources checked):

* **Kate 26.08.x** (`addons/lspclient/lspclientserver.cpp`, tag `v26.08.3`)
  * Sends **no** `general.positionEncodings`, so rass's UTF-16 forcing is a no-op for Kate.
  * Has **no pull diagnostics** in 26.08. `textDocument/diagnostic` only arrives in the 26.12 line (`v26.11.90` and master).
  * Answers `client/registerCapability` and `window/workDoneProgress/create` with `null` and otherwise ignores them. Answers `workspace/semanticTokens/refresh` with `null`. **Every other server→client request gets `MethodNotFound`.**
  * Shutdown sends `shutdown` and then `exit` immediately, without waiting for the reply. `TIMEOUT_SHUTDOWN = 200` ms, then SIGTERM, then 200 ms, then SIGKILL.
* **Eglot** (emacs master)
  * Sends `positionEncodings ["utf-32","utf-8","utf-16"]`.
  * Uses dynamic registration only for `didChangeWatchedFiles`.
  * Handles `semanticTokens/refresh`, `showDocument`, `showMessageRequest`, `applyEdit` and `configuration`. Other requests are ignored (no error unless strict mode).
  * Uses `prepareRename` and `willSaveWaitUntil`.
  * Shutdown timeout is 1.5 s; `exit` is sent only after the shutdown reply.
* **lsp-mode** (master)
  * Same encodings as Eglot.
  * Sends **`dynamicRegistration: t` for most `textDocument/*` features** (definition, references, formatting, rangeFormatting, onTypeFormatting, rename, codeAction, documentLink, foldingRange, selectionRange, typeHierarchy, ...).
  * Handles codeLens, semanticTokens and diagnostic refresh.
  * Uses `textDocument/inlineCompletion`.
  * Shutdown timeout is 0.5 s.

---

## 2. What's new in 3.18 that matters to a multiplexer

From the 3.18 changelog and the `since: 3.18` entries in the metaModel:

| 3.18 feature | Wire surface | Multiplexer impact |
|---|---|---|
| **Inline completions** | `textDocument/inlineCompletion`, server cap `inlineCompletionProvider`, client cap `textDocument.inlineCompletion` | New request. rass routes it to the **primary** by default (`frassum.py:233-234`), but the merged caps advertise it if *any* server has it. AI/copilot-style servers are usually *secondary*, so this is broken for lsp-mode. Needs capability-based routing (sibling #2/#3). |
| **Dynamic text document content** | `workspace/textDocumentContent` (C→S), `workspace/textDocumentContent/refresh` (S→C), server cap `workspace.textDocumentContent.schemes` | Must be **routed by URI scheme** to the server that declared that scheme (statically or dynamically). Today it goes to the primary. The refresh request is just forwarded. |
| **Folding range refresh** | `workspace/foldingRange/refresh` (S→C), client cap `workspace.foldingRange.refreshSupport` | One more `*/refresh` to forward and coalesce. Kate returns `MethodNotFound` but never advertises support, so compliant servers won't send it. |
| **Multi-range formatting** | `textDocument/rangesFormatting`, `documentRangeFormattingProvider.rangesSupport`, client cap `rangeFormatting.rangesSupport` | Must go to **the same server** chosen for `rangeFormatting`. Advertise `rangesSupport` only if *that* server has it. Today the merge ORs the flag in and the request goes to the primary. |
| **Snippets in workspace edits** | `SnippetTextEdit` in `TextDocumentEdit.edits`; client cap `workspace.workspaceEdit.snippetEditSupport` | Pass-through. Matters only if rass ever merges WorkspaceEdits (willRenameFiles fan-out): keep `SnippetTextEdit` intact. |
| **Workspace edit metadata** | `ApplyWorkspaceEditParams.metadata.isRefactoring`; `workspaceEdit.metadataSupport` | Pass-through on `workspace/applyEdit`. |
| **Code action kind documentation** | `CodeActionOptions.documentation: CodeActionKindDocumentation[]` (each has a `command`) | (a) The capability merge must union these lists. (b) **These `command`s can come back as `workspace/executeCommand`**, so they must go into `commands_map`. Today that map is built only from `executeCommandProvider.commands` and codeAction responses (`frassum.py:538-543, 589-593`). |
| Code action tags | `CodeAction.tags` (`LLMGenerated = 1`), client `codeAction.tagSupport` | Pass-through. |
| `Command.tooltip` | Field on Command | Pass-through. |
| **Diagnostic markup messages** | `Diagnostic.message: string \| MarkupContent` when client `diagnostic.markupMessageSupport` | Anything in rass that rewrites diagnostic messages (sibling #4 "hide source", #6 prefixes) must handle an object `message`. `_add_source_attribution` (`frassum.py:1011`) only touches `source`, so it is safe today. |
| **`CompletionList.applyKind`** (+ 3.17 `itemDefaults`) | `itemDefaults` / `applyKind` on CompletionList; client `completionList.applyKindSupport` | **The completion merge is wrong once N>1 lists carry defaults.** The `dmerge` at `frassum.py:677-683` applies server A's `itemDefaults` (editRange, commitCharacters, insertTextFormat, **data**) to server B's items. Fix: *materialize* each list's defaults into its own items, honoring applyKind replace/merge, then drop `itemDefaults` from the merged list. Kate, Eglot and lsp-mode don't advertise `itemDefaults` today, but Neovim and VS Code-family clients do. |
| `activeParameter: null` on SignatureHelp | `noActiveParameterSupport` | Pass-through. |
| **Relative patterns in document filters** | `TextDocumentFilter*.pattern: GlobPattern` (string or RelativePattern); client `textDocument.filters.relativePatternSupport` | Relevant if rass interprets `documentSelector`s from dynamic registrations (sibling #4). |
| `MessageType.Debug = 5` | showMessage / logMessage | Logging and severity mapping (sibling #6). |
| `SemanticTokenTypes.label`, `CodeActionKind.RefactorMove`, `CodeActionKind.Notebook`, `LanguageKind` D/Delphi/Pascal | enums | Pass-through. |
| Code lens `resolveSupport.properties` | client cap | Pass-through. Codelens `data` is **not stashed** by rass yet, so `codeLens/resolve` goes to the primary (sibling #2). |
| JSON-RPC batch disallowed | base protocol | `json.read_message` already assumes single objects. OK. |

Unchanged since 3.17 but central here:

* **Error codes**: `RequestCancelled -32800`, `ContentModified -32801`, `ServerCancelled -32802`, `RequestFailed -32803`, `ServerNotInitialized -32002`.
* `general.staleRequestSupport { cancel, retryOnContentModified[] }`.
* **positionEncoding negotiation.**
* Pull diagnostics: `ServerCancelled` plus `DiagnosticServerCancellationData.retriggerRequest`, which **defaults to true when `data` is absent**; `workspace/diagnostic/refresh`; `relatedDocuments`.
* Partial results: "if a server reports partial results ... the final response has to be empty".
* Work-done tokens: a client token "is only valid as long as the request has not sent a response back"; a server-created token "should only be used once".
* Cancellation: "a request that got canceled still needs to return from the server and send a response back".
* Shutdown: return `result: null`. Requests after shutdown get `InvalidRequest`. Exit code is 0 if shutdown came first, else 1.

---

## 3. Experiments (reproduced, not hypothetical)

Harness: `/tmp/rass-proto-exp/` (`fakesrv.py` is a scripted fake LSP server that logs everything it receives; `client.py` drives `python -m rassumfrassum` with two fake servers). Results:

1. **Client message reordering.**
   * Client sends `textDocument/hover` (id 2) and then `textDocument/didChange` in one write.
   * Both servers received **`didChange` before `hover`**.
   * Cause: requests are handled in a spawned task (`rassum.py:520-522`) while notifications are handled inline (`rassum.py:502-504`), so a later notification overtakes an earlier request.
   * Effect: position-based requests run against a newer document version than the one the client computed positions for.
2. **Kate-style teardown** (`shutdown` + `exit` back to back, which is exactly what Kate does).
   * Both servers received **`exit` and never `shutdown`**, and exited with code 1.
   * The client **never got a shutdown response**.
   * rass exited with code 0.
3. **Eglot-style teardown** (`shutdown`, wait, then `exit`).
   * The client got **`{"result": {}}`** where the spec says `null`.
   * **`exit` was never forwarded**: `notify_server` drops everything once `shutting_down` (`rassum.py:312-314`). The servers only ended on stdin EOF.
4. **Cancellation.**
   * The client cancelled a hover that the servers never answer.
   * **The client never received any response for id 2.** `$/cancelRequest` pops the inflight entry (`rassum.py:493`), and later responses are dropped (`rassum.py:656-658`).
5. **Registration-id collision.**
   * Two servers each registered `didChangeWatchedFiles` with `id: "watchers"`.
   * rass keyed `file_watchers` by id (`frassum.py:441`), so the second overwrote the first. **The change to `foo.s1` was never delivered to s1.**
   * Both registrations also went to the client with the **same id**. Eglot and lsp-mode key registrations by id, so an `unregisterCapability` from one server would remove the other's registration.
6. **Progress-token collision.**
   * Both servers ran `window/workDoneProgress/create {token: 1}` and sent `$/progress` `begin` on token 1.
   * rass forwarded both **verbatim**, so the client saw two `begin`s on one token.

---

## 4. Audit table

Legend for the "N>1 OK?" column: ✅ correct for N servers · ⚠️ works but has gaps · ❌ wrong.

| Area | Spec requirement (3.18) | rass today | N>1 OK? | Fix |
|---|---|---|---|---|
| Message ordering | Notifications such as didChange are ordered relative to requests; clients rely on FIFO delivery ([#messageOrdering](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#messageOrdering), [#textDocument_didChange](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_didChange)) | Requests go through `asyncio.create_task(handle_client_request…)` (`rassum.py:520`); notifications are handled inline (`rassum.py:502`). | ❌ (exp. 1) | Decide routing and **write the request to the servers inside the read loop, before reading the next message**. Only response collection is async. `on_client_request` needs to become effectively synchronous; its only await is the push-diag publish at `frassum.py:227-228`, which can be deferred to a task. |
| `initialize` encodings | Server must pick from `general.positionEncodings`; utf-16 is mandatory ([#initialize](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#initialize), [#positionEncodingKind](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#positionEncodingKind)) | Rewrites the client list to `['utf-16']` if `general` exists (`frassum.py:151-153`). The server's `positionEncoding` is merged first-non-null (`frassum.py:783-787`), with no check. | ⚠️ | Keep forcing utf-16 (see §7). **Validate** each server's answer: warn on anything other than `utf-16`/absent and pin the merged value to `"utf-16"`. Document this for Eglot/lsp-mode users, who lose their preferred utf-32. |
| `initialize` client caps fan-out | A server may register dynamically only if the client opted in ([#client_registerCapability](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#client_registerCapability)) | Client caps are forwarded verbatim to all servers (`frassum.py:141-160`), so lsp-mode's `dynamicRegistration: true` reaches them. | ❌ with lsp-mode | Either strip `dynamicRegistration` from request-feature client caps sent to servers, so they register statically (keep it for `didChangeWatchedFiles` and other notification-only features), or fully track dynamic registrations (§5.2). |
| `initialize` response merge | Merged caps must describe what the multiplexer can actually deliver | Generic: `_merge_initialize_payloads` + `dmerge`, which concatenates lists **with duplicates** (`util.py:86-88`) and keeps the first scalar (`frassum.py:771-824`). | ❌ | Per-capability merge table (§6). |
| `shutdown` | `result: null`; afterwards only `exit`; requests after shutdown get `InvalidRequest` ([#shutdown](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#shutdown)) | `res = {}` (`frassum.py:717-718`). The aggregation timeout is 3 s (`frassum.py:610`), longer than lsp-mode (0.5 s), Eglot (1.5 s) and Kate (0.2 s). Later requests are still forwarded. | ❌ (exp. 3) | Return `null`. Answer the client as soon as all servers reply **or** after ~150 ms. Reply `InvalidRequest` to any request after shutdown. |
| `exit` | Exit code 0 if shutdown preceded it, else 1 ([#exit](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#exit)) | Not forwarded (the `shutting_down` guard at `rassum.py:312`). If pipelined right after shutdown it overtakes it (exp. 2). rass ignores `exit` and only ends on stdin EOF. It returns 0 even without a shutdown, and `sys.exit(1)` only on server crash (`rassum.py:717-719`). | ❌ (exp. 2, 3) | Make sure `shutdown` has gone to every server before `exit` (follows from fixing ordering). Forward `exit` despite `shutting_down`. Then wait ≤ ~150 ms for children, SIGTERM/SIGKILL stragglers, and exit 0/1 per spec. Coordinate with sibling #1. |
| `$/cancelRequest` C→S | Every request still gets a response; on cancel, advise `RequestCancelled` ([#cancelRequest](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#cancelRequest)) | Forwarded to the target servers, but the inflight entry is popped (`rassum.py:487-500`), so server replies are dropped (`rassum.py:656-658`) and **the client gets nothing**. If an aggregation had already started, its timer still fires and *does* send a response later (`rassum.py:355-361`). Behavior is inconsistent. | ❌ (exp. 4) | Mark the request cancelled and keep collecting. Reply exactly once: the merged partial result if any server returned data, else `RequestCancelled`, with a short cap (e.g. 200 ms). Cancel the aggregation timer. Delete `response_aggregations[id]` on dispatch (it is never purged today). |
| `$/cancelRequest` S→C | Ids are in the sender's id space | Server notifications are forwarded verbatim (`frassum.py:514`), so a server cancelling its own request to the client sends **its** id, not rass's remapped id (`rassum.py:620-632`). | ❌ (rare) | Reverse-map through `server_request_mapping`, or drop if unknown. |
| Aggregation timeout | Implementation considerations: cancel what you no longer need ([#implementationConsiderations](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#implementationConsiderations)) | On timeout, rass answers with whatever it has (`rassum.py:355-361`). Stragglers keep computing and their replies are dropped as tardy. | ⚠️ | Send `$/cancelRequest` to the outstanding servers when the aggregation is dispatched by timeout. |
| Error mapping in fan-out | `ContentModified`: clients may retry (`staleRequestSupport.retryOnContentModified`). `ServerCancelled`: request-specific. `RequestFailed`: real error ([#errorCodes](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#errorCodes)) | All-error: return the **first** error to arrive (`frassum.py:630-632`). Some errors: silently dropped (`frassum.py:635`). | ⚠️ | Precedence (§5.3). Log dropped partial errors at debug level. |
| Unknown command / no route | `MethodNotFound` means the method is unknown | `[]` targets become `-32601 "no servers to handle"` (`rassum.py:458-468`), including `workspace/executeCommand` with an unknown command (`frassum.py:180-182`). | ⚠️ | `RequestFailed (-32803)` for a known method with no capable server or an unknown command. Keep `MethodNotFound` for unknown methods and `$/` requests. |
| Server→client request ids | Ids are unique per sender | Remapped to ints from 0 (`rassum.py:620-632`). Rass-originated ids are strings `rass{N}` (`rassum.py:243, 285`). | ✅ (mostly) | Harden the `rass{N}` namespace (random prefix). Today a client using string ids `"rass0"…` would collide with rass's internal pulls in `rass_request_mapping`. Low risk. |
| `client/registerCapability` | `id` is server-chosen; unregister by id (`unregisterations`, sic) | Forwarded verbatim. Only `didChangeWatchedFiles` is tracked, in `file_watchers[reg_id]` (`frassum.py:426-442`), which collides across servers. `client/unregisterCapability` is **not** tracked, so watchers are never removed. Other methods are **not mirrored into routing**. | ❌ (exp. 5) | Namespace ids per server: `"<srvidx>:<id>"` toward the client, unmapped on unregister. Track both directions. Mirror registrations into per-server dynamic caps used by routing (§5.2). |
| `workspace/didChangeWatchedFiles` | Send servers only the events matching their watchers | All of `params` goes to any server with ≥1 match (FIXME at `frassum.py:318-326`). `watchers[].kind` (create/change/delete mask) is ignored. | ⚠️ | Filter `changes[]` per server, honoring `kind`. |
| Progress tokens S→C | A server-created token is used once; `window/workDoneProgress/cancel` C→S ([#serverInitiatedProgress](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#serverInitiatedProgress), [#window_workDoneProgress_cancel](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#window_workDoneProgress_cancel)) | `create` and `$/progress` are forwarded verbatim. `window/workDoneProgress/cancel` goes to **all** servers via `forward_all` (`frassum.py:327-328`). | ❌ (exp. 6) | Namespace server tokens (`"rass:<srvidx>:<token>"`) in `create` and `$/progress`; unmap them on `workDoneProgress/cancel` and route it to the owning server only. |
| Progress tokens C→S (`workDoneToken`) | Valid only until the response is sent; one begin/end | The client's token is passed to every fan-out target, so N servers send N `begin`/`end` on one token, and they can keep reporting after rass has replied. | ⚠️ | For fan-out, give the token to one server only (the first capable), or give each server a private token and synthesize a single begin/report/end. Target editors don't send `workDoneToken` today, so this is low priority. |
| Partial results (`partialResultToken`) | If partials are used, the final result must be empty ([#partialResults](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#partialResults)) | The token is passed to all targets, so partials **bypass** rass's merge, dedupe and `data` stashing. Resolve routing for partially-delivered items breaks. | ⚠️ | Short term: **strip `partialResultToken`** when fanning out to >1 server. Long term: upstream #31 (rass owns per-server tokens, re-emits merged partials, then sends an empty final). |
| `*/refresh` S→C | Global; the client re-requests everything ([#semanticTokens_refreshRequest](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#semanticTokens_refreshRequest), [#workspace_inlayHint_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_inlayHint_refresh), [#codeLens_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#codeLens_refresh), [#diagnostic_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#diagnostic_refresh), [#workspace_inlineValue_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_inlineValue_refresh), [#workspace_foldingRange_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_foldingRange_refresh)) | Forwarded per server with a remapped id. | ⚠️ | Coalesce: answer the server immediately with `null`, and forward at most one refresh per method per ~100 ms window. In **streaming mode** handle `workspace/diagnostic/refresh` inside rass: re-pull open docs from that server and don't forward. To get it, advertise `workspace.diagnostics.refreshSupport: true` to the servers. |
| `workspace/applyEdit` | The client applies; versioned edits may be rejected ([#workspace_applyEdit](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_applyEdit)) | Forwarded per server. | ✅ | No dedupe needed. The client serializes, and a stale versioned edit correctly comes back `applied:false`. |
| `window/showMessageRequest`, `showDocument`, `workspace/configuration`, `workspaceFolders` | — | Forwarded. `configuration` gets the `rass` overlay (`frassum.py:398-413`). | ✅ | Optional: prefix the `showMessageRequest` message with the server name (sibling #6). |
| `$/setTrace`, `$/logTrace` | Notifications ([#setTrace](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#setTrace), [#logTrace](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#logTrace)) | `setTrace` goes to all servers (`frassum.py:327-328`). `logTrace` is forwarded without attribution. | ✅ / ⚠️ | Prefix `logTrace.message` (and `window/logMessage`) with `[server]` (sibling #6). |
| didOpen/didChange/didClose/didSave | Sync kind per server | `_forward_did_change` translates full↔incremental per server (`frassum.py:330-385`). All servers get every document. | ✅ / ⚠️ | Language/selector filtering belongs to sibling #4. Note that if a server never got a didOpen, it must never get a didChange/didClose either. |
| `textDocument/willSaveWaitUntil` | Request; edits applied before save ([#textDocument_willSaveWaitUntil](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_willSaveWaitUntil)) | Advertised if any server has it (merge). **Routed to the primary** (default). | ❌ | Route to the server(s) with `willSaveWaitUntil`. If several, pick the first, or concatenate non-overlapping edits. Eglot uses this. |
| `textDocument/prepareRename` | Same server as `rename`; `prepareProvider` ([#textDocument_prepareRename](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_prepareRename)) | `rename` goes to the first server with `renameProvider` (`frassum.py:199-209`); **`prepareRename` goes to the primary** (default). The merged `prepareProvider` is ORed. | ❌ | Route `prepareRename` to the server chosen for `rename`. Advertise `prepareProvider` only if *that* server has it. Eglot and lsp-mode both use prepareRename. |
| `textDocument/rangesFormatting` (3.18) | `rangesSupport` | Default route to primary; flag ORed. | ❌ | As in §2. |
| `textDocument/onTypeFormatting` | `firstTriggerCharacter` + `moreTriggerCharacter` | First scalar wins, lists concatenated; routed to the primary. | ❌ | Route by `params.ch` to the server whose triggers include it. Merge = union. |
| `textDocument/semanticTokens/*` | Legend is per server ([#textDocument_semanticTokens](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_semanticTokens)) | The cap is excluded from dmerge, so the *first* responder's legend wins (`frassum.py:791`). Requests go to the **primary**. | ❌ if the primary lacks semantic tokens | Pick a single "semantic tokens owner" (first server with the cap) and route all `semanticTokens/*` there. Never merge legends (that would need token remapping, L). |
| `workspace/willCreate/willRename/willDeleteFiles` | Each server's `fileOperations` filters ([#workspace_willRenameFiles](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_willRenameFiles)) | Filters concatenated; requests to the **primary**; `did*Files` to all servers. | ❌ | Fan out to the servers whose filters match. Merge the WorkspaceEdits (concatenate `documentChanges`, namespace `changeAnnotations` ids per server). The `did*` notifications can stay forward-all. |
| `workspace/executeCommand` | Command names are server-defined | `commands_map` comes from initialize, **last writer wins** (`frassum.py:589-593`), plus codeAction responses (`frassum.py:538-543`). Dynamic `workspace/executeCommand` registrations are ignored. | ⚠️ | First writer wins plus a warning on collision. Also index commands from `CodeActionKindDocumentation.command` (3.18), codeLens and inlayHint commands, `CompletionItem.command`, and dynamic registrations. Dedupe `executeCommandProvider.commands`. |
| Resolve requests | `data` round-trip | `*resolve` restores stashed `data` (`frassum.py:126-139`). Only codeAction, completion and diagnostics are stashed. A stash miss falls through to **primary** routing. | ⚠️ | Stash `data` for every aggregated resolvable kind: codeLens, inlayHint, documentLink, workspaceSymbol (sibling #2). |
| `textDocument/diagnostic` (pull) — client-originated | `previousResultId?: string`; `relatedDocuments`; `ServerCancelled`+`retriggerRequest` ([#textDocument_pullDiagnostics](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_pullDiagnostics)) | Fan-out plus merge into `{'kind':'full'}` with no `resultId` (`frassum.py:652-663`). **Typo: `'textDocument/diagnostics'` at `frassum.py:552`** makes the stash/resultId branch dead, so pulled-diagnostic `data` is not stashed. | ⚠️ | Fix the typo. If any server returns `ServerCancelled` and nothing else has items, propagate `ServerCancelled` with `retriggerRequest:true` so the client re-pulls. |
| `textDocument/diagnostic` — rass-originated (streaming) | Same | Sends `previousResultId: null` (or the int sentinel `-1` from `frassum.py:222`) at `frassum.py:906-913` (upstream #66; tsgo rejects it). Retriggers on **any** error only when `data.retriggerRequest` is truthy, immediately and **unbounded** (`frassum.py:915-917`). Crashes if `data` is `null` (`.get` on None). Superseded pulls are never cancelled. | ❌ | Omit `previousResultId` unless it is a string. Retrigger only on `-32802`, defaulting to true when `data` is absent, with backoff and a max retry count. `$/cancelRequest` outstanding pulls for a URI when a newer didChange arrives. |
| `textDocument/publishDiagnostics` | `version` optional | Stale-drop at `frassum.py:461` skips `version == 0` (falsy). | ⚠️ minor | `is not None`. |
| Notebook sync | Only to servers that declared `notebookDocumentSync` | `notebookDocument/*` goes to all servers. | ⚠️ low | Filter by capability. |
| Request before `initialize` / server that missed the initialize timeout | `ServerNotInitialized`; never send `initialized` before the initialize reply | A server that misses the initialize aggregation is "ignored" (`frassum.py:606-609`) but still gets `initialized`, didOpen, etc. | ⚠️ | Sibling #1: mark such servers *degraded* and exclude them from routing and from `_pushdiags_complete` (`frassum.py:877-879`, which otherwise waits for them forever until timeout). |
| JSON parse errors | `ParseError -32700` | An exception in the client loop kills the session (`rassum.py:571-577`). A missing `Content-Length` is treated as EOF (`json.py:159-161`). | ⚠️ | Sibling #1. |

---

## 5. Server→client fan-in, cancellation and errors

### 5.1 Server→client requests: forward, dedupe, or answer locally?

| Method | Policy for N servers | Why |
|---|---|---|
| `workspace/applyEdit` | **Forward**, never dedupe | Each edit is semantically distinct; the client serializes and versions guard against staleness. |
| `window/showMessageRequest` | **Forward**; optionally prefix `[server]` | The user must answer each one. |
| `window/showDocument` | Forward | — |
| `workspace/configuration` | Forward and apply the `rass` overlay (done) | Each server asks for its own sections. |
| `workspace/workspaceFolders` | Forward. Could later be answered from the cached `initialize.workspaceFolders` plus `didChangeWorkspaceFolders` | — |
| `client/registerCapability` / `unregisterCapability` | **Rewrite ids** and **track** (see 5.2); forward to the client | Ids are per-server. |
| `window/workDoneProgress/create` | **Rewrite token**; forward | Tokens are per-server. |
| `workspace/{semanticTokens,inlayHint,inlineValue,codeLens,foldingRange,diagnostic}/refresh`, `workspace/textDocumentContent/refresh` | **Coalesce**: reply `null` to the server at once, forward at most one per method per short window. Kate returns `MethodNotFound` to all but semanticTokens; compliant servers only send these if the client advertised `refreshSupport`. | The refresh is global; N copies cause N× re-requests. |
| `workspace/diagnostic/refresh` in streaming mode | **Handle locally** (re-pull open docs from that server); don't forward | rass is the pull client in streaming mode. |

### 5.2 Dynamic registration model (needed by lsp-mode; prerequisite for #3/#4)

Per server, keep `dyn: dict[reg_id, (method, registerOptions)]`. The
router's "does server S support method M for document D?" check becomes:

1. static cap from `initialize`, **or**
2. any `dyn` entry for M whose `documentSelector` (3.18 filters: `language`, `scheme`, `pattern` as string or RelativePattern; `notebook`) matches D.

Toward the client, ids become `"<srvidx>:<id>"` and are unmapped on
`client/unregisterCapability` (param `unregisterations`).

Cheaper alternative (S): in the `initialize` copy sent to servers, set `dynamicRegistration: false` for all request-type features. Keep it true for `didChangeWatchedFiles`, `didChangeConfiguration` and `workspace.fileOperations`. Compliant servers then register statically and today's static routing works. Recommended as **step 1**; full tracking as step 2.

### 5.3 Error precedence when merging fan-out responses

When every target errored or was cancelled:

1. If the client cancelled, return `RequestCancelled -32800`.
2. Else if any server returned `ContentModified -32801`, return that. Clients listed in `retryOnContentModified` will retry.
3. Else if any server returned `ServerCancelled -32802`, return that, keeping `data` (pull diagnostics `retriggerRequest`).
4. Else return the first `RequestFailed`/other error, with the message prefixed by the server name.

When some succeeded:

* Return the merged success.
* **Exception:** if every success is empty/null and some error is `ContentModified`, return `ContentModified`. An empty success would suppress the client's retry.

### 5.4 Cancellation propagation

* Client cancels, rass forwards to every target that received the request (done today).
* rass must **still answer once**. Cancel the aggregation timer and purge the state.
* Aggregation timeout: send `$/cancelRequest` to the stragglers.
* rass-originated pulls: cancel superseded ones.

---

## 6. Capability negotiation: merge rules (replace generic `dmerge`)

Principle (the **route/advertise invariant**): *rass must never advertise a capability or option it cannot route to a server that implements it.* Each row pairs a merge rule with its routing rule.

| Capability | Merge | Route |
|---|---|---|
| `positionEncoding` | Always `"utf-16"` (validate the servers) | — |
| `textDocumentSync` | Current change-kind logic (`frassum.py:704-715`). `save.includeText` OR; `willSave` OR; `willSaveWaitUntil` OR | willSaveWaitUntil to the capable server(s) |
| `completionProvider` | `triggerCharacters` **deduped** union; `resolveProvider` OR; **`allCommitCharacters`: drop if servers differ** and push them into each server's items' `commitCharacters` instead; `completionItem.labelDetailsSupport` OR | Today: filter by trigger character (`frassum.py:185-197`) |
| CompletionList (response) | `isIncomplete` OR; materialize `itemDefaults` with `applyKind` (3.18) per source list; drop `itemDefaults` | — |
| `signatureHelpProvider` | trigger/retrigger union, deduped | First capable server, or by trigger char (sibling #2) |
| `codeActionProvider` | If any server is `true` or has an object with no `codeActionKinds`, omit `codeActionKinds`; else union, deduped. `resolveProvider` OR; **`documentation` (3.18) union** | Fan out to capable servers; filter by `context.only` vs kinds |
| `executeCommandProvider.commands` | Deduped union; first writer wins in `commands_map`; warn on collision | `commands_map` |
| `renameProvider.prepareProvider` | From the *chosen rename server only* | `prepareRename` and `rename` to the same server |
| `documentRangeFormattingProvider.rangesSupport` (3.18) | From the *chosen rangeFormatting server only* | `rangesFormatting` to the same server |
| `documentOnTypeFormattingProvider` | `firstTriggerCharacter` from the first server; other servers' first chars plus all `more…` go into `moreTriggerCharacter` (deduped) | By `params.ch` |
| `semanticTokensProvider` | **Owner's object verbatim** (no merge) | All `semanticTokens/*` to the owner |
| `inlineCompletionProvider` (3.18) | OR | First capable (sibling #2 may fan out) |
| `workspace.textDocumentContent.schemes` (3.18) | Deduped union | By URI scheme |
| `workspace.fileOperations.*.filters` | Union, keeping filter→server provenance | `will*Files` fan out by matching filter; merge edits |
| `workspace.workspaceFolders` | `supported` OR, `changeNotifications` OR (`true` if any) | `didChangeWorkspaceFolders` to all |
| `diagnosticProvider` | `interFileDependencies` OR, `workspaceDiagnostics` OR; **drop `identifier`** if N>1 | Pull fan-out (existing) |
| `hoverProvider` etc. (`bool \| {workDoneProgress}`) | `true` if any; `workDoneProgress` only if **all** capable servers have it (FIXME at `frassum.py:793-800`) | — |
| `notebookDocumentSync` | Union of selectors; `save` OR | notebook notifications only to declaring servers |
| `experimental` | Shallow union; on a key clash keep the primary's | Custom `$/` and experimental methods go to the primary (status quo), configurable later (sibling #3) |

---

## 7. Is forcing UTF-16 still right?

**Yes.** Keep it, but validate and document.

* The spec makes `utf-16` the only encoding every server must support. Offering anything else lets servers diverge (upstream #8).
* rass's own didChange text mirror computes UTF-16 offsets (`frassum.py:960-991`).
* Kate 26.08 sends no encodings, so nothing changes there.
* Eglot and lsp-mode would prefer utf-32 or utf-8. They lose a little speed on non-ASCII lines but stay correct.

The "smart" alternative is to negotiate per server and translate positions:

* rass would need to translate every Position/Range in every message, both ways.
* For URIs that aren't open it would have to read files from disk, because definition/references results point at unopened files.
* That is L effort and high risk, for a performance gain only.

Recommended small changes:

* (a) Pin the merged `positionEncoding: "utf-16"`.
* (b) Warn and pin if a server answers something else.
* (c) Rewrite `positionEncodings` even when the client sent `general` without that key.
* (d) State this in the README.

---

## 8. Prioritized improvement list

Effort: S < 1 day, M 1–3 days, L > 3 days. "Sibling" refers to items #1–#6. New items are numbered #7 onward.

| # | Improvement | Rationale | Spec | Risk | Effort | Sibling |
|---|---|---|---|---|---|---|
| **P1** | **Preserve client→server message order.** Route and write requests synchronously in the read loop; only response gathering is async. | Experiment 1: didChange overtakes earlier requests. This is also the root cause of the Kate shutdown/exit race. | [#messageOrdering](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#messageOrdering), [#textDocument_didChange](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_didChange) | M: touches the core loop; needs a test with pipelined messages | S–M | **new #7** (core); affects #1 |
| **P2** | **Correct lifecycle**: shutdown → `null`; answer within ~150 ms; `InvalidRequest` after shutdown; forward `exit`; reap children; exit 0/1. | Experiments 2–3. Kate gives rass only 200 ms. Servers currently get `exit` without `shutdown` (exit code 1) or never get `exit`. | [#shutdown](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#shutdown), [#exit](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#exit) | Low | S | #1 (process supervision), new #7 |
| **P3** | **Namespace server-scoped identifiers**: registration ids, progress tokens (create, `$/progress`, workDoneProgress/cancel routing), server `$/cancelRequest` ids; track `unregisterCapability`; filter `didChangeWatchedFiles` per server, honoring `kind`. | Experiments 5–6: lost file events, wrong progress UI, a cancel button that cancels the other server's work. | [#client_registerCapability](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#client_registerCapability), [#serverInitiatedProgress](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#serverInitiatedProgress), [#window_workDoneProgress_cancel](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#window_workDoneProgress_cancel), [#workspace_didChangeWatchedFiles](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_didChangeWatchedFiles) | Low–M (clients see rewritten ids/tokens; they are opaque per spec) | M | **new #8** |
| **P4** | **Route/advertise invariant for paired and derived requests**: prepareRename↔rename, rangesFormatting↔rangeFormatting, willSaveWaitUntil, onTypeFormatting by char, semanticTokens owner, inlineCompletion, textDocumentContent by scheme, will*Files by filter. Default route = *first capable server*, not the primary. | Today the client is told a feature exists and the request then hits a server without it (MethodNotFound, or rename silently aborted after prepareRename fails). Eglot and lsp-mode use prepareRename and willSaveWaitUntil. | [#textDocument_prepareRename](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_prepareRename), [#textDocument_rangeFormatting](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_rangeFormatting), [#textDocument_willSaveWaitUntil](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_willSaveWaitUntil), [#textDocument_semanticTokens](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_semanticTokens), [#workspace_textDocumentContent](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_textDocumentContent) | Low | M | **#2, #3 must adopt this**; new methods list for #2 |
| **P5** | **Dynamic registration**: step 1 (S) strips `dynamicRegistration` for request features in the server-bound client caps; step 2 (M) tracks registrations (per-server, with documentSelector) and feeds routing. | lsp-mode advertises dynamic registration for ~15 features. Servers in the vscode-* family register formatting and others dynamically, and rass then never routes to them. | [#client_registerCapability](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#client_registerCapability) | Step 1: low (a few servers might expose fewer features). Step 2: M | S → M | #3 (routing tables), #4 (documentSelector filters) |
| **P6** | **Cancellation & error semantics**: always reply to cancelled requests (`-32800`); cancel stragglers on aggregation timeout; error precedence (§5.3); purge `response_aggregations`; `RequestFailed` instead of `MethodNotFound` for "no capable server / unknown command". | JSON-RPC conformance. Lets `retryOnContentModified` work through rass. Saves server CPU. | [#cancelRequest](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#cancelRequest), [#errorCodes](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#errorCodes), [#staleRequestSupportOptions](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#staleRequestSupportOptions) | Low | S–M | #1 (timeouts), #2 (merge) |
| **P7** | **Per-capability merge table** (§6): dedupe lists; codeActionKinds `true`-vs-list; `allCommitCharacters`; executeCommand first-wins plus 3.18 `CodeActionKindDocumentation.command` indexing; `diagnosticProvider.identifier`; `workDoneProgress` AND; pin `positionEncoding`. | The generic `dmerge` advertises over-restrictive or wrong options. Upstream #30 (inlay hints) is a symptom of the FIXME. | [#initialize](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#initialize), [#textDocument_codeAction](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_codeAction), [#workspace_executeCommand](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#workspace_executeCommand) | Low | M | **#2** (shares the table); #5 `rass check` can print the merged caps |
| **P8** | **Pull-diagnostics compliance**: omit a null/`-1` `previousResultId` (#66); fix the `'textDocument/diagnostics'` typo (`frassum.py:552`); retrigger only on `ServerCancelled`, default true, bounded, null-safe; handle `workspace/diagnostic/refresh` in streaming mode; cancel superseded pulls; `version is not None`. | tsgo breaks today (#66). Unbounded retrigger loop risk. Lost `data` for code actions on pulled diagnostics. | [#textDocument_pullDiagnostics](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#textDocument_pullDiagnostics), [#diagnostic_refresh](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#diagnostic_refresh) | Low | S | **new #9** (diagnostics protocol); touches #4 (diagnostic filters) |
| P9 | **Partial results / workDone tokens in fan-out**: strip `partialResultToken` (and keep `workDoneToken` on only one target) when N>1; later implement #31 properly. | Partials bypass merge and stash, breaking resolve routing; N servers write begin/end on one token. Target editors don't send these yet, so it is mostly future-proofing. | [#partialResults](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#partialResults), [#clientInitiatedProgress](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#clientInitiatedProgress) | Low (strip) / M (implement) | S / L | #2 |
| P10 | **Completion-list merge correctness**: materialize `itemDefaults` with 3.18 `applyKind` per source; `isIncomplete` OR. | Cross-server leakage of editRange, commitCharacters and `data`. | [#completionList](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#completionList) | Low | S | #2 |
| P11 | **Refresh coalescing** for all `*/refresh` (including 3.18 foldingRange and textDocumentContent). | N servers produce N global refreshes and N× re-requests. | refresh anchors above | Low | S | new #8 (fan-in) |
| P12 | **UTF-16 pinning + validation + docs** (§7). | Defends against non-compliant servers; documents the trade-off for Eglot and lsp-mode. | [#positionEncodingKind](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#positionEncodingKind) | Very low | S | #6 (docs) |
| P13 | **Attribution of server-originated messages**: `[server]` prefix on `window/logMessage`, `$/logTrace`, `showMessage(Request)`; map `MessageType.Debug (5)`; handle `MarkupContent` diagnostic messages in any rewriting. | Debuggability with N servers; 3.18 Debug type and markupMessage. | [#window_showMessageRequest](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#window_showMessageRequest), [#logTrace](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#logTrace), [#diagnostic](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#diagnostic) | Low | S | **#6** |
| P14 | Harden the internal id namespace (`rass{N}` → unguessable prefix); reverse-map server `$/cancelRequest`. | Theoretical collisions. | [#requestMessage](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#requestMessage) | Very low | S | new #8 |
| P15 | Notebook notifications only to `notebookDocumentSync` servers. | Spec hygiene; low impact for target editors. | [#notebookDocument_synchronization](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#notebookDocument_synchronization) | Low | S | #4 |

---

## 9. Notes for sibling items

* **#1 crash isolation**
  * P2 (lifecycle) and P6 (timeouts and cancel) overlap. Decide which spec owns `exit` handling and child reaping.
  * The initialize-timeout server ("ignored for the session", `frassum.py:606-609`) still gets every notification and still counts in `_pushdiags_complete` (`frassum.py:877-879`). Mark it *degraded*.
  * A dead server must also release its registrations (P3/P5), its progress tokens (end them toward the client), its `commands_map` entries and its stash entries.
  * Kate's 200 ms shutdown budget: any graceful-restart logic must not block shutdown.
  * Client-side JSON errors should produce a `ParseError` reply, not tear down the session (`rassum.py:571-577`).
* **#2 aggregating more methods**
  * Adopt the route/advertise invariant (P4) and the merge table (§6) instead of `dmerge`.
  * Stash `data` for codeLens, inlayHint, documentLink and workspaceSymbol so resolve routes correctly (`frassum.py:126-139`).
  * Never fan out `partialResultToken` or `workDoneToken` naively (P9).
  * Use the error precedence in §5.3.
  * New 3.18 methods to put in the routing table: `textDocument/inlineCompletion`, `textDocument/rangesFormatting`, `workspace/textDocumentContent`.
  * Hierarchies (`callHierarchy`/`typeHierarchy`): `prepare*` and the follow-up `incomingCalls`/`supertypes`/... must go to **the server that produced the item**. Stash the item's `data` the way codeAction does.
* **#3 declarative routing**
  * The routing table must express "same server as method X" (prepareRename→rename, rangesFormatting→rangeFormatting), "by URI scheme" (textDocumentContent), "by trigger character" (completion, onTypeFormatting, signatureHelp), "by fileOperations filter" and "owner" (semanticTokens).
  * Capability checks must consult dynamic registrations (P5).
* **#4 language/diagnostic filters**
  * Dynamic registrations carry `documentSelector`s, including 3.18 RelativePattern `pattern`s. Reuse the same matcher.
  * If a server is filtered out for a document it must get **none** of didOpen/didChange/didClose for it, and must not be counted as an expected diagnostics responder (`_pushdiags_complete`).
  * Diagnostic `message` may be `MarkupContent` (3.18).
* **#5 `rass check`**
  * Good place to print the merged capabilities and flag conflicts: semantic-token legend owner, executeCommand collisions, `positionEncoding` other than utf-16, servers that register dynamically, `codeActionKinds` true-vs-list, rename/prepareRename split.
* **#6 docs/logging/TOML presets**
  * Document the UTF-16 policy (§7), the `$streamingDiagnostics` extension, and that rass rewrites registration ids and progress tokens.
  * Server-name prefixes on log, trace and showMessage (P13); map `MessageType.Debug`.
  * Preset/TOML schema may need `semantic_tokens_owner`, `commands` priority, and a `dynamic_registration = false` override.

---

## 10. Open questions

1. **Ordering fix shape.** Process each client message fully (routing and writes) before reading the next? That would serialize `textDocument/diagnostic`'s push-publish await. Or use a single ordered dispatch queue? Either works. The first is simpler and matches what JSON-RPC peers expect.
2. **Cancelled requests.** Reply immediately with `RequestCancelled`, or wait briefly for partial results the client could use? The spec allows either. Immediate is simpler and is what Kate and Eglot effectively need (both forget the id).
3. **Dynamic registration.** Is stripping `dynamicRegistration` acceptable for all bundled presets? Need to verify that eslint, biome, tailwind, vue-language-server and the vscode-*-language-servers register statically when told the client can't do dynamic registration. Some only register `didChangeWatchedFiles` dynamically, which is fine.
4. **Refresh coalescing.** Should rass answer a server's refresh before the client has? The spec leaves it to the implementation. Answering early is safe because `void` responses carry no information.
5. **Progress tokens.** Does any target client special-case token *types*? Rewriting int tokens to strings is spec-legal (`ProgressToken = integer | string`). Spot-check Kate's `$/progress` handler.
6. **Kate 26.12** adds pull diagnostics (`textDocument/diagnostic`, seen in `v26.11.90`). Re-test the non-streaming pull merge with Kate before it ships. Kate 26.08 users only see push.
7. **3.19.** Nothing is in the changelog yet. Watch https://github.com/microsoft/language-server-protocol/tree/gh-pages/_specifications/lsp/3.19 (and the vscode-languageserver-node `next` releases) for proposed features before the spec freezes.
8. **WorkspaceEdit merging** for `will*Files` fan-out: concatenate `documentChanges` blindly, or detect overlapping ranges and drop the later server's edit with a warning? Overlap is rare but would make the client reject the whole edit.

---

### Sources

* LSP 3.18 spec: https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/ (sources: `_specifications/lsp/3.18/**`, `_includes/messages/3.18/**` in github.com/microsoft/language-server-protocol, gh-pages, fetched 2026-12-04)
* LSP 3.19 (upcoming): https://microsoft.github.io/language-server-protocol/specifications/lsp/3.19/specification/
* metaModel 3.18: https://github.com/microsoft/language-server-protocol/blob/gh-pages/_specifications/lsp/3.18/metaModel/metaModel.json
* vscode-languageserver-node releases: https://github.com/microsoft/vscode-languageserver-node/releases
* Kate LSP client: https://github.com/KDE/kate/blob/v26.08.3/addons/lspclient/lspclientserver.cpp (plus master for the 26.12 changes)
* Eglot: https://github.com/emacs-mirror/emacs/blob/master/lisp/progmodes/eglot.el
* lsp-mode: https://github.com/emacs-lsp/lsp-mode/blob/master/lsp-mode.el
* Upstream rass issues: #7, #8, #30, #31, #66 (github.com/joaotavora/rassumfrassum)
* Reproduction harness: `/tmp/rass-proto-exp/{fakesrv.py,client.py}`
