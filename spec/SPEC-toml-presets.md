# Spec: toml-presets — V1

Status: approved 2026-12-04 (round 3: targeted amendments per `spec/revision-decisions.md` R0–R14; round 2 rewrite per D13)

Module id: `toml-presets`, build step 6 (D14). Inherits `spec/CONVENTIONS.md`.
Research: `spec/research/06-editor-integration-logging-toml.md` part (c).

**Principle.** A TOML preset is a strict transliteration of the Python dict form of a preset. The schema is exactly the D13 key set; every key's meaning, defaults and value validation belong to its owner spec. This module owns only: reading the file, `version`, `~`/`${env:NAME}` expansion, discovery of `.toml` files, and turning errors into key-path messages.

## Assumptions

1. `server-spec` has landed: `ServerSpec`, `Preset` (incl. `path_prepend`), `resolve_logic_class(dotted)`, `cmd` only, unknown keys are errors naming the owning module (D9), `optional` (D7). Keys of owners not yet landed are rejected by server-spec ("provided by doc-filters, not available yet").
2. The loader builds the same Python dict a `.py` preset would and runs the same validators. There is no TOML-only path after parsing.
3. `tomllib` exists on Python ≥ 3.11 only; `requires-python` stays `>=3.10`. `logging` protects stdout before presets load.

## Objective

Let users write the common preset (servers, PATH, routes, filters, a bundled logic class) as data. The motivating user has `~/.config/rassumfrassum/kate-*.py` files that are mostly boilerplate: `sys.path.insert` + `import _mason`, a PATH prepend, a list of argv, and a `hover_to_all` class factory.

User stories: **US1** `kate-python.toml` runs the same argv and PATH head as the `.py` file; `hover_to_all` needs no replacement, because response-aggregation merges hover by default from step 3 (R9, R14), and a preset that wants primary-only hover writes `[routes] hover = "primary"`; **US2** a typo gives one line with file, key path and suggestion (a syntax error also gives the line); **US3** on Python 3.10 a TOML preset fails clearly while `.py` presets keep working.

`kate-vue` stays Python (A-Q8): its tsdk lookup (`presets/vue.py:92-131`) is code, and `Vue3Logic` intercepts hover/signature-help.

This is step 6 of the user's preset migration (`capability-map.md` "Preset migration", R14): by then the `globals()` hack (step 0), `setup_path` (step 1, now `path_prepend`) and `hover_to_all` (step 3) are already gone from the `.py` files, so the TOML form only has to carry what is left: servers, PATH, routes, filters.

## Tech Stack (delta)

`tomllib` (3.11+), `difflib`, `re`. No dependency added.

## Commands (delta)

```bash
rass kate-python                          # finds kate-python.toml in the config dirs
rass ./web.toml -- codebook-lsp serve     # path form; CLI servers still appended
rass check kate-python                    # check-command uses the same loader
```

## Project Structure (delta)

```
src/rassumfrassum/tomlpreset.py   NEW (~150 lines): parse, shape, expansion, TOML → dict
src/rassumfrassum/preset.py       discovery of NAME.toml beside NAME.py
```

## Code Style (delta)

Errors are `SpecError` (CONVENTIONS §Exceptions) whose text starts `FILE: key.path: `. The loader passes `origin = f'{path}: servers[{i}]'` (the `ServerSpec.origin` field), so owner validators' messages carry the key path without re-tagging.

## Design

### 1. Schema (exactly D13)

| TOML key | Type | Python form | Owner |
|---|---|---|---|
| `version` | int, must be `1` | — | top level (this spec) |
| `[[servers]]` | array of tables | `servers()` list of dicts | server-spec |
| `servers[].name` / `.cmd` / `.env` / `.cwd` / `.optional` | str / non-empty list of str / table str → str / str / bool | same keys (`optional`: D7) | server-spec |
| `[env] PATH.prepend` | list of str | `Preset.path_prepend` (no-op for an entry already on PATH) | server-spec |
| `logic_class` | str, dotted name | `resolve_logic_class(dotted)` | server-spec |
| `[routes]` | table: family or raw method → route word, `LABEL` or list of labels; `[routes.code-action]` may also carry `to` and a `kinds` table (`KIND_PREFIX`/`"*"` → value), exactly preset-routing's dict form | `routes` | preset-routing |
| `servers[].languages` / `.documents` / `.exclude` | per owner | same keys | doc-filters |
| `servers[].diagnostics.ignore` | list of DiagRule tables | same key | doc-filters |
| `[language_aliases]` | table str → str | `language_aliases` | doc-filters |

