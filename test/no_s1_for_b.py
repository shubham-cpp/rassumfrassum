"""Logic class for paired-routing and semantic-tokens-owner: s1 may not
see b.py."""

from rassumfrassum.frassum import LspLogic


class NoS1ForB(LspLogic):
    def admits(self, server, method, params):
        uri = ((params or {}).get('textDocument') or {}).get('uri', '')
        return not (server.name == 's1' and uri.endswith('b.py'))
