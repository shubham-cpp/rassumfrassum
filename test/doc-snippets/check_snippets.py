"""Check the pasteable snippets and links in rass's user docs.

Usage: check_snippets.py [FILE...]   (default: README.md doc/editors.md)

Every fenced block with a `<!-- snippet: NAME key=value ... -->` marker
on the line above is parsed by its `lang=`.  Global checks: orphan
markers, reference links defined and used, in-page anchors resolve, and
no forbidden (stale) strings.  Prints FILE:LINE: problems and exits 1 if
there are any; skipped blocks are reported but do not fail.

argv lint: every rass command line in a snippet (Kate `command`, Eglot
and Neovim string lists, Helix `command` + `args`, and lines of any
sh/bash block starting `rass` or `python3 -m rassumfrassum`) may use
only the flags of `rass --help` (or `rass check --help` after `check`),
with a valid value for flags with choices, and a bundled preset.  The
marker attribute `preset=user` allows a user preset (name or path).
Flags of either `--help` that the files never mention are printed as
"undocumented flag", without failing.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_FILES = ('README.md', 'doc/editors.md')

FORBIDDEN = (
    r'presets\.py',
    r'\btest\.py',
    r'ts-preset',
    r'default: enabled',
    r'enabled \(the default\)',
    r'--print-routes',
    r'--no-restart',
    r'--log-file auto',
)

MARKER = re.compile(r'<!--\s*snippet:\s*(.*?)\s*-->')
FENCE = re.compile(r'^\s*(```+|~~~+)')
REF_DEF = re.compile(r'^\s{0,3}\[([^\]]+)\]:\s*\S')
FULL_REF = re.compile(r'\]\[([^\]]+)\]')  # [text][label], text may nest
COLLAPSED_REF = re.compile(r'\[([^\]\[]+)\]\[\]')  # [label][]
SHORT_REF = re.compile(r'\[([^\]\[]+)\](?![\[(:])')  # [label]
ANCHOR_LINK = re.compile(r'\]\(#([^)\s]+)\)')
EXPLICIT_ANCHOR = re.compile(r'<a\s+name=["\']?([^"\'\s>]+)|\bid="([^"]+)"')
HEADING = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
CHECK_PARENS = (
    '(progn (find-file (car command-line-args-left))'
    ' (emacs-lisp-mode) (check-parens))'
)
INLINE_CODE = re.compile(r'`[^`]*`')
HOME_NAME = re.compile(r'/home/([^/"\s]+)')
SHELL_LANGS = ('sh', 'bash', 'shell', 'console')
# A rass argv as a list of string literals: Eglot/lsp-mode, Neovim
ELISP_ARGV = re.compile(r'"rass"((?:\s+"[^"]*")*)')
LUA_ARGV = re.compile(r"""['"]rass['"]((?:\s*,\s*['"][^'"]*['"])*)""")
STRING_LIT = re.compile(r"""['"]([^'"]*)['"]""")
PRESETS_DIR = REPO / 'src' / 'rassumfrassum' / 'presets'


class Options:
    """The flags of one `--help`: name -> (takes a value, choices)."""

    def __init__(self, help_text: str) -> None:
        self.flags: dict[str, tuple[bool, list[str] | None]] = {}
        for line in help_text.splitlines():
            if not line.startswith('  -'):
                continue
            spec = re.split(r'\s{2,}', line.strip())[0]
            for part in spec.split(', '):
                name, _, meta = part.partition(' ')
                choices = None
                if m := re.fullmatch(r'\{([^}]*)\}', meta):
                    choices = m.group(1).split(',')
                self.flags[name] = (bool(meta), choices)


