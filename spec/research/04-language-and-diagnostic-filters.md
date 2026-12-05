# 04 — Per-server language filters and diagnostic filtering/dedup

Status: research for spec, nothing implemented.
Branch inspected: `kate-improvements` @ `e503f74`. All `frassum.py` / `rassum.py` / `main.py` line numbers refer to that tree.
Experiments were run from `/tmp/r04` (pyrefly 1.5.0 + ruff 0.17.6 through `rass kate-python`) and `/tmp/lspres` (servers run directly by a probe client).

---

## 0. TL;DR

* **A. Language filters.** Today every `textDocument/did*` notification goes to every server (`frassum.py:241-243`, `:362`). Diagnostic aggregation waits for *all* servers (`frassum.py:871-879`). Several real servers misbehave when given foreign documents:
  * vscode-css-language-server reports CSS parse errors on `.html` files.
  * pyrefly parses `.ts` and `.toml` as Python; hover on `main.ts` returned `Literal[1]`.
  * vtsls hover on `.py`/`.css` returns JSON-RPC error `-32603`.
  * typescript-language-server throws on `didOpen` of non-JS files.
  * Tailwind starts project init on the first `didOpen` of *any* file.

  None of the servers gives rass a usable selector of its own:
  * Tailwind registers everything with `documentSelector: null`, and only when the client advertises dynamic registration.
  * vtsls, pyrefly and the CSS server register nothing.

  So V1 should use a **static, user/preset-declared selector per server** (languageIds plus LSP-style `DocumentFilter`s). Each document records the set of servers it was opened on, and every per-document message goes to that set.
* **B. Diagnostic filters.**
  * A per-server `ignore` list (match on code/source/severity/tags/message) applied at one choke point. Four diagnostic paths must all go through it; there is also a fifth path that bypasses the document table.
  * Optional cross-server **dedup** driven by an explicit equivalence rule, e.g. `pyrefly:unused-import ≡ ruff:F401`, same range, prefer ruff.
  * Dedup is stateful: it needs per-uri, per-server caches and must re-emit when the preferred server's set changes.
  * The `data` field must survive.
  * Ruff's quick fixes only work if the diagnostic sent back in `codeAction.context` has `source == "Ruff"` **and** carries its original `data` (`ruff_server/src/lint.rs:305-330`).
  * Shadowed diagnostics should therefore be kept and re-injected into code-action requests sent to their owning server.
* **Quick win that needs no rass change:** `[tool.pyrefly.errors] unused-import = "ignore"` in `pyproject.toml` removes pyrefly's duplicate, verified in experiment §2.6. The rass-side filter is still useful for servers with no such knob, for many-language instances, and for per-editor policy.

---

## 1. Current behaviour (file:line)

### 1.1 Document state

* `LspDocument` (`frassum.py:36-54`) holds:
  * `uri`, `docver`, `text` (a full mirror), and `language_id`;
  * stash bookkeeping;
  * `inflight_pushes` (server_id → diagnostics);
  * `push_diags_timer` and `push_dispatched`;
  * `inflight_pulls` (server_id → resultId).
* There is **no per-document record of which servers have the doc open.**
* `didOpen` (`frassum.py:289-297`):
  * calls `reset_state` (`:255-283`), which rebuilds `LspDocument` and keeps `text`/`language_id`;
  * stores `text` and `languageId` (`:292-293`);
  * calls `forward_all()` (`:241-243`), which sends to every server in `self.servers`;
  * in streaming mode, starts an internal pull (`:296-297`).
* `didChange` (`:298-306`) goes through `_forward_did_change` (`:330-385`), which loops over **all** servers (`:362`). Per server it translates the sync kind:
  * full-sync servers get the mirrored full text;
  * incremental servers get the changes verbatim;
  * `_RANGED_ONLY_SERVERS` (Ruby LSP) get a didClose + didOpen re-sync built from `state.language_id` (`:366-381`).
* `didSave` (`:307-314`) updates the mirror if text is included, then calls `forward_all`.
* `didClose` (`:285-288`): `close_state` (`:245-253`) cancels the timer, drops stash entries and the document, then calls `forward_all`.
* `workspace/didChangeWatchedFiles` (`:315-326`) is the **only** notification already filtered per server. It uses globs captured from `client/registerCapability` (`:425-442`). There is a FIXME: the whole params object is forwarded rather than the matching subset.
* Everything else goes through `forward_all()` (`:327-328`). That includes `initialized`, `workspace/didChangeConfiguration`, `workspace/didChangeWorkspaceFolders`, `$/setTrace`, `exit`, **`notebookDocument/did*`** and `textDocument/willSave`.

### 1.2 Request routing (`LspLogic.on_client_request`, `frassum.py:110-234`)

Routing is purely by **static** capability (`server.caps`, set from the initialize response at `:576-598`). It never looks at the document:

| Method(s) | Routing | Line |
|---|---|---|
| `*resolve` | Back to the stashing server, via the `data` lean-id | 126-139 |
| `initialize` / `shutdown` | All servers | 142-164 |
| `textDocument/codeAction` | All servers with `codeActionProvider` | 167-168 |
| definition / typeDefinition / implementation / declaration / references | All capable servers, merged | 171-178 |
| `workspace/executeCommand` | `commands_map` | 180-182 |
| `textDocument/completion` | All capable servers, filtered by triggerCharacter | 185-197 |
| rename / formatting / rangeFormatting / documentSymbol | First capable server | 200-209 |
| `textDocument/diagnostic` | All with `diagnosticProvider`; registers inflight pulls | 212-231 |
| everything else (hover, signatureHelp, semanticTokens, inlayHint, workspace/symbol, …) | **Primary only** | 234 |

* If no target is found, rass replies with JSON-RPC error `-32601 "[rass] no servers to handle …"` (`rassum.py:458-468`). This matters for language filters, because "no server handles this doc" would surface as an error in the editor.
* The user's `_mason.hover_to_all` (`~/.config/rassumfrassum/_mason.py`) is a subclass that fans hover/signatureHelp out to all capable servers. It shows that per-method routing is already being customised ad hoc; item #3's routing table should absorb it.

### 1.3 Capabilities advertised to the client

* `_merge_initialize_payloads` (`frassum.py:771-824`) unions the servers' capabilities:
  * the first non-null value wins for scalars;
  * dicts are deep-merged;
  * `semanticTokensProvider` is not merged (`:791`), so only one legend survives.
* The text sync kind is recomputed at `:701-715`.
* Nothing is scoped per language. A capability from any server is advertised for every document the editor attaches to rass.

### 1.4 Dynamic registration

* Server→client requests are forwarded to the client with remapped ids (`rassum.py:597-633`). `logic.on_server_request` (`frassum.py:415-442`) only snoops `workspace/didChangeWatchedFiles` registrations and always returns `None`, so the request is forwarded.
* **Pre-existing gap:** a dynamic registration for `textDocument/hover`, `completion`, `codeAction`, etc. reaches the client, but rass never records it, so routing (which uses static `s.caps`) does not know about it.
  * Tailwind registers hover/colorProvider/codeAction/codeLens/documentLink/completion dynamically **only if** the client advertises `textDocument.<feature>.dynamicRegistration` (`tailwindcss-language-server/src/tw.ts:919-960`).
  * Otherwise it falls back to static capabilities (`tw.ts:1133-1160`).
  * Kate, Eglot and Helix don't advertise dynamic registration for these features, so they get static caps and rass routes correctly.
  * Neovim advertises `dynamicRegistration=true` for hover, codeAction, formatting and others (`runtime/lua/vim/lsp/protocol.lua`). In Neovim, Tailwind would register dynamically and rass's `s.caps` lookups would miss it.
  * rass passes `capabilities` through almost untouched (`frassum.py:142-160`; only `$streamingDiagnostics`, `positionEncodings` and `diagnostic` are edited).

