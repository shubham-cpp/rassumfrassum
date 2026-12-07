"""Preset routes: parse, validate, and look up (SPEC-preset-routing).

An override layer on RA's routing model: the route words and what
they mean live in `strategy.py` and `LspLogic.select_targets`.  This
module only turns a preset's `routes` dict (or `--route` flags) into
a `RouteTable` that answers `Routes.word()`.
"""

import difflib
from dataclasses import dataclass, field
from typing import Any

from . import lspspec
from .json import JSON
from .serverspec import SpecError
from .strategy import (
    METHODS,
    NO_ROUTES,
    SINGLE_FAMILIES,
    MethodSpec,
    Routes,
    Strategy,
    Word,
    method_spec,
)

WORDS = ('primary', 'first', 'all', 'none')

# A route value after parsing: a word or label, or a tuple of labels
Value = str | tuple[str, ...]


@dataclass(frozen=True)
class KindsRoute:
    """The long `code-action` form: `{'to'?: VALUE, 'kinds': {...}}`."""

    to: Value | None = None
    kinds: dict[str, Value] = field(default_factory=dict)


# Route keys: every family RA's METHODS table names (§1)
FAMILIES: frozenset[str] = frozenset(
    s.family for s in METHODS.values() if s.family is not None
)


def _family_of(spec: MethodSpec) -> str | None:
    """The family a known method follows: its own, or its pair's for
    follow-ups (callHierarchy/incomingCalls follows call-hierarchy)."""
    if spec.family is not None:
        return spec.family
    if spec.pair is not None and spec.strategy is Strategy.PAIR:
        return METHODS[spec.pair].family if spec.pair in METHODS else None
    return None


def _check_key(key: Any, source: str) -> None:
    if not isinstance(key, str) or not key:
        raise SpecError(
            f'{source}: route keys must be non-empty strings, got {key!r}'
        )
    if '/' not in key and key not in METHODS:
        if key not in FAMILIES:
            msg = f'{source}: unknown route key {key!r}'
            if hint := difflib.get_close_matches(key, sorted(FAMILIES), n=1):
                msg += f'; did you mean {hint[0]!r}?'
            raise SpecError(msg)
        return
    if (spec := METHODS.get(key)) is not None:
        if fam := _family_of(spec):
            raise SpecError(
                f'{source}: route the {fam!r} family instead of {key}'
            )
        raise SpecError(f'{source}: {key!r} cannot be routed')


def _plain(where: str, value: Any, source: str) -> Value:
    """A word, a label, or a list of labels (as a tuple)."""
    if isinstance(value, str) and value:
        return value
    if isinstance(value, (list, tuple)) and all(
        isinstance(v, str) and v for v in value
    ):
        return tuple(value)
    raise SpecError(
        f'{source}: {where}: expected a route word, a label or a list '
        f'of labels, got {value!r}'
    )


def _kinds_route(value: dict, source: str) -> KindsRoute:
    where = "route 'code-action'"
    for k in value:
        if k not in ('to', 'kinds'):
            raise SpecError(
                f"{source}: {where}: unknown key {k!r}; expected 'to' or "
                "'kinds'"
            )
    if 'kinds' not in value:
        raise SpecError(f"{source}: {where}: the long form needs 'kinds'")
    raw = value['kinds']
    if not isinstance(raw, dict):
        raise SpecError(f"{source}: {where}: 'kinds' must be a dict")
    kinds: dict[str, Value] = {}
    for kind, v in raw.items():
        if not isinstance(kind, str) or (
            kind != '*' and not all(kind.split('.'))
        ):
            raise SpecError(f'{source}: {where}: empty kind key in {kind!r}')
        if v in ('primary', 'first'):
            raise SpecError(
                f'{source}: {where} kinds {kind!r} -> {v!r}: only labels, '
                "'none' or 'all' are allowed inside kinds"
            )
        kinds[kind] = _plain(f'{where} kinds {kind!r}', v, source)
    to = value.get('to')
    return KindsRoute(
        to=None if to is None else _plain(f'{where} to', to, source),
        kinds=kinds,
    )


def parse_routes(raw: Any, *, source: str) -> dict[str, Value | KindsRoute]:
    """RAW's routes, shape-checked against RA's METHODS (§1, §9).

    Labels are not checked here (`validate_routes`).  SOURCE prefixes
    every error, e.g. `preset kate-python`."""
    if not isinstance(raw, dict):
        raise SpecError(f'{source}: routes must be a dict')
    out: dict[str, Value | KindsRoute] = {}
    for key, value in raw.items():
        _check_key(key, source)
        if isinstance(value, dict):
            if key != 'code-action':
                raise SpecError(
                    f"{source}: route {key!r}: 'kinds' is only valid for "
                    'code-action'
                )
            out[key] = _kinds_route(value, source)
        else:
            out[key] = _plain(f'route {key!r}', value, source)
    return out


