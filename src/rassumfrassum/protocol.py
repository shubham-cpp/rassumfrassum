"""Pure protocol helpers (SPEC-core-protocol §3).

No IO here: the one helper with a side effect, cancel_stragglers, is
handed the enqueue function.
"""

from collections.abc import Callable
from typing import Any

# LSP error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603
REQUEST_CANCELLED = -32800
CONTENT_MODIFIED = -32801
SERVER_CANCELLED = -32802
REQUEST_FAILED = -32803


def cancel_stragglers(agg: Any, enqueue: Callable[[Any, dict], Any]) -> list:
    """Enqueue '$/cancelRequest {id}' to every server in AGG.outstanding,
    i.e. every target that has not answered.  Return those servers."""
    sent = []
    for proc in list(agg.outstanding):
        msg = {
            'jsonrpc': '2.0',
            'method': '$/cancelRequest',
            'params': {'id': agg.id},
        }
        enqueue(proc, msg)
        sent.append(proc)
    return sent
