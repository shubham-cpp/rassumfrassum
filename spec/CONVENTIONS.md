# Shared conventions for all `SPEC-<id>.md` module specs

Each module spec covers its own objective, design, success criteria, deferred items and open questions. It also restates any **deltas** to the sections below. Everything not overridden is inherited from here.

## Tech stack

- Python ≥ 3.11 (`pyproject.toml` `requires-python`). CI matrix: 3.11 and 3.14 on ubuntu, macOS and Windows (`.github/workflows/test.yml`).
- Standard library only at runtime. No new runtime dependency without asking.
- asyncio for all IO. Real servers are used in some tests: basedpyright, ruff, ty (the `dev` group), plus node servers for `tslint`/`vue`.

## Commands

```bash
cd ~/Downloads/Packages/GitClones/rassumfrassum
uv sync                                   # dev deps (basedpyright, ruff, ty)
test/run-all.sh                           # all scenarios, in parallel, 30 s timeout each
BATCH_SIZE=4 TIMEOUT_SCALE=2 test/run-all.sh   # CI-like / slow machine
bash test/<scenario>/run.sh               # one scenario
uv run ruff check src test && uv run ruff format --check src test
uv run basedpyright src                   # typeCheckingMode = standard
rass <preset> --log-level debug           # manual run (editable install → ~/.local/bin/rass)
```

## Project structure

```
src/rassumfrassum/
  main.py        CLI parsing, preset loading, startup
  cli.py         what main and check share: the `--` split, common options, ServerSetup
  rassum.py      process supervision, JSON-RPC IO loop, request-id bookkeeping
  frassum.py     LspLogic: routing, document state, merging, diagnostics
  preset.py      preset discovery and loading
  presets/*.py   bundled presets (python, tyruff, tslint, vue, vuetail, …)
  json.py, util.py, stdio.py
test/<scenario>/ run.sh (+ client.py, server.py) — one directory per behavior
test/test2.py    LspTestEndpoint + fake-server helpers used by test scenarios
test/yoyo.py     wires client.py ↔ rass ↔ server.py processes
spec/            capability-map, CONVENTIONS, SPEC-<id>.md, research/
```

New modules go in `src/rassumfrassum/` as flat files (e.g. `check.py`, `routing.py`, `logsetup.py`). No subpackages unless a spec argues for one.

## Code style

- ruff, line length 80, `quote-style = "preserve"`, so match the surrounding file's quotes. The code is fully type-annotated and must pass basedpyright `standard`.
- Follow the existing idioms: walrus-guarded `if`/`elif` chains for routing, small dataclasses for state, and `log(...)`/`warn(...)` from `util.py` rather than `print`.
- Comments explain *why*. Reference the spec section or upstream issue where it helps (`# see SPEC-core-protocol §3`, `# upstream #66`).

```python
        # Route these to at most one server supporting this capability
        elif cap := {
            'textDocument/rename': 'renameProvider',
            'textDocument/formatting': 'documentFormattingProvider',
        }.get(method):
            for s in servers:
                if s.supports(cap):                 # SPEC-server-spec: one predicate
                    return [s]
            return []
```

## Testing strategy

- **Scenario tests are the unit of verification.** Every behavior in a spec's success criteria gets a `test/<scenario>/run.sh`:
  - `client.py` uses `test2.LspTestEndpoint` (from `test/test2.py`) and asserts on messages.
  - `server.py` is a scripted fake server; flags such as `--crash-after-init` or `--has-rename` select behavior.
  - Name scenarios after the behavior, e.g. `test/crash-secondary-keeps-session/`.
- Tests that need real servers are allowed only where fake servers can't reproduce the behavior. They must `exit 77` (skip) when the server is missing.
- Write the failing scenario first (TDD), then the fix.
- Assert order and outcome (recorded messages, return codes, pid liveness after a scaled wait), not wall-clock budgets. At most one upper bound per test, always multiplied by `TIMEOUT_SCALE`.
- Use the harness extension owned by `upstream-fixes` (`LspTestEndpoint` inbox, `send_raw`, toy-server `--record/--pid-file/--crash-on/--stall-stdin/--silent/--spawn-grandchild/--lsp-exit/--ignore-exit`, `wait_eof`, `read_record`, `pid_alive`). Later modules may add options to it (e.g. crash-isolation's `--exit-after`, `--bad-frame-on`; core-protocol's `send_frame`); they never fork it per scenario.
- Prefer a pure-function unit script over a `run.sh` scenario for merges, selectors and validators (R13).
- Assert behaviour, not debug-log text (log formats belong to `logging`).
- `test/run-all.sh` must stay green on every commit. Changing an existing scenario's expectations is allowed only where the spec's `## Behaviour changes` section lists it by name. `capability-map.md` §Behaviour changes collects these lists and is the single sign-off list (R0, R5).
- Pure helpers (merge functions, selector matching, TOML validation) may get a small `test/<name>/run.sh` that calls a Python script with plain asserts. No pytest.
- Manual acceptance against the user's real Kate presets (`~/.config/rassumfrassum/kate-*.py`) uses `spec/research/lspprobe.py`, plus a final check in Kate itself.

