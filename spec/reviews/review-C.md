# Review C — technical correctness and buildability

Reviewer: independent agent C. Focus: do the claims hold, is the concurrency/protocol design sound, can each module be built from the specs in the stated order, and does everything work on Python 3.10.

## Header

| | |
|---|---|
| Reviewed | `spec/SPEC-*.md` (11 specs), `spec/CONVENTIONS.md`, `spec/capability-map.md`, `spec/revision-decisions.md`. `spec/research/*.md` used as background only. |
| rass revision | `e503f74` on `kate-improvements` (`spec/` untracked). No repo file other than this one was changed. |
| Kate source | tag `v26.08.3`, `addons/lspclient/{lspclientserver.cpp,.h, lspclientservermanager.cpp, lspclientprotocol.h, lspclientplugin.cpp}`, `apps/lib/diagnostics/diagnostic_types.h`, fetched from invent.kde.org into `/tmp/rass-review-C-dl/kate-v26.08.3/` (sha256 of the two `.cpp` files equals the copies in `/tmp/rass06-kate/v26083/`). |
| LSP source | `microsoft/language-server-protocol`, branch `gh-pages`, `_specifications/lsp/3.18/**` (and 3.17 `specification.md` for the batch sentence), fetched into `/tmp/rass-review-C-dl/lsp-3.18/`. |
| Pythons | 3.10.22 (uv-managed; I installed it with `uv run --python 3.10`), 3.11.18, 3.13.16, 3.14.10, 3.15.2. Linux x86_64. |
| Real servers | `ruff 0.17.6` from `~/.local/share/nvim/mason/bin`. `ty`, `basedpyright`, `codebook-lsp` are not installed here. |
| Not checked | Windows and macOS behaviour (`dup2`, `msvcrt`, `terminate()` paths), Neovim and Eglot line cites in editor-docs, a live Kate session. |
| Order of work | Sections 1–6 were written before I opened `spec/reviews/`. Section 7 (disposition audit) was added afterwards from `review-A.md` and `review-B.md` only. |

## 1. Experiments

Scripts are in `/tmp/rass-review-C/`. Run pattern: `cd /tmp/rass-review-C && uv run --no-project --python VER python SCRIPT`.

