"""Per-server document selectors and diagnostic filters (doc-filters).

Pure: no I/O and no dependency on the multiplexer.  Patterns go through
`util.glob_matches` only, so anchoring follows core-protocol's rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

from .serverspec import SpecError
from .util import glob_matches

# Matching only: the forwarded languageId is never rewritten.
LANGUAGE_ALIASES: dict[str, str] = {
    'sh': 'shellscript',
    'bash': 'shellscript',
    'zsh': 'shellscript',
    'c-sharp': 'csharp',
    'js': 'javascript',
    'jsx': 'javascriptreact',
    'js-jsx': 'javascriptreact',
    'ts': 'typescript',
    'tsx': 'typescriptreact',
    'py': 'python',
}

_DRIVE = re.compile(r'^/[A-Za-z]:(/|$)')


class DocKey(NamedTuple):
    uri: str
    language_id: str


@dataclass(frozen=True)
class DocumentFilter:
    """LSP TextDocumentFilter: every key that is set must match."""

    language: str | None = None
    scheme: str | None = None
    pattern: str | None = None


@dataclass(frozen=True)
class Selector:
    """`include` None means every document; `exclude` wins over it."""

    include: tuple[DocumentFilter, ...] | None = None
    exclude: tuple[DocumentFilter, ...] = ()


# Server-entry keys this module owns.
DOC_KEYS = ('languages', 'documents', 'exclude', 'diagnostics')
_FILTER_KEYS = ('language', 'scheme', 'pattern')
_DEFERRED = 'deferred to doc-dedup, not available'


@dataclass(frozen=True)
class DocConfig:
    """A server's doc-filters config: its selector and diagnostic rules."""

    selector: Selector | None = None
    ignore: tuple[DiagRule, ...] = ()


@dataclass(frozen=True)
class DiagRule:
    """One `diagnostics.ignore` rule: every field that is set must
    match (SPEC-doc-filters §6)."""

    code: tuple[str | int, ...] | None = None
    source: re.Pattern | None = None
    severity: frozenset[int] | None = None
    tags: frozenset[int] | None = None
    message: re.Pattern | None = None
    documents: tuple[DocumentFilter, ...] | None = None


SEVERITIES = {'error': 1, 'warning': 2, 'information': 3, 'hint': 4}
_RULE_KEYS = ('code', 'source', 'severity', 'tags', 'message', 'documents')
RAIL = (
    'refusing a rule that can hide errors without naming a code; '
    "add severity: ['warning','information','hint']"
)


def canon(language: str, aliases: dict[str, str]) -> str:
    return aliases.get(language, language)


def _scheme(uri: str) -> str:
    return uri.split(':', 1)[0] if ':' in uri else ''


def _file_path(uri: str) -> str | None:
    """Percent-decoded path of a `file:` URI, else None."""
    if _scheme(uri) != 'file':
        return None
    return unquote(urlsplit(uri).path)


def pattern_matches(pattern: str, uri: str) -> bool:
    path = _file_path(uri)
    if path is None:
        return False
    if _DRIVE.match(path):
        path, pattern = path.casefold(), pattern.casefold()
    return glob_matches(pattern, path)


def filter_matches(
    f: DocumentFilter, doc: DocKey, aliases: dict[str, str]
) -> bool:
    if f.language is not None:
        if not doc.language_id:
            return False
        if f.language != '*' and canon(f.language, aliases) != canon(
            doc.language_id, aliases
        ):
            return False
    if f.scheme is not None and f.scheme != _scheme(doc.uri):
        return False
    return f.pattern is None or pattern_matches(f.pattern, doc.uri)


def excluded_untracked(sel: Selector | None, uri: str) -> bool:
    """Whether SEL's exclude removes URI when there is no languageId:
    only `pattern`/`scheme` filters count; one that sets `language` is
    skipped (SPEC-doc-filters §4)."""
    if sel is None:
        return False
    doc = DocKey(uri, '')
    return any(
        filter_matches(f, doc, {}) for f in sel.exclude if f.language is None
    )