- Any other key, at any depth, is an error with a suggestion. Inside `[env]`, only `PATH`; inside `PATH`, only `prepend`.
- `cmd` only: `command` gets "unknown key (did you mean 'cmd'?)", with no alias (B-n3).
- Route values are D8 route words (`primary`, `first`, `all`, `none`) or labels. Whether a word is valid for a family, and `intercepts` conflicts, are preset-routing's checks.
- `logic_class` must be importable from rass's environment (bundled presets, installed packages). Classes defined in user files stay in `.py` presets.
- `--logic-class=X` on the command line overrides a TOML `logic_class`, exactly as it overrides a `.py` preset's (U12).

### 2. Loading

```
load_toml(path):
 1  data = tomllib.load(f)                     # syntax error → FILE:LINE:COL message
 2  check version == 1, top-level keys, [env] shape
 3  expand ~ and ${env:NAME} in cmd[*], cwd, env values, PATH.prepend[*]
 4  build the Python dict form: servers list, routes, language_aliases,
    path_prepend, logic_class (dotted string)
 5  same normaliser/validators as a .py preset (server-spec, preset-routing, doc-filters) → Preset
```

A TOML preset is self-contained: no `extends`, no Python layers, no user code runs during load.

### 3. Expansion

- **`~`**: a string that is exactly `~` or starts with `~/` is expanded with `os.path.expanduser`. `--tsdk=~/x` is not expanded.
- **`${env:NAME}`**: replaced by `os.environ[NAME]`. Unset → `servers[0].cmd[1]: environment variable 'NAME' is not set`.
- Any other `${…}` → `…: only ${env:NAME} is supported`.
- Only the four fields in step 3; patterns, routes and rules are never expanded. `~` goes first; results are not re-scanned.

### 4. Discovery

`rass NAME` and `rass check NAME` use one resolver (`preset.py:37-60`, extended):

1. NAME ending in `.toml` (or containing `/`) is a path.
2. Otherwise, for each config dir in today's order (`preset.py:12-34`), look for `NAME.toml` and `NAME.py`. Both in one dir → `SpecError`: `ambiguous preset 'kate-python': both .toml and .py in DIR; trash one`. First dir with a match wins.
3. Bundled presets stay `.py`. `rass _mason` behaviour is unchanged.

### 5. Errors

