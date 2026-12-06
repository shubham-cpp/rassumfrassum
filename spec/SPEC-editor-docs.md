# Spec: editor-docs — V1

Status: approved 2026-12-04 (round 3: targeted amendments per `spec/revision-decisions.md` R0–R14; round 2 revision per D15)

Module id: `editor-docs`, build step 6 (D14). Each section documents behaviour that already exists when it is written, so S0 sections ship now and the rest follow their owner (§D1).
Inherits everything in `spec/CONVENTIONS.md`. This file states only the deltas.
Research: `spec/research/06-editor-integration-logging-toml.md` part (a) and F4, F7–F11, F14; `spec/research/07-lsp-spec-audit.md` §7, §9 (#6); `spec/research/05-check-command.md` (desktop PATH).

## Assumptions

1. The audience already runs one LSP server per editor and wants several. The docs teach rass setup and editor quirks, not LSP basics.
2. Kate is the primary target. The acceptance environment is Kate **26.08.3** (installed, flat settings format). Kate master (expected 27.04) and its `servers` sub-object format stay labelled "unverified" until checked against a master build.
3. Eglot is secondary. Emacs is **not installed**, so Eglot snippets are parse-checked when `emacs` exists and otherwise labelled "from source reading". lsp-mode is docs-only. Helix is not installed ("untested"). Neovim 0.12.7 is installed and tested headless.
4. Kate parses `settings.json` with `QJsonDocument::fromJson`: strict JSON, **no comments** (26.08.3 `lspclientservermanager.cpp:1010`; master `:1123`). Every Kate snippet is strict JSON; explanations go in prose.
5. Kate resolves `command[0]` to an absolute path through PATH plus the entry's `"path"` list (26.08.3 `lspclientservermanager.cpp:878-898`), then approves the space-joined string `"/abs/rass arg1 arg2"` (26.08.3 `lspclientplugin.cpp:206`). Snippets use bare `"rass"`; the docs show the *resolved* string to pre-approve.
6. Kate's lifecycle on the wire (26.08.3, re-checked for this revision): `shutdown()` sends an **id-less** `shutdown` and then `exit`, back to back, with no reply handler (`lspclientserver.cpp:1723-1737`). The destructor calls `stop(200, 200)` (`TIMEOUT_SHUTDOWN = 200`, `lspclientserver.h:51`; `stop` at `lspclientserver.cpp:1921-1931`): SIGTERM at 200 ms, SIGKILL about 200 ms later. The manager's restart path sends TERM at 400 ms and KILL at 800 ms (`lspclientservermanager.cpp:547-562`). Restart policy: two quick failures within 60 s and Kate gives up for the session (`:604-637`).
7. Every editor-behaviour claim cites its source with the branch. Claims not re-checked against a primary source (A-Q9: Kate's default `settings.json` `use` aliases and Vue `initializationOptions`; lsp-mode shutdown and `dynamicRegistration`) keep an "unverified" label until the manual Kate pass or a source read confirms them. Neovim `_transport.lua:34-36` was re-checked against 0.12.7.
8. The README stays upstream-shaped. Long per-editor material goes in a new `doc/editors.md` (OQ1).
9. The user's real Kate config is the known-good reference. Docs generalise it: bundled presets (`python`, `tslint`, `vue`), no `/home/<user>` paths, no Mason paths.

## Objective

Make rass usable from each supported editor without reading source code, and keep the docs truthful as the other modules land.

User stories:
- **Kate user (primary):** "I paste one JSON block, approve one command line, and Python, TS/JS/JSX/TSX and Vue each get one rass per project root. When a server is missing because Kate was started from the desktop, the docs give me the one command that shows why."
- **Kate user upgrading to 27.x:** "The new `servers` format sits next to the old one, so my entry isn't silently ignored."
- **Eglot user:** "I bind presets in `eglot-server-programs`, send per-server options through the `rass` key, and know which log level avoids duplicating `*EGLOT events*`."
- **lsp-mode / Neovim / Helix user:** "I learn when rass adds value over native multi-server support, get a working snippet, and keep the editor log free of rass stderr."
- **Anyone debugging:** "One protocol-policy section says what rass changes on the wire."
- **Maintainer:** "A scenario parses every snippet and checks every `rass` argv against real flags and presets."

## Tech Stack (delta)

GitHub-flavoured Markdown, no site generator. The snippet checker is stdlib Python (`json`, `tomllib` when available, `re`, `subprocess`); `luac -p`, `emacs --batch`, `nvim --headless` are used only when present. No new dependency.

## Commands (delta)

```bash
bash test/doc-snippets/run.sh                 # parse + lint every tagged snippet (part of run-all)
bash test/doc-nvim-smoke/run.sh               # headless Neovim attach; exit 77 if nvim/ruff/ty missing
python3 spec/research/lspprobe.py '["rass","python"]' /tmp/proj a.py python 0 0   # manual probe
rass check --client kate --env-from-systemd python /path/to/project/a.py   # Kate PATH + routes (check-command)
kreadconfig6 --file katerc --group lspclient --key AllowedServerCommandLines   # verify approval strings
```

## Project Structure (delta)

```
README.md                      editor matrix, quick starts, protocol policy, options (edited)
doc/editors.md                 NEW: per-editor configs, quirks, log advice, troubleshooting
test/doc-snippets/run.sh       NEW: runs check_snippets.py over README.md + doc/editors.md
test/doc-snippets/check_snippets.py
test/doc-nvim-smoke/run.sh     NEW: nvim --headless with the README Neovim snippet
test/doc-nvim-smoke/init.lua   generated from the tagged snippet at test time
```

No `src/` file: the `--stream-diagnostics` help text (F7) is U10 in `upstream-fixes` (D1).

## Code Style (docs)

- Every pasteable fenced block has a marker on the line above it, which the checker keys on:
  `<!-- snippet: kate-flat-basic lang=json kind=kate-settings tested="Kate 26.08.3, 2026-12" -->`
- Optional `preset=user` marks a snippet whose preset argument is a user preset, so the argv lint does not require it to be bundled.
- `tested=` is "<editor version>, <yyyy-mm>", `untested`, `source-reading` or `unverified`; the prose shows the same label. An old label is re-labelled at the next docs pass, not failed.
- Placeholders are `USER`, `/path/to/project` and `~`. Bundled presets only.
- Kate snippets avoid knobs that change the approved command line. Log file and other per-user settings go through environment variables (`RASS_LOG_FILE`) set outside Kate, because TOML presets have no `[options]` or `settings` table (D13). The docs say plainly that editing `--log-level` in `command` triggers a new approval prompt.
- Short imperative paragraphs. Every editor-behaviour claim carries `<!-- src: kate v26.08.3 lspclientplugin.cpp:206 -->` (branch included) so a reviewer can re-check it.

## Design

### D0. Decisions taken in this spec

| Topic | Decision | Reason |
|---|---|---|
| `ts` alias preset for eglot.el's `("rass ts")` | **Not in V1.** Docs describe the bug and the workaround; a bug report is drafted for the user, who decides whether to file it. | eglot.el master `eglot-alternatives` lines 209-210: `(if (listp a) a (list a))`, so the program is the literal executable `"rass ts"`. No preset can fix that. |
| F7 `--stream-diagnostics` "default: enabled" | README sentence fixed here; the help string is U10. Default stays off. | Kate 26.08.3 drops unknown notifications (`lspclientserver.cpp:2197-2204`). |
| F11 stale README refs | Remove `ts-preset`; `presets.py` → `preset.py`; `test.py` → `test2.py`; LSP link → 3.18. | Pure docs. |
| `rass --print-editor-config` | Deferred (V2). | `rass check` covers diagnosis. |
| Route inspection | Point at `rass check` (static route table). | `--print-routes` is cut (D8, D11). |

### D1. Section → owning module → ships when

"S0" ships now as a standalone docs commit. "With X" is written by an `editor-docs` task right after module X merges, in the same branch. The final pass (step 6) reconciles everything.

| # | Section (README unless noted) | Documents behaviour of | Ships |
|---|---|---|---|
| 1 | Setup / quick start, link to `doc/editors.md` | existing CLI | **S0** |
| 2 | **Editor matrix** (native multi-server, wiring, init-options key, settings key, stderr destination, restart policy, log level, tested version) | existing | **S0**; columns updated with logging, crash-isolation |
| 3 | `doc/editors.md` Kate flat format: `use` sharing, root detection, approval, `initializationOptions: null` for vue | existing + Kate | **S0** |
| 4 | `doc/editors.md` Kate ≥27 `servers` format, built-ins disabled | Kate master | **S0**, "unverified" until OQ3 |
| 5 | `doc/editors.md` Kate desktop-PATH caveat | check-command | **S0** caveat + `systemctl --user show-environment`; `rass check` recipe with check-command |
| 6 | `doc/editors.md` Eglot: `eglot-server-programs`, `:initializationOptions (:rass …)`, F10 | existing; label wording from server-spec | **S0**; wording with server-spec |
| 7 | `doc/editors.md` Eglot `eglot-workspace-configuration` with the `rass` key | U7 (F4) | with upstream-fixes |
| 8 | `doc/editors.md` lsp-mode, Neovim, Helix | existing | **S0** |
| 9 | **Logging and per-editor log level** | U11, logging | **S0** table of today's flags; rewritten with logging |
| 10 | Lifecycle and crash behaviour per editor | U1, core-protocol (D2), crash-isolation (D5) | **S0** Kate quirk note; rewritten with U1, core-protocol, crash-isolation |
| 11 | Which server answers what, incl. hover merged by default and its opt-outs (`LspLogic.merge_hover = False` from response-aggregation, `hover = "primary"` route from preset-routing; R9) | response-aggregation, preset-routing | with each; points at `rass check` |
| 12 | Per-document servers, Kate languageIds (`typescriptreact`, `scss` …) | doc-filters | with doc-filters |
| 13 | TOML presets | toml-presets | with toml-presets |
| 14 | **Protocol policy** | existing; core-protocol; response-aggregation | **S0** for UTF-16 and streaming; rest with owners |
| 15 | Options: F7 README fix, F11 stale refs | existing | **S0** |
| 16 | Troubleshooting: `rass check` first, then logs; Ruff quick fixes in Kate | check-command, logging, response-aggregation | with each |

### D2. Per-editor content checklist

**Kate** (`doc/editors.md#kate`)
- [x] Flat-format strict-JSON block for `python`, `javascript`, `vue`. The vue entry sets `"initializationOptions": null` and explains F9 (Kate's default `{vue:{hybridMode:false}, typescript:{tsdk}}` otherwise reaches every child; unverified per Assumption 7).
- [x] `use` sharing: define only `javascript`; Kate's defaults alias `typescript`, `typescriptreact`, `javascriptreact` to it, so all four share **one** rass per root. The `didOpen` languageId stays the document's own. Vue is a separate rass.
- [x] Root detection: first ancestor with a `rootIndicationFileNames` entry, else home. One process per (root, entry). Recommended markers per language.
- [x] `AllowedServerCommandLines`: approve via Kate's prompt (the first open after a change gets no server) or, with Kate closed, `kwriteconfig6 … "<existing>,<new>"`. Kate rewrites `katerc` on exit and the key is a comma list, so the snippet appends.
- [x] `"path"` (`["%{ENV:HOME}/.local/bin"]`) helps Kate find `rass`; it does **not** change the children's PATH.
- [x] Desktop-PATH caveat: Kate from the desktop gets the systemd user environment, so Mason/mise/nvm binaries and `#!/usr/bin/env node` interpreters may be missing. Diagnose with `rass check --client kate --env-from-systemd <preset> <file>`. Fix with `~/.config/environment.d/*.conf`, a TOML `[env] PATH.prepend`, or launching Kate from a shell.
- [x] Kate ≥27 block: `"<lang>": {"servers": {"rass": {"command": […], "priority": 100}, "<builtin>": {"disabled": true}}}`; check built-in ids per release; run Kate from a terminal once to see the "old LSP config format" warning.
- [x] Settings duplication: no inheritance between entries, so keep Kate `settings` small. TOML presets cannot carry settings in V1 (D13); per-server overrides go in the `rass` key of `initializationOptions`.
- [x] Leave `--stream-diagnostics` off. Re-check when Kate 26.12 adds pull diagnostics (07 §10 Q6).
- [x] **Lifecycle note** (section 10): Kate sends an id-less `shutdown` and `exit` back to back and SIGTERMs rass at 200 ms. rass treats the id-less `shutdown` as the trigger (U1): it sends its own `shutdown` request to each server and forwards `exit` as each one answers. The exit code is 0 when every server answers `shutdown` and exits within Kate's 200 ms; otherwise Kate's SIGTERM arrives first, rass's graces collapse to `SIGNAL_GRACE_S` (D2): forward `exit` where possible, TERM then KILL each server process group, exit 143. Kate ignores the exit code; what matters is that no child survives, and none does either way (R2). To see which case applies to a preset, run `rass check --client kate <preset> <file>` once: it reports each server's `shutdown_ms` (time from `shutdown` sent to its reply); a server above about 200 ms means Kate's sessions end with 143.
- [x] **Crash note** (section 10, with crash-isolation): a secondary server's death keeps rass running (that server's features and diagnostics go away, one `showMessage`). A secondary that misses `--initialize-timeout-ms` counts as dead; a slow primary is waited for, with a warning in the log (R12). A primary death makes rass exit non-zero and Kate restarts it; after two quick failures within 60 s Kate stops for the session. rass has no restart of its own in V1 and no `--no-restart` flag.
- [x] **Ruff quick fixes in Kate** (section 16): Kate's Diagnostic drops `data` (`diagnostic_types.h:31-38`, 26.08.3), and Ruff offers per-diagnostic fixes only when `data` comes back (`ruff lint.rs:305-331`). Until response-aggregation's `data` restoration (D8, on by default) lands, Kate shows only "Fix all" and "Organize imports" for Ruff. After it lands, per-diagnostic fixes appear; the docs say which rass version.

**Eglot**
- [x] `add-to-list 'eglot-server-programs` for python, js/ts/tsx (`("rass" "tslint")`), vue; `C-u M-x eglot` for one-off use.
- [x] `:initializationOptions (:rass (:ruff …))`: keys are regexes matched against the server label (CONVENTIONS label format).
- [x] `eglot-workspace-configuration` with a per-server `rass` key (ships with U7). Eglot answers only exact top-level sections; a nil section returns nil.
- [x] F10: the built-in `("rass ts")` alternative can't work; bind `("rass" "tslint")`.
- [x] `--stream-diagnostics` works only with Eglot master's `$/streamDiagnostics` handler.
- [x] Log level `info` (`*EGLOT events*` holds the JSON-RPC trace). `eglot-autoreconnect` restarts rass after a primary death.

**lsp-mode** (docs-only, unverified)
- [x] `lsp-register-client (make-lsp-client :new-connection (lsp-stdio-connection …) :priority 10 :add-on? nil :server-id 'rass-python …)`.
- [x] Add the children's native clients (`ruff`, `pylsp`, `pyright`, `ty-ls`) to `lsp-disabled-clients`; lsp-mode's `ruff` is `:add-on? t` and would duplicate diagnostics.
- [x] "When is rass still useful here?": one preset across editors, logic presets (Vue3Logic, TypeScriptLogic), servers without an lsp-mode client.
- [x] Log level `info`; `*NAME::stderr*` is unbounded. Use `lsp-log-io` *or* the rass trace, not both.

**Neovim** (0.11+ `vim.lsp.config`)
- [x] Snippet with `cmd = {'rass','--log-level','warn','python'}`, `root_markers`, `init_options.rass`, `settings`, and `cmd_env = { RASS_LOG_FILE = … }` (with logging).
- [x] Neovim logs **every** stderr chunk to `lsp.log` as `[ERROR]` (`runtime/lua/vim/lsp/_transport.lua:34-36`, 0.12.7), hence `warn`. Don't also `vim.lsp.enable('ruff')`.

**Helix** (untested): `[language-server.rass-python]` with `command`, `args`, `environment` (`RASS_LOG_FILE`), `config.rass`; `language-servers = ["rass-python"]`. stderr is visible only with `hx -v`.

**Logging** (section 9, with logging): `--log-file PATH` or `RASS_LOG_FILE` (no `auto` naming); the env var changes nothing in Kate's approved command line. `--server-stderr=log|discard|inherit`. Warn-and-above lines are written immediately, so a session Kate TERMs and KILLs still leaves its last error. `silent` still prints the one fatal line. Recommended level per editor: Kate `warn` once U11 lands (errors visible at warn), `info` before.

_ED-18 (2026-12): every item above is checked against `doc/editors.md`. Kate items rest on `source-reading` (kate v26.08.3 source) until the final Kate acceptance; the Kate 27 block and lsp-mode stay `unverified`, Helix `untested`, Eglot `source-reading`. Each snippet's marker and prose carry its label._

### D3. Protocol policy section (README)

1. **Positions are UTF-16.** rass rewrites `general.positionEncodings` to `["utf-16"]`; its didChange mirror counts UTF-16 units. Kate sends no encodings. With response-aggregation, add that the merged `positionEncoding` is pinned to `utf-16` and other answers are logged.
2. **`$streamingDiagnostics`** is an opt-in client capability, off by default, implemented only by Eglot master.
3. **Rewritten server-scoped ids** (with core-protocol): registration ids, `$/progress` tokens and server-originated `$/cancelRequest` ids are namespaced per server; show core-protocol's exact format; spec-legal (`ProgressToken = integer | string`). `dynamicRegistration` is stripped from client capabilities.
4. **The `rass` key** is stripped from `initializationOptions`, `workspace/configuration` answers and `didChangeConfiguration` (U7).

### D4. Snippet checker (`test/doc-snippets/check_snippets.py`)

For each marked block in `README.md` and `doc/editors.md`:
- `lang=json`: strict `json.loads`. With `kind=kate-settings`, each `servers.<lang>` has a list-of-strings `command` or a `servers` object whose children do; no `//`; no `/home/<name>` except `/home/USER`.
- `lang=toml`: `tomllib.loads` (skip on 3.10). `lang=lua`: `luac -p`. `lang=elisp`: `emacs --batch … (check-parens)`. A missing tool skips that block and reports it.
- **argv lint:** every rass argv (Kate `command`, Eglot list, Neovim `cmd`, Helix `args`, shell lines starting `rass`) uses only flags in `rass --help` and bundled presets (or `preset=user`).
- **Global:** no orphan markers; reference links defined and used; in-page anchors resolve; README lacks `presets.py`, `test.py`, `ts-preset`, `default: enabled`, `--print-routes`, `--no-restart`, `--log-file auto`.

### D5. Neovim smoke (`test/doc-nvim-smoke/`)

Write the tagged Neovim snippet to a temp `init.lua`; run `nvim --headless --clean -u init.lua /tmp/x/a.py` with `XDG_STATE_HOME=$tmp`; assert one initialized `rass-python` client and no rass `[ERROR]` lines in `lsp.log` at the snippet's level. Exit 77 when `nvim`, `ty` or `ruff` is missing.

## Behaviour changes

(R0) None. This module changes no runtime behaviour and no existing scenario: it edits README, adds `doc/editors.md` and adds two doc scenarios (`doc-snippets`, `doc-nvim-smoke`).

## Testing Strategy

| Scenario | Asserts |
|---|---|
| `doc-snippets` | Every marked block parses; `kind=kate-settings` shape holds; argv lint passes. In a temp copy, an injected broken JSON block, `--log-levle` or preset `ts` each makes `run.sh` exit non-zero. |
| `doc-nvim-smoke` | One initialized `rass-python` client within `15 s × TIMEOUT_SCALE`; no rass `[ERROR]` in `lsp.log`. 77 when tools are missing. |
| manual: lspprobe | Each Kate snippet's argv and `settings` on python/TS/vue fixtures: initialize OK, diagnostics from every child, hover non-empty. Recorded in the PR. |
| manual: Kate 26.08.3 | Throwaway `XDG_CONFIG_HOME`, `kate -n`, open `.py/.ts/.tsx/.vue` under one root: (a) one `rass … tslint` process; (b) Kate's approval string equals the documented one; (c) no child gets `hybridMode` (debug log); (d) under `systemd-run --user kate`, the documented `rass check` line diagnoses a missing interpreter; (e) after closing Kate, `pgrep` finds no rass or child process. |
| manual: Kate master | Same steps; until done, section 4 keeps "unverified". |
| review gate | At each "with X" step, the reviewer diffs X's success criteria against the docs section. |

Eglot, lsp-mode and Helix: parse checks only; labels say so.

## Boundaries (delta)

- **Always:** tag every pasteable block; strict JSON for Kate; label each section with its tested version; cite editor sources with the branch; update the docs section right after its module merges.
- **Ask first:** changing a default to simplify the docs; adding a `ts` alias preset; restructuring README headings upstream may link to.
- **Never:** edit `src/`; edit `test/` beyond the two doc scenarios; copy user paths, user preset names or Mason paths into docs; edit the user's real `~/.config/kate` or `katerc`; file the eglot.el bug or any upstream issue without approval.

## Success Criteria

1. README has an editor matrix for Kate, Eglot, lsp-mode, Neovim and Helix with the D1 #2 columns.
2. `doc/editors.md` contains every D2 item, each ticked against existing content.
3. `test/doc-snippets` passes and fails on each injected fault (Testing Strategy).
4. Both Kate formats are strict JSON; the flat one is verified in Kate 26.08.3, steps (a)–(c) recorded.
5. The documented pre-approval string for `["rass","python"]` matches, byte for byte, what Kate 26.08.3 writes.
6. The vue snippet sets `"initializationOptions": null`; a debug log shows no child receives `hybridMode`.
7. JS, TS and TSX under one root in Kate run exactly one `rass … tslint` process.
8. `test/doc-nvim-smoke` passes locally with the README snippet unmodified.
9. The lifecycle and crash notes match U1, D2, D5 and R2: id-less shutdown handled, graces collapse on SIGTERM, exit code stated as 0 or 143 (ignored by Kate), the `rass check` `shutdown_ms` recipe present, secondary death survives, primary death exits; Kate step (e) leaves no process.
10. Protocol policy covers UTF-16, `$streamingDiagnostics` and namespaced ids in core-protocol's exact format.
11. `grep -nE 'presets\.py|\btest\.py|ts-preset|default: enabled|--print-routes|--no-restart' README.md doc/` returns nothing.
12. The Ruff-quick-fix note names the response-aggregation dependency and the "Fix all / Organize imports only" behaviour before it.
13. Each "with X" section matches X's shipped flags; `run.sh` prints any `rass --help` flag missing from the docs.
14. No file under README or `doc/` matches `/home/(?!USER\b)\w+` or `mason/`.

## Out of Scope (Deferred)

- `rass --print-editor-config`: needs language/root metadata and a Kate version switch (V2).
- `ts` → `tslint` alias preset: can't fix eglot.el's `("rass ts")`.
- Real-editor CI for Kate, Eglot, Helix: no headless harness; Emacs and Helix not installed.
- JSON Schema / SchemaStore for TOML presets: toml-presets defers it.
- Restart docs (`--max-restarts`, backoff): the `crash-restart` module is deferred (D5).
- Translations and a docs website: no audience yet.

## Open Questions

1. **README vs `doc/editors.md` split?** *Recommended:* matrix, quick starts and protocol policy in README; full configs in `doc/editors.md`, keeping the README diff upstream-friendly.
2. **Kate snippet: bare `"rass"` or absolute path?** *Recommended:* bare `"rass"` plus `"path": ["%{ENV:HOME}/.local/bin"]`; Kate resolves it, so the approval string is the same.
3. **Kate ≥27 format (F8): who builds Kate master, and by when?** *Recommended:* ship section 4 "unverified (from source)" and verify before Kate 27.04.
4. **Eglot with no Emacs installed?** *Recommended:* "source-reading" labels now; verify if Emacs is installed.
5. **File the eglot.el `("rass ts")` bug?** *Recommended:* the user decides; the draft goes to the user only.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-B1 (editor-docs part) | Fixed: lifecycle story uses id-less `shutdown`, U1 and D2 budgets | Assumption 6, D2 Kate lifecycle note, SC 9 |
| A-n6 | Fixed: line numbers carry their branch (26.08.3 `:1010`, master `:1123`) | Assumptions 4-6, Code Style |
| B-n2 | Fixed: OQ3 deleted; section 7 ships with U7 | D1 #7 |
| B verdict "S0 can ship now" | Fixed: S0 sections marked | D1 |
| A-M1 / D8 restoration | Added Ruff-quick-fix note | D2 Kate, SC 12 |
| A-Q9 | Unverified claims keep labels; Neovim cite re-checked (0.12.7) | Assumption 7 |
| A-m11, B-M8, B C4 | `--print-routes` gone; docs point at `rass check` | D0, D1 #11, D4 |
| A-m17 | Logging owns flushing (D10); docs only state warn+ lines survive Kate's KILL | D2 Logging |
| A cross-spec 1 | Covered by A-B1 fix | D2 Kate |
| F7 help string | Moved to U10; this module edits no `src/` | Project Structure, Boundaries |
| C-20, D-21 (Kate's sequence "ends with rc 0") | Fixed: 0 only when servers finish within Kate's 200 ms, else 143; Kate ignores it; no child survives (R2) | D2 Kate lifecycle note, SC 9 |
| D-27 / B-Q4 (Kate's 200 ms vs real server exit times) | Not measured; docs tell the user to run `rass check` once and read per-server `shutdown_ms` (R2) | D2 Kate lifecycle note |
| R9 (hover-merge opt-out) | Section 11 documents both opt-outs | D1 #11 |
| R12 (initialize timeout) | Crash note says a late secondary is dead, a late primary is waited for | D2 Kate crash note |
| D-05 (behaviour-change list) | Section added: none | Behaviour changes |
| C header (Neovim/Eglot cites not checked by C) | No change: those sections keep their `tested=`/`source-reading` labels | Assumptions 3, 7 |
| C §7.2 (A-n6, B-n2, A-m11 rows) | Checked true by review C; no change | — |
