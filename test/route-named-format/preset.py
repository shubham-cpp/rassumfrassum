"""Three toy formatters; routes pin formatting to s3."""

import json
import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.environ['ROUTE_REC']
FMT = {
    'documentFormattingProvider': True,
    'documentRangeFormattingProvider': True,
}
S3 = {
    # Option objects rass passes through (workDoneProgress is stripped)
    'documentFormattingProvider': {'x-owner': 's3'},
    'documentRangeFormattingProvider': {'rangesSupport': True},
}


def _toy(label, caps):
    return toy(
        label,
        os.path.join(HERE, 'server.py'),
        '--caps',
        json.dumps(caps),
        '--record',
        os.path.join(REC, f'{label}.jsonl'),
    )


def servers():
    return [_toy('s1', FMT), _toy('s2', FMT), _toy('s3', S3)]


routes = {'format': 's3'}