### 1.5 Diagnostic paths (every one a future filter must cover)

| # | Path | Where | Notes |
|---|---|---|---|
| P1 | push, non-streaming, tracked doc | `on_server_notification` `frassum.py:451-504`. `_stash_diagnostics_data` at `:457`, `_add_source_attribution` at `:458`, stale-version drop at `:461`, aggregate into `state.inflight_pushes` at `:475`, publish via `_publish_pushdiags` `:881-898` (concatenation of all servers' lists) | Completeness test `_pushdiags_complete` `:871-879` requires **every** server (`self.servers.keys()`) to have pushed or be pulling. Otherwise there is a 1000 ms timer (`:600-605`). |
| P2 | push, streaming, tracked doc | `:465-471`. Becomes `$/streamDiagnostics` with `token = f"{name}-{id}"` | One client-side bucket per server token. |
| P3 | push for an **untracked** uri | `:505-514` | Non-streaming: forwarded **raw, unaggregated, without source attribution or stash** (`:514`). Two servers publishing for the same untracked uri overwrite each other on the client. Streaming: converted with a token. |
| P4 | client-initiated pull (`textDocument/diagnostic`), non-streaming | Routing `:212-231`. Merge in `process_responses` `:652-663` (concatenates, adds source, drops `resultId`) | **Bug:** the stash branch in `on_server_response` tests `'textDocument/diagnostics'` (`:552`, extra `s`), so pull-diagnostic `data` is never stashed and reaches the client raw. Also `:544-550` is an unreachable duplicate `codeAction` branch. |
| P5 | rass-initiated pull in streaming mode | `_pull_and_stream_diags` `:900-953`. Stash `:928`, attribution `:929`, `$/streamDiagnostics` `:939` | Pulls **every** `diagnosticProvider` server (`:941`) and, for inter-file servers, every other open doc (`:950-953`). |
| P6 | `workspace/diagnostic` | Not special-cased, so it goes to primary only (`:234`) | Out of scope, but a filter should apply if it is ever fanned out. |

* `_add_source_attribution` (`frassum.py:1011-1014`) only sets `source` when it is missing, to `server.name`. Before initialize that name is `basename#index` (`rassum.py:110-111`). Afterwards it is `serverInfo.name` (`frassum.py:577-578`).
* Upstream #39 ("hide the language identifier server in the diagnosis") asked for a way to shorten or hide this. It was closed with no comment.
* `source` is **load-bearing for ruff**: `fixes_for_diagnostics` keeps only context diagnostics whose `source == "Ruff"` (`ruff/crates/ruff_server/src/lint.rs:310`). Any future source-rewriting (prefixing, hiding) must be undone before forwarding to ruff.

### 1.6 `data` stash and code actions

* `_stash_data` (`frassum.py:858-869`) replaces `data` with `id(payload)` and records `(payload, original_data, server)`.
* `process_request` (`:735-750`) restores the original `data` on every `context.diagnostics[*]` before *each* server receives a `codeAction`. So pyrefly also receives ruff's restored data, which is harmless.
* Stash entries are freed on `reset_state` / `close_state` (`:251-252`, `:265-266`). A diagnostic that is filtered out after being stashed would leak until the next version, so the filter should run **before** stashing.

---

## 2. Evidence from experiments

### 2.1 pyrefly + ruff on `import os` (rass `kate-python`, non-streaming, the user's real setup)

```
Ruff    F401          sev 2 (Warning) tags [1] range 0:7-0:9  "`os` imported but unused\n\nhelp: Remove unused import: `os`"  codeDescription ruff docs, data {...fix...}
Pyrefly unused-import sev 4 (Hint)    tags [1] range 0:7-0:9  "Import `os` may be unused"  codeDescription pyrefly docs, data {...}
Ruff    UP035 tags [2] (Deprecated) on `from typing import List` (no pyrefly twin)
```

The ranges are **identical** and both diagnostics are tagged `Unnecessary`. They differ in code, severity, message and source. Only an explicit equivalence table can call these "the same meaning".

### 2.2 Code actions at `os` (same session)

| `context.diagnostics` sent | Actions returned |
|---|---|
| both | Pyrefly "Remove unused import: `os`", Pyrefly "Add `# pyrefly: ignore[unused-import]`", Ruff (F401) remove, Ruff (F401) disable for this line, Ruff fixAll, Ruff organizeImports |
| only pyrefly's | Pyrefly remove + ignore, Ruff fixAll, Ruff organizeImports. **No Ruff F401 quick fixes.** |
| only ruff's | everything |
| none (`[]`) | Pyrefly remove + ignore, Ruff fixAll, Ruff organizeImports |

* **Pyrefly computes its quick fixes from its own analysis, regardless of context.**
* **Ruff's quick fixes exist only if its own diagnostic, with original `data` and `source: "Ruff"`, is in the context.**

So dropping pyrefly's twin and keeping ruff's loses nothing. Dropping ruff's loses the `noqa` and ruff-specific fixes unless rass re-injects it (§4.4).

### 2.3 What editors put in `context.diagnostics`

* **Kate** (`addons/lspclient/lspclientpluginview.cpp`, master fetched 2026-12-04):
  * From the diagnostics panel item, it sends **exactly that one diagnostic** (`:1196`, `documentCodeAction(url, range, {}, {diagnostic}, …)`).
  * From the "Code Action" menu, it sends **an empty list** (`:1686`).

  In Kate, ruff F401 fixes therefore only show when invoked from ruff's own diagnostic item. A hidden diagnostic is unreachable from Kate's panel.
* **Eglot** collects the flymake diagnostics in the region whose `eglot-lsp-diag` is the original LSP object, so it echoes `data` back. lsp-mode does the same.

### 2.4 Native knob (no rass change)

`pyproject.toml`:
```toml
[tool.pyrefly.errors]
unused-import = "ignore"
```
* Result: pyrefly's hint disappears, and ruff F401 and pyrefly `unsupported-operation` remain. Verified in `/tmp/r04/proj2`.
* Pyrefly still offers its "Remove unused import" code action. Duplicate *code actions* (pyrefly remove + ruff remove) are a separate issue, discussed in §4.5.
* Pyrefly error kinds `unused-import`, `unused-variable` and `unused-parameter` default to `hint` (https://pyrefly.org/en/docs/error-kinds/).

### 2.5 Foreign documents (servers run directly, `/tmp/lspres/exp`)

| Server | Given a foreign doc… | Harm |
|---|---|---|
| tailwindcss-language-server 0.16 | `didOpen` of `main.py` triggers project init (`onDidOpen → project.enable(); tryInit()`). It then publishes empty diagnostics and returns `null` hover. Language gating happens inside features (`isCssDoc`/`isHtmlDoc`/`isJsDoc` against `languages.ts` + `tailwindCSS.includeLanguages`). Project matching is path-only (single project ⇒ `<root>/**`). | Perf: init plus a 500 ms debounced validate on every change, and empty publishes. Not wrong output. |
| vscode-css-language-server | Unknown languageId: "Document type is X, using css instead". `validateTextDocument` has no language check. | **False diagnostics** (`css-ruleorselectorexpected` on `index.html`). Nonsense hover ("Selector Specificity") on `.py`/`.ts`. |
| vscode-html-language-server | Validation only for `languageId === 'html'`. Hover/completion parse anything as HTML (null in tests). | Mostly harmless. |
| vtsls 0.3 | Silently ignores the open. **Hover errors with `-32603` "Cannot find provider for hover"**. | Error popups in the editor. With rass hover routed to primary=vtsls, any non-TS doc in a shared instance errors. |
| typescript-language-server | `didOpenTextDocument` **throws** `Cannot open document … (languageId: …)` for non-JS/TS (src/lsp-server.ts). | Logged error per open. |
| vscode-eslint-language-server | `validate:"on"` lints every doc (flat-config `files` decides). With `onIgnoredFiles:"warn"` you get **"File ignored because no matching configuration was supplied."** on `.py`. `validate:"probe"` sends `eslint/probeFailed` requests. Pull diagnostics only. | False diagnostic, and an extra request round trip. |
| ruff 0.17 | Lints only Python (plus `pyproject.toml`/`ruff.toml` via `include`, which gives RUF200 parse errors). Markdown only for formatting (`resolve.rs is_document_excluded`). | Fine; but note **ruff wants `toml` docs** too. |
| pyrefly 1.5 | Accepts any languageId and parses it as Python. Errors are filtered by `project_includes`, but **hover on `main.ts` → `(variable) a: Literal[1]`** and every didOpen re-publishes all open files. | Wrong hover/completion; wasted work on big non-Python files. |

### 2.6 Dynamic registrations observed (client advertising `dynamicRegistration: true`)

| Server | Registrations | documentSelector |
|---|---|---|
| tailwind | hover, documentColor, codeAction, codeLens, documentLink, completion (after first project init), didChangeConfiguration, didChangeWatchedFiles | **`null`** for all text features |
| eslint | `textDocument/formatting` per file (if `format` on) | `[{scheme:'file', pattern:'<abs path>'}]` |
| ruff | formatting and rangeFormatting, plus watched files | `[{language:"python"},{language:"markdown"},{language:"python",notebook:"*"}]` |
| html | formatting and rangeFormatting (if `rangeFormatting.dynamicRegistration` and no `provideFormatter`) | `[{language:'html'},{language:'handlebars'}]` |
| pyrefly | watched files, didChangeConfiguration `{section:"python"}` | none |
| vtsls, css | none | — |

Conclusion: **no server registers `textDocument/didOpen` (sync) with a selector**, and the selectors that do exist are for formatting only. Auto-deriving routing from registrations is not viable as the primary mechanism.

---

## 3. Part A design — document selectors and routing

### 3.1 Selector model

Use LSP 3.17 `DocumentFilter` semantics (spec `#documentFilter`: `{language?, scheme?, pattern?}`, at least one set; glob syntax `* ? ** {} [] [!…]`), with VS Code's union and score semantics (`vscode.d.ts` `DocumentFilter`; `languages.match`: any defined field mismatching gives 0).

```text
ServerSelector := {
  languages?: [languageId | "*"],          # sugar for [{language: id}]
  documents?: [DocumentFilter],             # {language?, scheme?, pattern?}
  exclude?:   [DocumentFilter],             # evaluated after include
}
handles(server, doc) := (no selector) OR (matches(languages ∪ documents) AND NOT matches(exclude))
```

* **Default: no selector means all documents.** This keeps today's behaviour, so existing presets and `--` CLI usage are unchanged.
* `pattern` is matched against the filesystem path for `file:` URIs (reuse `_uri_matches_pattern`, `frassum.py:1055-1068`), extended to support `**` and braces properly. `PurePosixPath.match` treats `**` as a single segment before Python 3.13 (`full_match`), so this needs a real glob→regex. `expand_braces` already exists (`util.py`).
* `scheme` defaults to "any". Untitled buffers (`untitled:`) and Kate's unsaved docs have non-file schemes. Patterns never match them, but languages do.
* **languageId aliases.** Editors disagree:
  * Kate sends `bash`; Eglot and Neovim send `sh`; the spec says `shellscript`.
  * Kate sends `c-sharp`; the spec says `csharp`.
  * Kate's id is the settings key, so users can invent anything.

  Provide a small built-in alias table (`sh`/`bash`/`zsh` → `shellscript`, `c-sharp` → `csharp`, `js` → `javascript`, `jsx`/`js-jsx` → `javascriptreact`, …). It applies to **matching only**; the languageId forwarded to servers stays unchanged (see the open question on rewriting). Users can extend it.

### 3.2 Per-document routing state (the key structural change)

Add `LspDocument.servers: set[int]`, the ids of servers that were sent `didOpen` for this uri.

* **didOpen:**
  1. Compute `targets = [s for s in servers if handles(s, doc)]`.
  2. Send didOpen only to them, and record the set.
  3. If `targets` is empty, still track the document (the mirror is needed for codeAction, data stash and so on) and log at `info`.
* **didChange / didSave / willSave / willSaveWaitUntil / didClose:** send to `state.servers` and **never recompute**. This guarantees no `didChange` without a prior `didOpen`, even if config is reloaded. `_forward_did_change`'s loop (`:362`) iterates `state.servers` instead of `self.servers`.
* **didOpen for an already-tracked uri** (Eglot re-sends didOpen after a major-mode change without didClose; see §6):
  1. Diff the old and new target sets.
  2. Send synthetic `didClose` to servers leaving the set.
  3. Send `didOpen` to servers joining it.
  4. Servers in both sets get the didOpen as today. The spec-correct alternative is a didClose + didOpen pair, which rass could synthesize when `languageId` changed.
* **languageId change via Kate:** Kate connects `highlightingModeChanged → untrack` (`lspclientservermanager.cpp:1182`), and `untrack → _close` sends `didClose` (`:1202`, `:1219-1223`). A re-track then sends `didOpen` with the new id. This falls out naturally: close drops the state, and open recomputes the targets.

### 3.3 Diagnostic aggregation must use the per-doc set

* `_pushdiags_complete` (`:871-879`) must compare against `state.servers` (intersected with the servers that publish or pull), not `self.servers.keys()`. Otherwise **every aggregation for a filtered doc waits out the 1000 ms timer**. This is the most likely regression to slip through.
* `textDocument/diagnostic` targets (`:218`) become `[s for s in servers if id(s) in state.servers and s.caps.get('diagnosticProvider')]`.
* `_pull_and_stream_diags` (`:941-953`) must skip servers not in `state.servers`, and do the same for **each neighbour**. Otherwise vtsls would be pulled for `.py` neighbours.
* `on_server_notification` P1/P2: a server publishing for a tracked uri it was *not* opened on is legitimate. For example, pyrefly publishes for files it discovered, and vtsls publishes `tsconfig.json`. Treat it like P3 (untracked), or drop it via `ignore_unopened: true`. V1: forward as today, but do not add it to `inflight_pushes` for completeness counting.

### 3.4 Document-scoped requests

Introduce a single helper `doc_servers(method, params) -> list[Server] | None` that extracts the uri:
* `params.textDocument.uri` for almost everything;
* `params.item.uri` for `callHierarchy/*` and `typeHierarchy/*` (these could also be routed via the stash as with resolve);
* `params.notebookDocument.uri`;
* `None` for workspace-scoped methods.

All routing branches in `on_client_request` then intersect their candidate list with `doc_servers`:
* codeAction `:168`, location methods `:178`, completion `:186`;
* first-capable methods `:206`: pick the first capable server **that handles the doc**. This fixes "formatting goes to the wrong server" in a shared instance;
* the default-primary branch `:234`, which becomes "first server that handles the doc, preferring primary".

**Empty result after filtering:**
* Do not return `-32601` (`rassum.py:458-468`).
* For document-scoped methods, return a successful empty result (`null`; `[]` for codeAction, `{"items": [], "kind": "full"}` for `textDocument/diagnostic`) via `DirectResponse`.
* An error makes Kate show a message and Eglot log a warning, even though "nobody handles hover for CSS here" is a normal condition.

**Untracked uri** (request for a document that was never opened): evaluate `handles()` with `language` unknown, meaning pattern/scheme only. Language-only filters don't match, so fall back to all capable servers. This is today's behaviour and the safe direction.

**Resolve requests** (`:126-139`) already route by stash, so they need no change.

### 3.5 Workspace-scoped requests and notifications — unchanged in V1

* `workspace/symbol` (primary only today), `workspace/executeCommand` (`commands_map`), `workspace/didChangeConfiguration`, `workspace/didChangeWorkspaceFolders` and `initialized` all keep going to all servers or by their existing rule.
* `workspace/didChangeWatchedFiles` stays glob-filtered (`:315-326`). Its FIXME, sending only the matching `changes` per server, is orthogonal but cheap to fix in the same patch. Note that Kate never sends this notification; Eglot does.
* `workspace/willRenameFiles` / `didRenameFiles` / `willCreateFiles` etc.: servers declare `fileOperations` filters (`workspace.fileOperations.*.filters`) in their caps. A later improvement is to route by those; V1 sends to all, as today.

### 3.6 Capability advertisement effects

* Merged capabilities remain a union. The editor will send requests for documents no server serves, and §3.4's empty `DirectResponse` handles that.
* **Trigger characters:** the completion `triggerCharacters` union may include characters meaningful only to a server that doesn't handle this doc. `:189-195` already drops servers whose triggers don't include the character; combined with `doc_servers` this gives an empty list, which yields an empty completion result, not an error.
* **semanticTokens:** only one legend is advertised (`:791`, the first server's). Semantic token requests must go only to the server whose legend was advertised, and only if it handles the doc; otherwise return `null`. Legend remapping is deferred.
* **textDocumentSync:** unchanged; the client still opens everything it attaches to rass.
* **notebookDocumentSync:** currently merged and passed to the client (seen in the experiment: ruff advertises it). See §3.8.

### 3.7 Dynamic registration — what rass can and should do

* **The server already says what it wants.** `TextDocumentRegistrationOptions.documentSelector` (spec `#textDocumentRegistrationOptions`; `null` means "use the client-side selector") is exactly this information. Ruff's and html's formatting registrations carry real selectors, but Tailwind's are `null` and no server registers sync. So:
  * **V1 policy: absorb text-feature registrations.** In `on_server_request`, for `client/registerCapability` entries whose `method` starts with `textDocument/`:
    1. record `(server, method, registerOptions)` in `server.dyn_caps`;
    2. treat it as a capability for routing. A non-null `documentSelector` further restricts that method for that server; `null` means the server's static selector;
    3. reply success to the server via `DirectResponse`. Only forward to the client if the *client* advertised dynamic registration for that method, which is needed so Neovim et al. send requests at all. In practice the merged static caps usually already advertise the method.
  * **Alternative / complementary (simpler):** strip `textDocument.*.dynamicRegistration` from the client capabilities forwarded to servers in the `initialize` branch (`:142-160`). Servers such as Tailwind (`tw.ts:1133-1160`), eslint and html then fall back to static capabilities, which rass already routes on. Kate, Eglot and Helix lose nothing: Kate void-acks registrations and ignores them (`lspclientserver.cpp` around `:2325`), and Eglot only implements `workspace/didChangeWatchedFiles` (eglot.el `eglot-register-capability`). Neovim users lose per-file formatting registration from eslint, which is acceptable. **Recommend this for V1**, because it is a one-line, deterministic fix to a pre-existing gap. The absorb approach is deferred.
  * **`unregisterCapability`** must be handled symmetrically if absorbing.
* **Sync registration** (`textDocument/didOpen` with a selector) requires advertising `synchronization.dynamicRegistration: true` to servers. No observed server uses it. Deferred; if implemented, a registered sync selector would intersect with (and could replace) the configured one.
* **Static `documentSelector` inside capabilities:** some capabilities embed `StaticRegistrationOptions & TextDocumentRegistrationOptions`, e.g. `diagnosticProvider.documentSelector` (the CSS server sends `null`). A cheap improvement is to honour a non-null embedded `documentSelector` as a per-feature filter. Deferred.

### 3.8 Notebook documents (LSP 3.17 `notebookDocument/*`)

* Today `notebookDocument/didOpen|didChange|didSave|didClose` fall into `forward_all` (`:327-328`), which sends them to servers that never advertised `notebookDocumentSync`. That is a protocol violation even without filters.
* **V1:** route `notebookDocument/*` only to servers whose caps contain `notebookDocumentSync`, intersected with the server selector, matched against `notebookType` / notebook URI via `notebookSelector[*].notebook`. Track a minimal `notebook_servers[uri]` set so open and close are symmetric.
* Cell documents (`vscode-notebook-cell:` scheme) appear inside notebook messages, not as `textDocument/didOpen`, so the per-cell language filter (`notebookSelector[*].cells[*].language`) is deferred. Neither Kate nor Eglot sends notebook messages today, so this is low priority but cheap.

### 3.9 Is it harmful to send servers everything? (summary)

* **Harmful (wrong output):** CSS server on HTML/JS/py; pyrefly on non-Python (hover/completion nonsense); eslint `onIgnoredFiles` diagnostics; vtsls hover errors; ts-language-server didOpen exceptions.
* **Wasteful:** Tailwind project init and validation on every file; pyrefly re-publishing everything per open; eslint probe round trips.
* **Benign:** ruff (language-gated internally, but *wants* `pyproject.toml`/`ruff.toml`, so its selector must include those patterns) and the html server.
* In the user's current setup (one rass per Kate language), the only real exposure is **Tailwind in kate-ts/kate-css/kate-html**, which is legitimate for those languages. Filters become essential **only once one rass instance serves several Kate languages** (Proposal A's goal), e.g. `css`/`scss`/`less`/`html`/`vue`/JS/TS sharing one instance via Kate's `use` chains.
  * Kate shares a server process per *resolved* language after following `use` (`lspclientservermanager.cpp:704-723`).
  * The server id is `"%1/%2".arg(langId, serverKey)`, where `langId` is the post-`use` id (`:746`). On master the per-language config now has a `servers` sub-object (`:726-733`); the user's Kate 26.08 still uses the older flat format.

---

## 4. Part B design — diagnostic filters, dedup, code actions

### 4.1 Diagnostic shape (LSP 3.17 `#diagnostic`) — what a filter may read, and what it must preserve

* **Readable:**
  * `range`; `severity?` (1 Error, 2 Warning, 3 Info, 4 Hint);
  * `code?: int|string`; `codeDescription?: {href}`; `source?`; `message`;
  * `tags?: (1 Unnecessary | 2 Deprecated)[]`; `relatedInformation?`; `data?` (3.16+).
* **Preserve verbatim:** `data` (ruff's fix payload, eslint's rule metadata), `source` (ruff filters on `"Ruff"`), `code`.
* rass must never rewrite these on the forward path without restoring them in `process_request` (`:735-750`). If #39-style source shortening is ever added, it has to be a reversible display transform with the original kept in the stash.

### 4.2 Single choke point

Introduce `LspLogic._admit_diagnostics(diags, server, uri, state) -> list`, called **before** `_stash_diagnostics_data` on every path: P1 (`:457`), P2 (same block), P3 (`:505-514`, which currently skips stash and attribution entirely; give it at least attribution and filtering), P4 (`process_responses:652-663`, plus fix the `:552` typo so P4 stashes), and P5 (`:928`).

Order inside it:
1. **Attribute:** compute `effective_source = d.get('source') or server.name`, but do not mutate yet.
2. **Per-server ignore filters** (§4.3): matching diagnostics are dropped outright, with no stash, no re-injection and a `debug` log.
3. **Severity overrides** (optional V1): e.g. promote or demote by code.
4. **Record** the result in a per-uri, per-server cache `state.latest[server_id] = admitted` (needed for dedup and code-action re-injection).
5. **Dedup** (§4.4) computes the *visible* subset.
6. Stash `data` and add `source` on the visible subset only.

Hook point for presets: a `diagnostic_filter(server, uri, diag) -> bool` method on `LspLogic`, so Python presets can do arbitrary things. This matches lsp-mode's `lsp-diagnostic-filter` and none-ls's `filter`.

### 4.3 Filter rule shape

```text
DiagRule := {
  code?:     str | int | [..]          # exact; strings may be globs ("F4*", "reportUnused*")
  source?:   regex                      # matched against effective_source
  severity?: [1..4] | {"max": n} | {"min": n}
  tags?:     [1|2]                      # any-of
  message?:  regex
  documents?: [DocumentFilter]          # restrict to files (e.g. tests/**)
}
server.diagnostics = {
  ignore:   [DiagRule],                 # drop
  severity: [{match: DiagRule, set: 1..4}],   # override (optional V1)
}
```

* **Safety rails:**
  * Never drop severity 1 (Error) unless the rule explicitly names a `code`; reject `{severity: [1]}`-only rules at load time.
  * Log the count of dropped diagnostics per publish at `debug`.
  * `rass --no-diagnostic-filters` disables all filters for debugging.

### 4.4 Cross-server dedup

**Rule shape (explicit; no automatic "same meaning" guessing in V1):**
```text
DedupRule := {
  prefer: "<server name>",              # winner
  drop:   "<server name>",              # loser (or list)
  when:   { "<winner>": DiagRule, "<loser>": DiagRule },
  range:  "equal" | "contains" | "same-start-line"   # default "equal"
}
```

**Algorithm**, per uri, recomputed whenever any involved server's cached list changes:
```
for each loser diag L matching when[loser]:
   if exists W in latest[winner] matching when[winner] and range_rel(W.range, L.range):
       L is shadowed  -> state.shadowed[loser_id].append(L)   (keeps original data)
visible[loser] = latest[loser] - shadowed
```

**Version coherence:**
* Only dedup when both lists are for the same `docver`.
* In non-streaming mode, `reset_state` already clears `inflight_pushes` per version (`:255-283`).
* In streaming mode, `latest` must store `(docver, diags)` per server.
* If the winner hasn't reported for the current version, **show the loser** (fail-open).

**Re-emission:**
* *Non-streaming (Kate):* `_publish_pushdiags` concatenates the `visible` lists, so a winner arriving later just triggers the existing "tardy re-send" path (`:478-486`).
* *Streaming (Eglot):* when the winner's set changes, rass must **re-send the loser's token** with its new visible set. That is an extra `$/streamDiagnostics` for the loser's token with the same version, which is allowed because the client replaces per `(uri, token)`. When the winner's diagnostic goes away, the loser's reappears on the next re-send.
* *Client-pull mode (P4):* the client pulls each time and rass merges all servers in one response, so dedup is local to `process_responses`. Cross-channel dedup (winner pushes, loser is pulled by the client) is **impossible without caching**. V1: dedup only within a channel and document the limitation. With rass-initiated pulls in streaming mode, both servers' results land in `state.latest`, so it works.

**Built-in equivalence suggestions** (ship as a documented example, not as defaults):

| Concept | Server A | Server B | Notes |
|---|---|---|---|
| unused import | pyrefly `unused-import` (sev 4, tag 1) | ruff `F401` (sev 2, tag 1) | same range in experiment |
| unused import | basedpyright/pyright `reportUnusedImport` (hint, tag 1) | ruff `F401` | pyright hints often have no `code`; match `tags:[1]` plus message regex `is not accessed` |
| unused variable | pyrefly `unused-variable` / pyright hint | ruff `F841` | ranges may differ (name vs statement), so use `contains` |
| undefined name | ty `unresolved-reference` / pyrefly `unknown-name` | ruff `F821` | |
| unused local (TS) | tsserver `6133` / `6196` / `6192` (tag 1) | eslint `@typescript-eslint/no-unused-vars` / `no-unused-vars` | eslint ranges cover the identifier; ts may cover the whole declaration, so use `contains` |
| undefined (TS) | tsserver `2304` | eslint `no-undef` | eslint docs recommend disabling `no-undef` for TS anyway |

* **Prefer-server choice:** prefer the one with **richer quick fixes and suppression comments**, which is usually the linter (ruff/eslint). Type checkers often already offer the same fix without context (pyrefly, §2.2).
* **Why not automatic dedup** (same range + both tag Unnecessary)? Two different unused things can have the same range only rarely, but "same range, different meaning" is common for errors (e.g. a type error and a lint at the same token). Auto mode, if ever added, should be limited to `tags ∋ 1 or 2` **and** severity ≥ 2 **and** equal range. Defer it.

### 4.5 Interaction with code actions

1. **Shadowed (dedup) diagnostics should be re-injected for their owner.** In `process_request` for `textDocument/codeAction` targeting server S:
   1. look up `state.shadowed[id(S)]`;
   2. append those whose range overlaps `params.range` and that are not already present (compare by stash lean id);
   3. send them with original `data` and original `source`.

   Effect: with ruff losing, a Kate code-action request on the visible pyrefly diagnostic still yields "Ruff (F401): Remove unused import" and "Disable for this line".
   * Per-server params already exist (`process_request` returns per-server params, `rassum.py:437-438`; commit `818f05d`).
   * Copy `params` per server rather than mutating the shared dict. The current restore loop at `:743-750` mutates the shared object, which is fine today but not once params differ per server.
2. **Ignored (filter) diagnostics are not re-injected.** The user asked not to see them, and offering fixes for invisible problems is confusing.
3. **Cross-server context noise:** the client sends all visible diagnostics to all code-action servers today. Ruff already ignores foreign ones (`source` check). Optionally (the TODO at `:740-742`), send each server only its own context diagnostics, identified via the stash's server field. That makes re-injection and filtering cleaner and shrinks payloads. Cheap; consider for V1.
4. **Duplicate code actions:** pyrefly "Remove unused import: `os`" and ruff "Ruff (F401): Remove unused import: `os`" both appear when both diagnostics are in context. Code-action dedup by identical `edit` is deferred to a separate item. Note it so users aren't surprised that dedup of diagnostics doesn't dedup actions.
5. **`CodeAction.diagnostics`** in responses may reference a shadowed diagnostic. Kate and Eglot use it only for display or association, so it is harmless.
6. **Stash lifetime:** shadowed diagnostics keep their original `data` in `state.shadowed`, not in `self.stash`, so they are freed with the `LspDocument` on `reset_state`/`close_state`.

---

## 5. Config schema and examples (composes with item #3)

* Presets keep `servers()`, which may now return either the legacy `list[str]` or a **ServerSpec dict**.
* An optional `diagnostics()` (or a top-level `config()`) carries the cross-server rules.
* CLI `--` servers stay "match everything, no filters".
* Item #3's `routes` key lives in the same dict.

```python
# ServerSpec (dict) — keys owned by this item marked (#4)
{
  "name": "ruff",                         # stable id used by rules; default basename(command[0])
  "command": ["ruff", "server"],
  "routes": {...},                        # item #3
  "languages": ["python"],                # (#4) sugar for documents=[{"language": ...}]
  "documents": [                          # (#4) LSP DocumentFilter list, OR'ed with languages
      {"pattern": "**/{pyproject,ruff,.ruff}.toml"},
  ],
  "exclude": [{"pattern": "**/node_modules/**"}],   # (#4)
  "diagnostics": {                        # (#4) per-server filters
      "ignore": [{"code": "E501"}],
      "severity": [{"match": {"code": "F841"}, "set": 4}],
  },
}
```

* **Rule identity uses `name`, not `serverInfo.name`.** `Server.name` is overwritten by serverInfo (`frassum.py:577-578`), and the README's `rass` initOptions regex matches the executable name *before* initialize. Add `Server.spec_name` and match rules against it.

### 5.1 `~/.config/rassumfrassum/kate-python.py`

```python
def servers():
    return [
        {"name": "pyrefly", "command": ["pyrefly", "lsp"], "languages": ["python"]},
        {"name": "ruff", "command": ["ruff", "server"],
         "languages": ["python", "markdown"],               # markdown: formatting only
         "documents": [{"pattern": "**/{pyproject,ruff,.ruff}.toml"}]},
    ]

def diagnostics():
    return {
        "dedup": [{
            "prefer": "ruff", "drop": "pyrefly",
            "when": {"ruff": {"code": ["F401"]}, "pyrefly": {"code": ["unused-import"]}},
            "range": "equal",
        }],
    }
    # or, harsher: pyrefly spec gets "diagnostics": {"ignore": [{"code": "unused-import"}]}
    # or, no rass change at all: [tool.pyrefly.errors] unused-import = "ignore"
```

Kate wrinkle: to send `toml`/`markdown` docs to this rass, Kate's settings need e.g. `"toml": {"use": "python"}`. That would take TOML away from taplo, which is not wanted. So in the Kate setup the `documents` pattern mostly matters for Eglot / shared instances.

### 5.2 One instance for web languages (the many-languages goal)

```python
TW_LANGS = ["html", "css", "scss", "less", "javascript", "javascriptreact",
            "typescript", "typescriptreact", "vue", "svelte", "astro", "markdown", "php"]

def servers():
    return [
        {"name": "vtsls", "command": ["vtsls", "--stdio"],
         "languages": ["javascript", "javascriptreact", "typescript", "typescriptreact", "vue"]},
        {"name": "eslint", "command": ["vscode-eslint-language-server", "--stdio"],
         "languages": ["javascript", "javascriptreact", "typescript", "typescriptreact", "vue"]},
        {"name": "css", "command": ["vscode-css-language-server", "--stdio"],
         "languages": ["css", "scss", "less"]},
        {"name": "html", "command": ["vscode-html-language-server", "--stdio"],
         "languages": ["html"]},
        {"name": "tailwind", "command": ["tailwindcss-language-server", "--stdio"],
         "languages": TW_LANGS, "exclude": [{"pattern": "**/node_modules/**"}]},
    ]

def diagnostics():
    return {"dedup": [{
        "prefer": "eslint", "drop": "vtsls",
        "when": {"eslint": {"code": ["no-unused-vars", "@typescript-eslint/no-unused-vars"]},
                 "vtsls": {"code": [6133, 6196], "tags": [1]}},
        "range": "contains"}]}
```

* Kate side: `"typescript"`, `"typescriptreact"`, `"javascriptreact"`, `"css"`, `"scss"`, `"less"`, `"html"` all `"use": "javascript"`. Kate's default already aliases JS/TS. The `settings` blocks merge into one.
* Caveat: `vue` additionally needs Vue3Logic brokering (`presets/vue.py`). Combining logic classes is item #3's problem; keep `kate-vue` separate in V1.

### 5.3 `kate-css.py` / `kate-html.py`

These can be single-language today, so no selector is needed. They become one-line entries in §5.2 once merged.

### 5.4 Optional editor-side override (open question)

Reuse the `initializationOptions.rass` channel (`frassum.py:752-767`). Its keys are currently server-name regexes, so a reserved key would be needed, e.g. `"rass": {"$diagnostics": {...}}`. Alternatively use a separate `initializationOptions.rassConfig`. This would let Kate's `settings.json` or Eglot's `:initializationOptions` adjust filters without editing presets.

---

## 6. Editor specifics — languageIds

### Kate (KDE, `addons/lspclient/lspclientservermanager.cpp`, master)

* **The `languageId` is the `servers.<key>` from settings.json.** It is selected by `highlightingModeRegex`, or by the key itself when that is absent (built in `updateServerConfig`). Lookup is `_languageId(mode)` `:383-402`. `languageId(doc)` `:404-419` tries `doc->mode()` first, then `highlightingMode()` (bug 474887).
* Optional `"documentLanguageId": false` sends `""`.
* There is **no translation table**. Kate sends exactly the user/default key:
  * user's config: `python`, `javascript`, `vue`, `css`, `html`, `json`, `toml`, `sql`, …;
  * Kate defaults: `typescript`, `typescriptreact`, `javascriptreact` (which `use: javascript`); `scss`, `less` (which `use: css`); `bash` (not `shellscript`); `c-sharp`; `cpp`.
* A `use` chain shares the server process, but **didOpen still sends the original key** (e.g. `typescript`). Rass can therefore rely on the languageId even when one instance serves many Kate languages.
* **Mode change** sends didClose then didOpen (`:1182`, `:1202`, `:1219-1223`).
* **No dynamic registration** (void-ack). It sends `didSave` only if the server's `textDocumentSync.save` is set. It **never sends** `workspace/didChangeWatchedFiles`.
* **Code-action context:** a single diagnostic or empty (§2.3).

### Eglot (`lisp/progmodes/eglot.el`, master)

* The languageId comes from `eglot--lookup-mode` (around `:1465`), in order: explicit `:language-id`, then `(get mode 'eglot-language-id)`, then the mode name with `-ts-mode`/`-mode` stripped. So:
  * `python-ts-mode` → `python`; `sh-mode` → `sh`; `css-ts-mode` → `css`; `html-mode` → `html`;
  * `js-mode` / `js-ts-mode` → `javascript` (explicit);
  * `typescript-ts-mode` → `typescript`; `tsx-ts-mode` → `typescriptreact` (explicit).
* A single server entry can list several modes with different ids (docstring around `:363-381`).
* Eglot itself ships entries for `("rass" "python")` and `"rass ts"` (around `:257`, `:273`).
* Mode change: `change-major-mode-hook` turns managed mode off **without didClose** (around `:2441-2462`). Re-activation then sends **didOpen again**. Rass must tolerate a re-didOpen of a tracked uri (§3.2), and today it does (it resets state and forwards).
* Dynamic registration is only implemented for `workspace/didChangeWatchedFiles`. Others produce the warning "Server tried to register unsupported capability", as seen in #12 for eslint's `didChangeWorkspaceFolders`.
* It supports `$streamingDiagnostics`, so the streaming dedup path matters for Eglot.

### lsp-mode

* `lsp-language-id-configuration` (around `:807`) is an alist keyed by major-mode or filename regex, e.g. `(sh-mode . "shellscript")`, `("\\.tsx$" . "typescriptreact")`, `("\\.vue$" . "vue")`.
* Fallback is the stripped mode name, with a warning.
* It runs several servers per buffer natively (`:add-on?`, `:priority`, `:activation-fn`, `lsp--find-clients` around `:9198`). It would typically not need rass, but if rass is used, ids follow that table.

### Neovim

* `languageId = filetype` by default (`client.lua` `default_get_language_id`); override with `get_language_id`. So `sh`, `typescriptreact`, `vue`.
* On filetype change it sends didClose + didOpen (`lsp.lua` `lsp_enable_callback`, issue #39498).
* It advertises dynamic registration widely (§1.4).

---

## 7. Prior art

* **Helix** (https://docs.helix-editor.com/languages.html):
  * per-language `language-servers = [{name, only-features, except-features}, …]`;
  * feature priority follows array order, except that `diagnostics`, `code-action`, `completion`, `document-symbols` and `workspace-symbols` are merged across all servers;
  * per-server diagnostics on/off is the only filter;
  * the `language-id` key overrides the id sent (`document.rs language_id()`);
  * dynamic registration is only for watched files.

  This is the closest model to "rass routing table + per-server languages".
* **Neovim** (`:h vim.lsp.config`):
  * `filetypes` per client (`can_start` rejects others);
  * documentSelector matching for dynamic registrations in `Client:_get_registrations(provider, bufnr)` (language, scheme, glob pattern via `vim.glob.to_lpeg`; a null selector matches all);
  * diagnostic filtering by wrapping `vim.lsp.handlers['textDocument/publishDiagnostics']`; per-client namespaces are merged at display (`vim.lsp.diagnostic.get_namespace`).
  * nvim-lspconfig filetype lists to reuse as defaults:
    * `lsp/tailwindcss.lua`: about 50 ids incl. html, css, scss, less, postcss, sass, js/ts(x), vue, svelte, astro, markdown, mdx, php, templ, …;
    * `lsp/eslint.lua`: javascript, javascriptreact, typescript, typescriptreact, vue, svelte, astro, htmlangular;
    * `lsp/vtsls.lua`: js/ts(x), plus vue when using the plugin.
* **lsp-mode:** `:major-modes` / `:activation-fn` per client; `:add-on?` for multiple servers; `lsp-diagnostic-filter` `(params workspace) → params` applied before display.
* **efm-langserver:** per-languageId tool lists (`languages:` keyed by **didOpen languageId**, `=` wildcard); `lint-severity`, `lint-category-map` and `lint-source` post-processing. This is directly analogous, and the same Kate `bash` vs `sh` id pitfall applies.
* **none-ls / null-ls:** per-source `filetypes` / `extra_filetypes` / `disabled_filetypes`; `filter = function(diagnostic) … end`; `diagnostics_postprocess`. This is the closest model to `diagnostics.ignore` plus severity override.
* **diagnostic-languageserver:** `filetypes` → linters, `"*"` wildcard, `securities` severity map.
* **VS Code:** `DocumentSelector` (`language`, `scheme`, `pattern`, `notebookType`), plus `languages.match` scoring. The client restricts each extension's server by selector, so servers like the CSS server never see foreign docs there. That is why they don't defend themselves, and why rass must.

---

## 8. Edge cases

1. **Re-didOpen of a tracked uri** (Eglot mode change), possibly with a new languageId: diff the server sets (§3.2).
2. **didOpen with an empty `languageId`** (Kate `documentLanguageId: false`): language filters don't match, so treat it as "unknown language" and fall back to pattern-only. If the server has only `languages`, it does **not** get the doc. Document this, or add an extension→language fallback table, which is an open question.
3. **Untitled / non-file URIs:** patterns can't match; languages can.
4. **Server with zero docs:** it still gets `initialize`, `initialized` and workspace notifications. Never let it block initialize aggregation; it doesn't today (`initialize_timeout_ms`).
5. **Server publishes for uris it was never opened on** (pyrefly project-wide, vtsls `tsconfig.json`, ruff `pyproject.toml`): they must not count toward or block aggregation (§3.3). Untracked-uri publishes (P3) from two servers overwrite each other client-side today. A per-uri merge for untracked uris (cache by server, concat) is cheap with the `latest` cache and fixes it.
6. **`_RANGED_ONLY_SERVERS` reopen** (`:366-381`) must only fire for servers in `state.servers`.
7. **Primary not handling a doc:** the default-primary branch (`:234`) becomes the first handling server. Hover for a `.css` doc in the web preset goes to `css`, not `vtsls`.
8. **Completion `isIncomplete` / trigger chars** when only some servers handle a doc (§3.6).
9. **Workspace pull diagnostics** (`workspace/diagnostic`) with filtered servers: deferred.
10. **Inter-file neighbours** (`:950-953`): a neighbour must be handled by the same server.
11. **Dedup and stale versions:** a winner for version N vs a loser for N-1 means no dedup (fail-open, so a brief duplicate). A loser hidden by a winner that later disappears must reappear, so dedup has to be recomputed, not one-shot.
12. **Dedup when the winner is filtered by `ignore`:** the order is filter first, then dedup. The loser is then shown, which is good.
13. **Stash leak:** filtering must happen before `_stash_data`.
14. **Config reload mid-session:** not supported in V1 (selectors fixed at startup), which avoids the "didChange before didOpen" class of bugs.

## 9. Risks and gotchas

* **Hiding real errors.** A too-broad ignore rule (e.g. `source: ".*"`) blanks diagnostics silently. Mitigations:
  * forbid severity-only Error drops;
  * `debug` log counts;
  * a `--no-diagnostic-filters` escape hatch;
  * optionally surface the hidden count via `window/logMessage` once per document.
* **Breaking quick fixes:**
  * dropping the wrong twin (ruff's), or mutating `source`/`data`, breaks ruff (`lint.rs:310-313`);
  * re-injection (§4.5) mitigates the dedup case;
  * Kate's code-action menu sends empty context anyway, so ruff quick fixes there depend on the panel item.
* **Aggregation latency regression** if `_pushdiags_complete` isn't made per-document: every publish waits 1 s.
* **languageId mismatches across editors** (`bash` / `sh` / `shellscript`): a preset tested in Kate may silently route nothing in Eglot. The alias table and a warning when a doc matches zero servers mitigate it.
* **Servers that need foreign files:** ruff needs `pyproject.toml`; eslint may want `package.json`/`eslint.config.*` opened (it reads them from disk, so it's fine); tsserver learns about `tsconfig.json` from disk, not didOpen. Pyrefly's view of open files changes: overlays of non-Python docs are no longer sent, which is actually a fix.
* **Tailwind `includeLanguages`:** if a user maps e.g. `{"python": "html"}` in Tailwind settings, the rass selector must also include `python`. The two configs must agree; this is a documentation issue.
* **Upstream philosophy:** the README says `rassum.py` should stay LSP-agnostic (`README.md` architecture section). Everything here lives in `frassum.py`/`LspLogic`, which is consistent, plus a small `Server` dataclass extension.
* **Pre-existing bugs this work touches and should fix or flag:**
  * `frassum.py:552` typo (`textDocument/diagnostics`);
  * `:544-550` dead branch;
  * `:505-514` P3 raw forwarding;
  * notebook messages going to all servers (`:327-328`);
  * `main.py:104-109` help text saying streaming is "default: enabled" while `default=False`.

---

## 10. Test plan (existing harness: `test/<name>/run.sh` + `client.py` + toy `server.py` via `rassumfrassum.test2.run_toy_server`; `yoyo.py` relay; `test/run-all.sh`)

**Toy-server changes:** a `server.py` that:
* publishes one diagnostic per `didOpen` / `didChange` whose message is `"<name> saw <uri> lang=<languageId>"`;
* answers `textDocument/hover` with its name;
* answers `textDocument/codeAction` with a title listing the `code`s, `source`s and `data` it received in `context.diagnostics`.

Selectors are passed through a preset file in the test dir (path presets are supported, `preset.py:49-51`), since CLI `--` servers have no spec.

| Test dir | Asserts |
|---|---|
| `language-filter-routing` | s1 `languages:[python]`, s2 `[typescript]`. Open `a.py`: only s1 diagnostics. Open `b.ts`: only s2. didChange/didClose reach only the opener (toy server logs to a file or publishes on didClose). |
| `language-filter-aggregation-latency` | Same setup, non-streaming. The aggregated publish for `a.py` arrives in under 500 ms, which proves no 1000 ms timeout (`get_aggregation_timeout_ms`). |
| `language-filter-empty-result` | Hover on a doc no hover-capable server handles returns `result: null`, **not** `-32601`. |
| `language-filter-reopen` | didOpen `x` as `python`, then didOpen again as `typescript` without didClose (Eglot-style): s1 gets didClose, s2 gets didOpen. Also the Kate-style didClose + didOpen. |
| `language-filter-patterns` | `documents:[{pattern:"**/pyproject.toml"}]` routes the toml doc to the ruff-like server only. Braces and `**` work. |
| `language-filter-neighbours` | Streaming plus inter-file pull (reuse `neighbour-diagnostics/server.py`): neighbours not handled by a server are not pulled. |
| `diagnostic-ignore` | s1 emits codes A and B; `ignore:[{code:"A"}]` means the client sees only B. Run for P1 (push, non-stream), P2 (stream), P4 (client pull, also checks `data` is stashed after the `:552` fix) and P5 (stream pull). |
| `diagnostic-dedup` | s1 (winner) and s2 (loser) emit equivalent diagnostics at the same range. Only s1's is visible. Then s1 republishes without it and s2's reappears (non-stream re-send; stream: the loser token is re-sent). The winner arriving late gives a tardy re-send without the duplicate. |
| `diagnostic-dedup-codeaction` | After dedup, a codeAction with context = the winner's diagnostic. s2 (loser) receives its shadowed diagnostic with **original `data` and `source`**; s1 does not receive s2's. Ignored (non-dedup) diagnostics are **not** re-injected. |
| `dynamic-registration-stripped` | The client advertises `hover.dynamicRegistration:true`; the toy server records the received init caps. Assert they arrive stripped. |
| `notebook-routing` | `notebookDocument/didOpen` reaches only the server with `notebookDocumentSync`. |
| `pyrefly+ruff-dedup` (real servers, exit 77 if absent) | The §2.1 file: exactly one unused-import diagnostic per import, source Ruff. A code action on it includes `Ruff (F401): Remove unused import`. |
| regression | All existing tests pass unchanged with no selectors (default = everything). In particular `be-careful-when-merging-dianostics`, `out-of-order-diagnostics`, `late-diagnostics-from-s2`, `basedpyright+ruff+codebook(-streaming)`, `textdocumentsync-*`, `file-watcher-filtering`. |

Manual check: Kate with the §5.2 web preset and `use` aliases, opening `.ts`, `.css` and `.html` in one project. Confirm a single rass process (`ps`), no CSS errors in HTML, Tailwind hovers in all three, and no vtsls hover errors on CSS.

---

## 11. V1 scope vs deferred

**V1**
1. ServerSpec dict support in `servers()`, with `name`, `command`, `languages`, `documents` (`language`/`scheme`/`pattern`) and `exclude`. Legacy list form means "all". Co-designed with #3's `routes`.
2. `LspDocument.servers` and routing of all `textDocument/did*` (and willSave*) by it. The re-didOpen diff.
3. Per-doc filtering of document-scoped requests. An empty-success `DirectResponse` instead of `-32601` for doc-scoped methods. The default branch becomes "first handling server".
4. Per-doc aggregation completeness, pull targets and neighbour filtering.
5. Strip `textDocument.*.dynamicRegistration` from client caps sent to servers (configurable; on by default only when any selector is configured, to avoid changing today's behaviour; open question).
6. Notebook messages only to `notebookDocumentSync` servers.
7. `diagnostics.ignore` per server and a `diagnostic_filter` method hook, applied at a single choke point across P1–P5, before stashing. Fix the `:552` typo.
8. Explicit `dedup` rules (prefer/drop/when/range), per-version and fail-open, in both streaming and non-streaming modes, with shadowed-diagnostic re-injection into codeAction for the owner.
9. languageId alias table (matching only), plus a warning when a didOpen matches zero servers.
10. Docs: README section and the §5 examples. Mention the pyrefly native knob.

**Deferred**
* Absorbing dynamic registrations (with `documentSelector`) as routing caps; sync dynamic registration.
* Honouring embedded static `documentSelector`s in capabilities.
* Cell-language filtering for notebooks.
* `fileOperations` filter routing.
* Automatic (rule-less) dedup heuristics.
* Code-action dedup by identical edit.
* Cross-channel dedup (push vs client-pull).
* Per-server context-diagnostic narrowing (could move into V1 if cheap).
* Severity overrides (could be V1; trivial).
* `initializationOptions`-driven filter config.
* Config hot reload.
* `workspace/diagnostic` fan-out.
* Semantic-token legend remapping.
* Source shortening/hiding (#39) as a reversible display transform.

---

## 12. Open questions

1. Should rass **rewrite** a non-standard languageId to the canonical one when forwarding (e.g. Kate `bash` → `shellscript`), or only use aliases for matching? Rewriting helps servers like bash-language-server but could break servers keyed on editor ids (efm). Proposed: match-only by default, with an opt-in `language_map` per server.
2. Should a document with an unknown or empty languageId fall back to an **extension → language** table (like typescript-language-server's `getModeFromFileUri`)?
3. Default for stripping client `dynamicRegistration`: always, or only when selectors are configured? Stripping always would fix the latent Neovim + Tailwind routing gap but changes behaviour for existing users.
4. Which name do rules match on: the spec `name`, the executable basename, or `serverInfo.name`? Proposed: spec `name`, defaulting to the basename, with `serverInfo.name` accepted as an alias.
5. Where do cross-server rules live: `diagnostics()`, or one `config()` returning `{servers, dedup, aliases}` shared with item #3? This needs aligning with the #3 spec.
6. Should ignored diagnostics be counted or exposed (e.g. a custom `$/rass/hiddenDiagnostics`, or a `window/logMessage`) so users can tell that something was filtered?
7. For dedup in Kate (non-streaming), should rass **re-publish** when only the shadowing relationship changes (the winner removed a diagnostic), even if the loser didn't republish? Proposed: yes, with the existing tardy re-send path.
8. Is upstream (joaotavora) receptive to a dict-based preset schema, or should this stay a fork/`LspLogic`-subclass feature? Upstream's history (#34 led to the `rass` key in initOptions) suggests small, generic mechanisms are welcome.