# Standard LSP namespaces: a key in one that RA does not know is
# probably a typo, so it warns; other namespaces are extensions (§9)
LSP_NAMESPACES = (
    'textDocument/',
    'workspace/',
    'window/',
    'callHierarchy/',
    'typeHierarchy/',
    'notebookDocument/',
    '$/',
)


def _labels_ok(
    where: str, value: Value, labels: list[str], warns: list[str], source: str
) -> Value:
    """VALUE with unknown labels of a list dropped (warned); an unknown
    single label or a list with none left is an error."""
    if isinstance(value, str):
        if value not in WORDS and value not in labels:
            raise SpecError(
                f'{source}: {where} -> {value!r}: no such server; '
                f'servers: {", ".join(labels)}'
            )
        return value
    known = tuple(v for v in value if v in labels)
    if not known:
        raise SpecError(
            f'{source}: {where}: no known server in [{", ".join(value)}]'
        )
    warns.extend(
        f'{where}: no server {v!r}; skipped' for v in value if v not in labels
    )
    return known


def validate_routes(
    parsed: dict[str, Value | KindsRoute],
    labels: list[str],
    intercepts: frozenset[str],
    *,
    cls_name: str = 'the logic class',
    source: str = 'routes',
) -> list[str]:
    """Check PARSED against the preset's LABELS (every server,
    optional ones included) and the final logic class's INTERCEPTS.

    Return the warnings; raise SpecError on errors.  Unknown labels
    inside lists are dropped from PARSED in place."""
    warns: list[str] = []
    for key, value in parsed.items():
        where = f'route {key!r}'
        if key in intercepts:
            raise SpecError(
                f'{source}: {key!r} is handled by {cls_name} (intercepts); '
                'remove the route'
            )
        if key in SINGLE_FAMILIES and value == 'all':
            raise SpecError(
                f'{source}: {key!r} cannot fan out; choose one server'
            )
        # parse_routes already rejected raw keys that are in METHODS
        if key.startswith(LSP_NAMESPACES) and key not in lspspec.KNOWN:
            warns.append(
                f'route key {key!r} is not a known method; routing it anyway'
            )
        if isinstance(value, KindsRoute):
            parsed[key] = KindsRoute(
                to=None
                if value.to is None
                else _labels_ok(f'{where} to', value.to, labels, warns, source),
                kinds={
                    k: _labels_ok(
                        f'{where} kinds {k!r}', v, labels, warns, source
                    )
                    for k, v in value.kinds.items()
                },
            )
        else:
            parsed[key] = _labels_ok(where, value, labels, warns, source)
    return warns


def _word(value: Value) -> Word:
    """A parsed value as RA's route word."""
    if isinstance(value, tuple):
        return value
    if value in ('primary', 'first', 'all', 'none'):
        return value
    return (value,)


def _labels_in(value: Value | KindsRoute) -> list[str]:
    """The labels VALUE names, each once, in order of appearance."""
    vals = (
        [value.to, *value.kinds.values()]
        if isinstance(value, KindsRoute)
        else [value]
    )
    out: list[str] = []
    for v in vals:
        if v is None or v in WORDS:
            continue
        out.extend(v if isinstance(v, tuple) else (v,))
    return list(dict.fromkeys(out))


CODE_ACTION = 'code-action'
CA_METHOD = 'textDocument/codeAction'


def _within(kind: str, key: str) -> bool:
    """KEY is KIND or a dot-hierarchy prefix of it."""
    return kind == key or kind.startswith(key + '.')


def _only(params: JSON | None) -> list[str] | None:
    """`context.only` of code-action PARAMS, if a list of strings."""
    ctx = params.get('context') if isinstance(params, dict) else None
    only = ctx.get('only') if isinstance(ctx, dict) else None
    if isinstance(only, list) and all(isinstance(o, str) for o in only):
        return only
    return None


def _advertised_kinds(server: Any) -> list[str] | None:
    """SERVER's advertised `codeActionKinds`, None if it lists none."""
    caps = getattr(server, 'caps', None)
    opts = caps.get('codeActionProvider') if isinstance(caps, dict) else None
    kinds = opts.get('codeActionKinds') if isinstance(opts, dict) else None
    return kinds if isinstance(kinds, list) else None


