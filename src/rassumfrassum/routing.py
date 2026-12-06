"""Preset routes: parse, validate, and look up (SPEC-preset-routing).

An override layer on RA's routing model: the route words and what
they mean live in `strategy.py` and `LspLogic.select_targets`.  This
module only turns a preset's `routes` dict (or `--route` flags) into
a `RouteTable` that answers `Routes.word()`.
"""

import difflib
from dataclasses import dataclass, field
from typing import Any

from .serverspec import SpecError
from .strategy import METHODS, MethodSpec, Strategy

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
