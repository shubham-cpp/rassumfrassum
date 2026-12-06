"""Per-server document selectors and diagnostic filters (doc-filters).

Pure: no I/O and no dependency on the multiplexer.  Patterns go through
`util.glob_matches` only, so anchoring follows core-protocol's rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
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
    ignore: tuple = ()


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
                raise SpecError(
                    f'{who}: diagnostics.ignore: provided by doc-filters, '
                    'not available yet'
                )
            raise SpecError(
                f'{who}: diagnostics: unknown key {k!r} (allowed: ignore)'
            )
    return DocConfig(selector=selector, ignore=ignore)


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
