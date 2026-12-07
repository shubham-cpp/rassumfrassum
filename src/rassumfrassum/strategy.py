"""The routing model as data (SPEC-response-aggregation §2, §3, §4).

Every request method has one `MethodSpec`: its default strategy, the
capability that makes a server a candidate, its merge and its EMPTY
reply.  LSP requests without a row get one derived from the
metaModel (§3); other methods get `MethodSpec(Strategy.ONE)`.
"""

import copy
import enum
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from . import lspspec
from .json import JSON


class Strategy(enum.Enum):
    ONE = 'one'  # cands[:1]; sticky owner if owner_key set
    PAIR = 'pair'  # choose_server(spec.pair, params) if it supports spec.sub
    MERGE = 'merge'  # all cands; spec.merge
    FIRST = 'first'  # all cands; first non-empty by rank
    PER_POS = 'per-pos'  # all cands; per-index first non-null
    ORIGIN = 'origin'  # resolve: the item's origin
    CMD = 'cmd'  # executeCommand via commands_map
    ALL = 'all'  # initialize, shutdown; not routable


@dataclass(frozen=True)
class MethodSpec:
    strategy: Strategy
    family: str | None = None  # route key; None = not routable
    single: bool = False  # single-target family (§2)
    cap: str | None = None  # checked with Server.supports
    sub: tuple[str, ...] = ()
    merge: str | None = None  # key into merge.MERGES
    empty: Any = None  # EMPTY[method] (§4): JSON value or null
    echo: bool = False  # EMPTY is the request's params (a resolve)
    pair: str | None = None
    owner_key: str | None = None
    wrap: Literal['doc', 'global'] | None = None
    timeout_ms: int = 3000
    prefilter: str | None = None  # key into the prefilter registry


# Route words (§2): a word or a tuple of labels
Word = Literal['primary', 'first', 'all', 'none'] | tuple[str, ...]


class Routes(Protocol):
    def word(self, method: str, params: JSON | None) -> Word | None: ...
    def keeps(self, method: str, server: Any, item: JSON) -> bool: ...
    def keeps_kind(self, server: Any, kind: str) -> bool: ...


class _NoRoutes:
    """The default: no route words, every element and kind kept."""

    def word(self, method: str, params: JSON | None) -> Word | None:
        return None

    def keeps(self, method: str, server: Any, item: JSON) -> bool:
        return True

    def keeps_kind(self, server: Any, kind: str) -> bool:
        return True


NO_ROUTES: Routes = _NoRoutes()

SINGLE_FAMILIES = frozenset(
    {
        'rename',
        'format',
        'format-on-type',
        'semantic-tokens',
        'will-save',
        'call-hierarchy',
        'type-hierarchy',
    }
)

# HOVER_POLICY (CONVENTIONS): these families wait up to the method's
# timeout for the top-ranked target; once it answered non-empty the
# others get HOVER_GRACE_MS (SPEC-RA §10)
GRACE_FAMILIES = frozenset(
    {'hover', 'signature-help', 'document-highlight', 'selection-range'}
)
HOVER_GRACE_MS = 150

S = Strategy
TD = 'textDocument/'


def _row(
    strategy: Strategy, family: str | None = None, **kw: Any
) -> MethodSpec:
    if strategy in (S.ONE, S.FIRST, S.PAIR):
        kw.setdefault('merge', 'first')
    return MethodSpec(strategy, family, single=family in SINGLE_FAMILIES, **kw)


_CALLS = TD + 'prepareCallHierarchy'
_TYPES = TD + 'prepareTypeHierarchy'
_TOKENS = 'semanticTokensProvider'
_COMPLETION_EMPTY = {'isIncomplete': False, 'items': []}
_PULL_EMPTY = {'kind': 'full', 'items': []}
_RESOLVE: dict[str, Any] = {'sub': ('resolveProvider',), 'echo': True}

