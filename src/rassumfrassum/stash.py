"""Resolve tokens (SPEC-response-aggregation §7).

An item rass hands the client carries `data = {"$rass": n}`; the stash
maps n back to the item as its server sent it, the server, and the
scope it was produced in.  Pure: no IO, no clock.
"""

import itertools
import json
from collections import deque
from dataclasses import dataclass
from typing import Any

# Scopes: ('doc', uri, method), ('global', method), ('diag', uri, label)
Scope = tuple[str, ...]


class _Missing:
    def __repr__(self) -> str:
        return 'MISSING'

    def __deepcopy__(self, memo: dict) -> '_Missing':
        return self  # a sentinel: copies are itself


MISSING: Any = _Missing()  # the item had no 'data'

TOKEN_KEY = '$rass'
_K_COMPLETION = 5
_K_DIAG = 2
_K_OTHER = 3


def keep(scope: Scope) -> int:
    """How many generations of SCOPE are kept."""
    if scope[0] == 'diag':
        return _K_DIAG
    if scope[-1] == 'textDocument/completion':
        return _K_COMPLETION
    return _K_OTHER


def token_of(data: Any) -> int | None:
    """The n of a {"$rass": n} token, or None for anything else."""
    if isinstance(data, dict):
        n = data.get(TOKEN_KEY)
        if isinstance(n, int) and not isinstance(n, bool):
            return n
    return None


# Snapshots are shallow: rass only replaces an item's top-level keys
# ('data' with a token) once it is stashed, and whoever sends a
# snapshot on copies it deeply (LspLogic.process_request).
@dataclass
class StashEntry:
    item: Any  # snapshot of the item as its server sent it
    data: Any  # the item's original 'data', or MISSING
    server: Any
    scope: Scope
    generation: int
    shared: bool = False  # an itemDefaults.data token, many items' own


class ResolveStash:
    def __init__(self) -> None:
        self._tokens = itertools.count(1)
        self._gens = itertools.count(1)
        self._entries: dict[int, StashEntry] = {}
        # scope -> its kept generations, oldest first
        self._scopes: dict[Scope, deque[int]] = {}
        # generation -> the tokens made in it
        self._members: dict[int, list[int]] = {}

    def new_generation(self, scope: Scope) -> int:
        """Open a generation of SCOPE (one dispatched response); the
        oldest is evicted once SCOPE has more than keep(SCOPE)."""
        gens = self._scopes.setdefault(scope, deque())
        gen = next(self._gens)
        gens.append(gen)
        self._members[gen] = []
        while len(gens) > keep(scope):
            self._evict(gens.popleft())
        return gen

    def wrap(
        self, item: Any, server: Any, scope: Scope, shared: bool = False
    ) -> dict:
        """Stash ITEM from SERVER in SCOPE's newest generation (opened
        if SCOPE has none); return its token.  SHARED: the token
        stands for many items, so a resolve never updates it."""
        gens = self._scopes.get(scope)
        gen = gens[-1] if gens else self.new_generation(scope)
        n = next(self._tokens)
        self._entries[n] = StashEntry(
            _snapshot(item), _data(item), server, scope, gen, shared
        )
        self._members[gen].append(n)
        return {TOKEN_KEY: n}

    def lookup(self, data: Any) -> StashEntry | None:
        """The entry for token DATA; None for anything else, a foreign
        or evicted token included."""
        n = token_of(data)
        return None if n is None else self._entries.get(n)

    def update(self, data: Any, item: Any) -> None:
        """Replace the snapshot under token DATA with resolved ITEM,
        unless the token is shared."""
        if (e := self.lookup(data)) is not None and not e.shared:
            e.item, e.data = _snapshot(item), _data(item)

    def drop_uri(self, uri: str) -> None:
        """Forget the 'doc' and 'diag' scopes of URI (didClose)."""
        for scope in [
            s for s in self._scopes if s[0] in ('doc', 'diag') and s[1] == uri
        ]:
            for gen in self._scopes.pop(scope):
                self._evict(gen)

    def drop_server(self, server: Any) -> None:
        """Forget every entry of SERVER (it died)."""
        for n in [n for n, e in self._entries.items() if e.server is server]:
            del self._entries[n]

    def size(self) -> int:
        return len(self._entries)

    def _evict(self, gen: int) -> None:
        for n in self._members.pop(gen, ()):
            self._entries.pop(n, None)


def _snapshot(item: Any) -> Any:
    return dict(item) if isinstance(item, dict) else item


def _data(item: Any) -> Any:
    return item.get('data', MISSING) if isinstance(item, dict) else MISSING


# Diagnostic data restoration (SPEC-response-aggregation §8)
Fingerprint = tuple[Any, ...]


def fingerprint(diag: dict, attribution: str | None) -> Fingerprint:
    """What identifies DIAG once a client has echoed it: range, code as
    a string, message, and source, with ATTRIBUTION (the source rass
    adds) taken as absent.  Severity and tags are ignored."""
    code = diag.get('code')
    source = diag.get('source')
    if source == attribution:
        source = None
    return (
        json.dumps(diag.get('range'), sort_keys=True),
        None if code is None else str(code),
        diag.get('message'),
        source,
    )


class DiagIndex:
    """Per (server, uri), the last diagnostic list the server published:
    (fingerprint, original data) pairs."""

    def __init__(self) -> None:
        self._lists: dict[tuple[Any, str], list[tuple[Fingerprint, Any]]] = {}

    def replace(
        self, server: Any, uri: str, diags: list, attribution: str | None
    ) -> None:
        """Index DIAGS as SERVER's whole list for URI."""
        self._lists[server, uri] = [
            (fingerprint(d, attribution), d.get('data', MISSING))
            for d in diags
            if isinstance(d, dict)
        ]

    def find(self, server: Any, uri: str, fp: Fingerprint) -> Any:
        """The original data of SERVER's first diagnostic on URI with
        fingerprint FP; MISSING if none or it had no data."""
        for got, data in self._lists.get((server, uri), ()):
            if got == fp:
                return data
        return MISSING

    def drop_uri(self, uri: str) -> None:
        for key in [k for k in self._lists if k[1] == uri]:
            del self._lists[key]

    def drop_server(self, server: Any) -> None:
        for key in [k for k in self._lists if k[0] is server]:
            del self._lists[key]

    def size(self) -> int:
        """How many (server, uri) lists are kept."""
        return len(self._lists)
