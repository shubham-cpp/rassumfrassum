#!/usr/bin/env python
"""Server for message-attribution: after 'initialized' it sends
window/logMessage, $/logTrace, window/showMessage (type 5) and
window/showMessageRequest, each with text 'hello'.  The reply to the
request is echoed back as custom/gotReply, naming this server."""

import argparse
import sys

from rassumfrassum.json import read_message_sync, write_message_sync

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
NAME = args.name
REQ_ID = 777


def send(msg):
    write_message_sync({'jsonrpc': '2.0', **msg})


def note(method, params):
    send({'method': method, 'params': params})


while (msg := read_message_sync()) is not None:
    method, msg_id = msg.get('method'), msg.get('id')
    if method == 'initialize':
        # The same serverInfo.name for both: the prefix must be the label
        send(
            {
                'id': msg_id,
                'result': {'capabilities': {}, 'serverInfo': {'name': 'toy'}},
            }
        )
    elif method == 'initialized':
        note('window/logMessage', {'type': 5, 'message': 'hello'})
        note('$/logTrace', {'message': 'hello', 'verbose': 'v'})
        note('window/showMessage', {'type': 5, 'message': 'hello'})
        send(
            {
                'id': REQ_ID,
                'method': 'window/showMessageRequest',
                'params': {
                    'type': 3,
                    'message': 'hello',
                    'actions': [{'title': f'ok-{NAME}'}],
                },
            }
        )
    elif method is None and msg_id == REQ_ID:
        note('custom/gotReply', {'server': NAME, 'result': msg.get('result')})
    elif method == 'shutdown':
        send({'id': msg_id, 'result': None})
    elif method == 'exit':
        sys.exit(0)
    elif msg_id is not None and method:
        send({'id': msg_id, 'result': None})
