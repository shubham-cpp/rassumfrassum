# 03 — Declarative per-method routing in presets (and CLI)

Status: research only. Nothing under `src/` or `test/` was modified.
Experiments were run in `/tmp/rass03-caps` (real servers' capabilities) and
`/tmp/rass03-exp` (toy servers through real `rass`).

All `file:line` references are relative to the repo root on branch
`kate-improvements` (HEAD `e503f74`) unless prefixed with `~`.

---

## 1. Current behavior (file:line)

### 1.1 Where routing decisions are made

All client→server request routing happens in one method,
`LspLogic.on_client_request` (`src/rassumfrassum/frassum.py:110-234`), which
returns either a `list[Server]` or a `DirectResponse`. `rassum.py` then fans the
request out (`src/rassumfrassum/rassum.py:416-457`) or answers
`-32601 "[rass] no servers to handle '<method>'"` when the list is empty
(`rassum.py:458-468`).

The decisions are hard-coded:

| Method(s) | Rule | Capability test | Lines |
|---|---|---|---|
| `*resolve` whose `data` is in the stash | back to the originating server, or `DirectResponse` | — | `frassum.py:126-139` |
| `initialize`, `shutdown` | all servers | — | `frassum.py:142-164` |
| `textDocument/codeAction` | all capable | **truthy** (`s.caps.get(...)`) — `{}` counts as *not* capable | `frassum.py:167-168` |
| definition / typeDefinition / implementation / declaration / references | all capable, merged as LocationLinks | `is not None` — `false` counts as capable | `frassum.py:171-178`, merge `:637-650`, `:826-856` |
| `workspace/executeCommand` | the server that owns the command (`commands_map`), else nothing | — | `frassum.py:180-182` |
| `textDocument/completion` | all capable, filtered by `triggerCharacter` | truthy | `frassum.py:185-197` |
| rename / formatting / rangeFormatting / documentSymbol | **first** server in launch order with the capability | `is not None` | `frassum.py:199-209` |
| `textDocument/diagnostic` (pull) | all with `diagnosticProvider` | truthy | `frassum.py:212-231` |
| everything else (hover, signatureHelp, prepareRename, semanticTokens/*, documentColor, colorPresentation, inlayHint, codeLens, documentHighlight, documentLink, onTypeFormatting, willSaveWaitUntil, codeLens/resolve, inlayHint/resolve, …) | **primary** (`servers[0]`) | none | `frassum.py:233-234` |

Only the bundled Vue v3 logic changes this, by subclassing
(`src/rassumfrassum/presets/vue.py:194-202`: hover and signatureHelp to all
capable servers). The user's `~/.config/rassumfrassum/_mason.py:21-41`
(`hover_to_all`) does the same thing for kate-css, kate-html and kate-ts.

### 1.2 How servers are named today

- `Server` is a dataclass whose only identity is a mutable `name: str`
  (`frassum.py:25-33`).
- At launch the name is `basename(argv[0])`, plus `#<position>` for every
  server after the first, whether or not the name is a duplicate
  (`rassum.py:105-111`). For example `rass -- ty server -- ruff server` gives
  `ty` and `ruff#1`. Two toy servers both launched as `python` were named
  `python` and `python#1` (seen in `/tmp/rass03-exp/err-A.log`).
- When `initialize` returns, the name is **overwritten** with
  `serverInfo.name` when that field is present (`frassum.py:576-578`). Observed
  values for the user's servers (`/tmp/rass03-caps/capdump.py`):

  | Command | Launch name (as 2nd server) | `serverInfo.name` | Name after `initialize` |
  |---|---|---|---|
  | `pyrefly lsp` | `pyrefly` | `pyrefly-lsp` | `pyrefly-lsp` |
  | `ruff server` | `ruff#1` | `ruff` | `ruff` |
  | `vtsls --stdio` | `vtsls` | `vtsls` | `vtsls` |
  | `vscode-eslint-language-server` | `vscode-eslint-language-server#1` | *(none)* | unchanged, still has `#1` |
  | `tailwindcss-language-server` | `…#2` | *(none)* | unchanged, still has `#2` |
  | `vscode-css/html-language-server` | — | *(none)* | unchanged |
  | `vue-language-server` | `vue-language-server` | `@vue/language-server` | `@vue/language-server` |

- `name` is used for several things: diagnostic `source` attribution
  (`frassum.py:1011-1014`), the streaming token (`:467`, `:934`),
  `_RANGED_ONLY_SERVERS` matching (`:365`), the `rass` regex overlays for
  `initializationOptions` (`:752-767`, matched before rename) and for
  `workspace/configuration` (`:398-413`, matched after rename), and
  `'eslint' in server.name.lower()` in `presets/tslint.py:67`.
- **No stable, user-chosen identifier exists.** A preset author can refer to
  a server only by position (`Vue3Logic` uses `servers[0]` / `servers[1]`,
  `vue.py:163-164`) or by regex-matching a name that changes at `initialize`.

### 1.3 Preset loading and the logic class

- `load_preset` returns `(servers() or [], logic_class() or None)`
  (`src/rassumfrassum/preset.py:37-68`). The type is
  `PresetResult = tuple[ServerCommands, type | None]` (`util.py:4-7`).
- Preset modules are executed under the fixed module name `_preset_module`
  (`preset.py:75`, `:80`).
- `main.py:145-155` puts preset servers **before** CLI `--` servers
  (`:149`). It turns the class into a dotted string
  `f"{cls.__module__}.{cls.__name__}"` (`:153-155`), and `rassum.py:141-152`
  re-imports that string. This is why `_mason.hover_to_all` has to publish its
  dynamically created subclass into module globals
  (`~/.config/rassumfrassum/_mason.py:38-41`).
- Precedence gotcha: the preset's logic class is skipped only when the
  literal token `--logic-class` is in `rass_args` (`main.py:152`). Writing
  `--logic-class=Foo` is therefore **silently overridden by the preset**.
- Composition today is by plain Python: `vuetail.servers()` returns
  `vue.servers() + [...]` and `vuetail.logic_class()` returns
  `vue.logic_class()` (`presets/vuetail.py:6-12`). The user's kate-vue reuses
  `vue.Vue3Logic`, and kate-ts reuses `tslint.TypeScriptLogic`.

### 1.4 Capability advertisement today (verified bugs)

`_merge_initialize_payloads` (`frassum.py:771-824`) merges whatever
`initialize` responses arrive, **in arrival order**: the aggregate is keyed by
`id(proc)` in insertion order (`rassum.py:363-367`, `:391`). The rules:

- The first non-`None` value wins for scalars, and a non-scalar replaces a
  scalar (`:784-787`).
- Dicts are `dmerge`d, and lists are concatenated (`util.py:75-93`).
- `semanticTokensProvider` is excluded from dict merging (`:791`), so the
  **first responder's** legend is advertised.

The advertised capabilities are not tied to routing. Experiments with toy
servers through real `rass` (`/tmp/rass03-exp`) confirmed four bugs:

1. **The advertisement depends on startup timing.** With s1
   `{colorProvider:false, documentFormattingProvider:false}` and s2 `{…true}`:
   - If s1 answers first, the client is told `colorProvider=false` and
     `formatting=false`.
   - If s2 answers first, the client is told `true` / `true`.

   kate-ts has the same shape: vtsls advertises `colorProvider: false` and
   Tailwind advertises `true`. So whether the editor ever asks for colors
   depends on which server starts faster, and even when it asks, the request
   goes to vtsls (primary).
2. **`false` counts as capable.** In both runs, `textDocument/formatting` went
   to s1, which advertised `documentFormattingProvider: false`. The cause is
   the `is not None` test at `frassum.py:207`, introduced by the fix for #45.
   The two tests are also inconsistent: codeAction and completion use
   truthiness (`:168`, `:186`), under which `{}` would be rejected, which is
   exactly what #45 fixed elsewhere.
3. **The semantic-token legend does not match the token data.** With
   `primary` slow and `second` fast:
   - advertised legend: `["second-type"]`;
   - `semanticTokens/full` answered by `resultId: "primary"`.

   kate-vue is exposed to this: vue-language-server and vtsls both provide
   semantic tokens, and the request always goes to the primary (vue).
4. **`executeCommandProvider.commands` is concatenated with duplicates.** The
   result was `["shared.cmd","second.cmd","shared.cmd","primary.cmd"]`.
   `commands_map` is last-writer-wins in arrival order (`frassum.py:589-593`).

### 1.5 Other routing-relevant facts

- **`prepareRename` goes to the primary, but `rename` goes to the first
  capable server.** prepareRename has no rule, so it falls to the default at
  `frassum.py:233`. When the primary lacks rename but advertises nothing
  either, the editor's prepare step can fail or be skipped inconsistently.
- **Resolve requests without a stash entry go to the primary.**
  `codeLens/resolve`, `inlayHint/resolve`, `documentLink/resolve` and
  `workspaceSymbol/resolve` are never stashed. Only codeAction, completion and
  diagnostics `data` are stashed (`frassum.py:531-573`). So they fall through
  to the primary regardless of who produced the item.
- **Single-target responses bypass the merger.** When only one server was
  targeted, `process_responses` is called but its result is discarded, and the
  raw server message is forwarded (`rassum.py:676-681`). Any per-response
  transformation (for example filtering code actions by kind) must therefore
  mutate the payload in `on_server_response`, not in `process_responses`.
- **Hover with several servers is effectively "first arrival wins".** It falls
  into the generic `dmerge` (`frassum.py:720-725`): MarkupContent `value`
  strings conflict, and `d1` (first arrival) wins. `hover_to_all` describes
  this as "first non-empty answer wins", but it is really first arrival.
- **Dynamic registrations are not tracked.** `client/registerCapability` is
  forwarded verbatim; only file watchers are tracked (`frassum.py:425-442`).
  Routing decisions use static `server.caps` only. This matters for ESLint
  formatting and vscode-css/html formatting, which those servers register
  dynamically (or enable via init options).
- **Minor bugs spotted while reading:**
  - `frassum.py:544-550` duplicates the codeAction `elif` and is unreachable.
  - `frassum.py:552` checks `'textDocument/diagnostics'` (plural), so pull
    responses through the normal request path are never stashed by this
    branch.
- **`willSaveWaitUntil` is not handled consistently.** It is a request routed
  to the primary by default, but `textDocument_sync.willSaveWaitUntil` is
  advertised if *any* server says so (`dmerge` of `textDocumentSync`). Eglot
  does send `willSaveWaitUntil` when that is advertised.

### 1.6 Relevant capabilities of the user's real servers

From `/tmp/rass03-caps/capdump.py`, run against Mason binaries:

- **pyrefly**:
  - hover, rename (with prepare), documentSymbol, semanticTokens, inlayHint,
    codeLens, signatureHelp, callHierarchy;
  - codeActionKinds `quickfix, refactor.*, source.fixAll, source.fixAll.pyrefly`;
  - **no formatting**.
- **ruff**:
  - hover, formatting, rangeFormatting, pull diagnostics;
  - codeActionKinds `quickfix, source.fixAll.ruff, source.organizeImports.ruff, notebook.*`;
  - commands `ruff.applyFormat/applyAutofix/applyOrganizeImports/printDebugInformation`.
- **vtsls**:
  - formatting, rangeFormatting, onTypeFormatting, rename, semanticTokens;
  - `colorProvider:false`;
  - codeActionKinds `source, source.fixAll, source.organizeImports, quickfix, refactor*`;
  - 24 commands.
- **vscode-eslint**:
  - codeActionKinds `quickfix, source.fixAll.eslint`, pull diagnostics;
  - no static formatting (registered dynamically when `eslint.format.enable`
    is set);
  - no `serverInfo`.
- **tailwindcss-language-server**:
  - hover, `colorProvider:true`, `codeActionProvider:true`, codeLens,
    documentLink;
  - no `serverInfo`.
- **vscode-css/html**:
  - hover, rename, documentSymbol, `colorProvider:{}`, pull diagnostics;
  - `documentFormattingProvider:false` (formatting is enabled through
    `provideFormatter` / dynamic registration).
- **vue-language-server 3.3**:
  - formatting, rename, semanticTokens, `colorProvider:true`, codeAction
    `refactor`;
  - `serverInfo.name = "@vue/language-server"`.

---

## 2. Prior art

### Helix (`languages.toml`): the closest model

Sources: [book/src/languages.md](https://github.com/helix-editor/helix/blob/master/book/src/languages.md),
[helix-core/src/syntax/config.rs](https://github.com/helix-editor/helix/blob/master/helix-core/src/syntax/config.rs).

- Per language: `language-servers = [ { name = "efm-lsp-prettier", only-features = [ "format" ] }, "typescript-language-server" ]`.
  An entry is either a bare name or a table `{name, only-features, except-features}`.
- The semantics come from `has_feature`:
  `(only.is_empty() || only.contains(f)) && !excluded.contains(f)`.
  Both lists may be given; config.rs does not reject that combination.
- Unknown feature names fail serde deserialization. The feature names are a
  closed kebab-case enum (`deny_unknown_fields`): `format`,
  `goto-declaration`, `goto-definition`, `goto-type-definition`,
  `goto-reference`, `goto-implementation`, `signature-help`, `hover`,
  `document-highlight`, `completion`, `code-action`, `document-links`,
  `workspace-command`, `document-symbols`, `workspace-symbols`, `diagnostics`,
  `pull-diagnostics`, `rename-symbol`, `inlay-hints`, `document-colors`,
  `call-hierarchy`.
- "Each requested LSP feature is prioritized in the order of the
  `language-servers` array". The first server that is enabled **and**
  capable handles single-server features. "If a language server itself
  doesn't support a feature, the next language server array entry will be
  tried."
- Merged features run on all enabled servers and are combined:
  `diagnostics`, `code-action`, `completion`, `document-symbols`,
  `workspace-symbols`. List order also orders the code-action menu.

Lessons for rass:

- **Feature names are families**: `format` covers document and range
  formatting, `rename-symbol` covers prepare and rename. Note that rass's
  `prepareRename` bug in §1.5 is exactly what families prevent.
- **Selection = (enabled ∩ capable) in order, then a per-feature rule.** The
  rule is one server, or all servers merged.
- **The vocabulary is closed and validated.**
- **Server identity is an explicit `name`**, defined in a `[language-server]`
  table, not derived from the command.

### Neovim

- Each server is a separate client attached to the buffer, so there is no
  multiplexer. Selection happens per call:
  - `vim.lsp.buf.format({ name = ..., filter = function(client) ... end })`:
    "Restrict formatting to the client with name (client.name) matching this
    field".
  - `vim.lsp.buf.rename({ name = ..., filter = ... })` works the same way.
  - `vim.lsp.buf.code_action({ filter = ... })` filters per action.

  ([runtime/doc/lsp.txt](https://github.com/neovim/neovim/blob/master/runtime/doc/lsp.txt))
- The documented idiom for "disable this feature for this server" is to mutate
  the client's capabilities in `LspAttach`/`on_attach`. Ruff's own docs
  disable Ruff hover in favour of a type checker with
  `client.server_capabilities.hoverProvider = false`
  ([docs.astral.sh/ruff/editors/setup](https://docs.astral.sh/ruff/editors/setup/#neovim)).
  This is the per-server `except-features` model expressed imperatively.
- The client name is user-chosen (the `vim.lsp.config('name', …)` key), not
  the binary's basename.

### lsp-mode (Emacs)

- Clients are registered with `:priority` ("Break the tie when major-mode is
  supported by multiple clients") and `:add-on?` ("when set to t the server
  will be started no matter whether there is another server handling the same
  mode"). Source:
  [lsp-mode.el](https://github.com/emacs-lsp/lsp-mode/blob/master/lsp-mode.el)
  struct comments.
- `lsp-method-requirements` maps each method to the capability that gates it,
  e.g. `("textDocument/formatting" :capability :documentFormattingProvider)`,
  `("textDocument/documentColor" :capability :colorProvider)`. Its docstring:
  "used by request-sending functions to determine which server must be used
  for handling a particular message".
- `lsp--merge-results` concatenates results from several workspaces, with
  special cases for hover and completion.
- rass needs the same **method → capability table**, and today has it only
  partially, inline in `on_client_request`.

### Eglot

- One server per buffer, which is why rass exists. Its only knob is
  `eglot-ignored-server-capabilities`, a **global** capability blacklist. With
  rass it is all-or-nothing across the merged servers. Per-server routing in
  rass gives Eglot users the granularity Eglot itself lacks.

### Zed

- `languages.<L>.language_servers`: an ordered list where `"!name"` excludes a
  server and `"..."` stands for "all other default servers". Listing servers
  replaces the default list
  ([zed.dev/docs/configuring-languages](https://zed.dev/docs/configuring-languages)).
- Formatting is routed by name:
  `"formatter": {"language_server": {"name": "ruff"}}`.
- Format-time code actions are selected by kind:
  `"code_actions_on_format": {"source.organizeImports.ruff": true}`
  ([zed.dev/docs/languages/python](https://zed.dev/docs/languages/python)).
- So Zed has **named-server routing for formatting** and **kind-based
  selection for code actions**, which are the two Python use cases the user
  has.

### Summary of patterns to borrow

| Pattern | Helix | Neovim | lsp-mode | Zed | Proposal |
|---|---|---|---|---|---|
| Explicit server name | yes | yes | yes | yes | `name` in server spec, `@label` on CLI |
| Ordered priority with fallback to the next capable | yes | — | priority | yes | `[a, b]` = first capable in list |
| Per-server only/except | yes | via `on_attach` | — | `!name` | per-server `only`/`except` (sugar, V1-optional) |
| Feature families | yes | — | — | — | aliases `format`, `rename`, `semantic-tokens`, `color`, … |
| Merge for multi-server features | fixed set | per call | `lsp--merge-results` | — | strategy `all` + merge function from #2 |
| Code-action kind routing | — | filter | — | `code_actions_on_format` | `codeAction.kinds` map |

---

## 3. Proposed preset schema and CLI syntax

### 3.1 Server spec: backward compatible

`servers()` may return a mix of the old and new forms:

```python
def servers():
    return [
        ['pyrefly', 'lsp'],                                  # old form: argv list
        {'name': 'ruff', 'cmd': ['ruff', 'server']},         # new form
        {'name': 'tw', 'cmd': ['tailwindcss-language-server', '--stdio'],
         'except': ['hover']},                                # optional sugar (§4.5)
    ]
```

- `cmd` (required): argv list.
- `name` (optional): **label**, a stable identifier used in routes.
  - Default: `basename(cmd[0])`, with `.exe`/`.cmd`/`.bat` stripped on
    Windows.
  - On collision only, suffix `#2`, `#3`, … in order. So `ty` + `ruff` gives
    labels `ty` and `ruff`, not `ruff#1`.
  - Must match `[A-Za-z0-9_.@/+-]+`.
  - Must not be a reserved word: `primary`, `first`, `all`, `none`, `*`.
- `only` / `except` (optional): Helix-style feature filters (§4.5).
- Reserved for #4: `languages` (languageId filter), `diagnostics` filters.
  Unknown keys are an error, mirroring Helix's `deny_unknown_fields`.

Implementation notes:

- Add `Server.label: str`, set at launch and **never mutated**. Keep
  `Server.name` exactly as today: launch name, then `serverInfo.name`. This
  avoids breaking the `rass` regex overlays, diagnostic `source`,
  `_RANGED_ONLY_SERVERS` and `tslint`'s `'eslint' in server.name`.
- Normalize specs in `preset.py`/`main.py` into a `ServerSpec` dataclass
  before `run_multiplexer`. `launch_server` (`rassum.py:105`) then takes a
  spec instead of `list[str]`.
- Log both at startup: `Launching ruff (label 'ruff'): ruff server`.

### 3.2 Routes in presets

Routes are a module-level `routes` dict, or a `routes()` function for parity
with `servers()` and `logic_class()`. `load_preset` returns a `Preset`
dataclass `(servers, logic_class, routes)` instead of the 2-tuple
(`util.py:7`).

```python
routes = {
    'format': 'ruff',                    # family alias, named server
    'rename': 'pyrefly',
    'hover': ['pyrefly', 'ruff'],        # first capable, in this order
    'textDocument/documentColor': 'all', # raw LSP method, merged by #2
    'textDocument/inlayHint': 'none',    # disable and stop advertising
    'codeAction': {                      # kind-based routing (§4.4)
        'kinds': {
            'source.organizeImports': 'ruff',
            'source.fixAll': 'ruff',
            '*': 'all',
        },
    },
}
```

Long form (forward-compatible with #2 and #4):

```python
'hover': {'to': 'all', 'merge': 'concat-markdown'}            # merge name from the #2 registry
'hover': {'to': 'primary', 'languages': {'vue': 'all'}}       # per-languageId, deferred (§12)
```

Keys can be:

- **A raw LSP method** (`textDocument/hover`). Any string containing `/` is
  accepted, so extension methods are allowed. A warning is printed if it is
  not in the known table and not `$/`-prefixed.
- **A family alias** (closed set, validated). Proposed V1 list, mapping to
  methods:

  | Alias | Methods |
  |---|---|
  | `format` | `textDocument/formatting`, `textDocument/rangeFormatting`, `textDocument/rangesFormatting` (3.18) |
  | `format-on-type` | `textDocument/onTypeFormatting` |
  | `rename` | `textDocument/prepareRename`, `textDocument/rename` |
  | `hover` | `textDocument/hover` |
  | `signature-help` | `textDocument/signatureHelp` |
  | `semantic-tokens` | `textDocument/semanticTokens/full`, `…/full/delta`, `…/range` |
  | `color` | `textDocument/documentColor`, `textDocument/colorPresentation` |
  | `inlay-hints` | `textDocument/inlayHint`, `inlayHint/resolve` |
  | `code-lens` | `textDocument/codeLens`, `codeLens/resolve` |
  | `document-links` | `textDocument/documentLink`, `documentLink/resolve` |
  | `document-symbols` | `textDocument/documentSymbol` |
  | `document-highlight` | `textDocument/documentHighlight` |
  | `goto-*` | the five location methods |
  | `completion` | `textDocument/completion` (resolve stays stash-routed) |
  | `code-action`, also `codeAction` | `textDocument/codeAction` |
  | `will-save` | `textDocument/willSaveWaitUntil` |
  | `linked-editing` | `textDocument/linkedEditingRange` |
  | `folding`, `selection-range`, `call-hierarchy`, `type-hierarchy`, `workspace-symbols` | the obvious methods |

- **A raw member of a family** (e.g. `textDocument/rangeFormatting` alone) is
  an error: "route the family `format` instead". The family members must stay
  coupled: prepareRename with rename, and semanticTokens delta with full.

### 3.3 Composition of presets

The model is plain Python, the same as today:

```python
# vuetail.py
from rassumfrassum.presets import vue
def servers():     return vue.servers() + [{'name': 'tailwind', 'cmd': ['tailwindcss-language-server', '--stdio']}]
def logic_class(): return vue.logic_class()
def routes():      return {**vue.routes(), 'color': 'all', 'hover': 'all'}
```

- No magic inheritance.
- Labels defined by the base preset stay valid because the derived preset
  reuses its specs.
- If a base preset sometimes omits a server (vue v2 returns `[vue]` only, see
  `vue.py:239-261`), routes that name the missing label must use a fallback
  list, or the base must return routes conditionally (§6).

### 3.4 CLI

1. **Labels for CLI servers**: an optional leading `@label` token in a `--`
   segment.

   ```bash
   rass -- @types pyrefly lsp -- @lint ruff server
   rass kate-python -- @spell codebook-lsp serve
   ```

   A literal leading `@` in argv[0] (very unlikely) is written `@@`.
2. **Routes**: `--route KEY=TARGET`, repeatable. TARGET grammar:

   ```
   TARGET := primary | first | all | none | LABEL | LABEL(,LABEL)+   ; list = ordered fallback
   ```

   Optional merge suffix (needs #2): `--route hover=all:first-non-empty`.

   ```bash
   rass --route format=ruff --route hover=pyrefly,ruff -- pyrefly lsp -- ruff server
   ```

   The default labels make this work without `@` (`pyrefly`, `ruff`).

   Code-action kinds on the CLI:
   `--route code-action:source.organizeImports=ruff` (the key has a `:kind`
   suffix).
3. `--print-routes`: print the effective table (per method: strategy,
   resolved targets after `initialize`, advertised capability source) and
   exit. If servers must be started to resolve capabilities, start them,
   initialize, print, and shut down. This is very useful for debugging editor
   setups (Kate/Eglot users see only stderr).

### 3.5 Precedence (lowest to highest)

1. **Built-in defaults** (`DEFAULT_ROUTES`, §4.1), which encode today's
   behavior.
2. **Preset routes.** A user preset that imports a bundled one composes
   explicitly (§3.3). A user preset with the same name *replaces* the bundled
   one, as today (`preset.py:52-60`).
3. **CLI `--route`**, merged per key over the preset.
4. **Per-server `only`/`except`.** These are not a separate layer: they narrow
   the **candidate set** before any strategy runs (§4.5). An explicit named
   route to a server that has the feature in its `except` list is an error.
5. **`logic_class` overrides win over everything** ("code beats data").
   Subclasses that intercept a method before calling `super()` (e.g.
   `Vue3Logic` hover) keep working.
   - The base `on_client_request` consults the route table, so a subclass can
     opt in to routes by calling `super()`.
   - A public helper `self.route(method, params, servers) -> list[Server]`
     lets subclasses reuse it.
   - `self.server(label)` gives subclasses label lookup instead of
     `servers[0]`.
   - Document this precedence clearly. It is the main surprise risk: a preset
     with both `routes = {'hover': 'primary'}` and `Vue3Logic` gets Vue's
     "all".
6. **Fix `--logic-class=X`** (`main.py:152`): use `opts` provenance via
   argparse default sentinel instead of a literal token search.
7. Recommended adjacent change: pass the class object through `opts` instead
   of the dotted-name round trip (`main.py:153`, `rassum.py:141-152`). This
   removes the `_mason.hover_to_all` globals hack. With routes, most of the
   user's `logic_class()` functions disappear anyway.

---

## 4. Routing strategies and semantics

### 4.1 Pipeline per client request

```
0. stash short-circuit for */resolve with a stashed lean id   (unchanged, frassum.py:126-139; routes never apply)
1. fixed methods: initialize, shutdown -> all; $/cancelRequest handled in rassum.py:487-500   (not routable)
2. candidates = [s for s in servers in launch order
                 if s.initialized
                 and feature_enabled(s, family)          # per-server only/except (§4.5)
                 and language_ok(s, doc.language_id)]    # #4 filter hook
3. route = lookup(method)  ->  CLI > preset > DEFAULT_ROUTES  (by family)
4. targets = strategy(route, candidates, params)          # §4.2
5. built-in prefilters still apply (completion triggerCharacter; codeAction kinds §4.4)
6. empty targets -> today's -32601 "[rass] no servers to handle" (rassum.py:458-468)
   (consider: null result instead, for methods where null is valid; see open questions)
7. >1 target -> aggregation with merge fn from #2's registry (by method, or route.merge)
```

`has_cap(s, cap)` gets **one** definition: `v is not None and v is not False`.
This fixes bug 2 and keeps the #45 behavior for `{}`. The method → capability
table becomes data, like lsp-mode's `lsp-method-requirements`. Nested
capabilities need special cases:

- `prepareRename` → `renameProvider.prepareProvider`
- `semanticTokens/full/delta` → `semanticTokensProvider.full.delta`
- `codeLens/resolve` → `codeLensProvider.resolveProvider`
- `willSaveWaitUntil` → `textDocumentSync.willSaveWaitUntil`

`DEFAULT_ROUTES` reproduces today's behavior:

| Default | Families |
|---|---|
| `all` | `code-action`, `goto-*` (merge `locations`), `completion` (+ trigger prefilter), pull `diagnostic` |
| `first` | `rename`, `format`, `document-symbols` |
| `primary` | everything else |

Today's `prepareRename` → primary becomes "same as `rename`" via the family.
That is a bug fix; note it in the changelog.

### 4.2 Strategies

| Strategy | Targets | Capability check | Notes |
|---|---|---|---|
| `primary` | `[candidates[0]]` if it is the primary | **none** | Today's default, kept for compatibility. The primary is servers[0] even if it is filtered out. |
| `first` | first candidate with `has_cap` | yes | Today's rename/format rule. Helix's single-server rule. |
| `LABEL` | `[server(label)]` | **no (forced)** | Explicit intent. Covers dynamically registered capabilities (ESLint formatting, vscode-css formatting). Warn once at `initialize` if not statically capable. |
| `[L1, L2, …]` | first `Li` with `has_cap`; if none, `[]` | yes | Ordered fallback, as in Helix. Unknown labels inside a list are skipped with a warning (§6). |
| `all` | all candidates with `has_cap` | yes | Requires a merge function for the method (#2). Methods without one, such as `format`, `rename`, `semantic-tokens` and `format-on-type`, reject `all` at validation. |
| `none` | `[]` | — | Disables the method; its capability is removed from the advertisement. |

A runtime fallback chain (send to L1, and if it returns `null` or an error,
send to L2) is valuable for hover. It is deferred (§11): sequential latency,
plus interaction with cancellation and aggregation state in `rassum.py`.

### 4.3 Resolve, executeCommand, willSave

- **Stashed resolves** (completionItem, codeAction, diagnostics data) always
  return to the originating server, whatever the routes. This is required for
  correctness.
- **Unstashed resolves** (`codeLens/resolve`, `inlayHint/resolve`,
  `documentLink/resolve`) follow their parent family's route **when that
  route resolves to a single server**. When the parent is `all`, resolves are
  only correct if #2 extends `_stash_data` to codeLens, inlayHint and
  documentLink items (`frassum.py:858-869`). Until then, validation should
  reject `all` for those families, or warn and allow it with
  `resolveProvider` stripped from the advertisement.
- **`workspace/executeCommand`** stays `commands_map`-driven
  (`frassum.py:180-182`). Routes do not apply by default.
  - V1: deduplicate `executeCommandProvider.commands` in the advertisement.
  - On a collision (two servers own a command), the owner is the first by
    launch order, **not** arrival order. Log a warning.
  - Optional deferred `commands: {'shared.cmd': 'vtsls'}` override.
  - Kind routing (§4.4) does not change this: a command returned inside a
    code action is recorded against the responder (`frassum.py:538-543`),
    which is already right.
- **`will-save`** (`textDocument/willSaveWaitUntil`): default `first` over
  servers with `textDocumentSync.willSaveWaitUntil`, instead of today's
  primary. Advertise `willSaveWaitUntil` only if the route has a target. This
  matters for Eglot, which sends `willSaveWaitUntil` when advertised.
  **Format on save** is the editor's job (Kate's format-on-save, Eglot
  `before-save-hook` → `eglot-format-buffer`), so it just uses the `format`
  route.

### 4.4 Code-action kind routing (Python and TS use cases)

`route['code-action'] = {'kinds': {prefix: TARGET, …, '*': TARGET}}`. Kinds
are hierarchical (LSP 3.17 `CodeActionKind`), so the longest matching prefix
wins: `source.organizeImports.ruff` matches `source.organizeImports`.

- **Request side.** When `params.context.only` is set (Eglot's
  `eglot-code-action-organize-imports` sends
  `only: ["source.organizeImports"]`), compute the target set as the union of
  kind targets for each `only` entry. Also intersect it with servers whose
  advertised `codeActionKinds` contain a matching kind, or that advertise
  `codeActionProvider: true` without kinds. The intersection is worth doing
  even with no routes configured: it saves round-trips to servers that cannot
  answer.
- **Response side.** For requests without `only` (lightbulb/menu), drop
  actions whose `kind` is owned by a different server. For example, drop
  pyrefly's `source.fixAll` when `source.fixAll → ruff`.
  - Must be done in `on_server_response` by mutating the payload list, because
    single-target responses bypass `process_responses` (`rassum.py:676-681`).
  - Actions without a `kind`, or `quickfix`, use the `*` rule (default `all`).
- **Advertisement.** `codeActionProvider.codeActionKinds` is the union over
  kinds whose routed owner advertises them. `resolveProvider` is true if any
  target has it; resolve is stash-routed, so this is safe.

This addresses the user's Python setup: organize-imports from ruff only, and
fix-all from one server instead of two competing edits. It also addresses
upstream #34's complaint about ruff's always-present source actions:
`'source': 'none'` for ruff, or `kinds: {'source.fixAll': 'none'}`.

### 4.5 Per-server `only` / `except` (Helix sugar)

`{'name': 'ruff', 'cmd': [...], 'except': ['hover']}` is exactly Ruff's
documented Neovim recipe (disable Ruff hover). The semantics are Helix's
`has_feature`. The server is removed from the candidate set for those
families, and the families' advertisement is recomputed without it.

This is sugar that compiles into the same pipeline, so it is cheap. It is also
the most familiar form for Helix users. Mark it **V1-optional**: ship it if
time allows, since it is a strict subset of what `routes` can express.

---

## 5. Capability advertisement rules

Principle: **advertise exactly what the routing will deliver.** The client
should see a capability only if rass would send the request somewhere, and the
capability's options should come from the server(s) that would actually
answer.

For every routable family F with capability key K, after all `initialize`
responses arrive or the timeout fires (`frassum.py:685-715`):

1. Compute `targets_F` by running the strategy with `params = {}` and no
   document. Language overrides (deferred) take the union over all overrides.
2. Set `merged.capabilities[K]` according to the strategy:

   | Strategy | Advertised value |
   |---|---|
   | `none`, or `targets_F == []` | delete `K` |
   | single target (`primary`, `first`, `LABEL`, list) | `K` copied **verbatim** from that server. This fixes the semantic-token legend (bug 3) and `colorProvider` (bug 1). Formatting options such as `workDoneProgress`, onTypeFormatting trigger characters, and rename `prepareProvider` all come from the server that will answer. |
   | `LABEL` whose server lacks `K` statically | omit `K` and log *"route format → eslint: eslint does not advertise documentFormattingProvider; relying on dynamic registration"*. The server's own `client/registerCapability` (forwarded today) then turns the feature on in the client. |
   | `all` | per-capability merge over `targets_F` only (#2's capability-merge table) |

   Per-capability merges for `all`:
   - triggerCharacters: union.
   - codeActionKinds: union.
   - `workDoneProgress`: AND, as the FIXME at `frassum.py:793-800` asks.
   - `resolveProvider`: OR, but only for stash-backed families.
3. Merge all capabilities in **launch order, not arrival order**. Sort
   `items` by server index before the reduce in `process_responses`
   (`frassum.py:685-692`). This removes the timing dependency even for
   non-routed capabilities.
4. Non-routable keys (`textDocumentSync`, `workspace`, `positionEncoding`,
   `experimental`, `executeCommandProvider`) keep today's merge, with these
   changes:
   - `textDocumentSync.willSaveWaitUntil` follows the `will-save` route;
   - commands are deduplicated.
5. Dynamic registrations (deferred V2): when a server that is *not* the routed
   owner of F sends `client/registerCapability` for a method in F, answer it
   with a `DirectResponse` success and do not forward. Otherwise the client
   enables F based on a server that will never be asked. V1 only logs a
   warning in `on_server_request` (`frassum.py:415-442`).

Note: the advertisement is global. LSP has no per-language static
capabilities without dynamic registration with `documentSelector`, so
per-languageId routes can only narrow at request time.

---

## 6. Composition with aggregation (#2) and filters (#4)

Shared vocabulary:

- **#4 (filters) decides *who may* see the request**, per document. That
  includes per-server `languages`, URI or glob filters, and diagnostic
  filtering. In the pipeline it is step 2 (`candidates`).
- **#3 (routing) decides *who will* get it**, per method family, among the
  candidates. Strategy choice is step 4.
- **#2 (aggregation) decides *how* multiple answers become one**: response
  merge functions keyed by method or by `route.merge`, plus capability merge
  functions.
  - `all` is valid only when #2 registers a merge function for the method.
  - "first-non-empty", "race" and "concat" are #2 merges. They are not new
    routing strategies.

Contract between the three, as a sketch:

```python
@dataclass(frozen=True)
class Route:
    to: Literal['primary','first','all','none'] | str | tuple[str, ...]
    merge: str | None = None             # key into #2's MERGES registry
    kinds: Mapping[str, 'Route'] = {}    # code-action only
    languages: Mapping[str, 'Route'] = {}  # deferred; needs #4's doc->languageId

MERGES: dict[str, Callable[[list[PayloadItem]], JSON]]        # owned by #2
CAP_MERGES: dict[str, Callable[[list[JSON]], JSON | None]]    # owned by #2, used by §5
FAMILIES: dict[str, tuple[methods, capability_path, mergeable: bool, resolve_follows: bool]]  # owned by #3
```

Push diagnostics (`publishDiagnostics` notifications) are **not** routed by
#3. They are server→client notifications and belong to #4's diagnostic
filters. Pull diagnostics (`textDocument/diagnostic`) should also stay out of
`routes` in V1: they have special inflight bookkeeping (`frassum.py:212-231`,
`:871-879`) and streaming. Validation rejects routing them with a pointer to
#4.

Order of evaluation must be fixed. `candidates` (#4) is computed first, so a
named route to a server excluded by a language filter produces `[]` for that
document and a debug log, not an error.

---

## 7. Validation and errors

Validate at startup, before launching servers where possible, so editors show
a clear stderr message.

| Condition | When | Behavior |
|---|---|---|
| Duplicate explicit `name` | startup | **error**: `duplicate server name 'ruff' (servers 2 and 3)` |
| Name is a reserved word, or has an invalid character | startup | error |
| Unknown spec key | startup | error, listing allowed keys (Helix `deny_unknown_fields`) |
| Unknown family alias (e.g. `formating`) | startup | error with did-you-mean (difflib) and the alias list |
| Unknown raw method, not `$/`, not in the table | startup | **warning** only, since extension methods are legitimate |
| Raw method that belongs to a family | startup | error: `route the 'rename' family instead of textDocument/prepareRename` |
| Non-routable method (`initialize`, `shutdown`, `exit`, notifications, `textDocument/diagnostic`) | startup | error |
| Unknown label as a single target | startup | **error**: `route 'format' -> 'rufff': no such server; servers are: pyrefly (pyrefly lsp), ruff (ruff server)` |
| Unknown label inside a fallback list | startup | warning; the label is skipped. This supports conditional presets such as vue v2/v3. |
| `all` on a family with no merge function | startup | error: `'format' cannot be merged; choose one server` |
| Named route to a server lacking the static capability | after `initialize` | warning (once), still forwarded |
| Named route to a server that missed `initialize` (timeout; "ignored for the whole session", README) | request time | treated as not a candidate: `[]` → `-32601`. Warn once. |
| `only` and `except` both given | startup | allowed with Helix semantics; warn if they overlap |
| CLI `@label` without a command after it | startup | error |

All errors exit with status 2 and a message prefixed `rass: config error:`.
For Kate, stderr appears in the LSP client output; for Eglot, in the events
buffer.

---

## 8. Backward compatibility

- **Presets** returning only `list[list[str]]` from `servers()` keep working:
  labels are derived from the basename, with no routes and no behavior change.
- `PresetResult` is internal (`util.py:7`, used only by `preset.py:9,37` and
  `main.py:148`). Replace it with a dataclass. External presets do not import
  it.
- **CLI**: `rass python -- codebook-lsp serve` is unchanged. Appended servers
  get default labels. `--logic-class` is unchanged apart from the `=` fix.
- `Server.name`, the `rass` regex overlays, diagnostic `source` and stream
  tokens are all unchanged. Labels are a new field.
- **Intentional behavior changes**, which must go in the changelog:
  - `false` capabilities no longer count as capable;
  - capability merging is in launch order;
  - routed families advertise their owner's capability verbatim;
  - `prepareRename` follows `rename`;
  - `willSaveWaitUntil` goes to a capable server;
  - executeCommand commands are deduplicated.

  These are bug fixes, but they can change what a user sees, such as the
  `colorProvider` or semantic legend. Ship them with tests (§10).
- **Positional logic** (`Vue3Logic` `servers[0]`/`[1]`) keeps working. Migrate
  it to `self.server('vue')` once bundled presets adopt labels.

---

## 9. Edge cases, risks and gotchas

1. **Named routes and dynamic registration.** ESLint's formatting and
   vscode-css/html formatting appear only after `client/registerCapability`,
   or with `provideFormatter` init options. A strict capability check would
   make `format: 'eslint'` impossible, so named routes are forced (§4.2). The
   reverse problem, a non-owner registering dynamically, needs V2 filtering
   (§5.5).
2. **Fixing `false` may reveal hidden reliance on the bug.** Today
   vscode-css's `documentFormattingProvider: false` still gets formatting
   requests (`frassum.py:207`). After the fix, kate-css with no other
   formatter returns `-32601`. That is correct, because the server said false,
   but the user should set `css.format.enable`/`provideFormatter` or use a
   named route.
3. **Hover "all" latency.** The aggregation waits for the slowest server, up
   to 3000 ms (`frassum.py:610`). Pair `all` for hover with #2's
   early-dispatch merge (first-non-empty by launch order, with a short grace
   period).
4. **Merges need a deterministic order.** Sort by launch index, not arrival.
   Today hover "all" is first arrival (`frassum.py:720-725`).
5. **Families protect coupled requests.**
   - `semanticTokens/full/delta` must hit the server that issued the
     `resultId`.
   - `colorPresentation` must hit the server that produced the color.

   With `color: 'all'`, colorPresentation needs per-item stashing or
   range-based owner lookup. V1: route colorPresentation to the first `color`
   target that returned a color overlapping the range, else the first capable
   target. Alternatively, reject `all` for `color` until #2 stashes. **This
   choice matters for kate-css, where both css and Tailwind provide colors.**
6. **Labels versus `serverInfo` names.** Users may write
   `'pyrefly-lsp'` or `'@vue/language-server'` because they appear in logs and
   diagnostics. The error message should list labels *and* commands. After
   `initialize`, also print "label → serverInfo.name". Do not resolve routes by
   `serverInfo.name`: it is unstable, and ESLint and Tailwind send none.
7. **Changing a server's launch index shifts names.** `#index` naming makes
   `ruff` become `ruff#2` when a server is inserted before it, which already
   affects the `rass` regex overlays only through `re.search`. Labels avoid
   this, but the `Server.name` launch-name scheme stays as is. Optionally,
   switch it to collision-only suffixes too, as a separate change.
8. **Per-document languageId is not always available.** Workspace-scoped
   methods have no URI (`workspace/symbol`, `executeCommand`,
   `workspace/willRenameFiles`). For an unopened document,
   `documents[uri]` is missing. Language overrides must fall back to the
   family default.
9. **Interaction with `$/cancelRequest`.** None: cancel forwards to the
   recorded targets (`rassum.py:487-500`), whatever they were.
10. **Server crash.** rass exits on any crash today (`rassum.py:585-589`), so
    dead-target routing is moot until restart support exists.
11. **Preset loaded twice.** `vuetail` imports `rassumfrassum.presets.vue`
    while the user preset itself runs as `_preset_module`. If routes are
    computed at import time with side effects such as `shutil.which`, prefer
    the `routes()` function form.
12. **Upstream fit.** Upstream's philosophy is "presets are Python, hooking
    presets subclass LspLogic" (README "Presets"). Declarative routes fit
    "simple presets" and remove the most common reason to subclass (hover to
    all, issue #1 history, Vue3Logic). Still, the maintainer's appetite for a
    config DSL is unknown. Keep the surface small: a dict plus aliases, no
    expression language.
13. **Overlapping fix-all on save.** When both pyrefly and ruff answer
    `source.fixAll`, Eglot or Kate may apply one or prompt. Kind routing
    removes the ambiguity. Without it, users currently see duplicate entries.

---

## 10. Test plan (existing harness: `test/<name>/run.sh` + `yoyo.py` + `test2.run_toy_server`)

Toy servers launched as `python ./server.py` all get the basename `python`,
so these tests also exercise `@label` CLI labels. Patterns to reuse:

- `test/rename-routing/` (first-capable, three servers);
- `test/rass-originated-request/` (custom logic via `PYTHONPATH`);
- `/tmp/rass03-exp/server.py` (`--init-delay` for deterministic arrival order,
  async `initialize` handler).

New tests:

1. `route-named`: three servers with formatting; `--route format=@s3` → only
   s3 answers. Advertised `documentFormattingProvider` equals s3's options
   object, e.g. `{"workDoneProgress": true}`.
2. `route-fallback-list`: `--route hover=s2,s1`, where s2 lacks hover → s1.
3. `route-none`: `--route inlay-hints=none` → capability absent and the
   request gets `-32601`.
4. `route-all-merge`: `--route color=all` → both color lists concatenated in
   launch order (needs the #2 merge stub).
5. `caps-follow-routing`: semantic tokens with the primary slow and secondary
   fast (reproduces bug 3). Assert the legend comes from the primary. Repeat
   with the delays swapped. **Fails on today's code.**
6. `caps-launch-order`: the `colorProvider` false/true race (bug 1) gives the
   same result regardless of `--init-delay`. **Fails today.**
7. `false-cap-not-capable`: s1 `documentFormattingProvider:false`, s2 true →
   formatting to s2. **Fails today.**
8. `rename-family`: the primary lacks rename, s2 has `{prepareProvider:true}`
   → `prepareRename` reaches s2. **Fails today.**
9. `codeaction-kinds`:
   - `only:["source.organizeImports"]` goes only to the owner;
   - an unfiltered request drops the non-owner's `source.fixAll`;
   - `codeAction/resolve` still reaches the originator via the stash.
10. `route-validation`: `python -m rassumfrassum --route format=nope -- python
    server.py </dev/null` exits 2, and stderr names the valid labels. Also
    covers an unknown alias with did-you-mean, `all` on `format`, and
    duplicate labels.
11. `preset-routes`: a preset file in the test dir (loaded by path because it
    contains `/`) with dict server specs and `routes()`, plus CLI `--route`
    overriding one key. Covers precedence.
12. `logic-class-precedence`: a subclass that intercepts hover beats
    `routes['hover']`. Also covers `--logic-class=X` beating the preset (the
    `main.py:152` fix).
13. Real servers, skipped if missing:
    - extend `test/python-preset` / `ruff-organize-imports`: with
      `--route code-action:source.organizeImports=ruff`, Eglot-style
      organize-imports returns only ruff's action;
    - `format=ruff` on `ty`+`ruff`.
14. Regression: `test/run-all.sh` unchanged. `rename-routing`,
    `codeaction-aggregation`, `definition-aggregation`, `vue` and `tslint`
    must pass with `DEFAULT_ROUTES` only.
15. Manual check against the user's editors with
    `spec/research/lspprobe.py`, plus `--print-routes` for each `kate-*`
    preset.

---

## 11. V1 scope versus deferred

**V1:**

- `ServerSpec` (`cmd`, `name`); dict entries in `servers()`; immutable
  `Server.label`; collision-only default suffixes; CLI `@label`.
- `routes` / `routes()` in presets; repeatable `--route`; `--print-routes`.
- Family aliases (§3.2 table) and raw methods.
- Strategies `primary | first | LABEL | [LABELs] | all | none`.
- A single `has_cap` predicate; `DEFAULT_ROUTES` that reproduces today's
  behavior, plus the `prepareRename` and `willSaveWaitUntil` fixes.
- Capability advertisement derived from routes (§5.1-5.4); launch-order
  merging; executeCommand deduplication.
- `code-action` `kinds` map (request targeting and response filtering).
- Validation table (§7).
- Pass the logic class object directly; fix `--logic-class=`.
- Port the user's presets as acceptance criteria (§13 examples).

**V1-optional:** per-server `only`/`except` (Helix sugar).

**Deferred (V2+):**

- Per-languageId route overrides. Depends on #4; the schema is reserved via
  `languages`.
- Runtime fallback chains (try the next server on null or error).
- Filtering dynamic registrations by route ownership (§5.5).
- Stashing for codeLens, inlayHint and documentLink to allow `all` with
  resolve. Owned by #2.
- `executeCommand` collision overrides.
- Routes supplied by the editor through
  `initializationOptions.rass["$routes"]`. That would let Kate's
  `settings.json` or Eglot configure routes without a preset file. Note that
  `rass` keys are server-name regexes today, hence the `$` prefix.
- Routing server→client requests and notifications (#4 territory).

---

## 12. Open questions

1. When routing yields no target, should the response be `-32601` (today), or
   `null` for methods where null is a valid result (hover, documentColor)?
   Eglot and Kate surface `-32601` as an error message. A null result is
   quieter but hides misconfiguration. A possible compromise: return null when
   the capability was not advertised.
2. Should `primary` keep today's "no capability check" semantics, or become
   "primary if capable, else nothing"? Keeping it preserves compatibility,
   e.g. the Vue2 single server. Changing it makes `primary` equal to
   `[primary-label]`.
3. CLI label syntax: is a leading `@label` token acceptable upstream? The
   alternative, `--name` inside a segment, conflicts with server arguments.
   Another option is `--label N=label` addressing by position.
4. Should family aliases follow Helix's names exactly (`rename-symbol`,
   `document-colors`, `goto-reference`) for familiarity, or the shorter names
   above? Accepting both, with Helix names as the canonical documented ones,
   is cheap.
5. `color: 'all'`: implement colorPresentation owner lookup in V1, or forbid
   it until #2 adds stashing? kate-css and kate-vue want both css/vue colors
   and Tailwind colors.
6. Should the advertised capability for a forced named route whose server
   lacks it statically be omitted (proposed), or synthesized as `true` so
   clients without dynamic registration (Eglot, most likely Kate) still offer
   the feature? Synthesizing helps ESLint formatting with
   `eslint.format.enable`, which works without dynamic registration only if
   the server answers anyway. This needs probing per server.
7. Upstream appetite: propose upstream as one PR, or split it into
   (a) bug fixes (§1.4 bugs 1-4, prepareRename, `--logic-class=`) and
   (b) the routing feature?

---

## 13. The user's presets rewritten (acceptance examples)

```python
# kate-python.py: pyrefly (types, navigation) + ruff (lint, format, imports)
def servers():
    return [{'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp']},
            {'name': 'ruff',    'cmd': ['ruff', 'server']}]
routes = {
    'format': 'ruff',                   # today first-capable already picks ruff; explicit = order-proof
    'rename': 'pyrefly',
    'hover':  ['pyrefly', 'ruff'],      # ruff hover only explains noqa codes
    'code-action': {'kinds': {'source.organizeImports': 'ruff',
                              'source.fixAll': 'ruff',   # pyrefly also offers source.fixAll
                              '*': 'all'}},
}
```

```python
# kate-ts.py: vtsls + ESLint + Tailwind; no more hover_to_all subclass
def servers():
    return [{'name': 'vtsls',    'cmd': ['vtsls', '--stdio']},
            {'name': 'eslint',   'cmd': ['vscode-eslint-language-server', '--stdio']},
            {'name': 'tailwind', 'cmd': ['tailwindcss-language-server', '--stdio']}]
routes = {
    'hover': 'all',                    # vtsls + Tailwind class hover (merge from #2)
    'color': 'tailwind',               # vtsls advertises colorProvider:false (bug 1)
    'format': 'vtsls',                 # or 'eslint' with eslint.format.enable (forced named route)
    'code-action': {'kinds': {'source.fixAll': 'eslint',
                              'source.organizeImports': 'vtsls',
                              '*': 'all'}},
}
def logic_class():
    return tslint.TypeScriptLogic      # still needed for the ESLint workspace/configuration enrichment
```

```python
# kate-css.py / kate-html.py: no logic_class at all any more
routes = {'hover': 'all', 'color': 'all'}   # 'color': 'all' depends on open question 5
```

```python
# kate-vue.py
routes = {**vue.routes(),               # bundled preset could export hover/signature-help = all
          'semantic-tokens': 'vue',     # pin the legend to the server that answers (bug 3)
          'color': 'all',               # vue + Tailwind
          'format': 'vue'}
def logic_class():
    return vue.Vue3Logic                # still needed for tsserver/request brokering
```
