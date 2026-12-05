"""Check the pasteable snippets and links in rass's user docs.

Usage: check_snippets.py [FILE...]   (default: README.md doc/editors.md)

Every fenced block with a `<!-- snippet: NAME key=value ... -->` marker
on the line above is parsed by its `lang=`.  Global checks: orphan
markers, reference links defined and used, in-page anchors resolve, and
no forbidden (stale) strings.  Prints FILE:LINE: problems and exits 1 if
there are any; skipped blocks are reported but do not fail.
"""

from __future__ import annotations

import json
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
) -> None:
    lang = attrs.get('lang', '')
    if lang == 'json':
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            rep.fault(where, f'invalid JSON: {e}')
            return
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
            return
        try:
            tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            rep.fault(where, f'invalid TOML: {e}')
    elif lang == 'lua':
        if not shutil.which('luac'):
            rep.skip(where, 'luac not found')
            return
        if err := run_tool(['luac', '-p'], text, '.lua'):
            rep.fault(where, f'invalid Lua: {err}')
    elif lang == 'elisp':
        if not shutil.which('emacs'):
            rep.skip(where, 'emacs not found')
            return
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
    elif lang not in ('sh', 'bash', 'shell', 'text'):
        rep.skip(where, f'no checker for lang={lang!r}')


def check_file(path: Path, shown: str, rep: Report) -> None:
    lines = path.read_text(encoding='utf-8').splitlines()
    code = [False] * len(lines)
    fences = {}
    for start, end in blocks(lines):
        fences[start] = end
        for k in range(start, min(end + 1, len(lines))):
            code[k] = True

    # Snippet markers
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
        check_block(where, attrs, body, rep)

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
    for name in names:
        path = (root / name) if not Path(name).is_absolute() else Path(name)
        if not path.exists():
            rep.skip(name, 'file not found')
            continue
        check_file(path, name, rep)
    for line in rep.skips + rep.faults:
        print(line)
    print(f'doc-snippets: {len(rep.faults)} fault(s), {len(rep.skips)} skip(s)')
    return 1 if rep.faults else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
