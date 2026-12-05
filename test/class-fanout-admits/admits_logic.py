"""A logic class whose server lists must still pass admits() (F-14)."""

from rassumfrassum.frassum import LspLogic


def _uri(params):
    return ((params or {}).get('textDocument') or {}).get('uri', '')


class AdmitsLogic(LspLogic):
    def admits(self, server, method, params):
        # s2 may not see b.py at all
        return not (server.name == 's2' and _uri(params).endswith('b.py'))

    async def on_client_request(self, method, params, servers):
        by = {s.name: s for s in servers}
        if method == 'textDocument/hover':
            if params['position']['line'] == 9:
                return [by['s2']]
            return [by['s1'], by['s2']]
        if method == 'x/seen':
            return [by[params['who']]]
        return await super().on_client_request(method, params, servers)
