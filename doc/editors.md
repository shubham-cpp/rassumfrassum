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

## lsp-mode

## Neovim

## Helix

## Logging

## Lifecycle and crashes

## Which server answers what

## Per-document servers

## TOML presets

## Troubleshooting
