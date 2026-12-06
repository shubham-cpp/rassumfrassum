# Spec Delta: global-config — V1

Status: approved 2026-12-06 (open questions resolved: rass.toml; warn on 3.10; PATH.append included)

Module id: `global-config`, after step 6 (depends on `toml-presets`, `server-spec`, `check-command`). Inherits `spec/CONVENTIONS.md`.

## Objective

One user file sets PATH for **every** rass run, not just for presets that repeat a `PATH.prepend` line. Motivating case: Mason's `bin` (`~/.local/share/nvim/mason/bin`) is on neither the shell nor the desktop PATH. Today the four `kate-*.toml` presets and `kate-vue.py` each spell it out. The built-in presets (`rass python`), ad-hoc servers (`rass -- pyrefly lsp`) and `rass check -- …` cannot find Mason's servers at all.

User stories:
- **US1:** with `[env] PATH.prepend = ["~/.local/share/nvim/mason/bin"]` in the global file, `rass python`, `rass -- pyrefly lsp` and `rass check -- vtsls --stdio` all find Mason's executables, from a terminal and from Kate.
- **US2:** the user's presets drop their own Mason line and behave the same.
- **US3:** `rass check` says which PATH entries came from the global file and which from the preset.
- **US4:** a broken global file never leaves Kate without a language server unexplained: the error names the file and key.

## Current Behavior

`Preset.path_prepend` (SPEC-server-spec, SPEC-toml-presets §1) is applied by `preset._apply_path_prepend` while the preset loads. There is no file rass reads on every run. Preset lookup searches `_get_config_dirs()`: `$XDG_CONFIG_HOME/rassumfrassum`, `~/.config/rassumfrassum`, `~/.rassumfrassum`.

## New Behavior

### 1. File and lookup

- The file is `rass.toml`, in the first of `_get_config_dirs()` that contains one. Only one file is read; there is no merging across directories.
- `rass.toml` is **not** a preset. `rass rass` finds no preset named `rass`, and discovery skips that file name. (`config.toml` was rejected because `rass config` is a plausible preset name.)
- **Overrides:**
  - `RASS_CONFIG=FILE` uses FILE instead of the lookup. `RASS_CONFIG=` (empty) reads no file.
  - `--no-config`, on `rass` and on `rass check`, reads no file. It wins over `RASS_CONFIG`.
- **Tests:** the test harness (`test/env.sh`) exports `RASS_CONFIG=`, so a developer's own file cannot change any scenario's outcome.

### 2. Schema (V1)

```toml
# ~/.config/rassumfrassum/rass.toml
version = 1

[env]
PATH.prepend = ["~/.local/share/nvim/mason/bin"]
PATH.append  = []
```

| Key | Type | Meaning |
|---|---|---|
| `version` | int, must be `1` | as SPEC-toml-presets |
| `[env] PATH.prepend` | list of str | Put the entries at the head of PATH, first entry first. An entry already on PATH is left where it is (same rule as `_apply_path_prepend`). |
| `[env] PATH.append` | list of str | Add the entries to the end of PATH unless they are already on it. Use it for a directory that must not shadow system tools. |

- **Unknown keys** are errors, with a key path and a closest-key suggestion, using SPEC-toml-presets §5 wording, e.g. `rass.toml: env.PATH.prepnd: unknown key (did you mean 'prepend'?)`.
- **Expansion:** `~` and `${env:NAME}` are expanded in both lists, exactly as SPEC-toml-presets §3 does.

### 3. Order of application

1. Take the base environment: the inherited one, or `rass check --env-from-systemd`, or `rass check --path`.
2. Apply the global `PATH.prepend`, then the global `PATH.append`.
3. Load the preset, which applies its own `path_prepend`.

Because the preset applies its list last, its entries end up ahead of the global ones; a preset can therefore still put a different directory first. An entry that both lists name stays where the global step put it.

The global file applies to every launch form: a user preset, a bundled preset, `--` servers only, and a preset plus `--` servers.

