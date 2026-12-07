"""Pure protocol helpers (SPEC-core-protocol §3).

No IO here: the one helper with a side effect, cancel_stragglers, is
handed the enqueue function.
"""

from collections.abc import Callable
from typing import Any, cast

# LSP error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603
REQUEST_CANCELLED = -32800
CONTENT_MODIFIED = -32801
SERVER_CANCELLED = -32802
REQUEST_FAILED = -32803


def _valid_id(id: object) -> bool:
    return isinstance(id, (str, int)) and not isinstance(id, bool)


def client_message_kind(msg: object) -> str:
    """Classify a client message (§8.2): 'invalid', 'null-response',
    'response', 'request' or 'notification'."""
    if not isinstance(msg, dict):
        return 'invalid'
    method, id = msg.get('method'), msg.get('id')
    if method is None:
        if 'result' not in msg and 'error' not in msg:
            return 'invalid'
        if id is None:
            return 'null-response'
        return 'response' if _valid_id(id) else 'invalid'
    if not isinstance(method, str):
        return 'invalid'
    if 'id' not in msg:
        return 'notification'
    return 'request' if _valid_id(id) else 'invalid'


def watch_mask(change_type: object) -> int:
    """The WatchKind bit of a FileChangeType: Created(1) -> 1,
    Changed(2) -> 2, Deleted(3) -> 4; anything else -> 0."""
    if change_type in (1, 2, 3) and not isinstance(change_type, bool):
        return 1 << (cast(int, change_type) - 1)
    return 0


def ns(index: int, orig: object) -> str:
    """Namespace a server-scoped value (a progress token, a registration
    id) with its server's launch INDEX.  There is no inverse: the owner's
    dict keeps ORIG, with its int/str type (CONVENTIONS)."""
    return f'{index}:{orig}'


# Message builders.  Key order is what goes on the wire and in the event
# log, so each builder keeps the order rass has always sent.
_ABSENT: Any = object()


def notification(method: str, params: Any = _ABSENT) -> dict:
    """{jsonrpc, method[, params]}."""
    msg: dict = {'jsonrpc': '2.0', 'method': method}
    if params is not _ABSENT:
        msg['params'] = params
    return msg


def request(id: Any, method: str, params: Any = _ABSENT) -> dict:
    """{jsonrpc, id, method[, params]}."""
    msg: dict = {'jsonrpc': '2.0', 'id': id, 'method': method}
    if params is not _ABSENT:
        msg['params'] = params
    return msg


def outcome(payload: Any, is_error: bool = False) -> dict:
    """The body of a reply: {result} or {error}; id and jsonrpc are
    added by whoever sends it."""
    return {'error' if is_error else 'result': payload}


def error(code: int, message: str) -> dict:
    """{error: {code, message}}, a reply body like outcome()'s."""
    return {'error': {'code': code, 'message': message}}


def cancel_stragglers(agg: Any, enqueue: Callable[[Any, dict], Any]) -> list:
    """Enqueue '$/cancelRequest {id}' to every server in AGG.outstanding,
    i.e. every target that has not answered.  Return the servers it
    was queued for (ENQUEUE returning False refuses one)."""
    sent = []
    for proc in list(agg.outstanding):
        msg = notification('$/cancelRequest', {'id': agg.id})
        if enqueue(proc, msg) is not False:
            sent.append(proc)
    return sent


def _code(item: Any) -> object:
    p = item.payload
    return p.get('code') if isinstance(p, dict) else None


def pick_error(items: list, order: list[str]) -> tuple[dict | None, list]:
    """Error precedence for a fan-out reply (SPEC-core-protocol §3.5).

    ITEMS are the replies (duck-typed PayloadItems: payload, is_error,
    server.label); ORDER is the server labels in launch order.  Return
    (ERROR, DROPPED): ERROR is the error payload to answer with, or
    None when the merged success is the answer; DROPPED are the error
    items not chosen, for the caller to log.

    (a) All errored: ContentModified, then ServerCancelled (data kept),
        then the first in launch order, its message prefixed '[label] '.
    (b) Some succeeded: no error, unless every success is empty (null,
        [] or {}) and some error is ContentModified.
    (d) A single reply is returned verbatim."""
    rank = {label: i for i, label in enumerate(order)}
    errors = sorted(
        (i for i in items if i.is_error),
        key=lambda i: rank.get(i.server.label, len(rank)),
    )
    if not errors:
        return None, []
    if len(items) == 1:
        return items[0].payload, []
    successes = [i for i in items if not i.is_error]
    modified = [e for e in errors if _code(e) == CONTENT_MODIFIED]
    if successes:
        if modified and all(not s.payload for s in successes):
            return modified[0].payload, [
                e for e in errors if e is not modified[0]
            ]
        return None, errors
    cancelled = [e for e in errors if _code(e) == SERVER_CANCELLED]
    chosen = (modified or cancelled or errors)[0]
    payload = chosen.payload
    if not (modified or cancelled) and isinstance(payload, dict):
        payload = {
            **payload,
            'message': f'[{chosen.server.label}] {payload.get("message", "")}',
        }
    return payload, [e for e in errors if e is not chosen]