class RouteTable:
    """A validated routes dict as RA's `Routes` (§2).  LABELS are the
    servers in launch order (`all` inside `kinds`)."""

    def __init__(
        self, routes: dict[str, Value | KindsRoute], labels: list[str]
    ):
        self.routes = routes
        self.labels = list(labels)

    @classmethod
    def from_preset(
        cls,
        routes: dict[str, Value | KindsRoute] | None,
        labels: list[str] = [],  # noqa: B006 (never mutated)
    ) -> Routes:
        """The table for validated ROUTES; NO_ROUTES when there are
        none, so a preset without routes behaves exactly as RA."""
        return cls(routes, labels) if routes else NO_ROUTES

    def key(self, method: str) -> str | None:
        """METHOD's route key, if a route names it (§2 step 1)."""
        spec = METHODS.get(method)
        key = spec.family if spec is not None else method
        return key if key in self.routes else None

    def word(self, method: str, params: JSON | None) -> Word | None:
        """METHOD's route word for PARAMS (§2); None: RA's default."""
        key = self.key(method)
        if key is None:
            return None
        value = self.routes[key]
        if isinstance(value, KindsRoute):
            return self.request_targets(_only(params))
        return _word(value)

    @property
    def _kinds(self) -> KindsRoute | None:
        value = self.routes.get(CODE_ACTION)
        return value if isinstance(value, KindsRoute) else None

    def _resolve(self, value: Value) -> tuple[str, ...]:
        """A value inside `kinds` as labels (§1: labels, none, all)."""
        if value == 'all':
            return tuple(self.labels)
        if value == 'none':
            return ()
        return (value,) if isinstance(value, str) else value

    def _star(self, route: KindsRoute) -> Word | None:
        """T('*'): the '*' entry, else `to`, else None (RA default)."""
        if '*' in route.kinds:
            return self._resolve(route.kinds['*'])
        return None if route.to is None else _word(route.to)

    def target(self, kind: str) -> Word | None:
        """T(KIND) (§3): the targets of the longest `kinds` key that is
        a dot-hierarchy prefix of KIND, else T('*').  None is RA's
        default (all candidates)."""
        route = self._kinds
        if route is None:
            return None
        best = max(
            (k for k in route.kinds if _within(kind, k)),
            key=len,
            default=None,
        )
        if best is None:
            return self._star(route)
        return self._resolve(route.kinds[best])

    def request_targets(self, only: list[str] | None) -> Word | None:
        """The request-side word for `context.only` ONLY (§3); with no
        ONLY, the union of every kind target (also advertisement)."""
        route = self._kinds
        if route is None:
            return None
        if only is None:
            parts = [self._resolve(v) for v in route.kinds.values()]
            return self._union([*parts, self._star(route)])
        parts: list[Word | None] = []
        for o in only:
            keys = [k for k in route.kinds if k != '*']
            parts += [
                self._resolve(route.kinds[k])
                for k in keys
                if _within(o, k) or _within(k, o)
            ]
            if not any(_within(o, k) for k in keys):
                parts.append(self._star(route))
        return self._union(parts)

    def _union(self, parts: list[Word | None]) -> Word | None:
        """One word for the union of PARTS: None (RA default) wins,
        then 'all'/'first'; 'primary' stands alone or widens to 'all'
        beside labels; labels come back in launch order."""
        if any(p is None for p in parts):
            return None
        if any(p in ('all', 'first') for p in parts):
            return 'all'
        labels = {x for p in parts if isinstance(p, tuple) for x in p}
        if 'primary' in parts:
            return 'all' if labels else 'primary'
        if not labels:
            return 'none'
        order = {x: i for i, x in enumerate(self.labels)}
        return tuple(sorted(labels, key=lambda x: order.get(x, len(order))))

    def _holds(self, server: Any, kind: str) -> bool:
        """SERVER in T(KIND); a word (or RA's default) filters nothing
        but 'none'."""
        got = self.target(kind)
        if isinstance(got, tuple):
            return server.label in got
        return got != 'none'

    def rows(self) -> list[tuple[str, str]]:
        """(key, configured target) per route, for `rass check`: label
        lists joined with ',', a kinds route as its `to` (or
        'default') then one `code-action[KIND]` row per kind."""

        def show(value: Value) -> str:
            return value if isinstance(value, str) else ','.join(value)

        out = []
        for key, value in self.routes.items():
            if isinstance(value, KindsRoute):
                to = 'default' if value.to is None else show(value.to)
                out.append((key, to))
                out += [
                    (f'{key}[{k}]', show(v)) for k, v in value.kinds.items()
                ]
            else:
                out.append((key, show(value)))
        return out

    def missing_caps(self, servers: list[Any]) -> list[str]:
        """One warning per (route, label) whose server advertises none
        of the family's capabilities (§7).  SERVERS are the running
        ones; labels not among them are skipped."""
        by_label = {s.label: s for s in servers}
        out = []
        for key, value in self.routes.items():
            # A family's rows, or a raw method's own row (written or
            # derived), as routing reads them
            specs = (
                [s for s in METHODS.values() if s.family == key]
                if key in FAMILIES
                else [method_spec(key)]
            )
            caps = list(dict.fromkeys(s.cap for s in specs if s.cap))
            if not caps:
                continue
            for label in _labels_in(value):
                srv = by_label.get(label)
                if srv is not None and not any(srv.supports(c) for c in caps):
                    out.append(
                        f'route {key!r} -> {label!r}: {label} does not '
                        f'advertise {caps[0]}'
                    )
        return out

    def narrow(
        self, method: str, params: JSON | None, servers: list[Any]
    ) -> list[Any]:
        """SERVERS whose advertised `codeActionKinds` overlap an entry
        of `context.only`, or that advertise none (§3 request side).
        Only while a kinds route is active; else SERVERS unchanged."""
        only = _only(params)
        if self._kinds is None or method != CA_METHOD or only is None:
            return servers
        return [
            s
            for s in servers
            if (kinds := _advertised_kinds(s)) is None
            or any(_within(a, o) or _within(o, a) for a in kinds for o in only)
        ]

    def keeps(self, method: str, server: Any, item: JSON) -> bool:
        """Response side (§3): False for a code action from SERVER that
        is not in T(its kind); kind-less actions and bare Commands use
        T('*')."""
        if self._kinds is None or method != CA_METHOD:
            return True
        if not isinstance(item, dict):
            return True
        kind = item.get('kind')  # absent on bare Commands
        return self._holds(server, kind if isinstance(kind, str) else '*')

    def keeps_kind(self, server: Any, kind: str) -> bool:
        """Advertisement (§3, C-17): SERVER in T(KIND)."""
        return self._kinds is None or self._holds(server, kind)