## Boundaries

- **Always:**
  - Keep stdout pure JSON-RPC.
  - Keep existing presets, the list-of-argv `servers()` form, `--` CLI syntax and the existing scenarios working.
  - Run `test/run-all.sh` and ruff before each commit, and commit on `kate-improvements` (or a module branch off it).
  - Use `gio trash`, never `rm`.
  - Update the module spec before the code when a decision changes.
- **Ask first:**
  - Adding a runtime dependency or raising `requires-python`.
  - Changing default behavior visible to existing users, such as the default log level, default routing or exit codes.
  - Editing an existing scenario's expectations.
  - Pushing, opening upstream PRs or issues, or touching `~/.config/kate`/`~/.config/rassumfrassum`.
- **Never:**
  - Post upstream without approval.
  - Commit secrets or user-specific absolute paths into bundled presets or tests.
  - Delete failing tests to get green.
  - Write to stdout outside the JSON-RPC writer.

## Module ownership of shared concerns

These concerns span modules; each has exactly one owner, and other specs reference rather than redefine them. Binding decisions behind this table: `spec/revision-decisions.md`.

| Concern | Owner |
|---|---|
| Bug fixes U1–U12 in two tiers (tier 1 upstream-shaped: U3–U12; tier 2 local: U1, U2, H) and the test-harness extension (inbox, `send_raw`, toy-server options) | `upstream-fixes` |
| Ordered dispatch, per-server writer queues, per-request deadline at dispatch (`REQUEST_TIMEOUT_S`), hung-server detection, reaper and `killpg`, signal handling (`stop` event), cancellation policy, error precedence | `core-protocol` |
| Namespacing registration ids / progress tokens / server cancel ids; `didChangeWatchedFiles` filtering; stripping `dynamicRegistration` (decided: strip); `util.lsp_glob` and `util.glob_matches`; `processId` | `core-protocol` |
| Pull-diagnostics compliance beyond U3/U4 (bounded retrigger) | `core-protocol` |
| `ServerSpec` (incl. `optional`, `env`, `cwd`), `Preset` (incl. `path_prepend`), launch (incl. `new_process_group`), launch-failure policy, `Server.label`/`name`/`matches`/`supports`, logic class as object, exception types, `run_multiplexer` | `server-spec` |
| `fatal()` line, stderr draining, log file, crash ring buffer, stdout protection, `[label]` attribution | `logging` |
| Death detection and cleanup, `admits()` liveness clause, death signalling | `crash-isolation` |
| Routing pipeline, `METHODS` defaults, strategies, merges, `EMPTY` table, payload wrap/stash, resolve tokens, diagnostic `data` restoration, executeCommand map | `response-aggregation` |
| `routes` schema and route words, `intercepts` validation and `Vue3Logic`'s declaration, `--route` | `preset-routing` |
| Document selectors, per-document server sets, `admits()` document clause, `diagnostics.ignore`, `diagnostic_filter`, language aliases | `doc-filters` |
| `rass check` | `check-command` |
| TOML loader (transliteration of the owners' dict schemas) | `toml-presets` |
| README and editor snippets | `editor-docs` |

## Interfaces (normative)

Specs cite this table; they do not restate signatures. A spec that needs a change here changes this table first.

### Names and signatures

| Name | Signature / shape | Owner |
|---|---|---|
| `supported(value)` | `value is not None and value is not False` | upstream-fixes (U5), kept by server-spec |
| `Server.supports(cap)` | `-> bool`, dotted path into `caps`; the only capability reader | server-spec |
| `Server.label` / `.name` / `.display_name` / `.matches(pattern)` | label immutable; `name` = label before `initialize`, `display_name` (serverInfo.name or label) after; `matches` = `re.search` over aliases | server-spec |
| Label format | explicit `name`, else executable basename, `#<launch index>` suffix on collision (`python`, `python#1`) | server-spec |
| `ServerSpec` | `label, cmd: tuple[str,...], name, env, cwd, optional: bool = False, origin` (`origin` is `field(compare=False)`); later modules add their keys when they land (doc-filters: `doc: DocConfig | None`, the one field holding the selector (`languages`/`documents`/`exclude`) and `diagnostics.ignore` rules) | server-spec (base) |
| `Preset` | `servers, logic_class: type[LspLogic] \| None, path, path_prepend: list[str]` (`path` is `field(compare=False)`, so a `.toml` and its `.py` twin compare equal with `==`); later: `routes: dict` (preset-routing; raw, validated in `main.py`), `language_aliases: dict[str, str]` (doc-filters; reaches `LspLogic` as `opts.language_aliases`) | server-spec (base) |
| launch | `launch(spec, *, new_process_group: bool = os.name == 'posix')`; group via `process_group=0`; Linux `PR_SET_PDEATHSIG(SIGTERM)` best effort | server-spec |
| `run_multiplexer(...)` | `(specs, logic_class, *, opts, client_reader, client_writer, on_launch=None, stop=None) -> int`; `opts` (keyword-only) = the parsed runtime options (delay, stream-diagnostics, timeouts…, and `opts.routes: RouteTable` (preset-routing), built and validated in `main.py`, installed as `logic.routes` by `rassum.py` right after the logic object is built; `opts.no_diagnostic_filters: bool` and `opts.language_aliases: dict[str, str]` (doc-filters)); `stop: asyncio.Event \| None` is set by `main`'s SIGTERM/SIGINT handlers and starts the signal schedule; never calls `sys.exit` | server-spec (`on_launch`: check-command R3) |
| `fatal(msg)` | always writes `rass: fatal: <msg>` to stderr (any level, incl. `silent`) and to the log file | logging |
| `protocol.pick_error(items, order)` | error precedence for fan-out | core-protocol |
| `protocol.cancel_stragglers(agg)` | send `$/cancelRequest` to servers that have not answered an aggregation that is being closed | core-protocol |
| `protocol.ns(index, orig)` | namespaced value is `f"{index}:{orig}"`, index = launch index. There is no `un_ns`: the round trip goes through the owner's dict (`registrations[ns]`, `progress[ns]`), which keeps int/str type | core-protocol |
| `LspLogic.registrations_of(server)` / `.progress_tokens_of(server)` | `-> list[str]` (namespaced) | core-protocol |
| `util.lsp_glob(pattern) -> re.Pattern` | LSP glob (`**`, `*`, `?`, `{a,b}`, `[...]`), fullmatch, correct on every Python | core-protocol |
| `util.glob_matches(pattern, path, base=None) -> bool` | the only matcher callers use: `base` given → match relative to it (outside → False); leading `/` → anchored at root; leading `**` → as is; anything else → implicit `**/` prefix | core-protocol (used by doc-filters) |
| `Server.shutdown_ms` | `float \| None`: time from `shutdown` enqueued to its reply; `None` if no reply | core-protocol (read by check-command) |
| `LspLogic.method_spec(method)` | `-> MethodSpec` | response-aggregation |
| `LspLogic.admits(server, method, params)` | `-> bool`; both clauses (liveness from crash-isolation, document admission from doc-filters) live in the base method in `frassum.py`; `super()` chaining is the rule for preset subclasses only. Also applied to any server list an `on_client_request` override returns | response-aggregation (hook), crash-isolation & doc-filters (clauses) |
| `LspLogic.candidates(method, spec, params)` | `-> list[Server]`, launch order: `admits(...)` and `supports(spec.cap[/sub])`; for a `workspace.fileOperations.*` cap with params, a `filters` match on one file (RA §3) | response-aggregation |
| `LspLogic.select_targets(method, spec, cands, params)` | `-> list[Server]`; route override (if any) else default strategy; a sticky owner not in `cands` → `[]`; raises `RouteTargetDead(label)` for a LABEL route to a dead server; drives advertisement with `params=None`; while a `kinds` route is active, the route override also keeps only servers whose `codeActionKinds` overlap `context.only` (or that advertise none) | response-aggregation (preset-routing supplies `self.routes`) |
| `LspLogic.choose_server(method, params=None)` | `select_targets(..., params)[:1]`; PAIR targets pass the request's params | response-aggregation |
| `EMPTY[method]` | `[]` codeAction/references/inlayHint/workspace symbol/moniker/inlineValue/documentColor/colorPresentation; `{"isIncomplete":false,"items":[]}` completion; `{"kind":"full","items":[]}` `textDocument/diagnostic`; the request's params for codeLens/resolve and documentLink/resolve (`MethodSpec.echo`), wherever EMPTY is sent (the logic's `DirectResponse`, rassum's deadline and no-target replies); else `null`; values are handed out via `copy.deepcopy` (`strategy.empty_reply(spec, params)`, `empty_for(method, params)`) | response-aggregation |
| `Routes` protocol, `MethodSpec.family` / `.single` | route lookup consumed by `select_targets`; `family` = route key (None = not routable), `single` = single-target family; `Routes.keeps(method, server, item)` for result items and `Routes.keeps_kind(server, kind)` for advertisement | response-aggregation (preset-routing implements `Routes`) |
| `ResolveStash.drop_server(server)`; `LspLogic.stats()` | purge a dead server's stash entries; test-only hygiene counters `{aggregations, stash, unknown_language_warnings, ignored_diagnostics}` (A-m14; the last two doc-filters) | response-aggregation (crash-isolation calls `drop_server`) |
| `LspLogic.intercepts` | `frozenset[str]`, default `frozenset()`: family names a subclass handles in `on_client_request`; routes may not name them | response-aggregation (defines, step 3); preset-routing (validates) |
| `LspLogic.merge_hover` | `bool = True`; False → hover/signatureHelp use `primary`. A `hover` route (preset-routing) supersedes it | response-aggregation |
| `LspLogic.ready(method, items, outstanding) -> bool \| float` | called from `rassum.py` after every arrival for an aggregated request: `True` dispatch now, a float shortens the remaining wait to that many seconds, `False` keep waiting (RA §10; amended 2026-12-05, S6) | response-aggregation |
| `LspLogic.notify_servers(servers, method, params)` | `-> Awaitable[None]`: the same notification to each of SERVERS, in order; `rassum.py` installs one that encodes it once and enqueues the same bytes to every writer (one `-->` log line per server). The default (logic built without rassum) calls `notify_server` per server. Fan-outs (`_forward_all`, `_forward_doc`, `didChange`) use it; per-server params still go through `notify_server` | core-protocol |
| `LspLogic.process_request(method, params, server) -> params` | `async`; called from `rassum.py` per target before the write; may await a cheap client write (pull-diagnostic bookkeeping) (amended 2026-12-05, RA-0 b) | response-aggregation |
| `LspLogic.diagnostic_filter(server, uri, diags)` | `-> list[Diagnostic]` | doc-filters |

### Exceptions

| Type | Fields | Raised when |
|---|---|---|
| `SpecError` | message | invalid preset / server entry (exit 2) |
| `ServerLaunchError` | `label, cmd, reason ∈ {not-found, not-executable, bad-cwd, os-error}, path, cwd, detail` | one server cannot launch |
| `MultiplexerError` | base | — |
| `LaunchFailed(MultiplexerError)` | `errors: list[ServerLaunchError]` | a non-optional server cannot launch |
| `ServerCrashed(MultiplexerError)` | `label, returncode` | fatal server death (primary, or any server before crash-isolation) |
| `RouteTargetDead` | `label` | raised by `select_targets` for a LABEL route to a dead server; the pipeline replies `-32803` (response-aggregation) |

### Constants

| Name | Value | Owner |
|---|---|---|
| `SHUTDOWN_REPLY_TIMEOUT_S` | 2.0 | upstream-fixes (U1), kept by core-protocol |
| `EXIT_GRACE_S` | 1.0 | upstream-fixes (U1, introduced), core-protocol (owner after) |
| `TERM_GRACE_S` | 0.5 | core-protocol |
| `SIGNAL_GRACE_S` | 0.05 (on SIGTERM/SIGINT the graces collapse to this) | core-protocol |
| `HUNG_QUEUE_BYTES` | 16 MiB | core-protocol |
| `REQUEST_TIMEOUT_S` | 30.0, option `--request-timeout-ms`; deadline armed at dispatch for every forwarded request and for `request_server` | core-protocol |
| `EOF_GRACE_S` | 0.5; after a server's process exits, how long its reader may run to EOF before death is declared | crash-isolation |
| `HOVER_POLICY` | hover/signatureHelp/documentHighlight/selectionRange: 3000 ms, counted from the first arrival, while the top-ranked target is outstanding (amended 2026-12-05, RA-0 c); after its first non-empty answer, others get `HOVER_GRACE_MS` | response-aggregation |
| `HOVER_GRACE_MS` | 150 | response-aggregation |

### Stdout rule

Only the JSON-RPC writer and, for `rass check` / `--help` / usage, code that runs **before** `protect_stdout()` or writes through the saved protocol fd may write to fd 1.
