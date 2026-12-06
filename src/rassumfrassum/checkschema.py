"""The `rass check --json` contract, rass-check/1 (SPEC-check-command §7).

validate_report(obj) lists what is wrong with a report; [] means valid.
Pure and stdlib-only, so tests and scripts can check a document without
running anything.  Extra keys are allowed (adding fields keeps /1).
"""

from typing import Any

SCHEMA = 'rass-check/1'

# The closed set of finding codes (§7)
FINDING_CODES = frozenset(
    {
        'APPLY_EDIT_REFUSED',
        'CONFIG_ANSWERED_NULL',
        'FILE_SKIPPED',
        'GLOBAL_CONFIG_ERROR',
        'GLOBAL_CONFIG_IGNORED',
        'INIT_ERROR',
        'INIT_TIMEOUT',
        'INTERPRETER_MISSING',
        'LAUNCH_ERROR',
        'NO_SERVER_INFO',
        'PRESET_IMPORT_ERROR',
        'PRESET_NOT_FOUND',
        'RASS_EXECUTABLE_MISMATCH',
        'REQUEST_ERROR',
        'REQUEST_TIMEOUT',
        'SERVER_BINARY_MISSING',
        'SERVER_CRASHED',
        'SERVER_LOG_ERROR',
        'SERVER_LOG_WARN',
        'SERVER_NOT_EXECUTABLE',
    }
)

LEVELS = ('error', 'warn', 'info')
EXIT_CODES = (0, 1, 2, 3)

# A shape is a type, a tuple of alternatives, a literal set, a dict of
# required keys, or a one-item list (every element has that shape).
STR, INT, BOOL, NONE = str, int, bool, type(None)
OPT_STR = (STR, NONE)
OPT_INT = (INT, NONE)

SERVER = {
    'index': INT,
    'label': STR,
    'cmd': [STR],
    'resolved': OPT_STR,
    'interpreter': ({'name': STR, 'resolved': OPT_STR}, NONE),
    'status': STR,
    'init_ms': OPT_INT,
    'returncode': OPT_INT,
    'server_info': (dict, NONE),
    'capabilities': (dict, NONE),
    'config_sections': [
        {'section': OPT_STR, 'answer_kind': STR, 'answer_keys': INT}
    ],
    'log': [{'type': INT, 'message': STR}],
    'shutdown_ms': OPT_INT,
    'stderr_tail': [STR],
}

ROUTE = {'family': STR, 'targets': ([STR], frozenset({'code'}))}

FILE = {
    'path': STR,
    'language_id': STR,
    'position': ([INT], NONE),
    'hover': [{'server': STR, 'ms': OPT_INT, 'kind': STR, 'chars': OPT_INT}],
}

FINDING = {
    'level': frozenset(LEVELS),
    'code': frozenset(FINDING_CODES),
    'server': OPT_STR,
    'message': STR,
    'hint': OPT_STR,
}

REPORT = {
    'schema': frozenset({SCHEMA}),
    'exit_code': frozenset(EXIT_CODES),
    'rass': {
        'version': STR,
        'python': STR,
        'executable': STR,
        'which_rass': OPT_STR,
    },
    'preset': {'name': OPT_STR, 'path': OPT_STR, 'logic_class': STR},
    'client': {
        'profile': frozenset({'generic', 'kate'}),
        'max_pending_server_requests': OPT_INT,
    },
    'root': STR,
    'env': dict,  # empty when check stopped before reading it
    'servers': [SERVER],
    'routes': ([ROUTE], NONE),
    'files': [FILE],
    'findings': [FINDING],
    'internal_error': OPT_STR,
}


def _check(value: Any, shape: Any, path: str, errors: list[str]) -> bool:
    """Append to ERRORS what is wrong with VALUE at PATH; True if fine."""
    if isinstance(shape, tuple):  # alternatives
        if any(_check(value, alt, path, []) for alt in shape):
            return True
        if isinstance(value, (dict, list)):
            # Report the nested errors of the same-typed alternative
            for alt in shape:
                if isinstance(alt, type(value)):
                    return _check(value, alt, path, errors)
        errors.append(f'{path}: unexpected {value!r:.60}')
        return False
    if isinstance(shape, frozenset):
        ok = not isinstance(value, (dict, list)) and value in shape
        if ok and isinstance(value, bool) != any(
            isinstance(s, bool) for s in shape
        ):
            ok = False  # True == 1, but a bool is not an exit code
        if not ok:
            errors.append(
                f'{path}: {value!r:.60} is not one of {sorted(shape)}'
            )
        return ok
    if isinstance(shape, list):
        if not isinstance(value, list):
            errors.append(f'{path}: want a list, got {type(value).__name__}')
            return False
        before = len(errors)
        for i, item in enumerate(value):
            _check(item, shape[0], f'{path}[{i}]', errors)
        return len(errors) == before
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            errors.append(f'{path}: want an object, got {type(value).__name__}')
            return False
        before = len(errors)
        for key, sub in shape.items():
            if key not in value:
                errors.append(f'{path}.{key}: missing')
            else:
                _check(value[key], sub, f'{path}.{key}', errors)
        return len(errors) == before
    # A plain type; bool is not an int here
    ok = isinstance(value, shape) and not (
        shape is int and isinstance(value, bool)
    )
    if not ok:
        errors.append(
            f'{path}: want {shape.__name__}, got {type(value).__name__}'
        )
    return ok


def validate_report(obj: Any) -> list[str]:
    """What is wrong with OBJ as a rass-check/1 report; [] if valid."""
    errors: list[str] = []
    if not _check(obj, REPORT, '$', errors):
        return errors
    for i, route in enumerate(obj['routes'] or []):
        # Exactly one of route (a label) or default (no route given)
        if ('route' in route) == ('default' in route):
            errors.append(f'$.routes[{i}]: want one of route or default')
        elif 'route' in route and not isinstance(route['route'], str):
            errors.append(f'$.routes[{i}].route: want str')
    if obj['exit_code'] == 0 and any(
        f['level'] == 'error' for f in obj['findings']
    ):
        errors.append('$.exit_code: 0 with an error finding')
    if obj['exit_code'] == 3 and not obj['internal_error']:
        errors.append('$.internal_error: missing for exit_code 3')
    return errors