| Condition | Message (`FILE: ` prefix omitted) |
|---|---|
| TOML syntax | `LINE:COL: TOML syntax error: <tomllib text>` (`lineno`/`colno` on 3.14+, else parsed from `(at line N, column M)`; when the text has no position, as 3.11–3.13 give `(at end of document)` for an unclosed array or string, the file's last line, column 1) |
| unknown key | `servers[1].comand: unknown key (did you mean 'cmd'?)` |
| wrong type | `servers[0].cmd: expected a list of strings, got a string (use a list)` |
| `version` | `version: required; this rass understands version 1` |
| unset env var / bad `${…}` | §3 |
| owner validation | the owner's message, prefixed by the key path (`servers[2]: …`, `routes.hover: …`). `tomlpreset.py` catches the owner's `SpecError` once (`try/except SpecError`) and re-raises it with the `FILE: routes.<key>: ` or `FILE: servers[i].<key>: ` prefix, exactly once; a message that already carries the prefix (via `origin`) is not prefixed again |

- Line numbers appear **only** for syntax errors. Semantic errors carry the key path, never a guessed line.
- Suggestions: `difflib.get_close_matches(key, allowed, n=1, cutoff=0.6)`.
- The first error stops loading; rass exits 2 before any child starts.

### 6. Python 3.10

If `import tomllib` fails and a `.toml` is resolved: `SpecError` `FILE: TOML presets need Python >= 3.11 (running 3.10.N); use a .py preset`, exit 2. `.py` presets are unaffected, and no `.toml` is opened unless resolved.

### 7. Examples

`kate-python.toml`:

```toml
version = 1

[env]
PATH.prepend = ["~/.local/share/nvim/mason/bin"]

[[servers]]
name = "pyrefly"
cmd = ["pyrefly", "lsp"]
diagnostics.ignore = [{ code = "unused-import" }]   # doc-filters: Ruff owns F401

[[servers]]
name = "ruff"
cmd = ["ruff", "server"]
```

`kate-ts.toml` (replaces `hover_to_all(tslint.TypeScriptLogic)`):

```toml
version = 1
logic_class = "rassumfrassum.presets.tslint.TypeScriptLogic"   # ESLint configuration
servers = [                                    # inline form; same data as [[servers]]
  { name = "vtsls", cmd = ["vtsls", "--stdio"] },
  { name = "eslint", cmd = ["vscode-eslint-language-server", "--stdio"] },
  { name = "tailwind", cmd = ["tailwindcss-language-server", "--stdio"], exclude = [{ pattern = "**/node_modules/**" }] },
]                                              # tailwind `exclude`: doc-filters; one line per table (TOML 1.0)

[env]
PATH.prepend = ["~/.local/share/nvim/mason/bin"]

[routes]   # hover already merges (D8); FIRST family + "all" = first non-empty (D8)
signature-help = "all"
```

## Behaviour changes

(R0) `capability-map.md` §Behaviour changes is built from this section and is the single sign-off list.

**(a) User-visible changes**

- `rass NAME` and `rass check NAME` also find `NAME.toml` in the config dirs; `rass ./x.toml` loads a file. Bundled presets stay `.py`.
- **New error:** `NAME.toml` and `NAME.py` in the same config dir → `SpecError` `ambiguous preset 'NAME': both .toml and .py in DIR; trash one`, exit 2. Today the `.toml` file is ignored.
- A user `NAME.toml` shadows a bundled `NAME.py` preset, as a user `NAME.py` already does.
- On Python 3.10, resolving a `.toml` preset fails with the §6 message, exit 2; `.py` presets are unaffected.

**(b) Existing scenarios whose expectations change at this step**

None. `python-preset`, `vue`, `tslint` and every scenario from earlier modules stay green unedited; no scenario has a `.toml` beside a `.py` in a config dir.

## Testing Strategy

Loader scenarios are `run.sh` + a Python script with plain asserts, with `XDG_CONFIG_HOME` and `HOME` set to temp dirs so real presets are never read. On 3.10 every TOML scenario except `toml-py310` exits 77.

| Scenario | Asserts |
|---|---|
| `toml-preset-basic` | `rass ./p.toml` with two toy servers: initialize, hover, shutdown; both answered; rc 0. |
| `toml-equivalence` | For pairs `x.toml` / `x.py` with the same content (servers, env, cwd, optional, path_prepend, routes, selectors, ignore, aliases, logic_class): the resulting `Preset`s are equal, `logic_class` by identity. Keys of owners not yet landed: skip that pair (77-style per case). |
| `toml-validate-errors` | One bad file per §5 row: exact message incl. key path and suggestion; syntax error carries `LINE:COL` (sample: a duplicate key, which has a position on every Python; an unclosed array gives the last line, column 1 on 3.11–3.13); semantic errors carry none; `command` → suggests `cmd`; `[options]`, `extends`, `[vars]`, `PATH.append` → unknown key; `rass ./bad.toml` exits 2 with the message on stderr at `--log-level silent`. |
| `toml-expand` | `~` and `~/x` expanded, `--tsdk=~/x` not; `${env:FOO}` substituted; unset var and `${foo}` errors; patterns untouched. |
| `toml-discovery` | XDG dir beats `~/.config`; `.toml` + `.py` in one dir → ambiguity error; user `.toml` beats bundled `.py`; `./y.toml` is a path. |
| `toml-path-prepend` | A server whose `cmd[0]` exists only in the prepended dir launches; prepending an entry already on PATH leaves PATH unchanged. |
| `toml-py310` | `sys.modules['tomllib'] = None`: exact §6 message, exit 2; a `.py` preset still loads. Runs on every CI Python. |

Existing scenarios (`python-preset`, `vue`, `tslint`) stay green unedited.

## Boundaries

- **Always:** add a key only when its owner spec defines it in the Python form, with the same name; route all validation through the owners.
- **Ask first:** adding `tomli`, raising `requires-python`, bundling `.toml` presets, accepting key aliases.
- **Never:** shell or command expansion; `eval`/`exec`; import user code during TOML load; silently prefer `.toml` or `.py` when both exist.

## Success Criteria

1. `rass NAME` finds `NAME.toml` per §4 (`toml-discovery`).
2. A TOML preset runs a session equivalent to the `--` form (`toml-preset-basic`).
3. Every §1 key produces the same `Preset` as its Python form (`toml-equivalence`).
4. Every key outside §1 is rejected with a key path and, within cutoff, a suggestion; only syntax errors carry a line number (`toml-validate-errors`).
5. Config errors exit 2 before any child starts and are visible at every log level.
6. `~` and `${env:NAME}` are the only expansions (`toml-expand`).
7. `PATH.prepend` behaves as server-spec's `path_prepend`, including no-op for an existing entry (`toml-path-prepend`).
8. Without `tomllib`, the §6 message and exit 2; `.py` presets unaffected (`toml-py310`, CI 3.10).
9. Manual: the §7 files, copied to the config dir after trashing the `.py`, launch the same argv and PATH head as today's `kate-python.py`/`kate-ts.py` (`spec/research/lspprobe.py`, then Kate).
10. ruff, basedpyright and `test/run-all.sh` green on all CI platforms; no existing scenario edited.

## Out of Scope (Deferred)

- `extends` (all forms), mixins and self-extension: Python layers stay opaque; multi-level merging is a configuration language (B-M13). Mixed-chain `[env]` ordering (A-m16) is moot without it.
- `[vars]` and `call = "module:func"`: runs user code at load; `kate-vue` stays Python instead.
- `servers_mode`, `replaces`, `patch`: only meaningful with `extends`. PATH `strip`, `append`: no user story.
- PATH `strip_rass_python` (A-m15, #48): wrong under a system interpreter (would strip `/usr/bin`); #48 is attributed to nixpkgs packaging.
- `initialization_options`, `settings`: Kate already sends settings; the `rass` overlay covers per-server overrides.
- `[options]`: no 1:1 mapping decided; log level and log file use CLI flags or `RASS_LOG_*` env vars.
- Semantic-error line locator: key paths are reliable; raw-text scans are not (dotted keys).
- `description`, `${preset_dir}`, a `$${` escape, bundled `.toml`, JSON Schema: no consumer in V1.
- `tomli` fallback on 3.10: an extra untested path; 3.10 users keep `.py` presets.

## Open Questions

1. ~~`code-action` `kinds` in TOML?~~ **Resolved (round 2):** yes. It is part of preset-routing's dict form, so the 1:1 rule includes it; kate-python's organize-imports → ruff story needs it. D13 amended.
2. **Python form of `path_prepend`.** server-spec owns it; the module-level name in `.py` presets must match. *Recommended:* `path_prepend = [...]`, mirrored here as `[env] PATH.prepend` per D13.
3. **Collect several errors or stop at the first?** *Recommended:* stop at the first in V1; owner validators already raise on the first.

## Review disposition

| Finding | Action | Where |
|---|---|---|
| A-M5, B-B3, B-C5 | Fixed: schema = exactly D13, each key cites its owner | Principle, §1 |
| B-M13, A missing-scope (`call`) | Fixed: cut to D13 | Deferred |
| A-m15 | Deferred with reason (`/usr/bin` case) | Deferred |
| A-m16 | Moot without `extends`; `prepend` is no-op when present | Deferred, SC 7 |
| A-Q8 | Answered: `kate-vue` stays Python | Objective |
| A-m12 | Fixed: example uses `signature-help = "all"` as D8 defines it | §7 |
| B-n3 | Fixed: `cmd` only, no alias, no hint table | §1 |
| B-M5, A cross-spec 4, B §5 OQ2 | Fixed: `optional` serialised only (D7); `settings`/`initialization_options` cut | §1, Deferred |
| A-n7 | Fixed: `Preset` owned by server-spec | Assumption 1 |
| C-16 (`LINE:COL` with no position on 3.11–3.13) | Fixed: last line, column 1; test sample is a duplicate key (R12) | §5, `toml-validate-errors` |
| D-05, D §3.4 (no behaviour-change rows; `.toml`/`.py` ambiguity) | Fixed: Behaviour changes section (R0) | Behaviour changes |
| D §4 missing 1 (preset migration), R14 | Fixed: US1 no longer turns `hover_to_all` into a route; step 6 of the migration cited | Objective |
| D §5 (OQ3 stop at first error) | Agreed; unchanged | OQ3 |
| C §7.2 (A-M5 / B-B3, B-n3, B-M5 rows) | Checked true by review C; no change | — |