def handles(sel: Selector | None, doc: DocKey, aliases: dict[str, str]) -> bool:
    """Whether a server with selector SEL is given document DOC."""
    if sel is None:
        return True
    if sel.include is not None and not any(
        filter_matches(f, doc, aliases) for f in sel.include
    ):
        return False
    return not any(filter_matches(f, doc, aliases) for f in sel.exclude)


def _filters(raw, what: str, who: str) -> tuple[DocumentFilter, ...]:
    if not isinstance(raw, list):
        raise SpecError(f"{who}: '{what}' must be a list, got {raw!r}")
    out = []
    for i, f in enumerate(raw):
        where = f'{who}: {what}[{i}]'
        if not isinstance(f, dict):
            raise SpecError(f'{where}: must be a mapping, got {f!r}')
        for k in f:
            if k not in _FILTER_KEYS:
                raise SpecError(
                    f'{where}: unknown key {k!r} (allowed: language, scheme, pattern)'
                )
        if not f:
            raise SpecError(
                f'{where}: a filter needs at least one of language, scheme, pattern'
            )
        for k, v in f.items():
            if not isinstance(v, str) or not v:
                raise SpecError(
                    f"{where}: '{k}' must be a non-empty string, got {v!r}"
                )
        out.append(DocumentFilter(**f))
    return tuple(out)


def parse_selector(entry, label: str) -> DocConfig | None:
    """The DocConfig the doc-filters keys of server ENTRY describe.

    None when ENTRY sets none of them.  Errors name LABEL."""
    who = f"server '{label}'"
    if not any(k in entry for k in DOC_KEYS):
        return None
    selector = None
    if any(k in entry for k in ('languages', 'documents', 'exclude')):
        include = None
        if 'languages' in entry or 'documents' in entry:
            langs = entry.get('languages', [])
            if not isinstance(langs, list) or not all(
                isinstance(x, str) and x for x in langs
            ):
                raise SpecError(
                    f"{who}: 'languages' must be a list of non-empty strings, "
                    f'got {langs!r}'
                )
            include = tuple(DocumentFilter(language=x) for x in langs)
            include += _filters(entry.get('documents', []), 'documents', who)
        exclude = _filters(entry.get('exclude', []), 'exclude', who)
        selector = Selector(include=include, exclude=exclude)
    ignore: tuple = ()
    if 'diagnostics' in entry:
        diags = entry['diagnostics']
        if not isinstance(diags, dict):
            raise SpecError(
                f"{who}: 'diagnostics' must be a mapping, got {diags!r}"
            )
        for k in diags:
            if k == 'severity':
                raise SpecError(f'{who}: diagnostics.severity: {_DEFERRED}')
            if k == 'ignore':
                ignore = tuple(parse_rules(diags['ignore'], label))
                continue
            raise SpecError(
                f'{who}: diagnostics: unknown key {k!r} (allowed: ignore)'
            )
    return DocConfig(selector=selector, ignore=ignore)


def _code_ok(c) -> bool:
    return (isinstance(c, str) and bool(c)) or (
        isinstance(c, int) and not isinstance(c, bool)
    )


def _regex(v, where: str, k: str) -> re.Pattern:
    if not isinstance(v, str) or not v:
        raise SpecError(f"{where}: '{k}' must be a non-empty regex, got {v!r}")
    try:
        return re.compile(v)
    except re.error as e:
        raise SpecError(f"{where}: '{k}': bad regex {v!r}: {e}") from None