def parse_cli_routes(flags: list[str]) -> dict[str, str | list[str]]:
    """`--route FAMILY=TARGET` FLAGS as a raw routes dict (§8): split on
    the first `=`, comma-separated labels make a list, the last flag
    for a key wins."""
    out: dict[str, str | list[str]] = {}
    for flag in flags:
        key, eq, target = flag.partition('=')
        if not (key and eq and target):
            raise SpecError(f'--route {flag}: --route expects FAMILY=TARGET')
        out[key] = target.split(',') if ',' in target else target
    return out


def merge_routes(
    preset: dict[str, Value | KindsRoute], cli: dict[str, Value | KindsRoute]
) -> dict[str, Value | KindsRoute]:
    """PRESET routes overridden per key by CLI ones.  A CLI value for a
    preset long-form `code-action` replaces its `to` and keeps its
    `kinds`.  Neither input is changed."""
    out = dict(preset)
    for key, value in cli.items():
        old = out.get(key)
        if isinstance(old, KindsRoute) and not isinstance(value, KindsRoute):
            value = KindsRoute(to=value, kinds=old.kinds)
        out[key] = value
    return out


def build_routes(
    raw: Any,
    cli: list[str] | None = None,
    *,
    source: str,
    labels: list[str],
    logic_class: type,
) -> tuple[Routes, list[str]]:
    """The route table for the preset's RAW routes (None = none) and
    the CLI flags (`--route`), and its warnings.  LABELS are every
    server label in launch order; LOGIC_CLASS is the final one (after
    --logic-class), whose `intercepts` are checked.  Warnings carry
    the source prefix."""
    if raw is None and not cli:
        return NO_ROUTES, []
    parsed = {} if raw is None else parse_routes(raw, source=source)
    if cli:
        parsed = merge_routes(
            parsed, parse_routes(parse_cli_routes(cli), source='--route')
        )
        source = f'{source} + --route' if raw is not None else '--route'
    warns = validate_routes(
        parsed,
        labels,
        getattr(logic_class, 'intercepts', frozenset()),
        cls_name=logic_class.__name__,
        source=source,
    )
    return RouteTable.from_preset(parsed, labels), [
        f'{source}: {w}' for w in warns
    ]