def rass_help(*sub: str) -> str | None:
    """`rass [SUB] --help` from this tree (env.sh's PYTHONPATH)."""
    env = dict(os.environ)
    src = str(REPO / 'src')
    env['PYTHONPATH'] = src + os.pathsep + env.get('PYTHONPATH', '')
    p = subprocess.run(
        [sys.executable, '-m', 'rassumfrassum', *sub, '--help'],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    return p.stdout if p.returncode == 0 else None


class ArgvLint:
    def __init__(self) -> None:
        main, check = rass_help(), rass_help('check')
        self.ok = main is not None and check is not None
        self.main = Options(main or '')
        self.check = Options(check or '')
        self.presets = {
            f.stem
            for f in PRESETS_DIR.glob('*.py')
            if not f.stem.startswith('_')
        }

    def lint(
        self, where: str, argv: list[str], user: bool, rep: Report
    ) -> None:
        opts, positional, i = self.main, 0, 1
        while i < len(argv):
            tok = argv[i]
            i += 1
            if tok == '--':
                return  # server command lines follow
            if tok.startswith('-'):
                name, eq, value = tok.partition('=')
                if name not in opts.flags:
                    rep.fault(where, f'argv lint: unknown flag {name}')
                    continue
                takes, choices = opts.flags[name]
                if takes and not eq and i < len(argv):
                    value = argv[i]
                    i += 1
                if choices and value not in choices:
                    rep.fault(
                        where,
                        f'argv lint: {name} {value!r} is not one of'
                        f' {", ".join(choices)}',
                    )
            elif tok == 'check' and opts is self.main and positional == 0:
                opts = self.check
            else:
                positional += 1
                if positional == 1 and not user and tok not in self.presets:
                    rep.fault(
                        where,
                        f"argv lint: preset '{tok}' is not bundled (mark"
                        ' the snippet preset=user if it is a user preset)',
                    )


def is_rass(word: str) -> bool:
    return os.path.basename(word) == 'rass'


def find_argvs(lang: str, text: str, data: object = None) -> list[list[str]]:
    """Every rass argv in a block of LANG (DATA: its parsed JSON/TOML)."""
    out: list[list[str]] = []
    if lang == 'elisp':
        for m in ELISP_ARGV.finditer(text):
            out.append(['rass', *re.findall(r'"([^"]*)"', m.group(1))])
    elif lang == 'lua':
        for m in LUA_ARGV.finditer(text):
            out.append(['rass', *STRING_LIT.findall(m.group(1))])
    elif lang in SHELL_LANGS:
        for line in text.replace('\\\n', ' ').splitlines():
            try:
                words = shlex.split(line.removeprefix('$ '), comments=True)
            except ValueError:
                continue
            if words and is_rass(words[0]):
                out.append(words)
            elif words[1:3] == ['-m', 'rassumfrassum']:
                out.append(['rass', *words[3:]])
    elif lang in ('json', 'toml'):
        stack = [data]
        while stack:
            d = stack.pop()
            if isinstance(d, dict):
                stack += d.values()
                cmd, args = d.get('command'), d.get('args', [])
                if isinstance(cmd, list) and cmd and is_rass(str(cmd[0])):
                    out.append([str(a) for a in cmd])
                elif isinstance(cmd, str) and is_rass(cmd):
                    out.append(['rass', *map(str, args)])
    return out


class Report:
    def __init__(self) -> None:
        self.faults: list[str] = []
        self.skips: list[str] = []

    def fault(self, where: str, msg: str) -> None:
        self.faults.append(f'{where}: {msg}')

    def skip(self, where: str, msg: str) -> None:
        self.skips.append(f'{where}: skip: {msg}')


def parse_attrs(text: str) -> tuple[str, dict[str, str]]:
    words = shlex.split(text)
    name = words[0] if words else ''
    attrs = {}
    for w in words[1:]:
        key, _, value = w.partition('=')
        attrs[key] = value
    return name, attrs


def slugify(heading: str) -> str:
    """GitHub's heading anchor: lowercase, drop punctuation, spaces to '-'."""
    text = re.sub(r'<[^>]+>', '', heading)
    text = re.sub(r'\[([^\]]*)\](\([^)]*\)|\[[^\]]*\])?', r'\1', text)
    text = text.replace('`', '').lower()
    text = re.sub(r'[^\w\- ]', '', text)
    return text.replace(' ', '-')


def blocks(lines: list[str]):
    """Yield (start, end, fence_line_index) for fenced code blocks."""
    i = 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        fence = m.group(1)
        j = i + 1
        while j < len(lines) and not lines[j].strip().startswith(fence):
            j += 1
        yield i, j
        i = j + 1


def run_tool(argv: list[str], text: str, suffix: str) -> str | None:
    """Run argv + [tmpfile]; return an error message or None."""
    with tempfile.NamedTemporaryFile('w', suffix=suffix, delete=False) as f:
        f.write(text)
    try:
        p = subprocess.run(
            [*argv, f.name], capture_output=True, text=True, check=False
        )
    finally:
        Path(f.name).unlink()
    if p.returncode == 0:
        return None
    out = (p.stderr or p.stdout).strip().splitlines()
    return out[-1] if out else f'exit {p.returncode}'


def check_kate_settings(where: str, data: object, rep: Report) -> None:
    servers = data.get('servers') if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        rep.fault(where, 'kate-settings: no "servers" object')
        return
    for lang, entry in servers.items():
        if not isinstance(entry, dict):
            rep.fault(where, f'kate-settings: servers.{lang} is not an object')
            continue
        cmds = [('', entry)] if 'command' in entry else []
        if isinstance(entry.get('servers'), dict):  # Kate >= 27
            cmds += [
                (f'.servers.{k}', v)
                for k, v in entry['servers'].items()
                if not (isinstance(v, dict) and v.get('disabled') is True)
            ]
        if not cmds:
            rep.fault(where, f'kate-settings: servers.{lang} has no command')
        for sub, e in cmds:
            cmd = e.get('command') if isinstance(e, dict) else None
            if not (
                isinstance(cmd, list)
                and cmd
                and all(isinstance(a, str) for a in cmd)
            ):
                rep.fault(
                    where,
                    f'kate-settings: servers.{lang}{sub}.command is not'
                    ' a list of strings',
                )


def check_block(
    where: str, attrs: dict[str, str], text: str, rep: Report
) -> object:
    """Check one marked block; return its parsed JSON or TOML data."""
    lang = attrs.get('lang', '')
    data = None
    if lang == 'json':
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            rep.fault(where, f'invalid JSON: {e}')
            return None
        if attrs.get('kind') == 'kate-settings':
            if '//' in re.sub(r'"[a-z]+://', '"', text):
                rep.fault(where, 'kate-settings: contains "//"')
            check_kate_settings(where, data, rep)
        for name in HOME_NAME.findall(text):
            if name != 'USER':
                rep.fault(where, f'/home/{name}: use /home/USER')
    elif lang == 'toml':
        try:
            import tomllib
        except ImportError:
            rep.skip(where, 'TOML needs Python >= 3.11')
            return None
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            rep.fault(where, f'invalid TOML: {e}')
    elif lang == 'lua':
        if not shutil.which('luac'):
            rep.skip(where, 'luac not found')
            return None
        if err := run_tool(['luac', '-p'], text, '.lua'):
            rep.fault(where, f'invalid Lua: {err}')
    elif lang == 'elisp':
        if not shutil.which('emacs'):
            rep.skip(where, 'emacs not found')
            return None
        err = run_tool(
            [
                'emacs',
                '--batch',
                '--eval',
                CHECK_PARENS,
            ],
            text,
            '.el',
        )
        if err:
            rep.fault(where, f'unbalanced elisp: {err}')
    elif lang == 'python':
        try:
            ast.parse(text)
        except SyntaxError as e:
            rep.fault(where, f'invalid Python: line {e.lineno}: {e.msg}')
    elif lang not in (*SHELL_LANGS, 'text'):
        rep.skip(where, f'no checker for lang={lang!r}')
    return data


def check_file(
    path: Path, shown: str, rep: Report, lint: ArgvLint | None
) -> None:
    lines = path.read_text(encoding='utf-8').splitlines()
    code = [False] * len(lines)
    fences = {}
    for start, end in blocks(lines):
        fences[start] = end
        for k in range(start, min(end + 1, len(lines))):
            code[k] = True

    # Snippet markers
    marked: set[int] = set()
    for i, line in enumerate(lines):
        if code[i] or not (m := MARKER.search(line)):
            continue
        where = f'{shown}:{i + 1}'
        nxt = i + 1
        if nxt not in fences:
            rep.fault(where, 'orphan snippet marker (no fenced block below)')
            continue
        _, attrs = parse_attrs(m.group(1))
        body = '\n'.join(lines[nxt + 1 : fences[nxt]])
        data = check_block(where, attrs, body, rep)
        marked.add(nxt)
        if lint:
            user = attrs.get('preset') == 'user'
            for argv in find_argvs(attrs.get('lang', ''), body, data):
                lint.lint(where, argv, user, rep)

    # Unmarked shell blocks: their rass lines are linted too
    for start, end in fences.items():
        info = FENCE.sub('', lines[start]).strip()
        if lint and start not in marked and info in SHELL_LANGS:
            body = '\n'.join(lines[start + 1 : end])
            for argv in find_argvs(info, body):
                lint.lint(f'{shown}:{start + 1}', argv, False, rep)

    # Prose only from here on
    prose = [
        (i, INLINE_CODE.sub('', line))
        for i, line in enumerate(lines)
        if not code[i]
    ]

    # Reference links
    defs: dict[str, int] = {}
    for i, line in prose:
        if m := REF_DEF.match(line):
            defs.setdefault(m.group(1).lower(), i)
    used: set[str] = set()
    for i, line in prose:
        if REF_DEF.match(line):
            continue
        for label in FULL_REF.findall(line) + COLLAPSED_REF.findall(line):
            used.add(label.lower())
            if label.lower() not in defs:
                rep.fault(f'{shown}:{i + 1}', f'undefined reference [{label}]')
        rest = COLLAPSED_REF.sub('', FULL_REF.sub(']', line))
        for text in SHORT_REF.findall(rest):
            used.add(text.lower())
    for label, i in sorted(defs.items(), key=lambda kv: kv[1]):
        if label not in used:
            rep.fault(f'{shown}:{i + 1}', f'unused reference [{label}]')

    # In-page anchors
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for i, line in prose:
        if m := HEADING.match(line):
            slug = slugify(m.group(2))
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            anchors.add(slug if n == 0 else f'{slug}-{n}')
        for a, b in EXPLICIT_ANCHOR.findall(line):
            anchors.add(a or b)
    for i, line in prose:
        for target in ANCHOR_LINK.findall(line):
            if target not in anchors:
                rep.fault(f'{shown}:{i + 1}', f'dangling anchor #{target}')

    # Forbidden strings (anywhere, code included)
    for i, line in enumerate(lines):
        for pat in FORBIDDEN:
            if re.search(pat, line):
                rep.fault(f'{shown}:{i + 1}', f'forbidden string /{pat}/')


def main(argv: list[str]) -> int:
    root = Path.cwd() if argv else REPO
    names = argv or list(DEFAULT_FILES)
    rep = Report()
    lint: ArgvLint | None = ArgvLint()
    if not lint.ok:
        rep.skip(
            'argv lint', 'rass --help failed (cannot import rassumfrassum?)'
        )
        lint = None
    texts = []
    for name in names:
        path = (root / name) if not Path(name).is_absolute() else Path(name)
        if not path.exists():
            rep.skip(name, 'file not found')
            continue
        texts.append(path.read_text(encoding='utf-8'))
        check_file(path, name, rep, lint)
    if lint:
        everything = '\n'.join(texts)
        flags = sorted({*lint.main.flags, *lint.check.flags})
        for flag in flags:
            documented = re.search(re.escape(flag) + r'(?![\w-])', everything)
            if flag.startswith('--') and flag != '--help' and not documented:
                print(f'note: undocumented flag {flag}')
    for line in rep.skips + rep.faults:
        print(line)
    print(f'doc-snippets: {len(rep.faults)} fault(s), {len(rep.skips)} skip(s)')
    return 1 if rep.faults else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
