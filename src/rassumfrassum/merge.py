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

from .serverspec import supported
from .strategy import MethodSpec, Routes
from .util import dmerge


class Item(Protocol):
    payload: Any
    server: Any


@dataclass
class MergeCtx:
    method: str
    spec: MethodSpec
    client_caps: dict = field(default_factory=dict)
    params: Any = None  # the request's params
    responders: int = 1  # non-empty answers
    servers: Sequence[Any] = ()  # every server, by rank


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


def _is_link(x: Any) -> bool:
    return (
        isinstance(x, dict)
        and isinstance(x.get('targetUri'), str)
        and isinstance(
            x.get('targetSelectionRange') or x.get('targetRange'), dict
        )
    )


def _is_location(x: Any) -> bool:
    return (
        isinstance(x, dict)
        and isinstance(x.get('uri'), str)
        and isinstance(x.get('range'), dict)
    )


def _as_location(x: dict) -> dict:
    """X (a Location or a LocationLink) as a Location; a link lands on
    its selection range."""
    if _is_location(x):
        return x
    rng = x.get('targetSelectionRange') or x.get('targetRange')
    return {'uri': x['targetUri'], 'range': rng}


def _as_link(x: dict) -> dict:
    """X (a Location or a LocationLink) as a LocationLink ([emacs])."""
    if _is_link(x):
        return x
    return {
        'targetUri': x['uri'],
        'targetRange': x['range'],
        'targetSelectionRange': x['range'],
    }


def _location_key(x: dict) -> str:
    loc = _as_location(x)
    return _canon([loc['uri'], loc['range']])


def link_support(ctx: MergeCtx) -> bool:
    """Whether the client declared <method>.linkSupport."""
    td = ctx.client_caps.get('textDocument')
    m = td.get(ctx.method.rsplit('/', 1)[-1]) if isinstance(td, dict) else None
    return isinstance(m, dict) and m.get('linkSupport') is True


def normalise_locations(payload: Any, ctx: MergeCtx) -> Any:
    """A definition-like or references payload as a list of Location
    or LocationLink, garbage elements dropped: LocationLink[] if the
    client declared linkSupport ([emacs] up-conversion), else
    Location[] (SPEC-RA §6 step 3)."""
    if payload is None:
        return None
    xs = payload if isinstance(payload, list) else [payload]
    xs = [x for x in xs if _is_location(x) or _is_link(x)]
    if ctx.spec.merge == 'references' or not link_support(ctx):
        return [_as_location(x) for x in xs]
    return [_as_link(x) for x in xs]


