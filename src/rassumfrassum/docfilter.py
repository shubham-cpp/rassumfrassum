"""Per-server document selectors and diagnostic filters (doc-filters).

Pure: no I/O and no dependency on the multiplexer.  Patterns go through
`util.glob_matches` only, so anchoring follows core-protocol's rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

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


def handles(sel: Selector | None, doc: DocKey, aliases: dict[str, str]) -> bool:
    """Whether a server with selector SEL is given document DOC."""
    if sel is None:
        return True
    if sel.include is not None and not any(
        filter_matches(f, doc, aliases) for f in sel.include
    ):
        return False
    return not any(filter_matches(f, doc, aliases) for f in sel.exclude)