### 4. Errors and Python 3.10

- **Syntax error, unknown key or bad type:** this is fatal at startup in rass and in `rass check`, with the same one-line `FILE: key.path: message` form preset errors use. An editor shows the message the same way it shows a broken preset. Silently ignoring the file was rejected (US4).
- **Python 3.10, where `tomllib` is missing:** if a file exists, rass logs one warning (`rass.toml ignored: TOML needs Python 3.11+`) and continues without it. `rass check` reports this as a WARN finding, `GLOBAL_CONFIG_IGNORED`.
  - It is a warning rather than an error because 3.10 users with only `.py` presets must keep working (SPEC-toml-presets §6, US3).
- **`RASS_CONFIG=FILE` with FILE missing** is an error.

### 5. `rass check`

- **Text report:** a new header line, `config: /path/rass.toml` (or `config: none` / `config: disabled`).
- **PATH lines:** the existing `PATH added by preset:` line keeps its meaning. A new `PATH added by config:` line lists the global entries, both prepended and appended.
- **JSON:**
  - `env.config` holds `{ "path": str | null, "source": "lookup" | "RASS_CONFIG" | "disabled" | "none" }`.
  - `env.path_added_by_config` holds `{ "prepend": [...], "append": [...] }`.
  - `path_before_preset` becomes the PATH after the config step. `env.path_before_config` holds the PATH before it.
  - This is an additive change to schema `rass-check/1`.

## Success Criteria

1. A `--` launch with only `[env] PATH.prepend = [DIR]` in `RASS_CONFIG` resolves a toy server found only in DIR. The same run with `--no-config` fails with the existing `not found in PATH=` error.
2. A bundled preset run (`rass python`-shaped, using a toy preset path) sees DIR at the head of PATH.
3. Order: global prepend `[A]` plus preset `path_prepend` `[B]` gives `B:A:…`. Global append `[C]` gives `…:C`. An entry already on PATH does not move.
4. `rass.toml` in a config directory is never found as a preset. `rass rass` gives the usual "preset 'rass' not found".
5. **Errors:** an unknown key, a wrong type, `version = 2` and a syntax error each give one line naming the file and key path (and line and column for syntax errors). rass exits non-zero before any server starts.
6. On 3.10 a present `rass.toml` gives the warning, and the run proceeds. `rass check` shows `GLOBAL_CONFIG_IGNORED`.
7. `rass check` text and JSON show the config path, its source and the PATH it added. `--env-from-systemd` plus the config shows the entries added to the systemd PATH.
8. With the test harness exporting `RASS_CONFIG=`, the full suite is unchanged on both lanes, even with a `rass.toml` in the developer's own config directory.
9. **Docs:** a README section and a `doc/editors.md` section covering the file, the schema, the precedence order, and the Mason example. The `kate-desktop-path` troubleshooting entry names `rass.toml` first.
10. **Lint and types:** ruff, format and basedpyright are clean.

## Boundaries (delta)

- **Ask first:** editing the user's `~/.config/rassumfrassum` to add `rass.toml` and remove the per-preset Mason lines. This is a separate, optional migration task, like TP-9.
- **Never:** reading the global file from the preset-discovery path; changing the meaning of preset `path_prepend`.

## Out of Scope (Deferred)

- **Other environment variables** (`[env] NAME = value`): deferred because no current need, and preset `env` already covers per-server variables.
- **Global defaults** for `--log-level`, `--stream-diagnostics` and routes: possible V2 once there is a precedence story for CLI vs global vs preset.
- **Per-directory or per-project config files:** deferred.
- **A `.py` form of the global file:** deferred. The global file is data only.

## Open Questions

1. **File name:** `rass.toml`, or `config.toml` with `config` reserved as a preset name? Recommended: `rass.toml`.
2. **3.10 behaviour:** warn and continue, or fatal error? Recommended: warn.
3. **`PATH.append`:** include it in V1, or prepend only? Recommended: include it. It is small, and it lets Mason be found without shadowing a system `ruff`.