METHODS: dict[str, MethodSpec] = {
    'initialize': _row(S.ALL),
    'shutdown': _row(S.ALL),
    'workspace/executeCommand': _row(S.CMD),
    # Fan-out families
    TD + 'codeAction': _row(
        S.MERGE,
        'code-action',
        cap='codeActionProvider',
        merge='concat',
        empty=[],
        wrap='doc',
    ),
    TD + 'completion': _row(
        S.MERGE,
        'completion',
        cap='completionProvider',
        merge='completion',
        empty=_COMPLETION_EMPTY,
        wrap='doc',
        prefilter='completion-trigger',
    ),
    TD + 'definition': _row(
        S.MERGE, 'definition', cap='definitionProvider', merge='locations'
    ),
    TD + 'declaration': _row(
        S.MERGE, 'declaration', cap='declarationProvider', merge='locations'
    ),
    TD + 'typeDefinition': _row(
        S.MERGE,
        'typeDefinition',
        cap='typeDefinitionProvider',
        merge='locations',
    ),
    TD + 'implementation': _row(
        S.MERGE,
        'implementation',
        cap='implementationProvider',
        merge='locations',
    ),
    TD + 'references': _row(
        S.MERGE,
        'references',
        cap='referencesProvider',
        merge='references',
        empty=[],
    ),
    'workspace/symbol': _row(
        S.MERGE,
        'workspace-symbols',
        cap='workspaceSymbolProvider',
        merge='workspace_symbols',
        empty=[],
        wrap='global',
    ),
    TD + 'hover': _row(S.MERGE, 'hover', cap='hoverProvider', merge='hover'),
    TD + 'inlayHint': _row(
        S.MERGE,
        'inlay-hints',
        cap='inlayHintProvider',
        merge='inlay',
        empty=[],
        wrap='doc',
        timeout_ms=2000,
    ),
    TD + 'diagnostic': _row(
        S.MERGE,
        cap='diagnosticProvider',
        merge='pull_diagnostics',
        empty=_PULL_EMPTY,
    ),
    # First non-empty answer by rank (SPEC-RA §10 grace)
    TD + 'signatureHelp': _row(
        S.FIRST,
        'signature-help',
        cap='signatureHelpProvider',
        prefilter='signature-trigger',
    ),
    TD + 'documentHighlight': _row(
        S.FIRST, 'document-highlight', cap='documentHighlightProvider'
    ),
    TD + 'selectionRange': _row(
        S.PER_POS,
        'selection-range',
        cap='selectionRangeProvider',
        merge='per_pos',
    ),
    TD + 'prepareRename': _row(
        S.PAIR, 'rename', pair=TD + 'rename', sub=('prepareProvider',)
    ),
    TD + 'rangesFormatting': _row(
        S.PAIR, 'format', pair=TD + 'rangeFormatting', sub=('rangesSupport',)
    ),
    TD + 'colorPresentation': _row(S.PAIR, pair=TD + 'documentColor', empty=[]),
    'codeLens/resolve': _row(S.PAIR, pair=TD + 'codeLens', **_RESOLVE),
    'documentLink/resolve': _row(S.PAIR, pair=TD + 'documentLink', **_RESOLVE),
    # Follow-ups reach the server that produced the item
    'callHierarchy/incomingCalls': _row(S.PAIR, pair=_CALLS),
    'callHierarchy/outgoingCalls': _row(S.PAIR, pair=_CALLS),
    'typeHierarchy/supertypes': _row(S.PAIR, pair=_TYPES),
    'typeHierarchy/subtypes': _row(S.PAIR, pair=_TYPES),
    # ONE on a capability
    TD + 'documentSymbol': _row(
        S.ONE, 'document-symbols', cap='documentSymbolProvider'
    ),
    TD + 'rename': _row(S.ONE, 'rename', cap='renameProvider'),
    TD + 'formatting': _row(S.ONE, 'format', cap='documentFormattingProvider'),
    TD + 'rangeFormatting': _row(
        S.ONE, 'format', cap='documentRangeFormattingProvider'
    ),
    TD + 'onTypeFormatting': _row(
        S.ONE, 'format-on-type', cap='documentOnTypeFormattingProvider'
    ),
    TD + 'willSaveWaitUntil': _row(
        S.ONE, 'will-save', cap='textDocumentSync.willSaveWaitUntil'
    ),
    TD + 'codeLens': _row(S.ONE, 'code-lens', cap='codeLensProvider'),
    TD + 'documentLink': _row(
        S.ONE, 'document-links', cap='documentLinkProvider'
    ),
    TD + 'foldingRange': _row(S.ONE, 'folding', cap='foldingRangeProvider'),
    TD + 'linkedEditingRange': _row(
        S.ONE, 'linked-editing', cap='linkedEditingRangeProvider'
    ),
    TD + 'inlineCompletion': _row(
        S.ONE, 'inline-completion', cap='inlineCompletionProvider'
    ),
    # One owner, fixed at initialize: the legend is its alone
    TD + 'semanticTokens/full': _row(
        S.ONE,
        'semantic-tokens',
        cap=_TOKENS,
        owner_key='semanticTokens',
    ),
    TD + 'semanticTokens/full/delta': _row(
        S.ONE,
        'semantic-tokens',
        cap=_TOKENS + '.full.delta',
        owner_key='semanticTokens',
    ),
    TD + 'semanticTokens/range': _row(
        S.ONE,
        'semantic-tokens',
        cap=_TOKENS + '.range',
        owner_key='semanticTokens',
    ),
    TD + 'prepareCallHierarchy': _row(
        S.ONE, 'call-hierarchy', cap='callHierarchyProvider'
    ),
    TD + 'prepareTypeHierarchy': _row(
        S.ONE, 'type-hierarchy', cap='typeHierarchyProvider'
    ),
    # Not routable (B-B2); colorProvider from the chosen server
    TD + 'documentColor': _row(S.ONE, cap='colorProvider', empty=[]),
    # Resolves: the item's origin (§7); pair is the parent method
    'completionItem/resolve': _row(S.ORIGIN, pair=TD + 'completion'),
    'codeAction/resolve': _row(S.ORIGIN, pair=TD + 'codeAction'),
    'inlayHint/resolve': _row(S.ORIGIN, pair=TD + 'inlayHint'),
    'workspaceSymbol/resolve': _row(S.ORIGIN, pair='workspace/symbol'),
}


