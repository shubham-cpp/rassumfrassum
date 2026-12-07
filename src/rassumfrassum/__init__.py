"""rassumfrassum - A simple LSP multiplexer that forwards JSONRPC messages."""


def __getattr__(name: str) -> str:
    # PEP 562: importlib.metadata costs ~30 ms; only `--version` and
    # clientInfo need it, not every toy server importing a submodule
    if name != '__version__':
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    from importlib.metadata import PackageNotFoundError, version

    try:
        v = version('rassumfrassum')
    except PackageNotFoundError:
        v = 'unknown'
    globals()['__version__'] = v
    return v