def _rule(r, where: str, who: str) -> DiagRule:
    if not isinstance(r, dict):
        raise SpecError(f'{where}: must be a mapping, got {r!r}')
    if not r:
        raise SpecError(f'{where}: an empty rule would ignore everything')
    for k in r:
        if k not in _RULE_KEYS:
            raise SpecError(
                f'{where}: unknown key {k!r} (allowed: {", ".join(_RULE_KEYS)})'
            )
    f: dict = {}
    if 'code' in r:
        codes = r['code'] if isinstance(r['code'], list) else [r['code']]
        if not codes or not all(_code_ok(c) for c in codes):
            raise SpecError(
                f"{where}: 'code' must be a string, an int or a non-empty "
                f'list of them, got {r["code"]!r}'
            )
        f['code'] = tuple(codes)
    for k in ('source', 'message'):
        if k in r:
            f[k] = _regex(r[k], where, k)
    if 'severity' in r:
        sev = r['severity']
        if not isinstance(sev, list) or not sev:
            sev = [sev]
        out = set()
        for v in sev:
            if isinstance(v, str) and v in SEVERITIES:
                out.add(SEVERITIES[v])
            elif v in (1, 2, 3, 4) and not isinstance(v, bool):
                out.add(v)
            else:
                raise SpecError(
                    f"{where}: 'severity' items must be 1..4 or one of "
                    f'{", ".join(SEVERITIES)}, got {v!r}'
                )
        f['severity'] = frozenset(out)
    if 'tags' in r:
        tags = r['tags']
        if (
            not isinstance(tags, list)
            or not tags
            or not all(t in (1, 2) and not isinstance(t, bool) for t in tags)
        ):
            raise SpecError(
                f"{where}: 'tags' must be a list of 1|2, got {tags!r}"
            )
        f['tags'] = frozenset(tags)
    if 'documents' in r:
        f['documents'] = _filters(r['documents'], 'documents', where)
    rule = DiagRule(**f)
    if rule.code is None and (rule.severity is None or 1 in rule.severity):
        raise SpecError(f'{where}: {RAIL}')
    return rule


def parse_rules(raw, label: str) -> list[DiagRule]:
    """The DiagRules of server LABEL's `diagnostics.ignore` RAW."""
    who = f"server '{label}'"
    if not isinstance(raw, list):
        raise SpecError(
            f"{who}: 'diagnostics.ignore' must be a list of rules, got {raw!r}"
        )
    return [
        _rule(r, f'{who}: diagnostics.ignore[{i}]', who)
        for i, r in enumerate(raw)
    ]


def _code_matches(item: str | int, code) -> bool:
    if isinstance(item, int):
        return code == item or str(code) == str(item)
    return fnmatchcase(str(code), item)


def match_diag(
    rule: DiagRule,
    diag: dict,
    source: str,
    uri: str,
    lang: str,
    aliases: dict[str, str],
) -> bool:
    """Whether RULE matches DIAG, published for URI (languageId LANG)
    with effective SOURCE.  Every set field must match."""
    if rule.code is not None:
        code = diag.get('code')
        if code is None or isinstance(code, bool):
            return False
        if not any(_code_matches(c, code) for c in rule.code):
            return False
    if rule.source is not None and not rule.source.search(source or ''):
        return False
    if rule.severity is not None:
        sev = diag.get('severity')
        if not isinstance(sev, int) or sev not in rule.severity:
            return False
    if rule.tags is not None:
        tags = diag.get('tags')
        if not isinstance(tags, list) or not any(
            isinstance(t, int) and t in rule.tags for t in tags
        ):
            return False
    if rule.message is not None:
        msg = diag.get('message', '')
        if isinstance(msg, dict):
            msg = msg.get('value', '')
        if not isinstance(msg, str) or not rule.message.search(msg):
            return False
    if rule.documents is not None:
        key = DocKey(uri, lang or '')
        if not any(filter_matches(f, key, aliases) for f in rule.documents):
            return False
    return True


def check_preset_diagnostics(value, where: str) -> None:
    """Reject a preset-level `diagnostics` (only `dedup` is known, deferred)."""
    if isinstance(value, dict) and 'dedup' in value:
        raise SpecError(f'preset {where}: diagnostics.dedup: {_DEFERRED}')
    raise SpecError(
        f"preset {where}: 'diagnostics' is a per-server key, got a preset-level "
        f'{value!r}'
    )


def check_aliases(value, where: str) -> dict[str, str]:
    """Validate a preset's `language_aliases`."""
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and k and isinstance(v, str) and v
        for k, v in value.items()
    ):
        raise SpecError(
            f"{where}: 'language_aliases' must map non-empty strings to "
            f'non-empty strings, got {value!r}'
        )
    return dict(value)