def _derived(cap: str | None, result: str) -> MethodSpec:
    if result == 'list':
        return MethodSpec(S.MERGE, cap=cap, merge='concat', empty=[])
    if result == 'edit':
        return MethodSpec(S.MERGE, cap=cap, merge='workspace_edit')
    return _row(S.ONE, cap=cap)


# LSP requests without a row above: moniker, inlineValue, will*Files,
# textDocumentContent, workspace/diagnostic
DERIVED: dict[str, MethodSpec] = {
    m: _derived(cap, result)
    for m, (cap, result) in lspspec.REQUESTS.items()
    if m not in METHODS
}

_UNKNOWN = MethodSpec(Strategy.ONE)


def method_spec(method: str) -> MethodSpec:
    """METHOD's row, or ONE with no capability for unknown methods."""
    return METHODS.get(method) or DERIVED.get(method, _UNKNOWN)


def known(method: str) -> bool:
    """Whether METHOD has a row, written or derived."""
    return method in METHODS or method in DERIVED


def empty_for(method: str) -> Any:
    """A fresh copy of EMPTY[METHOD], never the shared object (C-23)."""
    return copy.deepcopy(method_spec(method).empty)


# Capability key -> the method whose routing decides its advertisement
# (SPEC-RA §5).  Keys without one (executeCommandProvider, workspace,
# experimental, ...) are merged over every server that has them.
CAP_METHODS: dict[str, str] = {
    'hoverProvider': TD + 'hover',
    'documentHighlightProvider': TD + 'documentHighlight',
    'selectionRangeProvider': TD + 'selectionRange',
    'definitionProvider': TD + 'definition',
    'declarationProvider': TD + 'declaration',
    'typeDefinitionProvider': TD + 'typeDefinition',
    'implementationProvider': TD + 'implementation',
    'referencesProvider': TD + 'references',
    'completionProvider': TD + 'completion',
    'codeActionProvider': TD + 'codeAction',
    'inlayHintProvider': TD + 'inlayHint',
    'workspaceSymbolProvider': 'workspace/symbol',
    'signatureHelpProvider': TD + 'signatureHelp',
    'renameProvider': TD + 'rename',
    'documentFormattingProvider': TD + 'formatting',
    'documentRangeFormattingProvider': TD + 'rangeFormatting',
    'documentOnTypeFormattingProvider': TD + 'onTypeFormatting',
    'documentSymbolProvider': TD + 'documentSymbol',
    'semanticTokensProvider': TD + 'semanticTokens/full',
    'codeLensProvider': TD + 'codeLens',
    'documentLinkProvider': TD + 'documentLink',
    'foldingRangeProvider': TD + 'foldingRange',
    'colorProvider': TD + 'documentColor',
    'linkedEditingRangeProvider': TD + 'linkedEditingRange',
    'callHierarchyProvider': TD + 'prepareCallHierarchy',
    'typeHierarchyProvider': TD + 'prepareTypeHierarchy',
    'inlineCompletionProvider': TD + 'inlineCompletion',
    'monikerProvider': TD + 'moniker',
    'inlineValueProvider': TD + 'inlineValue',
    'diagnosticProvider': TD + 'diagnostic',
}
