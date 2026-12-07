"""TypeScript preset: typescript-language-server + biome."""


def servers():
    return [
        ['typescript-language-server', '--stdio'],
        ['biome', 'lsp-proxy'],
    ]
