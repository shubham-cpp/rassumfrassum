# Research 06: Editor integration, logging, and declarative TOML presets

Status: research only. Nothing under `src/` or `test/` was changed.
Repo state: branch `kate-improvements`, HEAD `e503f74` ("Clean up vue preset"), version 0.3.5, `requires-python >=3.10`, no runtime dependencies.
Date of research: 2026-12-04.

Experiments ran in `/tmp/rass06-exp`. Upstream editor sources were downloaded to `/tmp/rass06-kate` (Kate master, `v26.08.3` = the installed `kate-26.08.3-1.fc45`, and `v26.11.90`) and `/tmp/rass06-emacs` (eglot.el master, jsonrpc.el, lsp-mode.el, and lsp-mode clients). Neovim 0.12.7 runtime files are from the local install.

Abbreviations: `rass/` = `src/rassumfrassum/`. "F*n*" labels are findings, collected in [Findings index](#findings-index).

---

## 0. Summary of findings that drive the design

| # | Finding | Evidence | Impact |
|---|---|---|---|
| F1 | `--quiet-server` deadlocks a chatty child. The stderr reader task is created only `if not opts.quiet_server` (`rass/rassum.py:712`), so nothing reads the pipe. Once a child writes more than about 64 KiB to stderr, it blocks. | Experiment: a server that writes 300 KB to stderr in `initialize` never answers ("TIMEOUT (no initialize response in 6s)"). It works without the flag. | Bug. Any "discard stderr" mode must still drain the pipe. |
| F2 | At `--log-level warn` (the user's Kate setting), child crashes and missing binaries print nothing. "Server died unexpectedly" (`rassum.py:588`), "Fatal error" (`rassum.py:716-719`), and child stderr (`rassum.py:88-102`) all log at INFO, because `log = info` (`util.py:70`). | `rass --log-level warn -- does-not-exist-lsp` exits 1 with 0 bytes on stderr. At info it prints `Fatal error: [Errno 2] No such file or directory`. A crashing child's panic line is lost at warn. | Kate only reports "Server terminated unexpectedly". The user can't tell why. |
| F3 | A `print()` in a Python preset goes to protocol stdout. | Preset with `print("hello from preset")`: client stdout ends with `...,"result": null}hello from preset\n`. It's block-buffered, so it appears at exit, but any flush mid-session would corrupt framing. | Presets need stdout protection, and TOML presets avoid the problem entirely. |
| F4 | The `rass` key is removed from `initializationOptions` and `workspace/configuration` answers (`frassum.py:398-414`, `751-768`), but `workspace/didChangeConfiguration` is forwarded verbatim (`frassum.py:328`, `forward_all`). | Code reading. | Every child receives the whole `rass` overlay tree in `settings`. Kate sends `didChangeConfiguration` on every start (see 1.1), so this happens in the user's setup on every start. |
| F5 | The preset's logic class is converted to a dotted string (`main.py:151-155`) and re-imported (`rassum.py:141-152`). File presets are registered as `sys.modules["_preset_module"]` (`preset.py:80`). | Code reading. This is why `~/.config/rassumfrassum/_mason.py` has to publish `HoverAll_<base>` into `globals()`. | It's fragile, and loading two presets would make them collide. Pass the class object directly. |
| F6 | `'--logic-class' not in rass_args` (`main.py:151`) doesn't match `--logic-class=Foo`. | Code reading. | Minor bug. With the `=` form, the preset's class silently wins over the user's flag. |
| F7 | `--stream-diagnostics` is `BooleanOptionalAction, default=False`, but its help text (`main.py:104-109`) and the README (around 328-335) say "(default: enabled)". | Code reading. | Docs mismatch. |
| F8 | Kate master (expected in 27.04) moves to a per-language `"servers": {...}` sub-object (`lspclientservermanager.cpp:731-734`, commits 04a8c0c3/da0c84d0/06471a68/bd0138b2 on 2026-10-28, `fallbackCommands` 5a33b0f8 on 2026-11-19). It isn't in v26.11.90. Kate merges the user's settings.json recursively over its built-in defaults (`apps/lib/json_utils.h` `json::merge`). | Source reading. I inferred the result and didn't run it. | Once the defaults use `servers`, an old flat user entry `{"command": [...rass...]}` merges next to the default `servers` object, which probably takes precedence. The rass command could then be ignored silently. Docs must show both formats. |
| F9 | Kate's built-in `vue` entry includes `initializationOptions: {typescript:{tsdk:"./node_modules/typescript/lib"}, vue:{hybridMode:false}}`. That merges into the user's `vue` entry, and `rass` passes it to every child. | Kate default `settings.json` at 26.08.3. | `hybridMode:false` is wrong for Vue 3 hybrid mode (Vue3Logic). Override it with `"initializationOptions": null` or with an explicit object. |
| F10 | The Eglot master `eglot-server-programs` JS/TS entry contains the alternative `("rass ts")`, a single string, and refers to a preset that no longer exists. `ts.py` was renamed to `tslint.py` in b8662d2. | `eglot.el` around line 257. | The alternative never works. Report it upstream to Emacs, and consider adding an alias preset `ts` → `tslint` in rass. |
| F11 | The README still links `ts-preset`, and mentions `presets.py` and `test.py`, which don't exist. | README. | Docs cleanup. |
| F12 | `load_preset` treats a name as a path only if it contains `'/'` (`preset.py:49`). | Code reading. | `C:\foo\bar.py` on Windows is looked up as a preset *name*. |
| F13 | `server.name` starts as the basename (`rassum.py:105-125`) and is replaced by `serverInfo.name` after `initialize` (`frassum.py:578`). Diagnostics `source` and `rass`-key regexes use the current name. | Code reading. | TOML presets need a stable `id` that's separate from the reported name. |
| F14 | How each editor treats rass's stderr differs a lot. Neovim writes *every* stderr chunk to `lsp.log` at ERROR level (`runtime/lua/vim/lsp/_transport.lua:34-36`; the default log level is WARN, `log.lua:39`). lsp-mode's `*NAME::stderr*` buffer has no size limit. Eglot copies stderr into the events buffer. Kate shows it in the LSP Client Output tab as `Log`. | Source reading. Default `event` level: 300 KB of child stderr produced 378,760 bytes / 3,007 lines of rass stderr. | The default verbosity is harmful for Neovim, lsp-mode, and Eglot users. A file log is needed. |
| F15 | When one child dies, rass dies (`RuntimeError` → `gather` → `sys.exit(1)`, `rassum.py:588`, `716-719`). | Code reading and the crash experiment. | Editor restart policy applies to the whole bundle (Kate: at most 2 quick failures, then it stops restarting). This overlaps with item #5. |
| F16 | On POSIX, `asyncio.create_subprocess_exec(..., env=E)` looks up the program in `E["PATH"]`. On Windows, `CreateProcess` searches the *parent's* PATH. | Experiment: `zzrasstool` is found only through the env PATH on Linux. CPython docs for Windows. | The TOML `env.PATH` must resolve commands with `shutil.which(cmd, path=E["PATH"])` before spawning. |

---

## (a) Editor integration

### a.0 What every editor does with the things rass cares about

| Concern | Kate 26.08 / master | Eglot (Emacs 30+/master) | lsp-mode | Neovim 0.11+ | Helix |
|---|---|---|---|---|---|
| Server spawn and cwd | `QProcess`, cwd = detected root (`lspclientserver.cpp:1906` @26.08.3) | `make-process`, cwd = project root (`default-directory` of the project) | `default-directory` unless `lsp-use-workspace-root-for-server-default-directory` (`lsp-mode.el:8061`) | `cmd_cwd` or `root_dir` (`client.lua:489`) | workspace root |
| Command approval | **Yes.** The exact joined command line must appear in `AllowedServerCommandLines` in `katerc`. Otherwise Kate shows an async prompt and refuses this time (`lspclientplugin.cpp:47-48, 202`) | no | no | no | no |
| `initializationOptions` | `"initializationOptions"` key, passed verbatim (master `lspclientservermanager.cpp:1027`; 26.08.3 `:957`) | contact form `(PROG ARGS... :initializationOptions PLIST)` (`eglot.el:388`) | `:initialization-options` (value or function) in `make-lsp-client` | `init_options` | `config` in `[language-server.X]` |
| `workspace/configuration` | walks the dotted `section` through `"settings"`. An empty section returns the whole settings (master `:1459`; 26.08.3 `:1346`) | answers only **exact top-level section** matches. A nil section returns nil (`eglot.el:3195-3211`) | section → `lsp-configuration-section` from `lsp-register-custom-settings`. No section returns everything (`lsp-mode.el:7248-7275`) | `lookup_section`. Nil or `''` returns all settings (`handlers.lua:218-249`) | `config` subtree lookup |
| `didChangeConfiguration` on start | yes, with `"settings"` (master around `:610`; 26.08.3 `:587`) | yes, via `eglot-connect-hook` → `eglot-signal-didChangeConfiguration` sends the whole plist (`eglot.el:1722`, `3178`) | sent when configuration changes / for `:synchronize-sections` | yes, if settings are non-empty (`client.lua:602`) | yes |
| Child-server stderr | read line by line and shown as a `Log` message in the Output tab (`lspclientserver.cpp:1675`). Visibility depends on the "Show Messages" and log-level UI | separate hidden buffer `*NAME stderr*` (`eglot.el:1814`), also copied to `*EGLOT events*` with a `[stderr] ` prefix (`jsonrpc.el:1232-1257`) | `*NAME::stderr*` buffer, unbounded (`lsp-mode.el:8085-8130`) | **every chunk → `lsp.log` at ERROR** (`_transport.lua:34-36`) | `helix.log` (with `-v`) |
| `window/logMessage` | shown as `[Error]/[Warn]/[Info]` Log (`lspclientpluginview.cpp:460-476`) | events buffer and `*Messages*` for important ones | `*lsp-log*` | `lsp.log` / `vim.notify` depending on level | log/status |
| `window/showMessage` | shown in the Output pane, which pops up depending on settings (`:2063`) | echo area | echo area | `vim.notify` | status line |
| `$/progress` | supported. Token key = server pointer + token (`:2112-2152`) | supported | supported | supported | supported |
| Crash restart | restart unless it died <60 s after start twice (failcount ≥ 2 → "NOT Restarting") (master `:631-660`; 26.08.3 `:616/630`) | `eglot-autoreconnect` 3 s (`eglot.el:446`) | `lsp-restart 'interactive` asks "Server %s exited (check corresponding stderr buffer...)" (`lsp-mode.el:266`, `8287`) | none (the user re-runs `:lsp restart`) | none by default |
| Natively multi-server? | master: several entries per language with priority, but only the *first running* one is used per document (see a.1.3) | **no**: one server per major mode/project. This is rass's original use case | **yes**: one main client (highest `:priority`) plus every `:add-on? t` client. Results are merged (`lsp-mode.el:1513`, `9200-9229`) | **yes**: any number of clients attach | **yes**: `language-servers = [...]` with feature filters |

Takeaways:

1. **The `rass` overlay key works in every editor for `initializationOptions`.** It works for `workspace/configuration` only where the child asks for a section the editor can resolve. rass rewrites the *answer*, not the question, so this is fine. F4 must be fixed because Kate, Eglot, and Neovim all send `didChangeConfiguration` with the full settings on start.
2. **rass's own stderr is user-visible noise in Neovim and lsp-mode.** The recommended `--log-level` should depend on the editor (a.6), and a log file should be used for detail.
3. **Crash restarts work only in Kate and Eglot.** Because rass dies when any child dies (F15), one flaky child, such as a Tailwind server that crashes in non-Tailwind projects, takes hover and diagnostics down with it, and Kate gives up after 2 quick crashes. That belongs to item #5, but the docs must mention it.

### a.1 Kate

#### a.1.1 Kate ≤ 26.12 (old flat format, the user's current Kate 26.08.3)

Recommended `~/.config/kate/lspclient/settings.json` entries. Paths are the user's. Use **absolute paths** so that the `AllowedServerCommandLines` string is stable.

```jsonc
{
  "servers": {
    "python": {
      "command": ["/home/USER/.local/bin/rass", "kate-python"],
      "rootIndicationFileNames": ["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", ".git"],
      "url": "https://github.com/joaotavora/rassumfrassum",
      "highlightingModeRegex": "^Python$"
    },

    // JS/TS: one entry. typescript, typescriptreact, javascriptreact already
    // have "use": "javascript" in Kate's defaults, so all four share ONE
    // rass process per root.
    "javascript": {
      "command": ["/home/USER/.local/bin/rass", "kate-ts"],
      "rootIndicationFileNames": ["package.json", "tsconfig.json", "jsconfig.json", ".git"],
      "highlightingModeRegex": "^JavaScript.*$",
      "settings": {
        "vtsls":       { "tsserver": { "globalPlugins": [] } },
        "typescript":  { "inlayHints": { "parameterNames": { "enabled": "literals" } } },
        "javascript":  { "inlayHints": { "parameterNames": { "enabled": "literals" } } },
        "tailwindCSS": { "validate": true }
      }
    },

    "vue": {
      "command": ["/home/USER/.local/bin/rass", "kate-vue"],
      "rootIndicationFileNames": ["package.json", ".git"],
      "highlightingModeRegex": "^Vue.*$",
      // F9: stop Kate's default {vue:{hybridMode:false}, typescript:{tsdk:...}}
      // from being merged in. null replaces the whole default object.
      "initializationOptions": null
    },

    "css":  { "command": ["/home/USER/.local/bin/rass", "kate-css"],  "highlightingModeRegex": "^(CSS|SCSS|Sass|LESS)$" },
    "html": { "command": ["/home/USER/.local/bin/rass", "kate-html"], "highlightingModeRegex": "^HTML$" }
  }
}
```

Notes:

* **There's no settings inheritance between entries.** `"use"` aliases the whole server entry (master `:706-723`, with cycle detection), not only `settings`. The user's large `settings` block is currently copied into javascript, vue, css, and html. Two fixes: (i) move server-specific settings into the rass preset (`[[servers]].settings` in the TOML design, c.3), so Kate's `settings` becomes tiny or empty; (ii) a per-project `.kateproject` `"lspclient"` key can override per project. There is no way to make one entry's `settings` reuse another's.
* **Logging flags and AllowedServerCommandLines.** Kate approves the *exact* string `cmdline.join(" ")` (`lspclientplugin.cpp:202`). It stores this in `~/.config/katerc` under `[lspclient] AllowedServerCommandLines=` as a comma-separated list. Any change to the args (for example `--log-level warn` → `info`) triggers a new prompt, and the first open of a file after the change gets *no* server. Recommendations:
  * Keep the command as `rass <preset>` and put knobs in the preset (`[options] log_level = "warn"`, c.3) or in env vars (`RASS_LOG_LEVEL`, b.2).
  * Approve through Kate's own prompt. Don't edit `katerc` while Kate is running, because Kate rewrites the file on exit.
* **Root detection.** The root is the first directory, searching upward, that contains any `rootIndicationFileNames` (or `rootIndicationFilePatterns`). A literal `"root"` overrides it. If nothing matches, Kate falls back to the home directory. Kate starts **one process per (root, language entry)**. With `"use"`, all aliased languages share one entry, so one rass per JS/TS root.
* **languageId.** Kate sends the settings.json key as the `didOpen` `languageId` (master around `:402`). Kate's defaults alias `typescript`, `typescriptreact`, and `javascriptreact` to `javascript` with `"use"`, so the key sent is still the *document's* language key (`typescriptreact`, etc.). Any rass `languages` filter (#4) must accept Kate's keys, and they mostly match LSP's standard IDs.
* **`%{ENV:HOME}` expansion in `settings`** exists only from Kate 26.12 (`expandSettings`, master `:100-125`, ec67afe4 2026-10-19; present in v26.11.90, absent in 26.08.3). On 26.08 the Mason path in `tsserver.globalPlugins` has to be written literally. That's another reason to move it into the preset.
* **Messages.** rass's stderr lines appear in the "LSP Client" Output tab as `Log`. Kate doesn't display unknown server→client notifications such as `$/streamDiagnostics` (it logs a warning and drops them, `lspclientserver.cpp:2197-2204` @26.08.3), so leave `--stream-diagnostics` off for Kate (that's the current default, F7).

#### a.1.2 Kate ≥ 27.x (new `servers` sub-object format, Kate master)

Master expects `"<lang>": { "servers": { "<serverId>": { command, priority, disabled, fallbackCommands, ... } } }`. It warns "Found old LSP config format ... please migrate" for flat entries (`:731-734`) and "Found old LSP command format" for string commands (`:874`). Because of `json::merge`, a user entry gets merged *into* the default entry. The safe pattern is to add a rass server with a high priority **and** disable the built-in ones:

```jsonc
{
  "servers": {
    "python": {
      "servers": {
        "rass":    { "command": ["/home/USER/.local/bin/rass", "kate-python"], "priority": 100 },
        "pylsp":   { "disabled": true },
        "pyrefly": { "disabled": true },
        "ty":      { "disabled": true }
      },
      "rootIndicationFileNames": ["pyproject.toml", "setup.py", ".git"]
    }
  }
}
```

The default server IDs for each language in master's `settings.json` must be checked on each Kate release. The disable list above uses master's python defaults (`pylsp`, `pyrefly`, `ty`). Master sorts candidates by `-priority`, then by name, skips `disabled` ones, and returns a server for a document only once it is `Running`. While rass is starting, master may therefore try a lower-priority server as well. Disabling the built-ins avoids that.

Doc requirement: show **both** formats, labeled by Kate version, and tell users to run Kate from a terminal once after an upgrade to see the migration warning.

#### a.1.3 What rass could do for Kate specifically

* **Send `window/showMessage` (type Error) for fatal problems** that happen before or around `initialize`: missing binary, preset load error, TOML validation error. LSP allows `showMessage` before the initialize response. Kate shows it in the Output pane instead of only "Server terminated unexpectedly". On a fatal error, rass should read the client's `initialize` request (it's already waiting for it), answer it with an error response *or* send `showMessage` and then exit non-zero. **This is the single highest-value Kate UX fix** (it addresses F2).
* **Crash restart.** Kate restarts the whole rass process, and gives up after 2 failures within 60 s. Until #5 isolates children, document that a crashing child disables the bundle.
* **No dependency on stderr level.** Kate shows stderr, but buried in the Output pane. `--log-level warn` is reasonable for daily use *only once* F2 is fixed (crash and missing-binary messages raised to WARN/ERROR).

### a.2 Eglot

Eglot is the original target. The README already documents `C-u M-x eglot RET rass python RET`. Recommended snippets:

```elisp
;; 1. Basic: bind rass presets to modes (prepended so they win over defaults).
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs
               '((python-mode python-ts-mode) . ("rass" "python")))
  (add-to-list 'eglot-server-programs
               '((js-mode js-ts-mode typescript-ts-mode tsx-ts-mode)
                 . ("rass" "tslint")))
  (add-to-list 'eglot-server-programs
               '(vue-mode . ("rass" "vue"))))

;; 2. Per-server initializationOptions through the `rass' key. Keys are regexes
;;    matched against each child's name (see F13: basename before initialize,
;;    serverInfo.name after).
(add-to-list 'eglot-server-programs
             '((python-mode python-ts-mode)
               . ("rass" "--log-level" "warn" "python"
                  :initializationOptions
                  (:rass (:ruff (:settings (:lineLength 100))
                          :ty   (:diagnosticMode "workspace"))))))

;; 3. Workspace configuration (.dir-locals.el), answered per *top-level
;;    section* only (eglot.el:3195-3211). The `rass' key is rewritten by rass
;;    for workspace/configuration answers, and should be stripped from
;;    didChangeConfiguration (F4).
((python-base-mode
  . ((eglot-workspace-configuration
      . (:ruff (:lint (:select ["E" "F" "I"]))
         :rass (:ty (:ty (:diagnosticMode "workspace"))))))))
```

Eglot notes:

* **Eglot already logs everything.** `*EGLOT events*` keeps the full JSON-RPC trace (default `:size 2000000`, `eglot.el:481`) and copies rass's stderr into it with a `[stderr]` prefix. rass's default `event` level duplicates every message. **Recommend `--log-level info` or `warn` for Eglot**, and `--log-file auto` (b.1) for per-child detail.
* `eglot-autoreconnect` (3 s) restarts rass after a crash, which hides F15 better than Kate does.
* `$/streamDiagnostics` has a handler in eglot master (`eglot.el:3342`), so `--stream-diagnostics` is useful *only* for Eglot master. Document that.
* **Upstream issue (F10).** eglot.el master's JS/TS entry has the alternative `("rass ts")`. It's one string, so the executable is literally named "rass ts", and the `ts` preset is gone anyway. Report this to Emacs (`M-x report-emacs-bug`) separately, and add a `ts` alias preset to rass so older eglot versions keep working. Per the brief, don't file anything upstream from this research.

### a.3 lsp-mode

lsp-mode is natively multi-server: the highest-`:priority` main client plus every `:add-on? t` client. It merges hover and completion results itself (`lsp--merge-results`, `lsp-mode.el:1513`) and fans requests out to every capable workspace (`lsp--send-request-async`, `:3733`). **So rass's value in lsp-mode is narrower:**

* the same preset across editors (one `kate-python.toml` also used from Emacs);
* presets with *logic*, for example `TypeScriptLogic` enriching the eslint `workspace/configuration`, or `Vue3Logic` brokering `tsserver/request` (lsp-volar already does this natively, so it isn't needed with lsp-mode for Vue);
* servers that have no lsp-mode client package;
* rass's data stash and diagnostic merging, if those turn out to be faster or better than lsp-mode's.

Snippet:

```elisp
(with-eval-after-load 'lsp-mode
  (lsp-register-client
   (make-lsp-client
    :new-connection (lsp-stdio-connection
                     (lambda () (list "rass" "--log-level" "info" "kate-python")))
    :activation-fn (lsp-activate-on "python")
    :major-modes '(python-mode python-ts-mode)
    :server-id 'rass-python
    :priority 10                    ; beat pylsp (-1), pyright, etc.
    :add-on? nil
    :initialization-options
    (lambda () '(:rass (:ruff (:settings (:lineLength 100)))))
    ;; Answer workspace/configuration for these sections from lsp-mode
    ;; custom settings (lsp-register-custom-settings).
    :synchronize-sections '("ruff" "ty")))

  ;; Stop lsp-mode from ALSO starting the same children directly.
  ;; Check `*lsp-log*' for "Found the following clients" to see what's active.
  (dolist (c '(ruff pylsp pyright ty-ls))
    (add-to-list 'lsp-disabled-clients c)))
```

Gotchas:

* lsp-mode's ruff client is `:add-on? t` with server-id `ruff`, priority -2. It starts *alongside* rass unless disabled, and then you get duplicate diagnostics.
* `*rass-python::stderr*` is unbounded. Use `--log-level info` or lower.
* lsp-mode never restarts automatically (`lsp-restart 'interactive` prompts).
* `lsp-log-io` (`lsp-mode.el:111`) duplicates rass's `event` trace. Use one or the other.

### a.4 Neovim (0.11+ `vim.lsp.config`)

```lua
vim.lsp.config('rass-python', {
  cmd = { 'rass', '--log-level', 'warn', 'python' },   -- F14: keep stderr quiet
  filetypes = { 'python' },
  root_markers = { 'pyproject.toml', 'setup.py', '.git' },
  init_options = { rass = { ruff = { settings = { lineLength = 100 } } } },
  settings = { ruff = { lint = { select = { 'E', 'F' } } } },
  cmd_env = { RASS_LOG_FILE = 'auto' },  -- if b.2 env vars land
})
vim.lsp.enable('rass-python')
```

* **Every rass stderr chunk is written to `lsp.log` as `[ERROR]`** (`_transport.lua:34-36`). The default `event` level grows `lsp.log` by megabytes per session and makes it look as if something is wrong. Recommend `--log-level warn` in all Neovim docs, and file logging for detail.
* Neovim is natively multi-server. As with lsp-mode, rass is useful for presets, logic, and cross-editor consistency. Don't also `vim.lsp.enable('ruff')`.

### a.5 Helix (brief; config schema from Helix docs, not tested here)

```toml
# ~/.config/helix/languages.toml
[language-server.rass-python]
command = "rass"
args = ["--log-level", "warn", "kate-python"]
environment = { RASS_LOG_FILE = "auto" }
config = { rass = { ruff = { settings = { lineLength = 100 } } } }

[[language]]
name = "python"
language-servers = ["rass-python"]
```

Helix is natively multi-server with per-feature `only-features`/`except-features`, so rass matters mainly for logic presets. Helix stderr goes to `helix.log` only with `-v`.

### a.6 Recommended log level per editor (until the defaults change)

| Editor | `--log-level` | Why |
|---|---|---|
| Kate | `warn` (after the F2 fix), else `info` | Output tab is buried; full traces are noisy |
| Eglot | `info` | events buffer already has the JSON-RPC trace |
| lsp-mode | `info` | unbounded stderr buffer; `lsp-log-io` exists |
| Neovim | `warn` | every stderr chunk becomes `[ERROR]` in `lsp.log` |
| Helix | `warn` | only visible with `-v` anyway |
| Debugging | `event` + `--log-file auto` | full trace to a file, not into the editor |

### a.7 Is `rass print-config --editor X` worth it?

* **A subcommand conflicts** with the positional preset name (`rass print-config` would be read as the preset "print-config"). Use flags instead: `rass --print-editor-config kate python`.
* A generator needs metadata rass doesn't have today: languages/filetypes, root markers, Kate `highlightingModeRegex`. Those arrive with #4 (`languages`) and could come from the TOML (`[editor]` table, c.3).
* Kate's format changes between 26.x and 27.x (F8), so the generator would need a version switch. Most of the value is in the *docs* table above.
* **V1: `rass --check <preset>`.** It loads and validates the preset, resolves every command against the effective PATH, prints the resolved command lines and env, and exits. Users run it in a terminal after editing a preset, and it explains failures Kate would otherwise hide. **Defer** `--print-editor-config` until #4 provides language metadata. Generating the exact Kate `AllowedServerCommandLines` string would be a nice small extra.

---

## (b) Logging design

### b.0 Current state

* `util.py:41-47`: `_log` prints `"{prefix}[HH:MM:SS.mmm] {msg}"` to `sys.stderr`. Levels: silent 0, warn 1, info 2, event 3, debug 4, trace 5. Default `event` (`main.py:117-123`). `log = info` (`util.py:70`).
* `rassum.py:75` `log_message`: at `event`, the full JSON of every message on every leg (client↔rass, rass↔each child), truncated to `--max-log-length 4000` *characters* (`util.py:35`). Truncation produces invalid JSON.
* Child stderr is copied line by line at INFO with a `[name]` prefix (`rassum.py:88-102`), or not read at all with `--quiet-server` (F1).
* No file logging, no rotation, no per-session naming.
* stdout is the protocol channel. On Unix the asyncio writer writes to fd 1 (`stdio.py:91`); on Windows, `sys.stdout.buffer.write` (`stdio.py:75-76`). Nothing stops presets or libraries from writing to it (F3).

### b.1 `--log-file`

```
--log-file PATH|auto|-      default: none (stderr only). '-' = explicit none.
--log-file-level LEVEL      default: event (file); --log-level still governs stderr
--log-file-max-bytes N      per-file cap, default 20 MiB; on reaching it: rotate once (.1), then continue
--log-retain N              keep newest N session files per preset (default 20) and ≤ 200 MiB total
```

* **`auto` location:** `$XDG_STATE_HOME/rassumfrassum/logs/` (default `~/.local/state/rassumfrassum/logs/`). On macOS, `~/Library/Logs/rassumfrassum/`. On Windows, `%LOCALAPPDATA%\rassumfrassum\logs\`.
* **File name:** `<preset>-<root-basename>-<YYYYmmdd-HHMMSS>-<pid>.log`, for example `kate-vue-myapp-20261204-101530-48211.log`. The root is unknown at spawn (it comes from `initialize.rootUri` / `workspaceFolders`), so open the file lazily, or open it as `<preset>-<pid>` and rename it after `initialize`. Rename is atomic on POSIX; on Windows, open it with the final name after initialize and buffer earlier lines in memory.
* A `latest` symlink per preset (POSIX only) makes `tail -f ~/.local/state/rassumfrassum/logs/kate-vue.latest.log` work.
* **Pruning** happens at startup, before the new file is created, and is best effort: ignore errors and never prune files that don't match the pattern.
* **Split verbosity.** Stderr stays at `--log-level` (it goes to the editor). The file gets `--log-file-level`. The intended setup is `--log-level warn --log-file auto`: quiet editor, full file.
* **Env equivalents** (they avoid Kate re-approval, a.1.1): `RASS_LOG_LEVEL`, `RASS_LOG_FILE`, `RASS_LOG_FILE_LEVEL`. Precedence: CLI > env > TOML `[options]` > built-in defaults.
* Write to the file through a background thread or a non-blocking queue. A slow disk must never stall the message loop, and stderr writes already block today.

### b.2 Structured trace (JSONL)

`--trace-file PATH|auto` (separate from the human log, because it has a different consumer):

```json
{"ts":"2026-12-04T10:15:30.123Z","dir":"in","peer":"client","kind":"request","method":"textDocument/hover","id":17,"msg":{...}}
{"ts":"...","dir":"out","peer":"ruff","kind":"request","method":"textDocument/hover","id":5,"client_id":17,"msg":{...}}
{"ts":"...","dir":"stderr","peer":"ty","line":"panicked at ..."}
```

* `peer` is the stable server **id** (F13), not the mutable `serverInfo.name`.
* `client_id` links a child request to the client request it serves, which makes aggregation debuggable.
* **Compatibility modes** with `--trace-format`:
  * `rass` (above, default);
  * `jsonrpc`: one raw JSON-RPC message per line, *client↔rass leg only*. This is what `lsp-devtools record --to-file` writes and what its `inspect` TUI reads (https://lsp-devtools.readthedocs.io/en/latest/lsp-devtools/guide/record-command.html);
  * `inspector`: `{"type":"send-request|recv-response|send-notification|...","message":{...},"timestamp":<ms>}`, the format of the Microsoft LSP Inspector (https://github.com/microsoft/language-server-protocol-inspector). Emit one file per leg, `…-client.inspector.json` and `…-<id>.inspector.json`, because the Inspector assumes one client/server pair.
* Don't integrate with the lsp-devtools *agent* (TCP localhost:8765) in V1.

### b.3 Redaction and truncation (structural, keeps JSON valid)

Today `_truncate` slices the serialized string. Replace it with a structural walk applied *before* serializing:

| Path | Default in stderr/log | Default in trace file | `--trace-full` |
|---|---|---|---|
| `textDocument/didOpen` `params.textDocument.text` | `"<1234 chars>"` | `"<1234 chars sha1:abcd>"` | full |
| `didChange` `contentChanges[*].text` | elided | elided with length | full |
| `semanticTokens` `result.data` | `"<N ints>"` | same | full |
| any string > 2 KB | head…tail | head…tail | full |
| any array > 200 items | first 20 + `"<+N more>"` | same | full |
| `initialize` `params.initializationOptions`, `settings` | **kept**, except values under keys matching `/token|secret|password|apikey|auth/i` → `"<redacted>"` | same | full (still redacts secrets unless `--trace-secrets`) |

The default is privacy-preserving. Log files end up in bug reports, so they should contain no source code by default.

### b.4 Child stderr

`--server-stderr=log|file|discard|inherit` (default `log`). This replaces `--quiet-server`, which becomes an alias for `discard`.

* `log`: the current behavior, but at a new level. Child stderr goes to the log at INFO, and **also** into a per-child ring buffer (last 200 lines / 64 KB).
* `file`: `…/logs/<session>-<id>.stderr` per child, which keeps rass's own log readable.
* `discard`: **still reads and drops** (fixes F1). This must be tested with a child that writes more than 64 KiB.
* `inherit`: pass rass's stderr fd to the child (`stderr=None`). It costs nothing, but the lines get no prefix.
* **On child exit (any mode):** log at **WARN**: `server 'ty' (ty server) exited with code 101 after 3.2s; last stderr lines:` followed by the ring buffer. Also send `window/showMessage` (Error) to the client with a one-line summary. This fixes F2 together with b.5.

### b.5 Level fixes

* `log()` call sites that are really errors become `warn()`: usage errors (`main.py:158-172`), "Fatal error", "Server died unexpectedly", preset load failures, initialize timeouts, and `--drop-tardy` drops (it's useful to know when results were dropped).
* Add an `error` alias that maps to WARN, so there are no new numeric levels.
* **Don't change the default level in V1.** The maintainer uses event-level stderr for development, and the README documents it. Offer per-editor recommendations (a.6), and *suggest* (open question) that the default becomes `info` once `--log-file` exists.

### b.6 Protecting stdout (F3)

At startup, **before loading presets**:

```python
proto_fd = os.dup(1)              # private protocol channel
os.dup2(2, 1)                     # fd 1 now points at stderr
sys.stdout = sys.stderr           # Python-level prints go to stderr too
# create the asyncio writer on proto_fd (Unix) / os.fdopen(proto_fd,'wb') (Windows)
```

This also catches C extensions and subprocesses that the preset runs (for example `npm root -g` in `vue.py`) that inherit fd 1. On Windows, `os.dup`/`os.dup2` work on CRT fds, and `msvcrt.setmode(proto_fd, os.O_BINARY)` is needed. The CI matrix already includes windows-latest, so this has coverage.

---

## (c) Declarative TOML presets

### c.0 Why

The user's presets today (`~/.config/rassumfrassum/kate-*.py`) are about 80% boilerplate: `sys.path.insert` to import `_mason`, PATH mutation through `os.environ`, a class factory (`hover_to_all`) that has to publish into `globals()` to survive the dotted re-import (F5), and copy-pasted server lists. Issue #48 (nix wrapper prepends Python's bin dir to PATH, nixpkgs#170887 effectively wontfix) and the Mason PATH dance both need a declarative `env`. Issues #34 and #18 (per-server config) need per-server `initializationOptions`/`settings` that don't go through the editor. #3 (routes) and #4 (language/diagnostic filters) need a home that isn't Python.

### c.1 TOML parsing on Python 3.10

* `tomllib` is stdlib from 3.11. Python 3.10 reached EOL in October 2026, but `pyproject.toml` still says `>=3.10`, and CI tests 3.10 and 3.14 on 3 OSes. `publish.yml` uses 3.10.
* Options:
  1. **`try: import tomllib except ImportError: import tomli as tomllib`**, with `tomli; python_version<'3.11'` as a conditional dependency. That adds a dependency only on 3.10.
  2. The same fallback without declaring the dependency. On 3.10, a TOML preset fails with "TOML presets need Python ≥ 3.11 or `pip install tomli`". Zero deps kept.
  3. Bump `requires-python` to `>=3.11` (3.10 is EOL). This is the cleanest option, but the maintainer decides.
  4. Also accept a `.json` preset with the same schema, which works everywhere.
* **Recommendation:** option 2 now, and propose option 3 to the maintainer. Option 4 costs almost nothing (the same validator) and helps generated presets, but don't advertise it.

### c.2 Discovery and precedence

Search order for `rass NAME` (extends today's `preset.py:37-54`):

1. If NAME looks like a path (contains `/`, or `os.sep`, or ends with `.py`/`.toml`/`.json` — fixes F12), load that file.
2. For each config dir in order (`$XDG_CONFIG_HOME/rassumfrassum`, `~/.config/rassumfrassum`, `~/.rassumfrassum`; `_get_config_dirs`):
   `NAME.toml`, then `NAME.py`. **If both exist in the same dir → error** ("ambiguous preset 'kate-vue': both kate-vue.toml and kate-vue.py in …"). Silently preferring one would confuse users.
3. Bundled `rassumfrassum/presets/NAME.py` (and later bundled `.toml`).
4. Names starting with `_` (for example `_mason.toml`) are **mixins**. They can be `extends`ed but not used directly as `rass _mason`, which gives an error that explains this.

`extends` resolution starts **after** the current file's position in the search order when the name is the same. That lets a user's `vue.toml` do `extends = "vue"` and get the bundled `vue.py`. `extends = "bundled:vue"` forces the bundled one. Detect cycles and report the chain.

### c.3 Schema (v1)

```toml
#:schema https://…/rassumfrassum/preset.schema.json   # optional: taplo completion in editors
version = 1                         # required; unknown versions → error
description = "Python: pyrefly + ruff (Mason binaries)"

# Inherit servers, logic, options, and env from Python or TOML presets.
# A string or a list; applied left to right, then this file.
extends = ["_mason"]                # mixin; or "python", "bundled:vue", "./other.toml"

# How [[servers]] combine with the extended preset's servers:
#   "append"  (default): base servers, then these
#   "replace": only these (base env/options/logic still inherited)
servers_mode = "append"

# Python escape hatch: "module:Class" or "file.py:Class" (relative to this file).
# The class OBJECT is passed to rass (no dotted re-import, fixes F5).
logic_class = "rassumfrassum.presets.vue:Vue3Logic"

[options]                           # same names as CLI flags; CLI > env > here > defaults
log_level = "warn"
log_file = "auto"
initialize_timeout_ms = 20000
stream_diagnostics = false
drop_tardy = false
server_stderr = "log"

[env]                               # process-wide; applied BEFORE evaluating Python bases
set   = { NODE_OPTIONS = "--max-old-space-size=4096" }
unset = ["PYTHONPATH"]
PATH  = { prepend = ["~/.local/share/nvim/mason/bin"], append = [], remove = [] }
strip_rass_python_bin = false       # #48: drop sys.prefix/bin from PATH for children

[vars]                              # named values usable as ${name}; resolved once at load time
# resolver tables: exactly one of find_up / first_existing / which / env / value
tsdk = { first_existing = [
  "${find_up:node_modules/typescript/lib}",
  "~/.local/share/nvim/mason/packages/vtsls/node_modules/@vtsls/language-server/node_modules/typescript/lib",
], required = true }

[[servers]]
id = "pyrefly"                      # stable label: logs, rass-key matching, routes, diagnostics source
command = ["pyrefly", "lsp"]        # argv; arg 0 resolved with shutil.which against the effective PATH
optional = false                    # true: skip with a WARN if command is not found
env = { RUST_LOG = "warn" }         # per-child additions on top of [env]
cwd = "${root}"                     # optional; default = rass cwd (what the editor set)
replaces = ""                       # id of a base server to swap in place (keeps position)
initialization_options = { }        # merged UNDER the editor's rass-key overlay for this id
settings = { }                      # defaults for workspace/configuration answers (editor wins)
diagnostics_source = "pyrefly"      # override for the diagnostic `source`; default = serverInfo.name
languages = ["python"]              # #4: only send documents of these languageIds
timeouts = { request_ms = 3000 }    # per-server override of aggregation timeout

[routes]                            # #3: per-method routing; replaces hover_to_all()
"textDocument/hover"         = { to = "all-capable", merge = "concat" }
"textDocument/signatureHelp" = { to = "all-capable" }
"textDocument/formatting"    = { to = "ruff" }

[editor]                            # optional; input for a future --print-editor-config
languages = ["python"]
root_markers = ["pyproject.toml", "setup.py", ".git"]
```

Semantics:

* **Interpolation** happens in strings in `command`, `env`, `cwd`, `vars`, `initialization_options`, and `settings`: `~` at the start of a string, `${env:NAME}`, `${preset_dir}`, `${cwd}`, `${root}` (only in values used after `initialize`), `${var_name}`, `${find_up:REL}` (search upward from cwd). Write `$${…}` for a literal. No other expansion and no shell.
* **Merging with `extends`:** `env.PATH.prepend` lists concatenate (child first). `env.set` and `options` are dict-merged with the child winning. `[[servers]]` follows `servers_mode`/`replaces`. `routes` are merged per method. `logic_class` from the child replaces the base's. `initialization_options` and `settings` use `util.dmerge` (child wins scalars, lists concatenate). Document that lists *concatenate*, because users will expect replacement.
* **Evaluation order:** (1) parse and validate every TOML in the chain; (2) apply the merged `[env]` to `os.environ`; (3) evaluate Python bases (`servers()`/`logic_class()`), so things like `vue.py`'s `_vue_server_info()` see the Mason PATH; (4) resolve `[vars]`; (5) build the server list; (6) resolve argv[0] with `shutil.which(cmd, path=effective_PATH)` (F16, needed on Windows).
* **How the `rass` key and TOML combine:** TOML `initialization_options` for server `id` work exactly like a client `initializationOptions.rass.<id>` overlay, and the client wins (`dmerge(client_overlay, toml)`). Regex keys in the client's `rass` object are matched against **both** `id` and the current name.
* **Interop with Python bases:** a Python base's servers get auto ids from basename and index (as today: `basename`, `basename#1`). `replaces`/`routes` can refer to them.
* **`logic_class` gets server ids.** `LspLogic` gets a `servers_by_id` mapping, so logics like `Vue3Logic` can look up `"vue"`/`"ts"` by role instead of `servers[0]`/`servers[1]` (cross-cutting #3).

### c.4 Validation

* Hand-written validator (zero deps), roughly 200 lines. Every error carries a path and a suggestion:
  `kate-vue.toml: servers[1].comand: unknown key (did you mean 'command'?)` (difflib `get_close_matches`).
  `kate-vue.toml: vars.tsdk: none of first_existing paths exist: …`
  `kate-python.toml: servers[0].command: 'pyrefly' not found on PATH (PATH=…/mason/bin:/usr/bin:…)`
* Type checks: `command` is a non-empty list of strings (a single string is rejected with "use a list"), and `id`s are unique and match `[A-Za-z0-9_.-]+`.
* On failure: exit code 2, the message on stderr at WARN, **and** `window/showMessage` to the client if a client is connected (a.1.3).
* `rass --check NAME` runs the same validation plus PATH resolution, and prints the effective config (a.7).
* Publish a JSON Schema (`preset.schema.json`) generated from the same spec table, so taplo/even-better-toml give completion in editors, Kate included through its TOML LSP support.

### c.5 The user's presets, rewritten

`~/.config/rassumfrassum/_mason.toml` (mixin):

```toml
version = 1
description = "Use binaries installed by Neovim's Mason"

[env]
PATH = { prepend = ["~/.local/share/nvim/mason/bin"] }

[vars]
mason = { value = "~/.local/share/nvim/mason" }
mason_tsdk = { value = "${mason}/packages/vtsls/node_modules/@vtsls/language-server/node_modules/typescript/lib" }
```

`~/.config/rassumfrassum/kate-python.toml`:

```toml
version = 1
extends = "_mason"
description = "pyrefly + ruff"

[options]
log_level = "warn"
log_file = "auto"

[[servers]]
id = "pyrefly"
command = ["pyrefly", "lsp"]

[[servers]]
id = "ruff"
command = ["ruff", "server"]
settings = { ruff = { lineLength = 100 } }  # was in Kate settings.json
```

`~/.config/rassumfrassum/kate-ts.toml` (replaces `hover_to_all(tslint.TypeScriptLogic)`):

```toml
version = 1
extends = "_mason"
logic_class = "rassumfrassum.presets.tslint:TypeScriptLogic"   # eslint config enrichment

[[servers]]
id = "vtsls"
command = ["vtsls", "--stdio"]
settings.vtsls.tsserver.globalPlugins = [
  { name = "@vue/typescript-plugin",
    location = "${mason}/packages/vue-language-server/node_modules/@vue/language-server",
    languages = ["vue"], configNamespace = "typescript" },
]

[[servers]]
id = "eslint"
command = ["vscode-eslint-language-server", "--stdio"]

[[servers]]
id = "tailwind"
command = ["tailwindcss-language-server", "--stdio"]
optional = true

[routes]
"textDocument/hover"         = { to = "all-capable" }
"textDocument/signatureHelp" = { to = "all-capable" }
```

`~/.config/rassumfrassum/kate-vue.toml`:

```toml
version = 1
extends = "_mason"
description = "Vue 3 hybrid: vue_ls + vtsls (tsserver plugin) + tailwind"
logic_class = "rassumfrassum.presets.vue:Vue3Logic"
servers_mode = "replace"        # don't take bundled vue.py's typescript-language-server

[vars]
tsdk = { first_existing = ["${find_up:node_modules/typescript/lib}", "${mason_tsdk}"], required = true }

[[servers]]
id = "vue"                      # Vue3Logic role: vue server
command = ["vue-language-server", "--stdio", "--tsdk=${tsdk}"]

[[servers]]
id = "ts"                       # Vue3Logic role: tsserver host
command = ["vtsls", "--stdio"]
settings.vtsls.tsserver.globalPlugins = [
  { name = "@vue/typescript-plugin",
    location = "${mason}/packages/vue-language-server/node_modules/@vue/language-server",
    languages = ["vue"], configNamespace = "typescript", enableForWorkspaceTypeScriptVersions = true },
]

[[servers]]
id = "tailwind"
command = ["tailwindcss-language-server", "--stdio"]
optional = true
```

Both Vue examples depend on `Vue3Logic` looking servers up by id (c.3). Until that lands, ordering is load-bearing (`servers[0]` = vue, `servers[1]` = ts), and the validator should enforce it when `logic_class` is `Vue3Logic`. `kate-css.toml`/`kate-html.toml` follow the same pattern as kate-ts, without the logic class.

With these presets, the Kate settings.json entries shrink to `command` plus root markers (a.1.1), and the Mason paths are no longer duplicated in four `settings` blocks.

---

## Cross-cutting with items #3, #4, #5

* **#3 routes.** `[routes]` in TOML is the declarative front end for #3, and the TOML loader should compile it into the same routing table #3 introduces. `hover_to_all()` in `_mason.py` is the motivating user case. Routes refer to server **ids** (F13). `Vue3Logic` already hard-codes routes for hover/signatureHelp, so define precedence: logic-class overrides beat TOML routes, or the reverse. Proposal: TOML routes win, because the user is more specific than the preset author, and the logic class can declare "non-overridable" routes (such as `tsserver/request` brokering).
* **#4 languages/diagnostic filters.** `languages` per server must use the languageIds editors actually send: Kate sends the settings.json key (`typescriptreact`, `vue`, `css`, `scss`), while Eglot and Neovim send their own IDs (e.g. Eglot's `:language-id`). In Kate one rass gets many languages through `"use"`. The `[editor] languages` list in the TOML feeds a future generator. Diagnostic filters (for example dropping tailwind "unknown at rule" on non-Tailwind files) need `id`, not name.
* **#5 lifecycle/robustness** (assumed scope: missing binaries, crashing children, restarts). `optional = true` in TOML is the declarative form of "skip if missing". The crash ring buffer and showMessage (b.4) are #5's reporting. Until #5 isolates children, any child crash kills rass, and editor policies differ (Kate gives up after 2 quick failures, Eglot reconnects after 3 s, lsp-mode prompts, Neovim/Helix do nothing). The **`$/progress` token** namespace is per *connection* from the client's view, so two children that use the same token (e.g. both `"1"`) would collide in Kate, Eglot, and Neovim. If rass doesn't already rewrite tokens, #5/#3 should prefix them by id.

---

## Edge cases

1. **Kate rewrites `katerc` on exit.** Manual edits to `AllowedServerCommandLines` while Kate is running are lost. Entries are comma-separated, so commas in paths must be escaped, which Kate's own writer handles.
2. **Command-line drift.** Changing `--log-level` in Kate triggers a new approval prompt, and the first file opened after the change has no LSP. Use env/TOML options instead.
3. **Kate falls back to the home directory as root** when no marker matches. rass then runs with cwd `~`, so a `find_up` from `~` must not walk to `/` and pick up something unrelated. Stop `find_up` at `$HOME` and at filesystem boundaries.
4. **`initializationOptions: null` in Kate.** It's needed to cancel the default vue options (F9), but rass must treat a `null`/missing `initializationOptions` as `{}` before applying the overlay. Check `frassum.py:751-768`.
5. **Log file name before `initialize`.** The root is unknown, so use the rename-after-initialize approach (b.1). If initialize never arrives, keep the pid name.
6. **Several rass processes** (one per root and language in Kate) log at the same time. The pid in the file name keeps them unique, and pruning must not delete a file another live process is writing (skip files modified in the last N minutes).
7. **Windows.** fd dup for stdout (b.6), backslash paths (F12), `%LOCALAPPDATA%` log dir, PATH lookup through `shutil.which(path=…)` (F16), `PATHEXT` for `.cmd` shims (npm-installed servers like `vtsls.cmd`). `create_subprocess_exec` won't run `.cmd` files without `shell=True` or `cmd /c`, so the resolved path needs to be checked.
8. **TOML `[env]` and Python bases that read the environment at import time.** `vue.py` calls `which`/`npm root -g` when `servers()` is called, not at import, so ordering (c.3 step 2 before 3) works. Mixins should still not depend on import-time env.
9. **Eglot's nil-section `workspace/configuration`** returns nil, so a child that asks without a section gets nothing, and the rass overlay can't add to nil. rass should overlay onto `{}` when the client returns null *and* there is a rass/TOML value for that server.
10. **`settings` from TOML vs client.** If the client answers `workspace/configuration` with a value, the client wins over TOML defaults (dmerge order). If the client sends `didChangeConfiguration` with `settings: null` (Kate with empty settings), rass should forward TOML-merged settings or nothing. Never forward `null` over TOML defaults.
11. **Multiple presets in one process** (future: auto-select by language). This is blocked by `_preset_module` (F5).
12. **Huge child stderr bursts** (tsserver traces). The ring buffer bounds memory, and file mode needs the size cap.

## Risks and gotchas

* **The Kate 27 format change (F8)** is the biggest user-facing risk. When the user's Kate updates, rass entries may be ignored silently. Mitigation: docs, and a test with a Kate master build before 27.04 ships. **Confirm by experiment.** I inferred this from merge semantics and didn't run it.
* **The TOML DSL could grow into a programming language** (`vars` resolvers, conditionals). Keep resolvers fixed and few, and leave real logic to `logic_class`.
* **Dependency policy.** rass has zero runtime deps. `tomli` on 3.10 breaks that unless option 2 or 3 is chosen (c.1).
* **Default log level.** Changing the `event` default would affect the maintainer's workflow and existing bug-report instructions. Keep it, and recommend per editor.
* **Redaction defaults** hide data maintainers want in bug reports. Provide `--trace-full` and say so in the issue template.
* **Changing the stdout fd** (b.6) interacts with the Windows writer path (`stdio.py:75-76`). That code is the most likely to regress on the windows-latest CI job.
* **Stripping the `rass` key from `didChangeConfiguration`** (F4) changes behavior for any server that, by accident, reads `settings.rass`. That's unlikely.
* **Upstream politics.** The Eglot entry (F10) belongs to Emacs, and the fix there is separate from rass.

## Test plan

Unit tests (new `test/unit/`, or whatever pytest-free harness the repo prefers; today the tests are `run.sh` scenarios using `yoyo.py`):

1. TOML loader: minimal preset; unknown key → path-qualified error with a suggestion; `version` missing or wrong; `command` as a string → error; duplicate `id`.
2. `extends`: user `vue.toml` extends the bundled `vue`; mixin chain; cycle → error with the chain; `servers_mode` append/replace; `replaces`.
3. `[env]`: PATH prepend/append/remove and `~` expansion; `strip_rass_python_bin`; env applied before a Python base's `servers()` (use a fake base that records `os.environ['PATH']`).
4. `[vars]`: `first_existing` with temp dirs, `find_up` stops at `$HOME`, `required` failure message.
5. Python 3.10 without tomllib/tomli → clear error. Simulate it by forcing `ImportError` through `sys.modules` patching, not by needing a 3.10 interpreter.
6. Same-dir `.toml` + `.py` → ambiguity error; `_mixin` used directly → error.
7. Path detection: `C:\x\y.toml` treated as a path (F12).

Scenario tests (`test/<name>/run.sh`):

8. **quiet-server-noisy** (F1): a server that writes more than 256 KB to stderr in `initialize`, run with `--quiet-server` / `--server-stderr=discard`, must answer.
9. **crash-at-warn** (F2): child exits 101 after printing a panic line; with `--log-level warn` rass stderr contains the exit code and the panic line; the client receives `window/showMessage` type 1.
10. **missing-binary-at-warn**: `rass --log-level warn -- nope-lsp` prints an error and sends `showMessage`.
11. **preset-print** (F3): a preset that prints at import and in `servers()`; client stdout must parse as clean LSP framing.
12. **didchangeconfig-rass-key** (F4): the client sends `didChangeConfiguration` with `settings.rass.*`; the fake server asserts that `rass` is absent and the overlay is applied.
13. **log-file**: `XDG_STATE_HOME=$(mktemp -d)`, `--log-file auto`; the file exists with the expected name after initialize; pruning keeps N files; the size cap rotates.
14. **trace-jsonl**: every line parses as JSON; `--trace-format jsonrpc` lines are valid JSON-RPC; didOpen text is elided by default.
15. **logic-class-equals** (F6): `--logic-class=X` overrides the preset class.
16. **toml-routes**: hover goes to all capable servers via `[routes]`, giving the same result as the existing hover-all test.
17. A TOML test skips with exit 77 when tomllib/tomli is missing, matching the existing `python-preset` convention.

Manual smoke tests (documented checklist): Kate 26.08 old format with an approval prompt; Kate master new format with defaults disabled; Eglot with `:initializationOptions (:rass …)`; lsp-mode with `lsp-disabled-clients`; Neovim `lsp.log` stays small at `warn`.

## V1 scope vs deferred

**V1**

* Fixes: F1 (drain stderr on discard), F2 (levels + crash ring buffer + `showMessage`), F3 (stdout fd protection), F4 (strip `rass` from didChangeConfiguration), F5 (pass the class object; unique module names), F6, F7, F11, F12.
* `--log-file PATH|auto` + `--log-file-level` + size cap + retention; `RASS_LOG_LEVEL`/`RASS_LOG_FILE` env vars.
* `--server-stderr=log|file|discard|inherit` (`--quiet-server` becomes an alias).
* TOML presets: `version`, `description`, `extends` (+ mixins), `servers_mode`, `[options]`, `[env]` (incl. PATH ops, #48 strip), `[[servers]]` with `id`, `command`, `env`, `optional`, `replaces`, `initialization_options`, `settings`; `logic_class` as an object; validation with suggestions; `rass --check`.
* `tomllib`, or a clear error on 3.10 (option 2).
* Docs: an editor matrix (a.0), Kate old and new formats, Eglot, lsp-mode, Neovim, Helix snippets, per-editor log levels. A `ts` alias preset for older eglot.

**Deferred**

* `[vars]` resolvers beyond `value`/`env` (`find_up`, `first_existing`). The Vue preset needs them, so consider them for V1.1.
* `[routes]` (lands with #3), `languages`/diagnostic filters (with #4), `timeouts` per server, `cwd` per server.
* `--trace-file` with `inspector`/`jsonrpc` formats and structural redaction. Structural truncation for the normal log could be in V1.
* `--print-editor-config`, JSON Schema publication, `.json` presets, bundled TOML presets.
* Changing the default log level.

## Open questions

1. Will the maintainer accept `requires-python >=3.11` (3.10 is EOL), or a conditional `tomli` dependency? Or should TOML stay unavailable on 3.10?
2. Is `--log-file auto` acceptable as the *recommended* setup in docs, and should the default stderr level become `info` once it exists?
3. Should TOML `[routes]` override routes the logic class hard-codes (Vue3Logic hover/signatureHelp), or the reverse?
4. Should the stable `id` replace `serverInfo.name` as the diagnostic `source`? That's better for filtering, but users see "ruff" vs "Ruff" changes.
5. Does `$/progress` token prefixing already happen? (Not verified in this research; check `frassum.py` before #5.)
6. Kate 27 new format: confirm F8 with a master build. Does a flat user entry really get ignored, or does Kate still honor a top-level `command`?
7. Is a bundled `ts` → `tslint` alias acceptable to keep the eglot.el entry working, or should eglot be asked to change its entry?
8. Should `optional = true` servers log at WARN when missing every start, or only once per root?
9. Should rass ship a JSON Schema and register it in SchemaStore, or is that too much for a small project?

---

## Findings index

F1 quiet-server deadlock · F2 errors invisible at warn · F3 preset print corrupts stdout · F4 `rass` key not stripped from didChangeConfiguration · F5 logic class re-import / `_preset_module` · F6 `--logic-class=` form · F7 stream-diagnostics default docs · F8 Kate 27 servers sub-object · F9 Kate default vue initializationOptions leak · F10 eglot `("rass ts")` dead entry · F11 README stale refs · F12 Windows preset paths · F13 server name mutates · F14 per-editor stderr handling · F15 one child crash kills rass · F16 Windows PATH lookup for env PATH.

## Sources

* rass: `src/rassumfrassum/{main,preset,rassum,frassum,util,stdio}.py`, `presets/{python,tyruff,basedruff,tsbiome,tslint,vue,vuetail}.py`, `README.md`, `.github/workflows/{test,publish}.yml`.
* Kate: https://invent.kde.org/utilities/kate/-/tree/master/addons/lspclient and tag `v26.08.3`: `lspclientservermanager.cpp`, `lspclientserver.cpp`, `lspclientplugin.cpp`, `lspclientpluginview.cpp`, `settings.json`; `apps/lib/json_utils.h`.
* Eglot / jsonrpc: https://github.com/emacs-mirror/emacs/blob/master/lisp/progmodes/eglot.el, `lisp/jsonrpc.el`.
* lsp-mode: https://github.com/emacs-lsp/lsp-mode/blob/master/lsp-mode.el, `clients/lsp-{ruff,pylsp,volar,tailwindcss,eslint}.el`.
* Neovim 0.12.7: `runtime/lua/vim/lsp/{_transport,log,handlers,client}.lua`.
* lsp-devtools record: https://lsp-devtools.readthedocs.io/en/latest/lsp-devtools/guide/record-command.html
* LSP Inspector: https://github.com/microsoft/language-server-protocol-inspector
* Upstream issues: joaotavora/rassumfrassum #48, #34, #18 (also read #5, #11, #20, #24, #39); NixOS/nixpkgs#170887.
* Experiments: `/tmp/rass06-exp/{srv,cli,cli2,crash,noisy_preset}.py`, `bin/zzrasstool`.
