#!/usr/bin/env python
"""s1 for crash-vue-broker-answers: plays vue-language-server.  The
custom request 'test/broker' is answered at once (null) and makes s1
send 'tsserver/request [[7, "quickinfo", {}]]'; the 'tsserver/response'
params that come back are sent on as the notification 'test/brokered'."""

from rassumfrassum.test2 import run_toy_server

sends = []


def broker(msg_id, _params, send):
    sends.append(send)
    send({'jsonrpc': '2.0', 'id': msg_id, 'result': None})
    send(
        {
            'jsonrpc': '2.0',
            'method': 'tsserver/request',
            'params': [[7, 'quickinfo', {}]],
        }
    )


def response(params):
    sends[0]({'jsonrpc': '2.0', 'method': 'test/brokered', 'params': params})


run_toy_server(
    name='s1',
    capabilities={'textDocumentSync': {'openClose': True, 'change': 1}},
    raw_request_handlers={'test/broker': broker},
    notification_handlers={'tsserver/response': response},
)
