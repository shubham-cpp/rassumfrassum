#!/usr/bin/env python
"""Server for progress-token-namespacing: run_toy_server, plus

test/progressBegin  ->  window/workDoneProgress/create {token: 1}
                        and $/progress {token: 1, begin}
test/progressEnd    ->  $/progress {token: 1, end}
test/progressRaw    ->  $/progress {token: 1, report}, never created
test/progressCreate ->  window/workDoneProgress/create {token: 2},
                        never begun"""

from test2 import run_toy_server, toy_args

from rassumfrassum.json import write_message_sync

args = toy_args('s1')


def send(msg):
    write_message_sync({'jsonrpc': '2.0', **msg})


def progress(kind):
    value = {'kind': kind}
    if kind == 'begin':
        value['title'] = args.name
    else:
        value['message'] = args.name
    return {'method': '$/progress', 'params': {'token': 1, 'value': value}}


def begin(_params):
    send(
        {
            'id': f'{args.name}-create',
            'method': 'window/workDoneProgress/create',
            'params': {'token': 1},
        }
    )
    send(progress('begin'))


run_toy_server(
    name=args.name,
    opts=args,
    notification_handlers={
        'test/progressBegin': begin,
        'test/progressEnd': lambda _p: send(progress('end')),
        'test/progressRaw': lambda _p: send(progress('report')),
        'test/progressCreate': lambda _p: send(
            {
                'id': f'{args.name}-create2',
                'method': 'window/workDoneProgress/create',
                'params': {'token': 2},
            }
        ),
    },
)