def merge_locations(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Concatenated by rank, deduped on (uri, range), each in the
    shape normalise_locations gives it."""
    out: list = []
    seen: set[str] = set()
    for it in items:
        for x in normalise_locations(it.payload, ctx) or []:
            if (k := _location_key(x)) not in seen:
                seen.add(k)
                out.append(x)
    return out or _empty(ctx)


def _client_completion(ctx: MergeCtx) -> dict:
    td = ctx.client_caps.get('textDocument')
    c = td.get('completion') if isinstance(td, dict) else None
    return c if isinstance(c, dict) else {}


def _takes_item_defaults(ctx: MergeCtx) -> bool:
    cl = _client_completion(ctx).get('completionList')
    return isinstance(cl, dict) and bool(cl.get('itemDefaults'))


def _takes_commit_chars(ctx: MergeCtx) -> bool:
    ci = _client_completion(ctx).get('completionItem')
    return isinstance(ci, dict) and ci.get('commitCharactersSupport') is True


_MERGE = 2  # ApplyKind.Merge (LSP 3.18)


def _materialise(item: dict, defaults: dict, apply: dict) -> None:
    """Apply a CompletionList's DEFAULTS to ITEM in place (SPEC-RA
    §6.1), with APPLY its per-field applyKind."""
    cc = defaults.get('commitCharacters')
    if isinstance(cc, list):
        own = item.get('commitCharacters')
        if not isinstance(own, list):
            item['commitCharacters'] = list(cc)
        elif apply.get('commitCharacters') == _MERGE:
            item['commitCharacters'] = _union([cc, own])
    for k in ('insertTextFormat', 'insertTextMode'):
        if k in defaults and k not in item:
            item[k] = defaults[k]
    if 'data' in defaults:
        d = copy.deepcopy(defaults['data'])
        own = item.get('data')
        if 'data' not in item:
            item['data'] = d
        elif (
            apply.get('data') == _MERGE
            and isinstance(d, dict)
            and isinstance(own, dict)
        ):
            item['data'] = {**d, **own}
    er = defaults.get('editRange')
    if isinstance(er, dict) and 'textEdit' not in item:
        text = item.pop('textEditText', None)
        text = text if isinstance(text, str) else item.get('label', '')
        if 'insert' in er and 'replace' in er:
            item['textEdit'] = {
                'newText': text,
                'insert': er['insert'],
                'replace': er['replace'],
            }
        else:
            item['textEdit'] = {'range': er, 'newText': text}


def normalise_completion(payload: Any, ctx: MergeCtx) -> Any:
    """Materialise a CompletionList's itemDefaults into its items, and
    drop itemDefaults and applyKind, unless it is the only answer and
    the client takes itemDefaults (SPEC-RA §6.1)."""
    if not isinstance(payload, dict) or 'itemDefaults' not in payload:
        return payload
    if ctx.responders <= 1 and _takes_item_defaults(ctx):
        return payload  # [emacs] RA-31
    defaults = payload.pop('itemDefaults')
    apply = payload.pop('applyKind', None)
    items = payload.get('items')
    if isinstance(defaults, dict):
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict):
                _materialise(
                    it, defaults, apply if isinstance(apply, dict) else {}
                )
    return payload


def _all_commit_chars(server: Any) -> Any:
    caps = getattr(server, 'caps', None)
    cp = caps.get('completionProvider') if isinstance(caps, dict) else None
    return cp.get('allCommitCharacters') if isinstance(cp, dict) else None


def merge_completion(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """One CompletionList: items concatenated by rank, no dedup,
    isIncomplete OR'd.  The highest-ranked allCommitCharacters is the
    advertised one; other servers' are copied into their items when
    the client takes commitCharacters (SPEC-RA §5)."""
    owner = next(
        (s for s in ctx.servers if isinstance(_all_commit_chars(s), list)), None
    )
    copy_cc = _takes_commit_chars(ctx)
    out: list = []
    incomplete = False
    for it in items:
        p = normalise_completion(it.payload, ctx)
        if isinstance(p, dict):
            incomplete = incomplete or p.get('isIncomplete') is True
            p = p.get('items')
        if not isinstance(p, list):
            continue
        cc = _all_commit_chars(it.server)
        for x in p:
            if (
                copy_cc
                and it.server is not owner
                and isinstance(cc, list)
                and isinstance(x, dict)
                and 'commitCharacters' not in x
            ):
                x['commitCharacters'] = list(cc)
            out.append(x)
    if not out and not incomplete:
        return _empty(ctx)
    return {'isIncomplete': incomplete, 'items': out}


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


def _label_text(label: Any) -> Any:
    """An inlay hint label's text: a string, or its parts' values."""
    if isinstance(label, list):
        return ''.join(
            str(p.get('value', '')) if isinstance(p, dict) else str(p)
            for p in label
        )
    return label


def _position_key(hint: Any) -> tuple:
    pos = hint.get('position') if isinstance(hint, dict) else None
    if not isinstance(pos, dict):
        return (float('inf'), float('inf'))
    line, char = pos.get('line'), pos.get('character')
    return (
        line if isinstance(line, (int, float)) else float('inf'),
        char if isinstance(char, (int, float)) else float('inf'),
    )


def merge_inlay(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Hints concatenated by rank, deduped on (position, label text,
    kind), sorted by position; at one position rank order stands."""
    seen: set[str] = set()
    out: list = []
    for it in items:
        for h in it.payload if isinstance(it.payload, list) else []:
            if not isinstance(h, dict):
                continue
            key = _canon(
                [h.get('position'), _label_text(h.get('label')), h.get('kind')]
            )
            if key not in seen:
                seen.add(key)
                out.append(h)
    return sorted(out, key=_position_key)


