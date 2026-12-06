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
environment, and says which server failed and why.  To fix it, list
the directories once in the [global `rass.toml`](#global-config),
which every rass run reads, whatever the preset.  Other fixes: add
them to `~/.config/environment.d/*.conf` (then log in again), prepend
them in one preset (`[env] PATH.prepend` in a
[TOML preset](#toml-presets), `path_prepend` in a `.py` one), or start
Kate from a shell.

### Ruff quick fixes

Kate keeps no `data` on the diagnostics it stores, so the diagnostics
it sends back in a `codeAction` request have none.  Ruff offers a
per-diagnostic fix ("Remove unused import", "Disable for this line")
only when that `data` comes back.  Without it, Kate shows only "Fix
all auto-fixable problems" and "Organize imports" for Ruff.
<!-- src: kate v26.08.3 apps/lib/diagnostics/diagnostic_types.h:31-38 (Diagnostic has no data); ruff 0.17.6 server probed with and without data -->

rass restores it.  It remembers the `data` of every diagnostic a
server published and puts it back on the matching diagnostic (same
range, code, message and source) before the `codeAction` request
reaches that server.  Each server gets back only its own `data`.  This
needs rass with response-aggregation: the `kate-improvements` branch
of this repository.  rass 0.3.5 and earlier releases don't have it,
so with them Kate shows only the two actions above.
<!-- src: src/rassumfrassum/frassum.py _restore_diagnostic, DiagIndex; test/ruff-codeaction-kate-shape; git merge-base: 7b29687 (RA-26) not in origin/master -->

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
`:initializationOptions`.  Each key under `:rass` is a regex searched
for in each server's label: its `name`, else its executable's
basename, with `#` and its position added when two servers would
clash (`python`, `python#1`).  See the README's "Configuring
individual servers":

<!-- snippet: eglot-init-options lang=elisp tested=source-reading -->
```elisp
(add-to-list 'eglot-server-programs
             '((python-mode python-ts-mode)
               . ("rass" "--log-level" "info" "python"
                  :initializationOptions
                  (:rass (:ruff (:settings (:lineLength 100)))))))
```
<!-- src: emacs master lisp/progmodes/eglot.el:388 -->

**Workspace configuration.**  `eglot-workspace-configuration` takes a
`:rass` key too.  Right after connecting, Eglot sends the whole plist
as the `settings` of `workspace/didChangeConfiguration`.  rass strips
`:rass` and merges the first entry whose key matches a server on top
of that server's copy.  Below, Ruff gets `ty` plus `lineLength`, and
ty gets only `ty`:

<!-- snippet: eglot-workspace-config lang=elisp tested=source-reading -->
```elisp
;; .dir-locals.el
((python-base-mode
  . ((eglot-workspace-configuration
      . (:ty (:diagnosticMode "workspace")
         :rass (:ruff (:lineLength 100)))))))
```
<!-- src: emacs master lisp/progmodes/eglot.el:1722-1723,3178-3187; src/rassumfrassum/frassum.py _rass_overlay, workspace/didChangeConfiguration -->

A server's `workspace/configuration` request is answered differently.
For each item, Eglot returns the value of the top-level section whose
name equals the item's `section` exactly, and `nil` for an item with
no `section`.  The top-level `:rass` above is never such a value, so
there a per-server entry works only inside a section's own plist.
<!-- src: emacs master lisp/progmodes/eglot.el:3189-3204; src/rassumfrassum/frassum.py on_client_response, workspace/configuration -->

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

Neovim 0.12.7, 2026-12: `test/doc-nvim-smoke` starts this snippet in
headless Neovim and checks one initialized client.  Needs Neovim 0.11+.

<!-- snippet: nvim-full lang=lua tested="Neovim 0.12.7, 2026-12" -->
```lua
vim.lsp.config('rass-python', {
  cmd = { 'rass', '--log-level', 'warn', 'python' },
  cmd_env = { RASS_LOG_FILE = vim.fn.stdpath('log') .. '/rass.log' },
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

`cmd_env` sets `RASS_LOG_FILE` for rass alone, so the `event` trace
goes to `rass.log` next to `lsp.log` while Neovim sees only `warn`.
The file is appended to and never rotated: drop the line when you
no longer need the trace.
<!-- src: neovim v0.12.7 runtime/lua/vim/lsp/client.lua:70,490; src/rassumfrassum/main.py RASS_LOG_FILE; logsetup.py open_log_file -->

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
environment = { RASS_LOG_FILE = "/tmp/rass.log" }
config = { rass = { ruff = { settings = { lineLength = 100 } } } }

[[language]]
name = "python"
language-servers = ["rass-python"]
```

Helix is natively multi-server, with per-feature filters, so rass
matters mainly for presets with logic.  rass's stderr reaches
`helix.log` only with `hx -v`; `environment` sends the `event` trace
to a file instead.

## Logging

rass logs to its stderr, one line per record, each starting with a
level letter and a time (`W[12:00:01.234] WARN: ...`).

| Flag | What it does | Default |
|---|---|---|
| `--log-level LEVEL` | `silent`, `warn`, `info`, `event`, `debug` or `trace`, each adding to the one before.  `warn`: warnings and errors.  `info`: also startup and the servers' stderr.  `event`: also one line per JSON-RPC message.  `debug`: routing decisions.  `trace`: whole messages.  `silent` still prints a fatal error as one line. | `event` |
| `--log-file PATH` | Also append the log to PATH, at `event` or the `--log-level` if that is more verbose.  Warnings and errors are flushed at once, so a session the editor kills still leaves its last error.  Env: `RASS_LOG_FILE`; the flag wins. | off |
| `--server-stderr log\|discard\|inherit` | The servers' stderr: logged at `info` as `[label] line`, dropped, or passed through raw to the editor. | `log` |
| `--quiet-server` | Same as `--server-stderr=discard`. | |
| `--max-log-length N` | Truncate each record to N characters; `0` for no limit. | `4000` |
<!-- src: rass --help; src/rassumfrassum/util.py _log, error() at LOG_WARN -->

Level per editor, for everyday use:

| Editor | `--log-level` | Why |
|---|---|---|
| Kate | `warn` | The "LSP Client" output tab shows every line; errors and warnings already appear at `warn`. |
| Eglot | `info` | `*EGLOT events*` already holds the JSON-RPC trace, so `event` would repeat it. |
| lsp-mode | `info` | `*NAME::stderr*` is unbounded. |
| Neovim | `warn` | Every stderr chunk goes to `lsp.log` as `[ERROR]`. |
| Helix | `warn` | stderr reaches `helix.log` only with `hx -v`. |

To capture a session for a bug report, keep the command line as it
is and set `RASS_LOG_FILE=/path/to/rass.log` in the editor's
environment: the file gets the `event` trace while the editor still
sees only `warn`.  For Kate, which approves exact command lines, this
avoids a new approval (see [Kate 26.x](#kate-26x-flat-format)).

## Lifecycle and crashes

### Kate

Kate stops a server by sending `shutdown` and `exit` back to back,
both without an id and without waiting for a reply, then signals the
process on a schedule that depends on why it stops:

| Why | SIGTERM | SIGKILL |
|---|---|---|
| Restart LSP Server, Restart All LSP Servers, or Kate restarting a server that died | at 400 ms | at 800 ms |
| Kate quits | at 500 ms | at 600 ms |
| Kate destroys the server object any other way | at 200 ms | at 400 ms |
<!-- src: kate v26.08.3 addons/lspclient/lspclientserver.cpp:1722-1736 (shutdown, exit), :1509-1530 (no handler, no id), :1921-1931 + lspclientserver.h:51 (TIMEOUT_SHUTDOWN 200), :1439-1442 (destructor); lspclientservermanager.cpp:295-353 (quit: 500 ms sleep, TERM, 100 ms, KILL), :538-557 (restart: 2x and 4x TIMEOUT_SHUTDOWN), :636 (restart after a crash) -->

rass treats Kate's id-less `shutdown` as the start of shutdown.  It
sends its own `shutdown` request to each server and forwards `exit`
to each one as it answers (or after 2 s).  It sends Kate no reply,
since there is no id to reply to.  It then gives the servers 1 s to
exit before it kills their process groups.  If Kate's SIGTERM comes
first, rass sends `exit` to every server still running, closes their
input, sends SIGTERM and then SIGKILL to their process groups 50 ms
apart, and exits with 143.  Kate ignores the exit code.  Either way
no server outlives the session.
<!-- src: src/rassumfrassum/rassum.py send_shutdown, send_exit, signal_schedule; SHUTDOWN_REPLY_TIMEOUT_S, EXIT_GRACE_S, SIGNAL_GRACE_S; main.py 128 + signal -->

If every server answers `shutdown` and exits before Kate's SIGTERM
(200 ms at the earliest), rass exits 0; otherwise it exits 143.  To
see which case applies to a preset, run it once against a file:

<!-- snippet: shutdown-ms lang=sh tested=untested -->
```sh
rass check --client kate python /path/to/project/a.py
```

The `shutdown N ms` figure on each server line is the time from
`shutdown` to its reply.  Ruff and ty answer in a few milliseconds.
A server above about 200 ms means Kate's sessions end with 143.
<!-- src: src/rassumfrassum/check.py KATE_SHUTDOWN, shutdown_ms -->

### When a server dies

**A secondary server** (any but the first in the preset) can die
without ending the session.  rass counts as a death: the process
exiting (even with code 0), its output closing or breaking the LSP
framing (a bad `Content-Length` header), a failed write to it, and a server that stops reading its
input while more than 16 MiB wait for it.  rass keeps serving with
the other servers.  It clears the dead server's diagnostics, ends its
progress reports, and tells the editor once, as a warning:

```text
[rass] ruff stopped (exit code 2); other servers are unaffected. Restart the language server to bring it back.
```

A request that only the dead server was answering gets the error
`[rass] ruff exited before answering 'textDocument/formatting'`, and
running one of its commands gets `[rass] command '...' belonged to
ruff, which exited`.
The server stays stopped until the editor restarts rass (in Kate,
Restart LSP Server).
<!-- src: src/rassumfrassum/rassum.py on_server_death, signal_death, HUNG_QUEUE_BYTES, cleanup rows 3-12 -->

**At start-up**, `--initialize-timeout-ms` (20 s) counts from the
first server's `initialize` reply.  A secondary that has not answered
by then is dead in the same way.  A primary that has not answered is
waited for, with a warning in the log, until `--request-timeout-ms`
(30 s).  Then the editor gets the error `[rass] no reply from ty`
(the primary's label) in reply to `initialize`.
<!-- src: src/rassumfrassum/rassum.py late_initialize, request_deadline; main.py --initialize-timeout-ms default 20000 -->

**The primary** dying ends the session.  rass shows the editor an
error, `[rass] ty (primary) stopped (signal SIGSEGV); rass is exiting
so the editor can restart it.`, logs a crash report with the end of
the server's stderr, stops the other servers and exits 1.
<!-- src: src/rassumfrassum/rassum.py fatal_death; main.py MultiplexerError → exit 1 -->

Kate then shows "Server terminated unexpectedly ... Restarting" and
starts rass again.  A death less than 60 s after rass started counts
as a failure; at the second failure in a Kate session, Kate shows "NOT
Restarting" and leaves rass stopped.  Eglot restarts rass if it ran for more
than `eglot-autoreconnect` seconds (3 by default).  rass has no flag
of its own for restarts.
<!-- src: kate v26.08.3 addons/lspclient/lspclientservermanager.cpp:604-636 (failcount, 60 s, retry), :870-873 (failcount kept across starts); emacs master lisp/progmodes/eglot.el:446-452, 1900-1907 -->

## Which server answers what

A request goes only to the servers whose `initialize` reply
advertised the matching capability.  "Rank" below is the order of the
servers in the preset; the first one is the primary.

| Request | Goes to | Reply |
|---|---|---|
| hover | every capable server | one markdown block per server in rank order, separated by a rule; identical text appears once, and a single answer passes unchanged |
| signatureHelp, documentHighlight | every capable server | the first non-empty answer by rank |
| selectionRange | every capable server | for each position, the first non-null answer by rank |
| definition, declaration, typeDefinition, implementation | every capable server | all locations, duplicates (same file and range) dropped |
| references | every capable server | all locations, duplicates dropped, always `Location[]` |
| completion | every capable server | one list with every server's items; incomplete if any server's list is |
| codeAction, inlayHint, `workspace/symbol`, pull diagnostics | every capable server | all answers concatenated by rank |
| rename, formatting, rangeFormatting, onTypeFormatting, documentSymbol, semanticTokens, codeLens, documentLink, foldingRange, documentColor, linkedEditingRange, call and type hierarchy, willSaveWaitUntil | the first capable server by rank | that server's answer |
| resolve requests (`completionItem/resolve`, `codeAction/resolve`, ...) | the server that made the item | |
| `workspace/executeCommand` | the server that advertised or last emitted the command; on a clash between advertisements the higher-ranked server keeps it | |
| any other method | the primary | |
<!-- src: src/rassumfrassum/strategy.py METHODS, SINGLE_FAMILIES; merge.py merge_hover, merge_locations, merge_per_pos, merge_completion; frassum.py select_targets -->

Definitions come back as `LocationLink[]` to a client that declares
`linkSupport` for that request, such as Eglot, and as `Location[]` to
one that doesn't, such as Kate.  Completion lists from several servers
are merged into one: rass copies each list's `itemDefaults` into its
items first, so a client never sees one server's defaults applied to
another server's items.
<!-- src: src/rassumfrassum/merge.py link_support, normalise_locations, merge_completion -->

**Timing.**  Once the first server has answered, rass waits up to
3000 ms more for the others (2000 ms for inlay hints), then replies
with what it has.  For hover, signatureHelp, documentHighlight and
selectionRange, once the highest-ranked server has answered with
something, the others get only 150 ms.  If it answered with nothing,
the 3000 ms bound stands, so a slower server can still supply the
only answer.  If no server answers at all, `--request-timeout-ms`
(30 s) ends the wait with an empty reply, or an error for requests
that change things, such as rename.
<!-- src: src/rassumfrassum/strategy.py HOVER_GRACE_MS, GRACE_FAMILIES, MethodSpec.timeout_ms; frassum.py LspLogic.ready; rassum.py _continue_aggregation (the first reply starts the timer), request_deadline -->

**No server can answer.**  When no running server advertises the
capability, rass answers with an empty result (`null`, `[]`, or an
empty completion list), not a "method not found" error.  `rass check`
shows each server's features, so you can see which server, if any,
provides a request.
<!-- src: src/rassumfrassum/rassum.py empty_for; strategy.py empty_for -->

### Routes

A preset can change where a family of requests goes with a
module-level `routes` dict, or a `routes()` function returning one.
Keys are feature families (`hover`, `signature-help`, `definition`,
`references`, `completion`, `code-action`, `rename`, `format`,
`inlay-hints`, `document-symbols`, ...) or raw extension methods with
a `/`, such as `tsserver/request`.  Values are a route word, a server
label, or a list of labels:

| Value | Goes to |
|---|---|
| `primary` | the highest-ranked capable server only |
| `first` | every capable server; the first non-empty answer by rank wins |
| `all` | every capable server, merged as in the table above |
| `none` | nobody: the editor gets an empty answer and the capability is not advertised |
| a label, or a list of labels | the named servers that have the capability, in rank order (not list order), merged as for `all` |
<!-- src: spec/SPEC-response-aggregation.md §2 (route words); src/rassumfrassum/routing.py WORDS, parse_routes; frassum.py LspLogic.select_targets -->

Labels are the ones from the [README](../README.md#configuring-individual-servers):
the entry's `name`, else the executable's basename.  So a plain
`['vscode-eslint-language-server', '--stdio']` entry is
`vscode-eslint-language-server`, not `eslint`; give it a `name` if
you want a short one.  A single-answer family such as `rename` or
`format` takes only the highest-ranked target, and `all` is an error
there.  For `code-action` only, a `kinds` table routes by
code-action kind prefix, with `'*'` for the rest; its values are a
label, a list of labels, `none` or `all`.

<!-- snippet: routes lang=python tested=untested preset=user -->
```python
"""~/.config/rassumfrassum/pyroutes.py"""

def servers():
    return [
        ['pyrefly', 'lsp'],
        ['ruff', 'server'],
        {'cmd': ['codebook-lsp', 'serve'], 'name': 'spell', 'optional': True},
    ]

routes = {
    'format': 'ruff',
    'rename': 'pyrefly',
    'hover': 'primary',
    'inlay-hints': 'none',
    'completion': ['pyrefly', 'spell'],
    'code-action': {
        'kinds': {'source.organizeImports': 'ruff', 'source.fixAll': 'ruff'},
    },
}
```
<!-- src: spec/SPEC-preset-routing.md §1; src/rassumfrassum/preset.py load_preset (routes); routing.py parse_routes, validate_routes -->

`--route FAMILY=TARGET` does the same from the command line, once per
family, and wins over the preset's route for that family.  `TARGET`
is a route word, a label, or comma-separated labels.  Code-action
`kinds` are preset-only.

<!-- snippet: route-cli lang=sh tested=untested preset=user -->
```sh
rass --route hover=pyrefly,ruff --route format=ruff pyroutes
```
<!-- src: src/rassumfrassum/main.py (--route); routing.py parse_cli_routes, build_routes -->

An unknown family, an unknown single label, or `all` on a
single-answer family stops rass with an error.  An unknown label
inside a list is skipped with a warning, so a preset can list a
server it only sometimes starts.  A raw method in a standard LSP
namespace that rass does not know, such as `textDocument/fooBar`, is
routed with a warning; other extension methods, such as
`tsserver/request`, route silently.  Families that the logic class
handles itself cannot be routed: the `vue` preset's `Vue3Logic`
handles `hover` and `signature-help`, so a route for either is an
error.
<!-- src: src/rassumfrassum/routing.py parse_routes, validate_routes, LSP_NAMESPACES; presets/vue.py Vue3Logic.intercepts -->

`hover = 'primary'` is the way to send hover to the primary only.
The older `merge_hover = False` class attribute still works, but a
route word always wins over it.  `rass check` prints a ROUTES section
whenever the preset declares `routes` or you pass `--route`: one
`family: route -> servers` line per family, with `default` where
nothing is configured.
<!-- src: spec/SPEC-response-aggregation.md "Hover-merge opt-out"; src/rassumfrassum/frassum.py LspLogic.merge_hover; check.py route_rows, _route_lines, routes_section_wanted -->

## Per-document servers

By default every server in a preset gets every document.  Three
per-server keys narrow that down:

- `languages`: a list of languageIds.  `"*"` matches any non-empty
  languageId.
- `documents`: a list of LSP document filters, each with at least one
  of `language`, `scheme` and `pattern` (a glob on the file's path;
  only `file:` documents have one).  Every key a filter sets must
  match.  `languages` and `documents` add up.
- `exclude`: document filters, checked last; a match removes the
  document.  With only `exclude`, the server gets everything else.

A server that does not get a document never sees its `didOpen`,
changes or requests.  A request on a document that no server gets is
answered empty, and rass logs, once per languageId, `no server
handles languageId 'X' (uri …)`: that usually means a `languages`
list is missing an id.
<!-- src: spec/SPEC-doc-filters.md §1, §2, Behaviour changes (a); src/rassumfrassum/docfilter.py parse_selector, handles, filter_matches; frassum.py LspLogic._open_set -->

**Which languageId does the editor send?**  Kate sends the name of
the `servers` entry in its LSP settings whose `highlightingModeRegex`
matched the document, so a `.tsx` file is `typescriptreact`, a
`.jsx` file `javascriptreact` and an SCSS file `scss`, not
`typescript`, `javascript` or `css`.  List those ids as well.  Other
editors send their own names; when a selector seems to miss, the
`no server handles` warning names the id that arrived.  For matching
only, rass treats these as the same:

| Sent | Matches |
|---|---|
| `sh`, `bash`, `zsh` | `shellscript` |
| `c-sharp` | `csharp` |
| `js` | `javascript` |
| `jsx`, `js-jsx` | `javascriptreact` |
| `ts` | `typescript` |
| `tsx` | `typescriptreact` |
| `py` | `python` |

A preset adds its own with a module-level `language_aliases` dict,
such as `{'mylang': 'python'}`.  Aliases never change the
`languageId` that servers receive.
<!-- src: ~/.cache/rass-work/kate-26.08.3 addons/lspclient/lspclientservermanager.cpp:359-395 (languageId from the matching servers key), addons/lspclient/settings.json:153,303,317; src/rassumfrassum/docfilter.py LANGUAGE_ALIASES, check_aliases -->

This keeps Tailwind out of `node_modules` and gives the TypeScript
servers only JavaScript and TypeScript:

<!-- snippet: doc-filters lang=python tested=untested preset=user -->
```python
"""~/.config/rassumfrassum/ts-tailwind.py"""

JS_TS = ['javascript', 'javascriptreact', 'typescript', 'typescriptreact']

def servers():
    return [
        {'name': 'vtsls', 'cmd': ['vtsls', '--stdio'], 'languages': JS_TS},
        {'name': 'eslint', 'cmd': ['vscode-eslint-language-server', '--stdio'],
         'languages': JS_TS},
        {'name': 'tailwind', 'cmd': ['tailwindcss-language-server', '--stdio'],
         'languages': [*JS_TS, 'html', 'css', 'scss'],
         'exclude': [{'pattern': '**/node_modules/**'}]},
    ]
```
<!-- src: spec/SPEC-doc-filters.md §7 -->

If Tailwind's `tailwindCSS.includeLanguages` setting maps another id,
list that id in Tailwind's `languages` too.

### Ignoring diagnostics

`diagnostics.ignore` drops a server's diagnostics before the editor
sees them.  Each rule is a dict; every field it sets must match:

| Field | Matches when |
|---|---|
| `code` | the code matches one item: a glob for strings (`"F4*"`), equality for numbers |
| `source` | a regex found in the diagnostic's source (else the server's label) |
| `severity` | the severity is listed: `1`–`4` or `"error"`, `"warning"`, `"information"`, `"hint"` |
| `tags` | any listed tag (`1` unnecessary, `2` deprecated) |
| `message` | a regex found in the message |
| `documents` | the document matches one of these filters |

```python
{'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp'],
 'diagnostics': {'ignore': [{'code': 'unused-import'}]}}
```

An empty rule is refused, and so is a rule without `code` that could
match errors: it must list a `severity` without `"error"`, or rass
exits with `refusing a rule that can hide errors without naming a
code; add severity: ['warning','information','hint']`.

**Caution:** the check only asks for a `code`, not a useful one.
`'code': '*'`, or a list of nothing but wildcards, passes it and
hides errors as well.  Name the real codes.

A logic class can drop more with its `diagnostic_filter(server, uri,
diags)` method, which returns the diagnostics to keep; it runs after
the server's `ignore` rules, and if it raises, rass logs a warning
once per server and keeps the list.  `--no-diagnostic-filters` turns
off both, which is the quick way to see whether a filter is hiding
something.  Dropped diagnostics are gone: they are never published
or restored later.
<!-- src: spec/SPEC-doc-filters.md §6; src/rassumfrassum/docfilter.py parse_rules (safety rail); frassum.py LspLogic.diagnostic_filter, _admit_diagnostics; main.py (--no-diagnostic-filters) -->

You may not need rass for this.  Pyrefly, for example, reads its own
settings from `pyproject.toml`:

<!-- snippet: pyrefly-ignore lang=toml tested=unverified -->
```toml
[tool.pyrefly.errors]
unused-import = "ignore"
```
<!-- src: spec/SPEC-doc-filters.md §7 (research 04 §2.4) -->

## TOML presets

A preset that only lists servers, `PATH` entries, routes and filters
can be a TOML file instead of Python.  `NAME.toml` sits in the same
directories as `NAME.py` (see the
[README](../README.md#user-presets)) and holds the same data as the
Python form:

<!-- snippet: toml-preset lang=toml tested=untested -->
```toml
# ~/.config/rassumfrassum/kate-python.toml
version = 1

[env]
PATH.prepend = ["~/.local/bin"]

[[servers]]
name = "ty"
cmd = ["ty", "server"]
languages = ["python"]

[[servers]]
name = "ruff"
cmd = ["ruff", "server"]
languages = ["python"]
diagnostics.ignore = [{ code = "F401", severity = ["hint"] }]

[routes]
format = "ruff"
hover = "primary"

[routes.code-action]
kinds = { "source.organizeImports" = "ruff", "source.fixAll" = "ruff" }
```
<!-- src: spec/SPEC-toml-presets.md §1, §7; src/rassumfrassum/tomlpreset.py TOP_KEYS, SERVER_KEYS, load_toml_preset; test/toml-equivalence -->

| Key | Python form | Checked by |
|---|---|---|
| `version` | (none; must be `1`) | TOML loader |
| `[[servers]]` with `name`, `cmd`, `env`, `cwd`, `optional` | `servers()` dict entries ([README](../README.md#user-presets)) | server-spec |
| `[env] PATH.prepend` | `path_prepend` | server-spec |
| `logic_class` | `logic_class()`, as a dotted name such as `"rassumfrassum.presets.tslint.TypeScriptLogic"` | server-spec |
| `[routes]`, `[routes.code-action]` | `routes` ([Routes](#routes)) | preset-routing |
| `servers[].languages`, `.documents`, `.exclude`, `.diagnostics.ignore` | same keys ([Per-document servers](#per-document-servers)) | doc-filters |
| `[language_aliases]` | `language_aliases` | doc-filters |

Every server needs a table with `cmd`; there is no plain-list entry
and no `command` alias.  TOML has no null, so `env` can set variables
but not remove one.  `logic_class` must be importable from rass's own
environment, so a class you wrote yourself stays in a `.py` preset.
`--logic-class` on the command line still wins over it.  Any other
key, at any depth, is an error that names the key path and suggests
the closest key, such as `servers[1].comand: unknown key (did you
mean 'cmd'?)`.  Only syntax errors carry a line and column.
<!-- src: spec/SPEC-toml-presets.md §1, §5; src/rassumfrassum/tomlpreset.py unknown_key, _check_server, _syntax_error; main.py (--logic-class precedence) -->

**Expansion.**  In `cmd` items, `cwd`, `env` values and
`PATH.prepend` items only, a leading `~` (the whole string, or before
a `/`) is your home directory, and `${env:NAME}` is the variable
`NAME`, an error if it is unset.  Nothing else is expanded: no other
`${...}` form, no `~` inside `--flag=~/x`, nothing in routes or
filters.
<!-- src: spec/SPEC-toml-presets.md §3; src/rassumfrassum/tomlpreset.py _expand, _expand_all -->

**Finding the file.**  `rass NAME` and `rass check NAME` look in each
config directory in turn for `NAME.toml` and `NAME.py`; the first
directory with either wins, and a user file beats a bundled preset of
the same name.  Both in the same directory is an error:
`ambiguous preset 'NAME': both .toml and .py in DIR; trash one`.  A
name ending in `.toml` or `.py`, or containing a `/`, is a file path,
such as `rass ./x.toml`.
<!-- src: spec/SPEC-toml-presets.md §4; src/rassumfrassum/preset.py looks_like_path, _find_preset; test/toml-discovery -->

TOML presets need Python 3.11 or later (for `tomllib`).  On 3.10,
rass stops with `FILE: TOML presets need Python >= 3.11 (running
3.10.N); use a .py preset`, and `.py` presets work as before.
<!-- src: spec/SPEC-toml-presets.md §6; src/rassumfrassum/tomlpreset.py _parse; test/toml-py310 -->

<a name=global-config></a>
## Global config: `rass.toml`

`rass.toml` sets `PATH` for every rass run: user presets, bundled
presets such as `rass python`, and `--` servers such as
`rass -- pyrefly lsp`.  Use it for directories that no preset should
have to repeat, such as Mason's:

<!-- snippet: global-config lang=toml tested=untested -->
```toml
# ~/.config/rassumfrassum/rass.toml
version = 1

[env]
PATH.prepend = ["~/.local/share/nvim/mason/bin"]
PATH.append = []
```
<!-- src: spec/SPEC-global-config.md §1, §2; src/rassumfrassum/globalconfig.py TOP_KEYS, PATH_KEYS, _check; test/global-config-launch -->

| Key | Meaning |
|---|---|
| `version` | must be `1` |
| `[env] PATH.prepend` | put these at the head of `PATH`, first entry first; an entry already on `PATH` stays where it is |
| `[env] PATH.append` | add these at the end of `PATH` unless already on it, for directories that must not shadow system tools (a Mason `ruff` ahead of your own, say) |

`~` and `${env:NAME}` expand in both lists as in
[TOML presets](#toml-presets).  Any other key is an error that names
it, such as `env.PATH.prepnd: unknown key (did you mean 'prepend'?)`.
`rass.toml` is not a preset: it holds no servers, and `rass rass`
finds no preset.

**Finding the file.**  rass reads `rass.toml` from the first config
directory that has one (`$XDG_CONFIG_HOME/rassumfrassum`,
`~/.config/rassumfrassum`, `~/.rassumfrassum`), and only that one.
`RASS_CONFIG=FILE` reads FILE instead (an error if it does not
exist), and `RASS_CONFIG=` (empty) reads none.  `--no-config`, on
`rass` and on `rass check`, reads none and wins over `RASS_CONFIG`.
<!-- src: spec/SPEC-global-config.md §1; src/rassumfrassum/globalconfig.py find_config, ENV_VAR; main.py, check.py --no-config; test/global-config-errors -->

**Order.**  rass starts from its inherited environment, applies the
global `PATH.prepend` and then `PATH.append`, and then loads the
preset, whose own `PATH.prepend` (or `path_prepend`) goes in front.
With global prepend `[A]`, append `[C]` and preset prepend `[B]`, PATH
is `B:A:...:C`.
<!-- src: spec/SPEC-global-config.md §3; src/rassumfrassum/main.py (apply_global_config before load_preset); test/global-config-launch -->

**Errors.**  A syntax error, unknown key, wrong type or
`version = 2` stops rass before any server starts, with one line
naming the file and key path, as for a broken preset.  On Python 3.10,
which has no `tomllib`, rass warns `FILE ignored: TOML needs Python
3.11+` and runs without the file.
<!-- src: spec/SPEC-global-config.md §4; src/rassumfrassum/globalconfig.py load_global_config; main.py; test/global-config-errors -->

**Checking it.**  `rass check` prints `config: FILE` (or `config:
none`, `config: disabled`) and `PATH added by config: ...` in its
header; its JSON has `env.config`, `env.path_before_config` and
`env.path_added_by_config`.  A bad file is a `GLOBAL_CONFIG_ERROR`
finding, a file ignored on 3.10 a `GLOBAL_CONFIG_IGNORED` warning.
With `--env-from-systemd` (or `--path`), the file is still found from
the environment you ran `rass check` in, and its entries are added to
the systemd PATH, which is what Kate started from the desktop sees.
<!-- src: spec/SPEC-global-config.md §5; src/rassumfrassum/check.py run, _header_lines; checkschema.py FINDING_CODES; test/check-global-config -->

## Troubleshooting

Start with `rass check`.  It runs a preset the way an editor would,
opens the files you give it, and then reports per server: whether it
started, its version, its `initialize` and `shutdown` times, the
features it provides, its diagnostics and a hover sample.  A
FINDINGS list at the end names what went wrong.

<!-- snippet: check lang=sh tested=untested -->
```sh
rass check --client kate python /path/to/project/a.py
rass check --verbose --position 2:5 python /path/to/project/a.py
rass check --json python /path/to/project/a.py > report.json
```

- `--client kate` behaves like Kate 26.08.3: its capabilities, its
  id-less `shutdown`, its answers to server requests.
- `--settings FILE` answers `workspace/configuration` from Kate's
  `lspclient/settings.json` (or from a plain JSON object), through
  rass's `rass` key as in real use.
- `--env-from-systemd` uses the desktop session's environment (see
  [Servers missing when Kate starts from the desktop](#kate-desktop-path)).
- `--verbose` shows rass's log and the servers' stderr as they come.
- `--position L:C` (1-based) moves the hover sample.
- `--settings-key LANG` picks which `servers.LANG.settings` block of
  the `--settings` file to use; the default is the languageId of the
  first file.
- `--path PATHSTR` replaces `PATH` before the preset is loaded, to
  try an editor's narrower `PATH` without the systemd environment.
- `--timeout-ms N` bounds `initialize` (default 20000) and
  `--settle-ms N` how long check collects after opening the files
  (default 3000); raise it for a server that is slow to publish
  diagnostics.
- With servers given after `--` instead of a preset, list the files
  to open with `--files FILE ...` before the first `--`.

It exits 0 with no error finding, 1 with one (a missing binary, a
crash, an `initialize` timeout or error, a failed request), and 2 on
a usage error such as an unknown preset.
<!-- src: src/rassumfrassum/check.py (rass check --help; Report.exit_code; PRESET_NOT_FOUND) -->

If `rass check` is clean and the editor still misbehaves, read rass's
log.  Set `RASS_LOG_FILE` in the editor's environment, reproduce the
problem, and look for the `W` and `E` lines first.  The
[Logging](#logging) section has the flags and the level to use per
editor.

In Kate, if Ruff offers only "Fix all auto-fixable problems" and
"Organize imports", see [Ruff quick fixes](#ruff-quick-fixes).