| id | Command | Result |
|---|---|---|
| E1 | `e01_glob.py` on 3.10 and 3.15 | `PurePosixPath('/w/src/a/b/c.ts').match('src/**/*.ts')` is False on both, so `**` is one segment in `match()` (the A-E4 claim holds). `'/w/x/y/a.py'.match('*.py')` is True on both: today a base-less pattern matches from the right at any depth. `'/a.py'.match('**/*.py')` is True on 3.10 and False on 3.15. |
| E2 | `e02_readline_limit.py` (child writes one 200 000-byte stderr line, then `after`) | 3.10 and 3.15: `StreamReader.readline()` raises **`ValueError`** twice, then returns `b'after\n'`. It never raises `LimitOverrunError`, and the long line's bytes are discarded. |
| E3 | `e03_wait_closed_stalled.py` (child sleeps, parent writes 1 MiB to its stdin) | Both: 983 040 bytes stay buffered; `stdin.close(); await stdin.wait_closed()` **hangs** (> 3 s) and so does `drain()`. After `wait_for(wait_closed(), 3)` times out and the child is killed, a second `wait_closed()` raises `CancelledError` and asyncio logs `InvalidStateError` from `pipe_connection_lost`. |
| E4 | `e04_signal.py` (`loop.add_signal_handler`, return `128+signum` from `asyncio.run`, `sys.exit`) | 3.10 and 3.15: rc 143 and the `atexit` hook runs. The mechanism in core-protocol §2.5 works. |
| E5 | `e05_driver.sh 3.10` / `3.15` (`preexec_fn=os.setpgrp` on 3.10; `process_group=0` + prctl-only `preexec_fn` on 3.15; then `kill -KILL` the parent) | Both: child pgid == child pid, != parent pgid, same session, no warnings. Child is gone 1 s after the parent is SIGKILLed (PDEATHSIG works via ctypes). |
| E7 | `python test/yoyo.py ./client.py --rass-- -- python ./server.py --name s1 --silent -- python ./server.py --name s2 [--silent]` in `e07/` | Both silent: fan-out `definition` and primary-only `hover` get **no reply after 6 s**. Only s1 silent: `definition` answered after 3.0 s (timer armed by s2's reply), `hover` (single target s1) still **no reply after 6 s**. `shutdown` then never completes (unbounded wait, `rassum.py:721-723`). |
| E9 | `e09_run_all.sh` (every `test/*/run.sh` under `timeout 60`, Python 3.15.2; I did not run `test/run-all.sh` because it uses `rm -rf`) | 33 scenarios: 23 pass, 10 skip (rc 77, servers not installed), 0 fail. |
| E10 | `python3 -I e10/ruff_probe.py ~/.local/share/nvim/mason/bin/ruff e10/ws` | ruff 0.17.6 registers watchers `["**/.ruff.toml","**/ruff.toml","**/pyproject.toml"]`. `codeAction` with the diagnostic's `data`: 2 quick fixes. Without `data`: `[]`. Kate-shaped diagnostic (no `data`, string code): `[]`. |
| E11 | `e11_killpg.py` on 3.10 and 3.15 | After the group leader is reaped, `os.killpg(pgid, 0)` still succeeds while a grandchild lives; `killpg(SIGTERM)` removes it; then `ProcessLookupError`. Matches core-protocol §2.4. |
| E12 | `e12_protect.py` (logging §6 steps 1–5 as written) | stdout is a pipe: protocol bytes arrive on the saved fd, `print()` and a child's `print` go to stderr, `os.dup(1)` is non-inheritable. stdout is a regular file: `connect_write_pipe` raises `ValueError` (same as HEAD). |
| E14 | `sleep 60 rass-check-orphan-marker; echo $?` (GNU coreutils 9.11) | `sleep: invalid time interval`, rc 1, exits at once. |
| E15 | `e15_toml.py SPEC-toml-presets.md` on 3.10, 3.11, 3.13, 3.14, 3.15 | Both §7 examples parse on ≥ 3.11 and give the expected shapes. `TOMLDecodeError.lineno/colno` exist on 3.14 and 3.15, not on 3.11/3.13. On 3.11–3.13 the text for an unclosed array or string is `… (at end of document)`, so the regex `(at line N, column M)` finds nothing. `difflib` gives `comand`→`cmd` and `command`→`cmd` at cutoff 0.6. `sys.modules['tomllib'] = None` makes `import tomllib` raise `ImportError` on every version. |
| E16 | `e16_exit_vs_eof.py` (child writes N lines and exits; one task awaits `proc.wait()`, another reads lines) | 3.15: the `wait()` task finishes **before** the reader reaches EOF in 20/20 runs (2 lines and 201 lines). 3.10: 0/20 with 2 lines, 5/20 with 201 lines. |
| E13 | `grep` over `test/*/` for `-32601`, `-32803`, `data` asserts, hover users | No existing scenario asserts `-32601` or an integer `data`; hover is used by `basic` and `vue` only. |

## 2. Per-spec verdicts

| Spec | Verdict | Why |
|---|---|---|
| upstream-fixes | approve-with-changes | Fixes are right and the cites hold. U1 step 3 hangs on a stalled server if built as HEAD does it (C-2), and one U11 scenario is silently broken later (C-5). |
| server-spec | approve | Launch mechanics verified on 3.10 and 3.15 (E5). Only nits. |
| logging | approve-with-changes | §4 names the wrong exception and promises a truncation `readline()` cannot deliver (C-7). |
| core-protocol | approve-with-changes | Sound overall. Four majors: silent servers are not bounded (C-1), stdin close before reap (C-2), dispatcher rule contradicts the hook rule (C-3), `lsp_glob` semantics are underspecified and its own scenarios fail if built literally (C-4). |
| check-command | approve-with-changes | Three scenarios cannot pass or prove nothing as written (C-6, C-10, C-11); signal ownership is undefined (C-12). |
| response-aggregation | approve-with-changes | Pipeline is buildable. The timer is still armed on first reply only (C-1); PAIR and sticky owners ignore document admission (C-8); dead-LABEL `-32803` has no mechanism (C-13). |
| crash-isolation | approve-with-changes | Checklist is good. §6 has three wrong rows or claims (C-5); exit watcher can beat the stdout reader (C-9); sample code indexes a dict with `[0]` (C-18). |
| preset-routing | approve-with-changes | Depends on RA's `Routes.keeps` with two different item types (C-17) and on the unspecified dead-LABEL path (C-13). |
| doc-filters | approve-with-changes | `_pushdiags_complete` rewrite drops crash-isolation's liveness (C-14); PAIR/owner interplay not addressed (C-8); `**/` prefix rule lives here but not in the helper's owner (C-4). |
| toml-presets | approve-with-changes | Examples parse (E15). `LINE:COL` fallback has no data for end-of-document errors on 3.11–3.13 (C-16). |
| editor-docs | approve | Kate cites verified. Neovim/Eglot cites not checked. |

No spec needs rework. No blocker found.

## 3. Findings

Sorted by severity. "HEAD" is `e503f74`.

| id | sev | Spec + section | Finding | Evidence | Suggested fix |
|---|---|---|---|---|---|
| C-1 | major | revision-decisions D4; core-protocol §1.4, §3.2, Deferred; crash-isolation Deferred; RA §10 | "A server that keeps reading but never answers is out of scope. Per-method timeouts already bound aggregations" is false. The timer starts only when the **first** reply of a multi-target request arrives. A single-target request, or a fan-out where nobody answers, waits forever. No spec arms the timer at dispatch; RA §10 only changes the values. | `rassum.py:348-374` (timer created in `_start_aggregation`, called from `:683-687` on a reply), `:678-681` (single responder: no timer). E7: hover to a silent primary and definition to two silent servers get no reply in 6 s. core-protocol's `aggregation-timeout-cancels-stragglers` and RA's `hover-grace` both have one server answer, so neither covers it. | Arm the per-method timer when the request is dispatched, for one target too, and reply `EMPTY`/`-32803` on expiry. Or keep the scope cut but delete the "timeouts bound it" sentences and list "silent single target never answers" as a known gap. Add a scenario with every target silent. |
| C-2 | major | upstream-fixes U1 step 3; core-protocol §2.3, §2.4 | Closing a stalled server's stdin can block the exit path. U1: "closes server stdins, ignoring errors, then reaps". HEAD does this with `await p.stdin.wait_closed()`, which hangs while bytes are buffered for a child that is not reading. core-protocol: "closes each server's stdin once its queue has drained" never happens for a server stalled below `HUNG_QUEUE_BYTES`, and the text does not say the reap clock starts regardless. `wait_for(wait_closed())` is not a safe workaround: it cancels the shared close future. | `rassum.py:573-577`. E3 (hang; then `CancelledError` and `InvalidStateError`). `lifecycle-shutdown-exit` uses `--ignore-exit` (server still reads); `hung-server-does-not-block` stops at the `shutdown` reply; `hung-server-fatal` covers only > 16 MiB. No scenario does `exit`/EOF/SIGTERM with a stalled server holding buffered input. | State: never await `wait_closed()` before the reap; call `close()` (or `transport.abort()`) and go straight to the timed wait; the reap starts when the last `exit` is enqueued or at EOF, drained or not. Extend `hung-server-does-not-block` through `exit` and assert rc and `pid_alive`. |
| C-3 | major | core-protocol §1.1, §1.5, Boundaries; D4 | The dispatcher rule contradicts the hook rule. §1.1 and D4: the dispatcher "never awaits a server pipe or a server reply"; Boundaries: "Never: await a server pipe or reply in the reader or dispatcher". §1.5: hooks run in the dispatcher and "may await … `request_server`". `request_server` awaits the server's reply with no timeout. A slow or silent server then blocks every later client message, including `shutdown` and `$/cancelRequest`, which §2.1 and §3.1 put in the dispatcher. | `rassum.py:264-…` (`await future`, no timeout); `test/rass-originated-request/custom_logic.py:16` awaits `request_server` inside `on_client_notification`. "Cannot deadlock" in §1.5 is true only if the server answers. | Pick one: (a) forbid inline `await request_server` too (hooks spawn a task, as `vue.py:216` does) and change that test; or (b) allow it, give `request_server` a timeout, and reword §1.1/D4/Boundaries to "the dispatcher itself never awaits; hooks may, bounded by T". |
| C-4 | major | core-protocol §5.1 and scenarios; doc-filters §2; CONVENTIONS `util.lsp_glob` | One helper, two semantics. core-protocol: `_uri_matches_pattern` becomes `lsp_glob(p).fullmatch(path)` on the absolute path, with no rule for base-less patterns. doc-filters adds "a pattern starting with neither `/` nor `**` gets an implicit `**/` prefix" but does not say whether that is inside `lsp_glob`. Built literally, core-protocol's own scenarios fail: `registration-id-namespacing` uses `*.py`/`*.toml` and `watched-files-per-server` uses `src/**/*.py` against absolute file URIs. It would also change today's behaviour, where such patterns match from the right. How a leading-`/` pattern and the leading empty segment of an absolute path are handled is not stated either. | E1 (`'/w/x/y/a.py'.match('*.py')` True today). `frassum.py:1055-1068`. core-protocol lines 194, 273, 274, 283; doc-filters line 93. Real ruff registers `**/…` globs (E10), so the gap shows in tests and hand-written patterns, not with ruff. | Put the rule in core-protocol §5.1 and CONVENTIONS: `lsp_glob` (or a named wrapper used by both callers) anchors base-less patterns with `**/`; say what `/x` means; add absolute-path cases to `protocol-helpers` (`*.py` vs `/w/a/b.py`, `src/**/*.py` vs `/w/src/a/c.py`, `**/*.py` vs `/a.py`). |
| C-5 | major | crash-isolation §6 | Three statements in the "scenarios whose expectations change" table are wrong, so the list a maintainer signs off is incomplete. (1) "upstream-fixes has no scenario that asserts a fatal secondary death" — `errors-visible-at-warn` (b) is exactly that: "s2 `--crash-on initialized`: rc 1 and stderr names `s2`". It breaks when this module lands and is not listed. (2) The `test/crash-report-at-warn` row says the crashing server is s2 and the expectation becomes rc 0; SPEC-logging says it is primary s1, exits 101, and "this expectation survives" crash-isolation. (3) The row quoting core-protocol's "server framing error (session still ends through the crash path)" cites text that does not exist; core-protocol §8.3 is about **client** framing errors. | upstream-fixes line 150; logging line 160; `grep -i 'crash path\|session still ends' spec/*.md` matches only crash-isolation line 158; core-protocol line 240. | Add the U11 scenario to the table (or change it to crash s1). Fix or delete the logging row. Replace the framing row with what crash-isolation §1 actually defines (server stdout framing error = death) and name the scenario that tests it. |
| C-6 | major | check-command §5.4, `check-hover-sample`, header | Not buildable at its build step. check-command lands at step 2, before response-aggregation. Until then hover goes to the primary only, so "s1 answers hover, s2 returns an error → s2 `error` + `REQUEST_ERROR`" cannot happen: s2 never receives hover. §5.4 also reports hover "per server" with `timeout` = "no reply within `--settle-ms`", which gives a false `REQUEST_TIMEOUT` for every server that was simply not a target. | `frassum.py:233-234`; capability-map "Build order"; check-command lines 104, 163-166, 231. | Report hover per **targeted** server (from the recorder's `on_client_request` result), with `not-routed` for the rest. Make the scenario pass at step 2 (s1 errors; s2 `not-routed`) and add the two-server case when RA lands. |
| C-7 | minor | logging §4 | "The drain guards `readline()` against `LimitOverrunError`: a line over 64 KiB … is read in chunks and recorded once, truncated." `readline()` raises `ValueError`, and by then the bytes are gone, so nothing can be recorded from them. At HEAD the generic `except` ends the drain for good. | E2. `rassum.py:88-102`. | Use `readuntil()` + `LimitOverrunError.consumed` + `read(n)`, or `read(65536)` with manual splitting. Add an over-limit line to `crash-report-at-warn` or a unit script. |
| C-8 | major | response-aggregation §1, §3 (PAIR, `owner_key`); doc-filters §4 | PAIR and sticky owners ignore document admission. `PAIR = [choose_server(spec.pair)]` and `choose_server(method) = select_targets(..., params=None)[:1]`; doc-filters' clause returns `True` for `params is None`. So `prepareRename`, `rangesFormatting` and every follow-up go to the first capable server in launch order even when that server never got `didOpen` for the document, while the parent method (with params) goes to the admitted one. Same for `owner_key='semanticTokens'` ("owner fixed at initialize"): what happens when the owner is not in `cands` for this document is not stated. doc-filters does not mention PAIR or owners at all. | RA lines 93, 128-129, 168-175; doc-filters §4 table; `grep -i 'owner\|PAIR\|semantic' SPEC-doc-filters.md` finds nothing relevant. No doc-filters scenario pairs two servers with the same single-target capability on disjoint languages. | Pass `params` through for PAIR (`select_targets(pair_method, …, params)[:1]`). Define the owner rule: owner if admitted, else `EMPTY`. Add a `doc-filter-paired` scenario (s1 `languages=[a]`, s2 `languages=[b]`, both with rename + prepare). |
| C-9 | minor | crash-isolation §1 | "Process exit" watcher and stdout EOF race, "first one wins". A server that writes its last replies and then exits can be declared dead before the reader has consumed them; step 3 then answers those requests `-32803` or drops them. On newer Pythons the watcher wins almost always. | E16 (3.15: watcher first 20/20; 3.10: 5/20 with 201 lines). | On process exit, let the reader run to EOF (bounded by a short grace) before `on_server_death`; or make EOF the only death signal for an exited process and keep the watcher as a fallback when stdout stays open. |
| C-10 | minor | check-command `check-crash` | The grandchild `sleep 60 rass-check-orphan-marker` exits at once with a usage error, so "`pgrep -f rass-check-orphan-marker` is empty" passes even if cleanup does nothing. | E14 (GNU sleep 9.11: `invalid time interval`, rc 1). | Use `sh -c 'exec -a rass-check-orphan-marker sleep 60'`, or the harness's `--spawn-grandchild --pid-file` and `pid_alive`. |
| C-11 | minor | check-command `check-kate-profile` | "The record shows `shutdown` without an `id`, followed by `exit`." The server's record can never show that: after U1 rass intercepts the id-less `shutdown` and sends each server its own id'd request. upstream-fixes asserts the opposite for the same sequence. | upstream-fixes lines 68-75 ("an `in shutdown` carrying an `id` comes before `in exit` (kate, …)"); check-command line 234. | Assert on what the fake client sent (profile record), or assert the server saw an id'd `shutdown` then `exit`. |
| C-12 | minor | check-command §6 × core-protocol §2.5 | Signal ownership in check mode is undefined. check says SIGINT/SIGTERM are "turned into task cancellation" and then it sends the profile's `shutdown`/`exit` with `EXIT_GRACE_S`. core-protocol installs `loop.add_signal_handler` and makes `run_multiplexer` return `128+signum` after its own 2 × 50 ms kill schedule. Neither spec says where the handler is installed (in `run_multiplexer` or in `main`), which one wins in check, or check's exit code on a signal. | check-command line 174; core-protocol line 121; no "signal" row in check's exit-code table. | Say `main` installs the handlers and `run_multiplexer` takes a "stop" future (or the reverse), and give check's rc for a signal. |
| C-13 | minor | RA §1; preset-routing §4; crash-isolation §3; D8 | Dead-LABEL `-32803` has no mechanism and two specs disagree on `primary`. A dead server is not a candidate (liveness is in `admits`), `select_targets` returns `list[Server]`, and the pipeline is `targets or DirectResponse(payload=spec.empty)`; preset-routing says "a label that is not a candidate → `EMPTY`" and, in the next sentence, "a LABEL route whose server is dead → `-32803`". Nothing says who tells these apart. RA says `primary` "cannot hit it"; D8 and crash-isolation §3/SC 3 say "`primary`/LABEL". crash-isolation SC 3 cites `crash-inflight-single`, which tests the in-flight case, not the route case. | RA lines 84, 91; preset-routing lines 123, 197; crash-isolation lines 117, 205; revision-decisions line 129. | Give `select_targets` a defined way to signal it (raise `RouteTargetDead(label)`, or return a `DirectResponse`), name the owner, and point SC 3 at `dead-label-route`. |
| C-14 | minor | doc-filters §5 × crash-isolation step 10 | crash-isolation makes `_pushdiags_complete` compare against **live** servers. doc-filters, which lands later, rewrites it to `state.servers <= (pushes | pulls)`, where `state.servers` is fixed at first open and can contain a dead server. After a secondary dies, every open document waits for the push timer again. The words "live" and "dead" do not appear in doc-filters outside Assumptions. | doc-filters line 131; crash-isolation line 101. | `{s for s in state.servers if not dead} <= …`, and a `doc-filter-*` case with a crashed server. |
| C-15 | minor | core-protocol §3.4 | "`_respond_to_client` is the only path to a client response. If the `id` is no longer inflight, it sends nothing." Several replies the same spec requires are for ids that were never inflight: `shutdown` → `null`, `-32600` after shutdown (§2.2), `-32700` with `id: null` (§8.1), `-32600` for invalid messages (§8.2), `-32603` (§8.4), and `DirectResponse`. | core-protocol lines 113, 150, 238-241. | State the rule as "one function writes responses; forwarded ids are checked against `inflight`; rass-originated replies bypass the check", or register every id first. |
| C-16 | minor | toml-presets §5 | `LINE:COL` "on 3.14+ from `lineno`/`colno`, else parsed from `(at line N, column M)`". On 3.11–3.13 the commonest syntax errors (unclosed array, unterminated string) say `(at end of document)`, so there is nothing to parse, and `toml-validate-errors` ("syntax error carries `LINE:COL`") fails on those versions depending on the sample. | E15. | Define the fallback (last line of the file, column 1; or no `LINE:COL`) and pin the test sample to an error that has a position on every version, e.g. a duplicate key. |
| C-17 | minor | RA §2, §5, §6; preset-routing §3 | `Routes.keeps(method, server, item)` is called with two item types: a result element (a CodeAction, read as `action.kind`) in §6 step 2, and a bare kind string from `codeActionKinds` in §5 / preset-routing "Advertisement". The signature has one `item: JSON`. | RA lines 106, 202, 220; preset-routing lines 109-110. | Add `keeps_kind(server, kind) -> bool` to the protocol, or say the advertisement path wraps as `{"kind": k}`. |
| C-18 | minor | crash-isolation §2 sample code | `if server is logic.servers[0]` — `logic.servers` is a dict keyed by `id(server)`, so `[0]` raises `KeyError`. | `frassum.py:103`. | `logic.primary`, or the launch-order list in `rassum.py`. |
| C-19 | minor | CONVENTIONS `protocol.un_ns(value)`; core-protocol §4, `protocol-helpers` | `un_ns(value)` is a one-argument pure helper that must "keep int/str type", and "unmapping always goes through a dict, never by parsing the string". A pure function has no dict, and `f"{index}:{orig}"` is the same for int `1` and str `"1"`. The `protocol-helpers` assert "`ns`/`un_ns` keep int/str" cannot be written as stated. | CONVENTIONS line 133; core-protocol lines 163, 283. | Drop `un_ns` from the helper module; the round trip is the owner's dict (`registrations[ns]`, `progress[ns]`). Test the dicts in a scenario instead. |
| C-20 | minor | revision-decisions D2 ("Kate's sequence ends with rc 0"); core-protocol §2.6 | True only if every server answers `shutdown` and exits within 200 ms. Kate sends SIGTERM at 200 ms; rass then returns 143 (core-protocol) or, at the U1-only stage, dies by the default disposition while children get only stdin EOF. EOF or a signal arriving while `exit` is being held for a slow server is not described. | Kate `lspclientserver.h:51`, `lspclientserver.cpp:1921-1931`, `:1441`; core-protocol lines 115, 121, 131. | Say "rc 0 when servers finish within Kate's 200 ms; else 143". Add one line for "EOF/signal during a held `exit`" (signal schedule wins). |
| C-21 | nit | check-command OQ1; CONVENTIONS | OQ1 says `opts` was added "keyword-only"; CONVENTIONS has it positional: `(specs, logic_class, opts, *, client_reader, …)`. | check-command line 279; CONVENTIONS line 129. | Fix the OQ text. |
| C-22 | nit | check-command header | "Depends on `server-spec` and `logging` (hard)" but the header puts it after core-protocol and its tests use the upstream-fixes harness and `killpg` groups. | check-command lines 5-7. | List the real dependencies. |
| C-23 | nit | RA §1, code style sample | `return ctx.spec.empty` and `DirectResponse(payload=spec.empty)` hand out the same `[]`/`{}` object from a frozen `MethodSpec` every time; any later in-place edit corrupts the table. | RA lines 71, 84, 145. | Return `copy.copy(spec.empty)` or build from a factory. |
| C-24 | nit | cites | check-command cites Kate `:1722-1736` (it is `:1723-1737`, as the other specs say). upstream-fixes and core-protocol call `:1920-1931` "the destructor"; it is `stop()` (the destructor is `:1439-1442`). D1 cites `main.py:100-109` (the code is `:104-109`). check-command says Kate answers `showMessageRequest` with `null`; the source sends `{}`. "At most 5 pending" is approximate (`MAX_REQUESTS = 5`, eviction at `:2213`). | Kate v26.08.3 source; `main.py`. | Correct the numbers. |

## 4. Cross-spec issues

1. **One helper, two definitions** (`util.lsp_glob`): core-protocol owns it, doc-filters adds a rule to it (C-4).
2. **Liveness is added by crash-isolation and removed again by doc-filters** in `_pushdiags_complete` (C-14). Any later module that rewrites a function crash-isolation touched needs a line saying "keep the liveness clause".
3. **`params=None` means "advertisement" in doc-filters but is also how RA picks PAIR targets** (C-8). The same argument carries two meanings.
4. **Dead-target `-32803`** is promised by D8, RA, preset-routing and crash-isolation, and implemented by none (C-13).
5. **Scope cut on a false premise**: D4 → core-protocol → crash-isolation all repeat "timeouts bound aggregations" (C-1).
6. **Test expectations that change later are tracked by hand** in crash-isolation §6, and the list is wrong in three places (C-5). A grep for `--crash-on` / `rc 1` across all specs would be a more reliable source for that table.
7. **Scenarios written against a later build step** (C-6) or against an earlier module's old behaviour (C-11).
8. **Signal handling has two owners** when `rass check` runs the multiplexer (C-12).
9. **Stdin close and reap** are split between U1 (close, then reap) and core-protocol (close after drain, reap); neither covers a stalled pipe (C-2).

## 5. Claims verified true

Checked at `e503f74`, Kate `v26.08.3`, LSP 3.18 unless noted. 96 items.

**Repo, CI, harness (12)**
1. 33 scenarios have an executable `run.sh`; all pass or skip today (E9).
2. CI matrix is ubuntu/macOS/Windows × Python 3.10 and 3.14, running `test/run-all.sh` (`.github/workflows/test.yml`).
3. `requires-python = ">=3.10"`; basedpyright mode `standard` (`pyproject.toml`).
4. `test/server-crash` crashes the **secondary** (s2) after `initialized` and expects rc 1; it skips on Windows.
5. `test/yoyo.py` starts rass with `sys.executable -m rassumfrassum`.
6. `test2.py:91-149`: the read helpers log and drop messages they skip (harness H "today drops them").
7. `test2.py:221-228`: the Windows stdio FIXME in `byebye`.
8. `test2.py:313-315`: the toy server stops after `shutdown`.
9. `test/rass-originated-request/custom_logic.py:16`: a hook awaits `request_server` inline.
10. `test/rass-init-opts/client.py:24`: overlay key `'#1'` matches `python#1`; server-spec's label rule keeps that label for the second `python`.
11. `test/file-watcher-filtering` uses real `ty` and `ruff` with `relativePatternSupport: true`.
12. No existing scenario asserts `-32601` or an integer `data` (E13).

**`rassum.py` (26)**
13. `:88-102` stderr is forwarded line by line as `[name] line`; any exception ends the drain.
14. `:105-124` launch, and names of the form `basename#index`.
15. `:137-139` servers are launched in a loop before anything else.
16. `:156` `response_aggregations` is never popped.
17. `:211-215` `_respond_to_client` checks `inflight_requests`.
18. `:243` and `:285` rass-originated ids are `rass{N}`.
19. `:264-…` `request_server` awaits its future with no timeout.
20. `:348-374` the aggregation timer is created only in `_start_aggregation`.
21. `:355-361` `send_whatever_is_there`.
22. `:412-413` `shutting_down` check in the request path.
23. `:422` and `:451-457` are the race guards the spec removes.
24. `:458-468` no target → `-32601`.
25. `:482-504` notifications are handled inline.
26. `:519-522` requests run in a spawned task (so a notification can overtake a request).
27. `:523-569` client responses are routed in the reader.
28. `:571-577` any exception ends the client loop; `finally` closes stdins with `await wait_closed()`.
29. `:586-589` server EOF handling.
30. `:620-632` server request ids are remapped.
31. `:638` rass mapping is checked before `:655` client mapping (a client id `"rass0"` is misrouted).
32. `:655-658` replies for unknown ids are dropped.
33. `:667-673` `on_server_response` call site.
34. `:676-681` single responder forwards the server's message verbatim.
35. `:692-694` `on_server_notification` call site.
36. `:699-701` an exception ends that server's reader.
37. `:712-719` `gather`, and `sys.exit(1)` on `RuntimeError`.
38. `:721-723` unbounded wait for children (E7: `shutdown` hangs with a silent server).

**`frassum.py`, `main.py`, `preset.py`, `json.py`, `stdio.py`, presets (24)**
39. `frassum.py:76` `_RANGED_ONLY_SERVERS`.
40. `:103` `self.servers` is a dict keyed by `id(server)`.
41. `:141-160` client capabilities go to every server; `:159` drops `textDocument.diagnostic` in streaming mode.
42. `:185-197` completion `triggerCharacter` prefilter.
43. `:233-234` default route is the primary only.
44. `:274-276` the document state is replaced on re-open (doc-filters' `reset_state` cite).
45. `:290` `KeyError` on `didOpen` without `textDocument`.
46. `:297`, `:306` pull diagnostics are started from the notification hook; `:946`, `:953` run them as tasks.
47. `:327-328` `workDoneProgress/cancel` goes to every server.
48. `:387-413` `on_client_response`; `:408` overlay match by `re.search` on the name.
49. `:425-442` only watchers are tracked, keyed by the raw registration id.
50. `:451-504` push-diagnostics path; `:493-502` its timer.
51. `:513-514` other server notifications are forwarded verbatim.
52. `:552` the `textDocument/diagnostics` typo.
53. `:589-593` last arrival wins in `commands_map`.
54. `:600-610` initialize aggregation timeout.
55. `:629-632` all-error → first arrival; `:635` errors next to successes are dropped silently.
56. `:871-879` `_pushdiags_complete`.
57. `:906` `request_server` for pulls; `:941-953` loop over servers with `diagnosticProvider`.
58. `:1011-1014` `_add_source_attribution`.
59. `:1017-1052` `_process_watcher`; `:1055-1068` `_uri_matches_pattern` uses `PurePosixPath.match` and fails open.
60. `main.py:104-109`, `:147-150`, `:171`; `preset.py:12-34` (config dirs), `:37-68` (`load_preset`), `:49` (`/` means path).
61. `json.py:34-36` (no `Content-Length` → `None`), `:38-39`, `:55-77`; `stdio.py:75-76`, `:104-106`.
62. `presets/vue.py:163-164` (`servers[0]`/`[1]`), `:194-202` (hover and signatureHelp to all capable), `:216` (`create_task(self._broker…)`), `:222`; `presets/tslint.py:67` (`'eslint' in server.name.lower()`).

**Kate v26.08.3 (20)**
63. `lspclientserver.cpp:1723-1737`: `shutdown` and `exit` are both sent without a reply handler.
64. `:1509-1543`: `write()` adds an `id` only when there is a handler, so `shutdown` is id-less.
65. `lspclientserver.h:51`: `TIMEOUT_SHUTDOWN = 200`.
66. `:1921-1931`: `stop()` sends TERM, then KILL.
67. `:1441`: the destructor calls `stop(200, 200)`.
68. `:213-237`: the diagnostic serializer emits range, message, code (string), severity, source, relatedInformation only — no `data`, `tags`, `codeDescription`.
69. `diagnostic_types.h:31-38`: the struct has no `data` member.
70. `:1044-1087`: the parser turns integer codes into strings and ignores `tags`/`data`.
71. `:881-885`: completion `data` is kept as a JSON string.
72. `:1997-2013`: resolve re-parses `data` as object, else array (scalars become `[]`), and sends exactly seven fields.
73. `:2197-2204`: unknown notifications are discarded.
74. `:2249-2313`: `null` replies go to exactly `window/workDoneProgress/create`, `client/registerCapability`, `workspace/semanticTokens/refresh`; other unknown requests get MethodNotFound.
75. `:1407` `MAX_REQUESTS = 5`.
76. `lspclientservermanager.cpp:547-562`: restart sends TERM at 400 ms and KILL at 800 ms.
77. `:604-637`: fail count within 60 s; fewer than 2 → restart.
78. `:1010`: settings parsed with `QJsonDocument::fromJson`.
79. `:878-898`: command resolved through PATH plus `"path"`.
80. `lspclientplugin.cpp:206`: `cmdline.join(" ")`.
81. Kate's `initialize`: no `clientInfo`, no `general.positionEncodings`, `hover.contentFormat [markdown, plaintext]`, `workspace.configuration true`, no `didChangeWatchedFiles`, `rootPath` + `rootUri`.
82. Kate omits `processId` when sandboxed (so core-protocol §2.7 setting rass's pid is harmless).

**LSP 3.18 and Python (14)**
83. "does not support JSON-RPC batch messages" is in 3.18 and not in 3.17.
84. `ServerCancelled` data defaults to `{ retriggerRequest: true }`.
85. Error codes `-32600`, `-32800`, `-32801`, `-32802`, `-32803` as used.
86. A cancelled request must still be answered.
87. `unregisterCapability` really spells the param `unregisterations`.
88. `applyKind` / `applyKindSupport` exist in 3.18 completion.
89. `textDocument/rangesFormatting` and `rangesSupport` exist.
90. `PurePosixPath.match` treats `**` as one segment on 3.10 and 3.15 (E1).
91. `process_group=0` (≥ 3.11) and `preexec_fn=os.setpgrp` (3.10) both give a new group in the same session through `asyncio.create_subprocess_exec` (E5).
92. `PR_SET_PDEATHSIG` via ctypes in `preexec_fn` kills the child when rass is SIGKILLed, on 3.10 and 3.15, with no warning (E5).
93. `killpg(pgid, 0)` succeeds after the leader is reaped while a grandchild lives (E11).
94. `add_signal_handler` + returning `128+signum` gives rc 143 and runs `atexit` (E4).
95. `protect_stdout()` as specified keeps stray prints off the protocol fd; the dup is non-inheritable (E12).
96. Real ruff returns no quick fix without diagnostic `data` — the premise of RA §8 (E10). Both toml-presets examples are valid TOML, and `TOMLDecodeError.lineno/colno` start at 3.14 (E15).

## 6. Questions for the author

1. C-1: is "a silent single target never gets a reply" acceptable for V1? If yes, please say so in D4 instead of "timeouts bound it". If no, who arms the timer at dispatch — core-protocol or response-aggregation?
2. C-3: should `test/rass-originated-request` keep awaiting `request_server` inline? The answer decides which of the two rules in core-protocol §1 is the real one.
3. C-4: is the implicit `**/` prefix part of `lsp_glob` itself (so watchers get it too), or only of doc-filters' matcher? What should a pattern starting with `/` match?
4. C-8: with doc filters, which server owns semantic tokens for a document the initialize-time owner does not handle — nobody (`EMPTY`), or the first admitted server with a legend the client was not told about?
5. C-2: when `exit` is held for a server that has stopped reading, is that server's `exit` simply never delivered and the group killed after `EXIT_GRACE_S + TERM_GRACE_S`? If so, please write that sentence.
6. C-12: in `rass check`, should Ctrl-C produce a partial report or just clean up and exit 130?
7. C-9: should a server that answers and then exits 0 mid-session count as a crash at all, or as an orderly loss with the same cleanup but no Warning?
8. server-spec §4: PDEATHSIG is tied to the thread that forked. Today the fork happens on the loop thread. Is there a guard (a comment or test) against someone moving `launch` into an executor later?

## 7. Disposition audit ("fixed" claims vs reviews A and B)

Added after sections 1–6 were complete. Only `review-A.md` and `review-B.md` were read, and only to check each spec's "Review disposition" rows marked fixed.

**Result.** No "fixed" row is flatly false. Seven rows are only partly true or carry stale text. They add no blocker and change no verdict. Each points to the finding in section 3 that holds the evidence.

### 7.1 Rows that are partly false or stale

| id | Severity | Spec, disposition row | Claimed | What the text does | Evidence | Suggested fix |
|---|---|---|---|---|---|---|
| C-25 | major (same defect as C-5) | crash-isolation, row A-m2 | "Fixed: constants cited by name; every changed scenario listed" | The first half is true: no numeric budget is left in the spec. The second half is false. §6 misses upstream-fixes `errors-visible-at-warn` (b) and says no such scenario exists. Its `crash-report-at-warn` row says the crashing server is s2 and the expectation changes, while logging's own A-m2 row says "crash report scenario uses the primary, so it survives crash-isolation". | crash-isolation lines 150-162; upstream-fixes line 150 ("s2 `--crash-on initialized`: rc 1 and stderr names `s2`"); logging lines 160 and 217. | Fix §6 as in C-5, then make the two A-m2 rows agree. |
| C-26 | major (same defect as C-4) | core-protocol, row A-m5 (E4); doc-filters, row A-m5 / E4 | "fixed: `util.lsp_glob` for watchers"; "Fixed: `util.lsp_glob`, every Python; `PurePosixPath` banned" | The helper is named and `PurePosixPath.match` is gone. But review A's complaint was that watchers silently miss files. With `fullmatch` on the absolute path and no rule for base-less patterns, `*.py`, `*.toml` and `src/**/*.py` match nothing, which is the same symptom. doc-filters adds an implicit `**/` prefix that core-protocol does not have. | core-protocol §5.1 and scenarios `registration-id-namespacing`, `watched-files-per-server`; doc-filters line 92; E1; E10 (ruff registers `**/…` patterns, so real servers hide the gap). | One definition of `lsp_glob` in core-protocol, including base-less and relative patterns (C-4). |
| C-27 | minor | core-protocol, row "A-M3, B-M9"; crash-isolation, row B-M9 | "fixed: dispatcher, writer queues, `HUNG_QUEUE_BYTES`"; "silent-but-reading is out of scope" | The three things the reviews asked for are there: per-server queues, the `request_client` hook rule, and `hung-server-does-not-block`. Three holes remain in the same area. (a) The out-of-scope statement rests on "Timeouts bound its aggregations", which is false (C-1). (b) The same section lets a hook await `request_server` in the dispatcher, with no timeout (C-3). (c) The scenario stops at the `shutdown` reply. The `exit` and stdin-close path with a stalled server is not covered and hangs at HEAD (C-2). | core-protocol lines 79-97, 263; E3, E7. | Fix C-1 to C-3. Extend `hung-server-does-not-block` through `exit` to rc and pid liveness. |
| C-28 | minor | check-command, row "A cross-spec 1" | "Fixed: kate profile sends it" | The profile does send id-less `shutdown` then `exit`. The scenario that should prove it asserts that the server's record shows `shutdown` without an `id`. After U1 that cannot happen. | C-11. | Assert on what the profile wrote, or on the id'd `shutdown` the server received. |
| C-29 | minor | check-command, row B-m4 | "Taken: step 2" | The spec is scheduled at step 2, but `check-hover-sample` and §5.4 need response-aggregation's hover fan-out (step 3). | C-6; `frassum.py:233-234`. | Move that scenario and the per-server hover table to step 3, or make them primary-only. |
| C-30 | nit | core-protocol, row "A-n4, B-M6 … cited"; core-protocol §4.5 and OQ2; crash-isolation OQ4 | Interfaces are cited from CONVENTIONS | Stale text. core-protocol line 181 says `progress_tokens_of` "is not in CONVENTIONS yet", and OQ2 recommends adding it. crash-isolation OQ4 says neither `progress_tokens_of` nor `drop_server` is in CONVENTIONS. Both are there. `un_ns` is cited but cannot be built as described (C-19). | CONVENTIONS lines 134, 143; core-protocol lines 181, 340; crash-isolation line 233. | Delete the two open questions and the "not yet" sentence. |
| C-31 | nit | check-command, row B-m3 | "one file, 13 flags, two profiles" | The flag table has 14 flags: 11 rows plus one row with three pass-through flags. `--files` in the synopsis makes 15, and it has no table row. | check-command lines 76-95. | Correct the count and give `--files` a row. |

### 7.2 Rows checked and found true

- **upstream-fixes:** A-B1 (id-less `shutdown`, raw-wire scenario), A-Q1 (no timer), A-Q2 (rc 0), A-m1 (order and outcome asserts, one scaled bound), A-n2 (192 KiB), A cross-spec 8 (harness H defined once), B-m11 (listed as behaviour change).
- **server-spec:** A-m3 / B-M3 / B-M4 (group not session, PDEATHSIG; E5), A-m7 / B-m2 / B-M6 (exception shapes match CONVENTIONS lines 152-155), A-m16 (`path_prepend` leaves present entries), A-n7, A cross-spec 4 / B-M5, A cross-spec 7, B-M14 (the launch-error line is byte-identical in server-spec line 201 and logging line 158), B-m6 (no `RESERVED_KEYS`, `register_spec_key` or `extra` left), B-m12, B-n3, "rass SIGKILLed" (E5). B-n4 is marked rejected, but the CONVENTIONS sample now uses `s.supports(cap)`, so it is fixed anyway.
- **logging:** A-n2, A-n1 (no "40+" left in any spec), A-m17 (synchronous warn+, signal flush, no `os._exit`; E4), B-M8 (E12), B-M14.
- **core-protocol:** A-B1, "server→rass exceptions" (§1.6 and `server-handler-exception`), A-m1 (also "a signal during a normal reap switches to this schedule"), A-m2 / B-M1 / B-M10 (CONVENTIONS constants; the only "200 ms" left describes Kate), A-m3 / B-M4 (E11), A-m17, A-m18 / B-M7, A-n4 (`pick_error`), B-M2, B-m11.
- **check-command:** A-m7 / B-m2 (only R3 left), A-m8 (deferred, `/bin/sleep` noted), A-m9 (the three replies match Kate's source), A-m11 / B-C4 (no `--print-routes` flag), B-M3 (no `new_session`, no OQ7), B-M6 (names match CONVENTIONS), B-M8 (E12).
- **response-aggregation:** B-M6 / A-n4, B-M7 / A-m18, B-M12 / A cross-spec 2 (one `EMPTY` table), A-M1 (premise confirmed by E10), A-m13, A-m14 (`stats()`; no log-text asserts), A-n3 (`Replace = 1`, `Merge = 2`, shallow merge for `data`, checked against the 3.18 completion page), A-n5, A-m1 (`hover-grace` has a 450 ms margin against an unscaled 150 ms timer, which is acceptable).
- **crash-isolation:** A-m4 (`optional-skip-message` asserts nothing arrives before `initialize`), A cross-spec 1, B-M1, B-M2. B-M12 holds for dead candidates. The dead-LABEL case is C-13.
- **preset-routing:** B-B1 / B-C1 (no own defaults or `DEFAULT_ROUTES`), B-B2 (`color` gone), B-M8 / A-m11, B-m13, A-n7.
- **doc-filters:** A cross-spec 2, A cross-spec 5, A-n7, B-M12, B-m6.
- **toml-presets:** A-M5 / B-B3 (every key row names an owner), B-n3, B-M5 (`settings` and `initialization_options` cut).
- **editor-docs:** A-n6 (`:1010` on 26.08.3), B-n2 (the old OQ3 is gone; the current OQ3 is a different question), A-m11.

### 7.3 Not checked

- Rows marked deferred, moved, rejected, decided, agreed or open. They make no "fixed" claim.
- response-aggregation B-m9 (the upstream issue #35 position) and editor-docs A-Q9 (Neovim 0.12.7 cite). Both need upstream sources I did not fetch.
- response-aggregation A-m10, A-m12, A cross-spec 3, A-Q6, B-B1, B-B2, B-m1; preset-routing A-m10, A-m12, A cross-spec 3, A-M5; doc-filters B-B1, B-M7, B-m7, B §5 OQ9, A cross-spec 3; toml-presets A-m12. I read these sections for sections 2 to 4 and found the problems listed there (C-8, C-13, C-17), but I did not re-check each row against the review text.
