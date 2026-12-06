[![Tests](https://github.com/joaotavora/rassumfrassum/actions/workflows/test.yml/badge.svg)][build-status]
[![PyPI version](https://img.shields.io/pypi/v/rassumfrassum)](https://pypi.org/project/rassumfrassum/)

# rassumfrassum

Connect an LSP client to multiple LSP servers. 

The `rass` program, the main entry point, behaves like an LSP stdio
server, so clients think they are talking to single LSP server, even
though they are secretly talking to many.  Behind the scenes more
stdio [LSP][lsp] server subprocesses are spawned.  Zero dependencies
beyond Python standard library (3.10+).

![demo](./doc/demo.gif)

## Setup

Install the `rass` tool and some language servers, say, Python's
[ty][ty] and [ruff][ruff]:

```bash
pip install rassumfrassum ty ruff
```

Now teach your LSP client to call `rass`.  The quick starts below
cover the common case; [doc/editors.md](doc/editors.md) has full
configurations for [Kate](doc/editors.md#kate),
[Eglot](doc/editors.md#eglot), [lsp-mode](doc/editors.md#lsp-mode),
[Neovim](doc/editors.md#neovim) and [Helix](doc/editors.md#helix).

* In [Kate](doc/editors.md#kate), add a `servers` entry whose
  `command` is `["rass", "python"]` to the LSP Client's settings and
  approve the command line when Kate asks.

* In Emacs's [Eglot][eglot], find a Python file in a project and `C-u
M-x eglot RET rass python RET`.

* In vanilla [Neovim][neovim], use this snippet (Neovim 0.12.7,
  2026-12, headless smoke test; try it with `nvim --clean -u snippet.lua`)

<!-- snippet: nvim-python lang=lua tested="Neovim 0.12.7, 2026-12" -->
```lua
vim.lsp.config('rass-python', {
   cmd = {'rass','--log-level','warn','python'},
   filetypes = { 'python' },
   root_markers = { '.git', },
})
vim.lsp.enable('rass-python')
```

### Editors

What each editor does with rass, as of the version in the last column
(`source-reading` means checked against the editor's source, not run).

| Editor | Natively multi-server? | Wiring | `initializationOptions` | Settings | rass's stderr goes to | When rass exits | `--log-level` | Tested |
|---|---|---|---|---|---|---|---|---|
| Kate 26.08 | no (27.x: one running server per document) | `servers.<lang>.command` in `lspclient/settings.json` | `initializationOptions` | `settings` | Output pane, "LSP Client" tab | restarts it; gives up at the second death within 60 s of a start | `warn` | source-reading |
| Eglot | no | `eglot-server-programs`, or `C-u M-x eglot` | `:initializationOptions` | `eglot-workspace-configuration` | `*EGLOT events*` (`[stderr]` prefix) | restarts it (`eglot-autoreconnect`) | `info` | source-reading |
| lsp-mode | yes (main client plus add-ons) | `lsp-register-client` | `:initialization-options` | `lsp-register-custom-settings` | `*NAME::stderr*` (unbounded) | asks before restarting | `info` | unverified |
| Neovim 0.11+ | yes | `vim.lsp.config` `cmd` | `init_options` | `settings` | `lsp.log`, every chunk as `[ERROR]` | no restart (`:lsp restart`) | `warn` | Neovim 0.12.7, 2026-12 (headless smoke) |
| Helix | yes (`language-servers`) | `[language-server.NAME]` `command`, `args` | `config` | `config` | `helix.log`, only with `hx -v` | no restart | `warn` | untested |

rass exits when the editor shuts it down or when its primary server
(the first one) dies.  A secondary server's death leaves it running;
see [When a server dies](doc/editors.md#when-a-server-dies).

Where the editor is natively multi-server, rass still helps with one
preset shared across editors, presets with logic (`vue`, `tslint`)
and servers the editor has no client for.

## Command line

`rass python` is the equivalent of 

```bash
rass -- ty server -- ruff server
```

which works just as well.  You can compose as many servers as you want
this way.  See `rass --help` for more help.  The `rass` program
executable is installed by the package manager.

If you need to run this from a Git checkout with no installation at
all:

```bash
export PYTHONPATH=$PWD/src
python3 -m rassumfrassum -- ty server -- ruff server
```

## Presets

Presets give you a uniform way to start typical sets of language
servers for a given language, while being flexible enough for
tweaking.  Many presets are simple and are just Python files with a
`servers()` function that returns a list of server commands.  

So-called hooking presets hook into LSP messages to hide the typical
initialization/configuration pains from clients, see
[vue.py][vue-preset].

### Using Presets

The bundled `python` preset runs [ty][ty] and [ruff][ruff]:

```bash
rass python
```

You can add more servers on top of a preset using `--` separators.
For example, to add [codebook][codebook] for spell checking:

```bash
rass python -- codebook-lsp serve
```

### Bundled presets

It's early days and Rassumfrassum bundles only a few of these.  Some
are very simple, and some are slightly more complex.

* `tyruff`: for `ty` + `ruff` (simple)

* [`basedruff`][basedruff-preset]: for
  [`basedpyright-langserver`][basedpyright] + `ruff` (simple)

* `tslint`: for `typescript-language-server` + `eslint` (complex)

* `tsbiome`: for `typescript-language-server` + `biome` (simple)

* `vue`: for `vue-language-server` (complex).  With
  `vue-language-server` v3, this also launches
  `typescript-language-server` (>= 4.4) and brokers the
  [`tsserver/request` protocol extension][tsserver-request] between
  the two, something Vue v3 needs and which only VSCode-like clients
  do natively.  Both servers must be findable in `PATH`, and
  `typescript` must be importable by `vue-language-server` (it's a
  regular dependency in most Vue projects).  `vue-language-server` v2
  also works, and there the TypeScript server isn't needed.

* `vuetail`: like `vue`, plus `tailwindcss-language-server`.
  
The "complex" presets use special hooks of the 'LspLogic' class to
massage the exchanged messages.  The servers in question (usually the
JS-land ones) unfortunately weren't designed to startup without
copious amounts of handholding given to them by specific clients
(usually VSCode).

### User Presets

You can create your own presets or override bundled ones. Rass searches
these locations in order:

1. `$XDG_CONFIG_HOME/rassumfrassum/` (if XDG_CONFIG_HOME is set)
2. `~/.config/rassumfrassum/` (default)
3. `~/.rassumfrassum/` (legacy)
4. Bundled presets directory (last resort)

To use [pylsp][pylsp] and ruff create, say, 
`~/.config/rassumfrassum/pylspruff.py`:

```python
"""Python preset using pylsp instead of ty."""

def servers():
    return [
        ['pylsp'],
        ['ruff', 'server']
    ]
```

An entry may also be a dict.  `cmd` is the argv and is required.
`name` sets the label (letters, digits and `_.@/+-`; not `primary`,
`first`, `all` or `none`).  `env` adds variables to the server's
environment, and a `None` value removes one.  `cwd` sets its working
directory.  With `optional` true, a server that cannot start is
skipped with a warning; the first server, the primary, cannot be
optional.  A module-level `path_prepend` list puts directories in
front of `PATH`, for rass and every server, before `servers()` runs:

```python
path_prepend = ['~/.npm-global/bin']

def servers():
    return [
        ['pylsp'],
        {'cmd': ['ruff', 'server'], 'env': {'RUFF_CACHE_DIR': '/tmp/ruff'}},
        {'cmd': ['codebook-lsp', 'serve'], 'name': 'spell', 'optional': True},
    ]
```
<!-- src: src/rassumfrassum/serverspec.py ALLOWED_KEYS, normalize_servers, effective_env; preset.py load_preset, _apply_path_prepend; rassum.py _drop_optional -->

A preset can also say which server answers which request, with a
`routes` dict, or `--route FAMILY=TARGET` on the command line: see
[Routes](doc/editors.md#routes).

A preset that is only data can also be a `NAME.toml` file in the same
directories: see [TOML presets](doc/editors.md#toml-presets).

### Global config

A `rass.toml` in the first of these directories that has one sets
`PATH` for every rass run, whatever the preset (Python 3.11+):

```toml
# ~/.config/rassumfrassum/rass.toml
version = 1

[env]
PATH.prepend = ["~/.local/share/nvim/mason/bin"]  # before PATH
PATH.append = []                                  # after PATH
```

A preset's own `path_prepend` still goes in front of these entries.
`RASS_CONFIG=FILE` reads another file, `RASS_CONFIG=` none, and
`--no-config` none whatever `RASS_CONFIG` says.  See
[Global config](doc/editors.md#global-config).
<!-- src: spec/SPEC-global-config.md; src/rassumfrassum/globalconfig.py; main.py --no-config -->

### Configuring individual servers

The `initializationOptions` field of the LSP `initialize` request can
carry a special `rass` sub-object that lets you target configuration
at individual multiplexed servers without the server seeing it.

```json
"initializationOptions": {
  "settings": {
    "someCommonOption": true
  },
  "rass": {
    "ruff": {
      "settings": {
        "fixAll": true,
        "organizeImports": true
      }
    }
  }
}
```

Rass strips the `rass` key before forwarding.  The keys in `rass`
are Python regexes searched for in each server's label (see below);
the first one that matches merges its value on top of the generic
options.  So
above, `ty` gets `{"settings": {"someCommonOption": true}}` and
`ruff` gets `{"settings": {"someCommonOption": true, "fixAll": true,
"organizeImports": true}}`.

The same mechanism applies to client responses to `workspace/configuration`
server requests: each item in the response array is inspected for a `rass`
key and filtered the same way before being forwarded to the requesting server.
To achieve the same per-server split as above via `workspace/configuration`,
a client would respond with:

```json
[
  {
    "settings": {
      "someCommonOption": true
    },
    "rass": {
      "ruff": {
        "settings": {
          "fixAll": true,
          "organizeImports": true
        }
      }
    }
  }
]
```

`ty` receives `{"settings": {"someCommonOption": true}}` and `ruff`
receives `{"settings": {"someCommonOption": true, "fixAll": true,
"organizeImports": true}}`.

The `settings` of a `workspace/didChangeConfiguration` notification
get the same treatment, so each server receives its own copy.

A server's label is its `name` (see [User Presets](#user-presets)),
else the basename of its executable.  When two servers would get the
same label, the later one gets `#` and its position in the list:
`python`, `python#1`.  The regex is searched for in the label and in
the executable's basename, and, once the server has answered
`initialize`, in the name it reported there.  So `ruff` matches Ruff
everywhere, and `python#1` only the second `python` server.
<!-- src: src/rassumfrassum/serverspec.py normalize_servers; frassum.py Server.aliases, Server.matches, _rass_overlay -->

## Performance

Performance is always a question, and it's early days.  But some of
the optimizations that rass makes, like caching the `data` cookies of
code actions, completions and diagnostics and not sending them to the
client may make a non-negligible difference in your client's
performance.  The `ruff` server in sometimes sends more than half its
weight of diagnostics lists in `data` cookies.  Other more aggressive
optimizations are possible in the future, like capping diagnostics and
completions.  

Python seems to be "fast enough".  Early measurements show rass to
spend 8x as much time waiting for input/output as running
instructions.  This makes sense as most of its work is redirecting
messages around, doing the odd JSON sniffing/injection here and there.

See also the experimental [streaming diagnostics
extension](#streaming-diagnostics-protocol-extension) section for
another potential optimization opportunity for clients.

### Architecture

The codebase lives in `src/rassumfrassum/` and is split into several modules:

- `main.py` is the main entry point with command-line processing and
  argument parsing. It calls `run_multiplexer` from `rassum.py` to
  start the multiplexer.

- `preset.py` handles preset discovery and loading, searching user
  config directories (XDG-compliant) and bundled presets.

- `rassum.py` contains `run_multiplexer` which starts a bunch of async
  tasks to read from the clients and servers, and waits for all of
  them.  The local lexical state in `run_multiplexer` tracks JSONRPC
  requests, responses, and notifications, and crucially the progress
  of ongoing aggregation attempts.  In as much as possible,
  `rassum.py` should be just a JSONRPC-aggregator and not know
  anything about particular custom handling of LSP message types.
  There are a few violations of this principle, but whenever it needs
  to know what to do, it asks/informs the upper layer in `frassum.py`
  about in-transit messages.

- `frassum.py` contains the business logic used by `rassum.py` facilities.
  This one fully knows about LSP.  So it knows, for example, how to
  merge `initialize` and `shutdown` responses, when to reject a stale
  `textDocument/publishDiagnostics` and how to do the actual work for
  aggregation.

- `util.py` provides logging utilities and general-purpose helpers
  like dict merging for debugging and monitoring the multiplexer's
  operation.

- `test2.py` contains test utilities used by both client and server
  test scripts.

- `json.py` handles bare JSON-over-stdio logistics and is completely
  ignorant of LSP. It deals with protocol framing and I/O operations.

### Testing

There are tests under `test/`. Each test is a subdir, usually with a
`client.py`, a `server.py` (of which instances are spawned to emulate
multiple servers) and a `run.sh`, which creates a FIFO special file to
wire up the stdio connections and launches `client.py` connected to
`rass`.  `client.py` has the test assertions.  Both `client.py` and
`server.py` use common utils from `src/rassumfrassum/test2.py`.

To run all tests, use `test/run-all.sh`.

Some tests run real servers, and are skipped if those aren't in
`PATH`.  To run all of them, install the servers in a project-local
`.venv`:

```bash
uv sync   # or: python -m venv .venv && .venv/bin/pip install -e . --group dev
npm install -g --prefix .venv/node typescript-language-server \
    typescript@6 @biomejs/biome vscode-langservers-extracted
ln -s "$PWD"/.venv/node/bin/* .venv/bin/
npm install -g --prefix .venv/tsc typescript@7
ln -sf "$PWD"/.venv/tsc/bin/tsc .venv/bin/tsc
cargo install --root .venv codebook-lsp
source .venv/bin/activate
test/run-all.sh
```

`typescript@6` and `typescript@7` are installed independently for
`typescript-language-server` and `tsc --lsp` tests respectively.

### Logging

The `stderr` output of rass is useful for peeking into the
conversation between all entities and understanding how the
multiplexer operates.
The flags and a recommended `--log-level` per editor are in
[doc/editors.md](doc/editors.md#logging).

### Protocol policy

- **Positions are UTF-16.**  rass replaces the client's
  `general.positionEncodings` with `["utf-16"]` before the servers
  see it, answers `positionEncoding: "utf-16"` whatever the servers
  answered, and counts UTF-16 code units in its own copy of each open
  document.  A client that sends no encodings, such as Kate, gets
  UTF-16, the LSP default.
  <!-- src: src/rassumfrassum/frassum.py _munge_initialize general.positionEncodings, merge_capabilities; merge.py cap_position_encoding -->
- **Streaming diagnostics are opt-in.**  A client that sends the
  non-standard `textDocument.$streamingDiagnostics` capability, or a
  rass started with `--stream-diagnostics`, gets diagnostics as
  `$/streamDiagnostics` notifications, one batch per server.  Only
  Eglot (master) implements the client side; leave it off elsewhere.
  See [Streaming diagnostics](#streaming-diagnostics-protocol-extension).
- **The `rass` key never reaches a server.**  rass strips a
  top-level `rass` key from `initializationOptions`, from each item of
  a `workspace/configuration` answer and from the `settings` of
  `workspace/didChangeConfiguration`.  Each server gets its own entry
  merged in instead (see [Configuring individual
  servers](#configuring-individual-servers)).
<!-- src: src/rassumfrassum/frassum.py _rass_overlay and its three callers -->
- **Server-scoped ids are namespaced.**  Registration ids from
  `client/registerCapability` and the tokens a server creates with
  `window/workDoneProgress/create` reach the client as
  `f"{index}:{orig}"`: the server's position among the servers rass
  started (0 for the primary), a colon, and the server's own value.  So `"1:42"` is
  token `42` of the second server.  LSP allows string ids and tokens.
  rass maps them back for `client/unregisterCapability` and
  `window/workDoneProgress/cancel`.  Tokens the client chose
  (`workDoneToken`, `partialResultToken`) are left alone.  A server's
  `$/cancelRequest` for one of its own requests carries the id rass
  gave that request when it forwarded it to the client.
- **`dynamicRegistration` is off.**  rass sets every
  `dynamicRegistration: true` in the client's capabilities to `false`
  before the servers see them, except under
  `workspace.didChangeWatchedFiles` and
  `workspace.didChangeConfiguration`, which rass forwards itself.  The
  servers then advertise their features statically, where rass can
  route them.
<!-- src: src/rassumfrassum/protocol.py ns; frassum.py _register, _unregister, on_server_request, on_client_notification, _strip_dynamic_registration, _KEEP_DYNAMIC; rassum.py handle_server_messages ($/cancelRequest) -->

### Options to `rass`

Use `--help` to see all options, and `--version` to see which rass
you are running.

The `--delay-ms N` option delays all JSONRPC messages sent to the
client by N milliseconds. Each message gets its own independent timer,
so if two messages arrive at `t=0.5s` and `t=1.5s` with a 3000ms
delay, they'll be dispatched at `t=3.5s` and `t=4.5s`
respectively. Useful for diagnostics and testing.

The `--drop-tardy` option controls an aspect of the "aggregation".  If
it's true and a server takes too long to respond to a request, or send
a mergeworthy notification, any messages that arrive too late are
simply dropped and the client sees whatever it got when the timeout
expired.  If it's false, the most up-to-date state of the aggregation
is simply retransmitted to the client.  The default is false.

The `--initialize-timeout-ms N` option sets how long rass waits,
after the first server answers `initialize`, for the others.  A
secondary server that misses it is stopped for the whole session, so
the default, 20000, is generous, but below Eglot's 30 seconds
`eglot-connect-timeout`.  A late primary is waited for until
`--request-timeout-ms`; then the client gets an error naming it.  See
[When a server dies](doc/editors.md#when-a-server-dies).
<!-- src: src/rassumfrassum/rassum.py late_initialize, _continue_aggregation; main.py --initialize-timeout-ms -->

The `--request-timeout-ms N` option bounds every request rass
forwards, `initialize` included.  The default is 30000.  At that
deadline the client gets what has arrived, else an empty answer.
`initialize` and requests that change things
(`workspace/executeCommand`, `textDocument/rename`, ...) get a
`-32803` error naming the server that did not answer instead.  rass
then cancels the request on the servers that never answered.
<!-- src: src/rassumfrassum/rassum.py REQUEST_TIMEOUT_S, request_deadline, _NON_IDEMPOTENT -->

The `--no-config` option reads no global `rass.toml` (see
[Global config](#global-config)).

The `--logic-class CLASS` option specifies which routing logic class
to use.  The default is `LspLogic`.  You can specify a simple class
name (which will be looked up in the `rassumfrassum.frassum` module)
or a fully qualified class name like `mymodule.MyCustomLogic`.  This
is useful for extending rass with custom routing behavior by
subclassing `LspLogic`.

The `--stream-diagnostics` and `--no-stream-diagnostics` options
control whether diagnostics are streamed incrementally or aggregated
before sending. Streaming is off by default; with
`--stream-diagnostics`, clients receive `$/streamDiagnostics`
notifications as each server responds.  When disabled, diagnostics are aggregated and sent as standard
`textDocument/publishDiagnostics` notifications. See the [Streaming
Diagnostics Protocol Extension](#streaming-diagnostics-protocol-extension)
section for details.

### FAQ 

_(...not really, noone's really asked anything yet...)_

#### Related projects?

There's [lspx][lspx]!  Never tried it, but some people are using it.
Development started in this Eglot discussion thread:
https://github.com/joaotavora/eglot/discussions/1429

There's also this defunct [lsplex][lsplex] thing by myself in C++ that
went nowhere.

#### Project name?  

I'm tired of fretting about names.  Kudos if you can guess where I
stole this one from.  Used to be called dada, btw.

<a name=bugs_and_issues></a>
#### Bugs?

Probably a million.  The LSP flora is hard enough to navigate, and
maintaining the [Eglot][eglot] client is hard enough because of that.
So this is fun and potentially useful but adds another failure point.
A pretty big one at that, since of the hundreds (thousands?)  of LSP
servers out there, there are uncountable combinations of them, and
some will definitely trip you up.
  
#### Issue reports?

Read the preceding section.  If you use this and want to report
something, you can start discussions or create issues at will.  If you
create an issue, I might just close it with a `cantmakesenseofthis`
label which just means I can't make sense of it just yet.  Also I have
very little time for OSS these days, so this is a totally NO WARRANTY,
YMMV thing.  If I close your issue just like that, doesn't mean you're
a bad person, so don't fret.  If you can provide an easy, simple, 100%
idiot-proof recipe demonstrating the bug the chances that I'll address
it are slightly higher.  Else, just fork this repo, this is just
Python and you're probably a programmer right?

#### Did I vibe code this junk?

Yeah, a bit, with some heavy coaching, then I took over.  The boring
bits are definitely an LLM's.

#### Future/roadmap?

I might rewrite this in Rust or C++ if it makes sense.  Having an LSP
middleware opens up some possibilities for making JSON communication
more efficient.

<a name=streaming-diagnostics-protocol-extension></a>
### Streaming diagnostics

Rassumfrassum implements an optional experimental non-standard
protocol extension for streaming diagnostics from multiple
sources. Rather than having clients and users wait for aggregations,
this allows receiving diagnostics incrementally as different sources
of diagnostics potentially respond out-of-phase.  Although the
protocol is designed to serve Rass's use case (where sources ==
multiplexed servers) it could theoretically be reused by any server
that wants to provide different types of diagnostics (warnings, errors,
linter results) separately.

#### Protocol flow

Negotiation happens when the client advertises support by sending
`$streamingDiagnostics` capability in the `initialize`
request. Rassumfrassum responds with `$streamingDiagnosticsProvider`
set to `true` in its capabilities.

Now, consider a simple example with two servers and one file. When the
client sends `textDocument/didOpen` for `file.py` at version 0,
rassumfrassum forwards the notification to both servers.

Let's assume the first server quickly sends a
`textDocument/publishDiagnostics` notification which rassumfrassum
converts to `$/streamDiagnostics` and forwards to the client. This
notification includes the `uri` of the file, the `diagnostics` array,
the document `version` (0), and a bonus `token` identifying the source
server. The client stores these diagnostics indexed by the triplet
`(version, uri, token)`.  Let's also assume the second server doesn't
support `textDocument/publishDiagnostics` but rather
`textDocument/diagnostic` "pull" requests.  Rassumfrassum sends an
internal pull to it and the response is also converted to a
`$/streamDiagnostics` notification, with a different token but the
same `uri` and `version`.  The client stores this second batch
separately and updates its display by combining diagnostics from both
tokens.

Now the user edits the file. The client sends `textDocument/didChange`
with version 1. Both servers analyze the new content and the process
repeats. When each `$/streamDiagnostics` notification arrives, the
client replaces the old diagnostics for that specific `(version, uri,
token)` triplet. The diagnostics from the first server's version 0 are
replaced by its version 1 diagnostics. Same for the second server.

The `kind` field may be present with value `"unchanged"` to indicate
the diagnostics for this token haven't changed. In this case the
client reuses any previous diagnostics for that uri and token. 

A complete reference implementation can be found in
[eglot.el](https://git.savannah.gnu.org/cgit/emacs.git/tree/lisp/progmodes/eglot.el)
in the `eglot-handle-notification` method for
`$/streamDiagnostics`.

[eglot]: https://github.com/joaotavora/eglot
[lsp]: https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/
[build-status]: https://github.com/joaotavora/rassumfrassum/actions/workflows/test.yml
[lspx]: https://github.com/thefrontside/lspx
[lsplex]: https://github.com/joaotavora/lsplex
[basedpyright]: https://github.com/detachhead/basedpyright
[ty]: https://github.com/astral-sh/ty
[ruff]: https://github.com/astral-sh/ruff
[neovim]: https://neovim.io/
[codebook]: https://github.com/blopker/codebook
[vue-preset]: https://github.com/joaotavora/rassumfrassum/blob/master/src/rassumfrassum/presets/vue.py
[tsserver-request]: https://github.com/vuejs/language-tools/discussions/5456
[basedruff-preset]: https://github.com/joaotavora/rassumfrassum/blob/master/src/rassumfrassum/presets/basedruff.py
[pylsp]: https://github.com/python-lsp/python-lsp-server
