"""s1 and s2, both formatting.  $ROUTE_MODE: `dead` (format: s2, s2
crashes on didSave), `primary` (format: primary, same crash) or
`absent` (format: s2, s2 optional with a missing command)."""

import os

from routekit import toy

MODE = os.environ['ROUTE_MODE']
CAPS = {'documentFormattingProvider': True}


def servers():
    if MODE == 'absent':
        s2 = {'name': 's2', 'cmd': ['rass-no-such-server'], 'optional': True}
    else:
        s2 = toy('s2', CAPS, '--crash-on', 'textDocument/didSave')
    return [toy('s1', CAPS), s2]


routes = {'format': 'primary' if MODE == 'primary' else 's2'}
