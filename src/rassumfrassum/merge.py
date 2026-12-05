"""Result merges (SPEC-response-aggregation §3, §6).

Every function in MERGES takes the items of one request, sorted by
rank (launch order), and is total: any JSON in, never raises.  Items
are anything with `.payload` and `.server` (frassum.PayloadItem).
"""

import copy
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .strategy import MethodSpec
from .util import dmerge


class Item(Protocol):
    payload: Any
    server: Any


@dataclass
class MergeCtx:
    method: str
    spec: MethodSpec
    client_caps: dict = field(default_factory=dict)


def _blank_markup(c: Any) -> bool:
    """Whether hover contents C (MarkupContent, MarkedString or an
    array of MarkedString) holds no text."""
    if c is None:
        return True
    if isinstance(c, str):
        return not c.strip()
    if isinstance(c, list):
        return all(_blank_markup(x) for x in c)
    if isinstance(c, dict):
        v = c.get('value')
        return not (isinstance(v, str) and v.strip())
    return False


def is_empty(payload: Any) -> bool:
    """None, [], {}, "", and Hover / SignatureHelp / list shells with
    nothing in them."""
    if payload is None or payload == [] or payload == {}:
        return True
    if isinstance(payload, str):
        return not payload.strip()
    if isinstance(payload, dict):
        if 'contents' in payload:  # Hover
            return _blank_markup(payload['contents'])
        if 'signatures' in payload:  # SignatureHelp
            return not payload['signatures']
        if payload.get('items') == [] and not payload.get('isIncomplete'):
            return True  # CompletionList, full diagnostic report
    return False


def _canon(x: Any) -> str:
    try:
        return json.dumps(x, sort_keys=True, separators=(',', ':'))
    except (TypeError, ValueError):
        return repr(x)


def _empty(ctx: MergeCtx) -> Any:
    return copy.deepcopy(ctx.spec.empty)


def merge_first(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """First non-empty result by rank (items pre-sorted)."""
    for it in items:
        if not is_empty(it.payload):
            return it.payload
    return _empty(ctx)


def merge_concat(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Lists concatenated by rank; non-list payloads are skipped."""
    out = [
        x for it in items if isinstance(it.payload, list) for x in it.payload
    ]
    return out


def merge_generic(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Fallback for class-made fan-outs of methods without a merge:
    all lists → concatenated, deduped by canonical JSON; all dicts →
    dmerge by rank; anything else → first non-empty by rank."""
    payloads = [it.payload for it in items if not is_empty(it.payload)]
    if not payloads:
        return _empty(ctx)
    if all(isinstance(p, list) for p in payloads):
        seen: set[str] = set()
        out = []
        for p in payloads:
            for x in p:
                if (k := _canon(x)) not in seen:
                    seen.add(k)
                    out.append(x)
        return out
    if all(isinstance(p, dict) for p in payloads):
        acc: dict = {}
        for p in payloads:
            acc = dmerge(acc, p)
        return acc
    return payloads[0]


def merge_workspace_symbols(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Symbols concatenated by rank, deduped on (name, kind,
    containerName, uri, range); SymbolInformation and WorkspaceSymbol
    may mix."""
    seen: set[str] = set()
    out: list = []
    for it in items:
        for sym in it.payload if isinstance(it.payload, list) else []:
            loc = sym.get('location') if isinstance(sym, dict) else None
            key = _canon(
                [
                    sym.get(k) if isinstance(sym, dict) else sym
                    for k in ('name', 'kind', 'containerName')
                ]
                + [
                    loc.get(k) if isinstance(loc, dict) else None
                    for k in ('uri', 'range')
                ]
            )
            if key not in seen:
                seen.add(key)
                out.append(sym)
    return out


def add_source_attribution(diags: Any, server: Any) -> None:
    """Give each diagnostic in DIAGS without a 'source' SERVER's name."""
    for d in diags if isinstance(diags, list) else []:
        if isinstance(d, dict) and 'source' not in d:
            d['source'] = server.name


def merge_pull_diagnostics(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Full reports' items concatenated by rank, attributed; any
    'resultId' is elided."""
    out: list = []
    for it in items:
        p = it.payload
        diags = p.get('items') if isinstance(p, dict) else None
        if isinstance(diags, list):
            add_source_attribution(diags, it.server)
            out.extend(diags)
    return {'kind': 'full', 'items': out}


MERGES: dict[str, Callable[[Sequence[Item], MergeCtx], Any]] = {
    'first': merge_first,
    'concat': merge_concat,
    'generic': merge_generic,
    'pull_diagnostics': merge_pull_diagnostics,
    'workspace_symbols': merge_workspace_symbols,
}
