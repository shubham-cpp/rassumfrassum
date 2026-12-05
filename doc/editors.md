# Using rass from your editor

Per-editor configuration, quirks and log advice for `rass`.  The
[README](../README.md) has the quick starts and the editor matrix.
Each section says which editor version it was checked against:
`source-reading` means checked against the editor's source but not
run, `unverified` and `untested` mean neither.

Contents: [Kate](#kate) · [Eglot](#eglot) · [lsp-mode](#lsp-mode) ·
[Neovim](#neovim) · [Helix](#helix) · [Logging](#logging) ·
[Lifecycle and crashes](#lifecycle-and-crashes) ·
[Which server answers what](#which-server-answers-what) ·
[Per-document servers](#per-document-servers) ·
[TOML presets](#toml-presets) · [Troubleshooting](#troubleshooting)

## Kate

Checked against Kate 26.08.3 source (`source-reading`); the manual
pass in Kate itself is still to do.  Kate 27.x changes the settings
format: see [below](#kate-27-format).

<a name=kate-flat-format></a>
### Kate 26.x: flat format

Open *Settings → Configure Kate → LSP Client → User Server Settings*
(the file is `~/.config/kate/lspclient/settings.json`) and add:

<!-- snippet: kate-flat lang=json kind=kate-settings tested=source-reading -->
```json
{
  "servers": {
    "python": {
      "command": ["rass", "python"],
      "path": ["%{ENV:HOME}/.local/bin"],
      "rootIndicationFileNames": ["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", ".git"],
      "url": "https://github.com/joaotavora/rassumfrassum"
    },
    "javascript": {
      "command": ["rass", "tslint"],
      "path": ["%{ENV:HOME}/.local/bin"],
      "rootIndicationFileNames": ["package.json", "tsconfig.json", "jsconfig.json", ".git"],
      "url": "https://github.com/joaotavora/rassumfrassum"
    },
    "vue": {
      "command": ["rass", "vue"],
      "path": ["%{ENV:HOME}/.local/bin"],
      "rootIndicationFileNames": ["package.json", ".git"],
      "url": "https://github.com/joaotavora/rassumfrassum",
      "initializationOptions": null
    }
  }
}
```

The file is strict JSON: no comments, no trailing commas.  Otherwise
Kate shows "Failed to parse server configuration" and uses only its
defaults.
<!-- src: kate v26.08.3 addons/lspclient/lspclientservermanager.cpp:1010-1019 -->

Your entries are merged key by key into Kate's defaults, so the
defaults' `highlightingModeRegex` still applies.  A value that is not
an object replaces the default outright.
<!-- src: kate v26.08.3 apps/lib/json_utils.h:16-33 -->

**Vue.**  Kate's default `vue` entry sends
`{"typescript": {"tsdk": …}, "vue": {"hybridMode": false}}` as
`initializationOptions`.  rass would pass that to every server in the
`vue` preset.  `"initializationOptions": null` replaces it.
<!-- src: kate v26.08.3 addons/lspclient/settings.json:338-350 -->

**One rass for JavaScript and TypeScript.**  Define only `javascript`.
Kate's defaults point `typescript`, `typescriptreact` and
`javascriptreact` at it with `"use": "javascript"`, so all four
share one `rass tslint` per project root.  Each document still goes
out with its own `languageId`.  Vue is a separate rass.
<!-- src: kate v26.08.3 addons/lspclient/settings.json:153,313,317; lspclientservermanager.cpp:688 -->

**Project roots.**  Kate searches upwards from the document for the
first directory holding any of `rootIndicationFileNames`, and falls
back to your home directory when none matches.  It starts one process
per root and settings entry.  The markers above suit most projects;
`"root": "/path/to/project"` pins the root instead.
<!-- src: kate v26.08.3 addons/lspclient/lspclientservermanager.cpp:39-80,712,735,794-798 -->

**Approving the command line.**  Kate runs a server only after you
approve its exact command line: `command[0]` resolved to an absolute
path, then the arguments, joined with spaces.  For the `python` entry
above that is `/home/USER/.local/bin/rass python`.  Kate asks the
first time; the document that triggered the question gets no server
until you reopen it.  Changing any argument, `--log-level` included,
means a new question, so keep knobs out of `command`: use
`RASS_LOG_FILE` (see [Logging](#logging)) and the preset instead.
<!-- src: kate v26.08.3 addons/lspclient/lspclientplugin.cpp:202-215 -->

To approve ahead of time, close Kate (it rewrites `katerc` on exit)
and append to the comma-separated list:

<!-- snippet: kate-approve lang=sh tested=source-reading -->
```sh
key="--file katerc --group lspclient --key AllowedServerCommandLines"
old=$(kreadconfig6 $key)
kwriteconfig6 $key "${old:+$old,}$HOME/.local/bin/rass python"
```
<!-- src: kate v26.08.3 addons/lspclient/lspclientplugin.cpp:47,149,196 -->

**`"path"`.**  Kate looks for `command[0]` on its own `PATH` first and
only then in `"path"` (which may use `%{ENV:HOME}`).  It changes
nothing for the servers rass starts: they see Kate's environment.
<!-- src: kate v26.08.3 addons/lspclient/lspclientservermanager.cpp:880-899 -->

**Settings.**  One entry cannot reuse another's `settings`, so a
large block ends up copied into each language.  Keep Kate's
`settings` small and put per-server options under the `rass` key of
`initializationOptions` (see the README's "Configuring individual
servers").  TOML presets cannot carry settings either.

**Leave `--stream-diagnostics` off.**  Kate drops notifications it
does not know, `$/streamDiagnostics` included.  Worth re-checking
once Kate supports pull diagnostics (expected in 26.12).
<!-- src: kate v26.08.3 addons/lspclient/lspclientserver.cpp:2203 -->

<a name=kate-27-format></a>
### Kate 27.x: `servers` format

`unverified`: from a reading of Kate master, not yet run.  Kate 27
expects each language to hold a `servers` object and warns about the
old format.  Your entry is merged into the defaults, so give rass a
high priority and disable the built-in servers, or Kate may use one of
them while rass starts:

<!-- snippet: kate-27 lang=json kind=kate-settings tested=unverified -->
```json
{
  "servers": {
    "python": {
      "servers": {
        "rass": {"command": ["rass", "python"], "priority": 100},
        "pylsp": {"disabled": true},
        "pyrefly": {"disabled": true},
        "ty": {"disabled": true}
      },
      "rootIndicationFileNames": ["pyproject.toml", "setup.py", ".git"]
    }
  }
}
```

The built-in server ids change between releases: check them in the
default settings of your Kate version.  After upgrading, start Kate
from a terminal once and look for "Found old LSP config format".

<a name=kate-desktop-path></a>
### Servers missing when Kate starts from the desktop

Kate started from the desktop gets the systemd user environment, not
your shell's.  Servers installed by mise, nvm or Mason, and
`#!/usr/bin/env node` scripts, may then be missing.  Compare:

<!-- snippet: kate-path lang=sh tested=untested -->
```sh
systemctl --user show-environment | grep '^PATH='
rass check --client kate --env-from-systemd python /path/to/project/a.py
```

`rass check` runs the preset the way Kate would, with that
environment, and says which server failed and why.  To fix it, add the
directories to `~/.config/environment.d/*.conf` (then log in again),
prepend them in the preset, or start Kate from a shell.

## Eglot

`source-reading`: checked against `eglot.el` on Emacs master, not run
(Emacs is not installed here).

Eglot runs one server per major mode and project, which is the case
rass was written for.  On Emacs master, Python already lists
`("rass" "python")` as its first alternative, so with `rass` on `PATH`
`M-x eglot` picks it.
<!-- src: emacs master lisp/progmodes/eglot.el:255-262 -->
Bind presets explicitly for other modes, or to pass options:

<!-- snippet: eglot-programs lang=elisp tested=source-reading -->
```elisp
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs
               '((python-mode python-ts-mode) . ("rass" "python")))
  (add-to-list 'eglot-server-programs
               '((js-mode js-ts-mode typescript-ts-mode tsx-ts-mode)
                 . ("rass" "tslint")))
  (add-to-list 'eglot-server-programs
               '(vue-mode . ("rass" "vue"))))
```

For a one-off, `C-u M-x eglot` and type `rass python`.

**Per-server options.**  Put them under `:rass` in
`:initializationOptions`.  Each key under `:rass` is a regex matched
against a server's executable name (see the README's "Configuring
individual servers"):

<!-- snippet: eglot-init-options lang=elisp tested=source-reading -->
```elisp
(add-to-list 'eglot-server-programs
             '((python-mode python-ts-mode)
               . ("rass" "--log-level" "info" "python"
                  :initializationOptions
                  (:rass (:ruff (:settings (:lineLength 100)))))))
```
<!-- src: emacs master lisp/progmodes/eglot.el:388 -->

**TypeScript: bind `("rass" "tslint")`.**  Emacs master's default
TypeScript entry offers `("rass ts")`.  Eglot treats that one string
as the program name, so it looks for an executable called `rass ts`,
which never exists.  The binding above avoids it.
<!-- src: emacs master lisp/progmodes/eglot.el:209-210,273 -->

**Streaming diagnostics.**  `--stream-diagnostics` is for Eglot
master, which handles `$/streamDiagnostics`.  Older Eglot ignores it.
<!-- src: emacs master lisp/progmodes/eglot.el:3342-3345 -->

**Logging.**  `*EGLOT events*` already holds the JSON-RPC trace and a
copy of rass's stderr, so use `--log-level info`.  The server's
stderr also goes to a `*NAME stderr*` buffer.
<!-- src: emacs master lisp/progmodes/eglot.el:1815 -->

**Restarts.**  `eglot-autoreconnect` (3 seconds by default) restarts
rass when it exits after running at least that long.
<!-- src: emacs master lisp/progmodes/eglot.el:446 -->

## lsp-mode

`unverified`: written from lsp-mode's source and docs, not run.

lsp-mode is natively multi-server: one main client plus any number of
add-ons, with results merged.  rass is still useful for a preset you
also use from other editors, for presets with logic (`vue`,
`tslint`), and for servers lsp-mode has no client for.

<!-- snippet: lsp-mode lang=elisp tested=unverified -->
```elisp
(with-eval-after-load 'lsp-mode
  (lsp-register-client
   (make-lsp-client
    :new-connection (lsp-stdio-connection
                     (lambda () (list "rass" "--log-level" "info" "python")))
    :activation-fn (lsp-activate-on "python")
    :major-modes '(python-mode python-ts-mode)
    :server-id 'rass-python
    :priority 10
    :add-on? nil
    :initialization-options
    (lambda () '(:rass (:ruff (:settings (:lineLength 100)))))))
  ;; Don't also start rass's servers directly.
  (dolist (c '(ruff pylsp pyright ty-ls))
    (add-to-list 'lsp-disabled-clients c)))
```

lsp-mode's own `ruff` client is an add-on, so it starts next to rass
and duplicates every Ruff diagnostic unless disabled as above.  Check
`*lsp-log*` for the clients lsp-mode chose.

**Logging.**  `*rass-python::stderr*` grows without bound: use
`--log-level info`.  `lsp-log-io` and rass's `event` trace show the
same messages; turn on one, not both.

## Neovim

`unverified` until the headless smoke test runs it; Neovim 0.11+.

<!-- snippet: nvim-full lang=lua tested=unverified -->
```lua
vim.lsp.config('rass-python', {
  cmd = { 'rass', '--log-level', 'warn', 'python' },
  filetypes = { 'python' },
  root_markers = { 'pyproject.toml', 'setup.py', '.git' },
  init_options = { rass = { ruff = { settings = { lineLength = 100 } } } },
  settings = { ruff = { lint = { select = { 'E', 'F' } } } },
})
vim.lsp.enable('rass-python')
```

Neovim writes **every** chunk of a server's stderr to `lsp.log` as
`[ERROR]`, so rass's default `event` level fills it with megabytes of
false alarms.  Use `--log-level warn`.
<!-- src: neovim v0.12.7 runtime/lua/vim/lsp/_transport.lua:34-36 -->

Neovim is natively multi-server; rass's value is the same as for
lsp-mode.  Don't also `vim.lsp.enable('ruff')`: Ruff would run twice.

## Helix

`untested`: from Helix's configuration docs.

<!-- snippet: helix lang=toml tested=untested -->
```toml
# ~/.config/helix/languages.toml
[language-server.rass-python]
command = "rass"
args = ["--log-level", "warn", "python"]
config = { rass = { ruff = { settings = { lineLength = 100 } } } }

[[language]]
name = "python"
language-servers = ["rass-python"]
```

Helix is natively multi-server, with per-feature filters, so rass
matters mainly for presets with logic.  rass's stderr reaches
`helix.log` only with `hx -v`.

## Logging

## Lifecycle and crashes

## Which server answers what

## Per-document servers

## TOML presets

## Troubleshooting