def merge_workspace_edit(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """WorkspaceEdits by rank as one: `changes` concatenated per URI,
    or, once any answer has `documentChanges`, every answer's edits as
    `documentChanges`; changeAnnotations merged, higher rank winning."""
    edits = [it.payload for it in items if isinstance(it.payload, dict)]
    as_docs = any(isinstance(e.get('documentChanges'), list) for e in edits)
    changes: dict = {}
    docs: list = []
    notes: dict = {}
    for e in edits:
        if isinstance(e.get('documentChanges'), list):
            docs.extend(e['documentChanges'])
        elif isinstance(ch := e.get('changes'), dict):
            for uri, xs in ch.items():
                if not isinstance(xs, list):
                    continue
                if as_docs:
                    doc = {'uri': uri, 'version': None}
                    docs.append({'textDocument': doc, 'edits': xs})
                else:
                    changes.setdefault(uri, []).extend(xs)
        if isinstance(ca := e.get('changeAnnotations'), dict):
            notes = {**ca, **notes}
    out: dict = {'documentChanges': docs} if as_docs else {}
    if changes:
        out['changes'] = changes
    if notes:
        out['changeAnnotations'] = notes
    return out or _empty(ctx)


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


_MD_SPECIAL = set('\\`*_[]<>#|')


def _escape_md(text: str) -> str:
    """Plaintext TEXT shown as markdown, metacharacters escaped."""
    return ''.join('\\' + ch if ch in _MD_SPECIAL else ch for ch in text)


def _hover_text(c: Any, markdown: bool) -> str:
    """Hover contents C as one markdown (or, MARKDOWN false, plain)
    block: MarkupContent, MarkedString, or an array of MarkedString."""
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return '\n\n'.join(
            t for x in c if (t := _hover_text(x, markdown).strip())
        )
    if not isinstance(c, dict) or not isinstance(c.get('value'), str):
        return ''
    value = c['value']
    if 'language' in c:  # MarkedString {language, value}
        lang = c['language'] if isinstance(c['language'], str) else ''
        return f'```{lang}\n{value}\n```' if markdown else value
    if c.get('kind') == 'plaintext' and markdown:
        return _escape_md(value)
    return value


def merge_hover(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """Non-empty hovers by rank as one MarkupContent, blocks deduped
    and joined by a rule; a single block left is its first
    contributor's payload unchanged (SPEC-RA §3)."""
    fmt = (ctx.client_caps.get('textDocument') or {}).get('hover') or {}
    fmt = fmt.get('contentFormat') if isinstance(fmt, dict) else None
    markdown = not isinstance(fmt, list) or 'markdown' in fmt
    blocks: list[str] = []
    first: Any = None
    hover_range: Any = None
    for it in items:
        p = it.payload
        if is_empty(p) or not isinstance(p, dict):
            continue
        text = _hover_text(p.get('contents'), markdown).strip()
        if not text or text in blocks:
            continue
        blocks.append(text)
        first = p if first is None else first
        if hover_range is None and isinstance(p.get('range'), dict):
            hover_range = p['range']
    if not blocks:
        return _empty(ctx)
    if len(blocks) == 1:
        return first
    out: dict = {
        'contents': {
            'kind': 'markdown' if markdown else 'plaintext',
            'value': '\n\n---\n\n'.join(blocks),
        }
    }
    if hover_range is not None:
        out['range'] = hover_range
    return out


def merge_per_pos(items: Sequence[Item], ctx: MergeCtx) -> Any:
    """selectionRange: one entry per requested position, each the
    first non-null by rank; a short array counts as null there."""
    lists = [it.payload for it in items if isinstance(it.payload, list)]
    ps = ctx.params.get('positions') if isinstance(ctx.params, dict) else None
    n = len(ps) if isinstance(ps, list) else max(map(len, lists), default=0)
    out = [
        next(
            (lst[i] for lst in lists if i < len(lst) and lst[i] is not None),
            None,
        )
        for i in range(n)
    ]
    return out if any(x is not None for x in out) else _empty(ctx)


MERGES: dict[str, Callable[[Sequence[Item], MergeCtx], Any]] = {
    'first': merge_first,
    'per_pos': merge_per_pos,
    'locations': merge_locations,
    'references': merge_locations,
    'completion': merge_completion,
    'hover': merge_hover,
    'concat': merge_concat,
    'generic': merge_generic,
    'pull_diagnostics': merge_pull_diagnostics,
    'workspace_symbols': merge_workspace_symbols,
    'inlay': merge_inlay,
    'workspace_edit': merge_workspace_edit,
}


# Capability merges (SPEC-RA §5).  Each rule takes the advertised
# values of targets_K as (server, value) pairs in rank order and the
# logic's routes; it returns the merged value, or None to omit K.

Cap = list[tuple[Any, Any]]
_NOT_OPTIONS = ('workDoneProgress', 'id', 'documentSelector')


# Per-item shaping before the merge, also for a single responder
# (SPEC-RA §6 step 3), keyed by MethodSpec.merge
NORMALISERS: dict[str, Callable[[Any, MergeCtx], Any]] = {
    'locations': normalise_locations,
    'references': normalise_locations,
    'completion': normalise_completion,
}


def clean_cap(value: Any) -> Any:
    """VALUE without workDoneProgress and static-registration keys;
    None if it means no support, True for an options object left
    empty."""
    if not supported(value):
        return None
    if not isinstance(value, dict):
        return value
    out = {k: v for k, v in value.items() if k not in _NOT_OPTIONS}
    return out or True


def _opts(vals: Cap) -> list[tuple[Any, dict]]:
    """The supported values as (server, options dict) pairs; true and
    other non-objects give {}."""
    out = []
    for srv, v in vals:
        v = clean_cap(v)
        if v is not None:
            out.append((srv, v if isinstance(v, dict) else {}))
    return out


def _union(lists: Any) -> list:
    """Ordered dedup union of the lists in LISTS; non-lists skipped."""
    out: list = []
    seen: set[str] = set()
    for lst in lists:
        for x in lst if isinstance(lst, list) else []:
            if (k := _canon(x)) not in seen:
                seen.add(k)
                out.append(x)
    return out


def _rest(opts: list[tuple[Any, dict]], known: tuple[str, ...]) -> dict:
    """The keys of OPTS outside KNOWN, dmerged by rank (primary wins)."""
    acc: dict = {}
    for _, o in opts:
        acc = dmerge(acc, {k: v for k, v in o.items() if k not in known})
    return acc


def _finish(out: dict) -> Any:
    return {k: v for k, v in out.items() if v not in (None, [])} or True


def cap_any(vals: Cap, routes: Routes) -> Any:
    """true if any target supports K."""
    return True if _opts(vals) else None


def cap_chosen(vals: Cap, routes: Routes) -> Any:
    """The chosen (first) target's value."""
    return clean_cap(vals[0][1]) if vals else None


def cap_resolve(vals: Cap, routes: Routes) -> Any:
    """Options whose only merged field is resolveProvider (any)."""
    opts = _opts(vals)
    if not opts:
        return None
    out = _rest(opts, ('resolveProvider',))
    out['resolveProvider'] = (
        any(o.get('resolveProvider') for _, o in opts) or None
    )
    return _finish(out)


def cap_completion(vals: Cap, routes: Routes) -> Any:
    opts = _opts(vals)
    if not opts:
        return None
    known = (
        'triggerCharacters',
        'resolveProvider',
        'allCommitCharacters',
        'completionItem',
    )
    out = _rest(opts, known)
    out['triggerCharacters'] = _union(
        o.get('triggerCharacters') for _, o in opts
    )
    out['resolveProvider'] = (
        any(o.get('resolveProvider') for _, o in opts) or None
    )
    out['allCommitCharacters'] = next(
        (
            o['allCommitCharacters']
            for _, o in opts
            if 'allCommitCharacters' in o
        ),
        None,
    )
    if any(
        (o.get('completionItem') or {}).get('labelDetailsSupport')
        for _, o in opts
    ):
        out['completionItem'] = {'labelDetailsSupport': True}
    return _finish(out)


def cap_code_action(vals: Cap, routes: Routes) -> Any:
    opts = _opts(vals)
    if not opts:
        return None
    out = _rest(opts, ('codeActionKinds', 'resolveProvider', 'documentation'))
    if all(isinstance(o.get('codeActionKinds'), list) for _, o in opts):
        out['codeActionKinds'] = _union(
            [k for k in o['codeActionKinds'] if routes.keeps_kind(srv, k)]
            for srv, o in opts
        )
    out['resolveProvider'] = (
        any(o.get('resolveProvider') for _, o in opts) or None
    )
    out['documentation'] = _union(o.get('documentation') for _, o in opts)
    return _finish(out)


def cap_signature_help(vals: Cap, routes: Routes) -> Any:
    opts = _opts(vals)
    if not opts:
        return None
    known = ('triggerCharacters', 'retriggerCharacters')
    out = _rest(opts, known)
    for k in known:
        out[k] = _union(o.get(k) for _, o in opts)
    return _finish(out)


def cap_execute_command(vals: Cap, routes: Routes) -> Any:
    opts = _opts(vals)
    if not opts:
        return None
    return {'commands': _union(o.get('commands') for _, o in opts)}


def cap_workspace(vals: Cap, routes: Routes) -> Any:
    """workspace.workspaceFolders any; fileOperations.* filters union;
    other keys dmerged by rank."""
    ws = [(srv, v) for srv, v in vals if isinstance(v, dict)]
    if not ws:
        return None
    out = _rest(ws, ('workspaceFolders', 'fileOperations'))
    folders = [
        v['workspaceFolders']
        for _, v in ws
        if isinstance(v.get('workspaceFolders'), dict)
    ]
    if any(f.get('supported') for f in folders):
        wf: dict = {'supported': True}
        if any(f.get('changeNotifications') for f in folders):
            wf['changeNotifications'] = True
        out['workspaceFolders'] = wf
    ops: dict = {}
    for _, v in ws:
        fo = v.get('fileOperations')
        for op, o in fo.items() if isinstance(fo, dict) else ():
            if isinstance(o, dict) and isinstance(o.get('filters'), list):
                ops.setdefault(op, []).append(o['filters'])
    if ops:
        out['fileOperations'] = {
            op: {'filters': _union(fs)} for op, fs in ops.items()
        }
    return out or None


def cap_diagnostic(vals: Cap, routes: Routes) -> Any:
    """interFileDependencies any; identifier only if every target
    has the same; workspaceDiagnostics false (rass does not merge
    workspace/diagnostic)."""
    opts = _opts(vals)
    if not opts:
        return None
    known = ('identifier', 'interFileDependencies', 'workspaceDiagnostics')
    out = _rest(opts, known)
    out['interFileDependencies'] = any(
        o.get('interFileDependencies') for _, o in opts
    )
    out['workspaceDiagnostics'] = False
    ids = {_canon(o.get('identifier')) for _, o in opts}
    if len(ids) == 1:
        out['identifier'] = opts[0][1].get('identifier')
    return _finish(out)


def cap_experimental(vals: Cap, routes: Routes) -> Any:
    """dmerged by rank, the primary winning."""
    acc: dict = {}
    for _, v in vals:
        if isinstance(v, dict):
            acc = dmerge(acc, v)
    return acc or None


def cap_position_encoding(vals: Cap, routes: Routes) -> Any:
    return 'utf-16'


_ANY = (
    'hoverProvider',
    'documentHighlightProvider',
    'selectionRangeProvider',
    'definitionProvider',
    'declarationProvider',
    'typeDefinitionProvider',
    'implementationProvider',
    'referencesProvider',
    'monikerProvider',
    'inlineValueProvider',
)
_CHOSEN = (
    'renameProvider',
    'documentFormattingProvider',
    'documentRangeFormattingProvider',
    'documentOnTypeFormattingProvider',
    'documentSymbolProvider',
    'semanticTokensProvider',
    'codeLensProvider',
    'documentLinkProvider',
    'foldingRangeProvider',
    'colorProvider',
    'linkedEditingRangeProvider',
    'callHierarchyProvider',
    'typeHierarchyProvider',
    'inlineCompletionProvider',
)

CAP_MERGES: dict[str, Callable[[Cap, Routes], Any]] = {
    **{k: cap_any for k in _ANY},
    **{k: cap_chosen for k in _CHOSEN},
    'completionProvider': cap_completion,
    'codeActionProvider': cap_code_action,
    'inlayHintProvider': cap_resolve,
    'workspaceSymbolProvider': cap_resolve,
    'signatureHelpProvider': cap_signature_help,
    'executeCommandProvider': cap_execute_command,
    'diagnosticProvider': cap_diagnostic,
    'workspace': cap_workspace,
    'experimental': cap_experimental,
    'positionEncoding': cap_position_encoding,
}
