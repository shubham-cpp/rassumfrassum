"""
Server specifications: what to launch, and how it is named.

This module imports nothing from `frassum` or `rassum`.
"""

import asyncio
import ctypes
import difflib
import ntpath
import os
import posixpath
import re
import shlex
import shutil
import signal
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .docfilter import DocConfig

ALLOWED_KEYS = frozenset(
    {'cmd', 'name', 'env', 'cwd', 'optional'}
    | {'languages', 'documents', 'exclude', 'diagnostics'}  # doc-filters
)
RESERVED_LABELS = frozenset({'primary', 'first', 'all', 'none'})  # route words
LABEL_RE = re.compile(r'[A-Za-z0-9_.@/+-]+')  # explicit names

_WINDOWS_EXTS = ('.exe', '.cmd', '.bat', '.com')


def supported(value) -> bool:
    """Whether a server capability VALUE means support.

    LSP capabilities are absent, `false`, `true` or an options object.
    An empty options object `{}` still means support."""
    return value is not None and value is not False


@dataclass(frozen=True)
class ServerSpec:
    """One server to launch, after normalisation."""

    label: str
    cmd: tuple[str, ...]
    name: str | None = None  # the explicit name, if any
    # an overlay on os.environ; None unsets
    env: Mapping[str, str | None] = field(default_factory=dict)
    cwd: str | None = None  # absolute
    optional: bool = False
    origin: str = field(default='', compare=False)  # error-message prefix
    doc: 'DocConfig | None' = None  # doc-filters: selector and rules


class SpecError(Exception):
    """Invalid preset or server entry (exit 2)."""


class ServerLaunchError(Exception):
    """One server cannot launch.

    PATH is the search path for `not-found` and the resolved executable for
    `not-executable`.  CWD is the missing directory for `bad-cwd`.  DETAIL is
    the OS error text for `os-error`."""

    REASONS = frozenset({'not-found', 'not-executable', 'bad-cwd', 'os-error'})

    def __init__(
        self,
        label: str,
        cmd: Sequence[str],
        reason: str,
        *,
        path: str | None = None,
        cwd: str | None = None,
        detail: str | None = None,
    ):
        if reason not in self.REASONS:
            raise ValueError(f'unknown launch error reason {reason!r}')
        self.label = label
        self.cmd = tuple(cmd)
        self.reason = reason
        self.path = path
        self.cwd = cwd
        self.detail = detail
        super().__init__(str(self))

    @property
    def reason_text(self) -> str:
        """What went wrong, without the server and command."""
        if self.reason == 'not-found':
            return f"'{self.cmd[0]}' not found in PATH={self.path}"
        if self.reason == 'not-executable':
            return f"'{self.path}' is not executable"
        if self.reason == 'bad-cwd':
            return f"cwd '{self.cwd}' does not exist"
        return f'{self.detail}'

    def __str__(self) -> str:
        return (
            f"cannot launch server '{self.label}' "
            f'({shlex.join(self.cmd)}): {self.reason_text}'
        )

    @property
    def brief(self) -> str:
        """str(self) without the PATH value: for an editor popup."""
        if self.reason == 'not-found':
            return str(self).removesuffix(f'={self.path}')
        return str(self)


class MultiplexerError(Exception):
    """Base class for errors that end a multiplexer run."""


class LaunchFailed(MultiplexerError):
    """A non-optional server cannot launch."""

    def __init__(self, errors: list[ServerLaunchError]):
        self.errors = list(errors)
        super().__init__(str(self))

    def __str__(self) -> str:
        return '\n'.join(str(e) for e in self.errors)


class ServerCrashed(MultiplexerError):
    """A server died fatally."""

    def __init__(self, label: str, returncode: int | None):
        self.label = label
        self.returncode = returncode
        super().__init__(str(self))

    def __str__(self) -> str:
        if self.returncode is None:
            return f"server '{self.label}' exited"
        return f"server '{self.label}' exited with code {self.returncode}"


def default_label(argv0: str, *, windows: bool = os.name == 'nt') -> str:
    """The executable basename of ARGV0.

    On Windows the basename is taken with `ntpath` and a trailing
    .exe/.cmd/.bat/.com (any case) is stripped."""
    if windows:
        base = ntpath.basename(argv0)
        stem, ext = ntpath.splitext(base)
        if ext.lower() in _WINDOWS_EXTS and stem:
            base = stem
    else:
        base = posixpath.basename(argv0)
    return base or argv0


def _check_argv(argv, origin: str) -> tuple[str, ...]:
    if isinstance(argv, str):
        raise SpecError(f'{origin}: argv must be a list, got {argv!r}')
    if not isinstance(argv, (list, tuple)):
        raise SpecError(
            f"{origin}: 'cmd' must be a list of strings, got {argv!r}"
        )
    if not argv:
        raise SpecError(f"{origin}: 'cmd' must not be empty")
    for a in argv:
        if not isinstance(a, str):
            raise SpecError(f"{origin}: 'cmd' items must be strings, got {a!r}")
    if not argv[0]:
        raise SpecError(f"{origin}: 'cmd' must start with a program name")
    return tuple(argv)


def _check_keys(entry: Mapping, origin: str) -> None:
    for key in entry:
        if key not in ALLOWED_KEYS:
            allowed = ', '.join(sorted(ALLOWED_KEYS))
            msg = f'{origin}: unknown key {key!r} (allowed: {allowed})'
            if isinstance(key, str) and (
                hint := difflib.get_close_matches(key, ALLOWED_KEYS, 1, 0.5)
            ):
                msg += f'; did you mean {hint[0]!r}?'
            raise SpecError(msg)


def _check_env(env, origin: str) -> dict[str, str | None]:
    if not isinstance(env, Mapping):
        raise SpecError(f"{origin}: 'env' must be a mapping, got {env!r}")
    out: dict[str, str | None] = {}
    for k, v in env.items():
        if not isinstance(k, str):
            raise SpecError(f"{origin}: 'env' keys must be strings, got {k!r}")
        if v is not None and not isinstance(v, str):
            raise SpecError(
                f"{origin}: 'env' value for {k!r} must be a string or None, got {v!r}"
            )
        out[k] = v
    return out


def _check_cwd(cwd, origin: str) -> str:
    try:
        p = os.fspath(cwd)
    except TypeError:
        raise SpecError(
            f"{origin}: 'cwd' must be a path, got {cwd!r}"
        ) from None
    if not isinstance(p, str):
        raise SpecError(f"{origin}: 'cwd' must be a str path, got {cwd!r}")
    return os.path.abspath(os.path.expanduser(p))


def _check_name(name, origin: str) -> str:
    if not isinstance(name, str) or not LABEL_RE.fullmatch(name):
        raise SpecError(
            f"{origin}: 'name' {name!r} must be a non-empty string of letters, "
            f'digits and _.@/+-'
        )
    if name.lower() in RESERVED_LABELS:
        reserved = ', '.join(sorted(RESERVED_LABELS))
        raise SpecError(f"{origin}: 'name' {name!r} is reserved ({reserved})")
    return name


def normalize_servers(
    entries,
    *,
    origins: Sequence[str] | None = None,
    windows: bool = os.name == 'nt',
) -> list[ServerSpec]:
    """Validate ENTRIES and turn them into `ServerSpec`s.

    An entry is an argv list/tuple or a mapping with the keys in
    ALLOWED_KEYS.  ORIGINS, one per entry, prefix every error message.
    Raise `SpecError` on any invalid entry."""
    from .docfilter import parse_selector  # docfilter imports SpecError

    entries = list(entries)
    if origins is None:
        origins = [f'server {i}' for i in range(len(entries))]
    if len(origins) != len(entries):
        raise ValueError('origins must have one item per entry')

    parsed: list[dict] = []
    explicit: dict[str, str] = {}  # name -> origin
    for i, (entry, origin) in enumerate(zip(entries, origins)):
        if isinstance(entry, (str, list, tuple)):
            entry = {'cmd': entry}
        elif not isinstance(entry, Mapping):
            raise SpecError(
                f'{origin}: server entry must be an argv list or a mapping, got {entry!r}'
            )
        _check_keys(entry, origin)
        if 'cmd' not in entry:
            raise SpecError(f"{origin}: 'cmd' is required")
        item: dict = {
            'cmd': _check_argv(entry['cmd'], origin),
            'origin': origin,
        }
        if 'name' in entry:
            name = _check_name(entry['name'], origin)
            if name in explicit:
                raise SpecError(
                    f"{origin}: duplicate server name '{name}' (also used by {explicit[name]})"
                )
            explicit[name] = origin
            item['name'] = name
        if 'env' in entry:
            item['env'] = _check_env(entry['env'], origin)
        if 'cwd' in entry:
            item['cwd'] = _check_cwd(entry['cwd'], origin)
        if 'optional' in entry:
            optional = entry['optional']
            if not isinstance(optional, bool):
                raise SpecError(
                    f"{origin}: 'optional' must be true or false, got {optional!r}"
                )
            if optional and i == 0:
                raise SpecError(
                    f'{origin}: the first server (the primary) may not be optional'
                )
            item['optional'] = optional
        item['_entry'] = entry
        parsed.append(item)

    taken: set[str] = set()
    specs: list[ServerSpec] = []
    for i, item in enumerate(parsed):
        label = item.get('name')
        if label is None:
            base = default_label(item['cmd'][0], windows=windows)
            bare_ok = (
                base not in explicit
                and base not in taken
                and base.lower() not in RESERVED_LABELS
            )
            label = base if bare_ok else f'{base}#{i}'
            if label in taken:  # only for odd basenames that contain '#'
                raise SpecError(
                    f"{item['origin']}: label '{label}' is already taken; set 'name'"
                )
        taken.add(label)
        entry = item.pop('_entry')
        try:
            doc = parse_selector(entry, label)
        except SpecError as e:
            raise SpecError(f"{item['origin']}: {e}") from None
        specs.append(ServerSpec(label=label, doc=doc, **item))
    return specs


def effective_env(spec: ServerSpec) -> dict[str, str] | None:
    """The child's environment: os.environ now plus SPEC's overlay.

    None (inherit) when SPEC has no overlay."""
    if not spec.env:
        return None
    env = dict(os.environ)
    for key, value in spec.env.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _has_sep(s: str) -> bool:
    return any(sep in s for sep in {'/', os.sep, os.altsep} - {None})


def resolve_executable(
    spec: ServerSpec, env: Mapping[str, str] | None = None
) -> str:
    """The file SPEC's cmd[0] runs, searched for on ENV's PATH.

    ENV defaults to the process environment.  A cmd[0] with a separator
    is taken relative to spec.cwd (or the process cwd).  Raise
    ServerLaunchError if there is no such executable."""
    argv0 = spec.cmd[0]
    if _has_sep(argv0):
        path = os.path.join(spec.cwd or os.getcwd(), argv0)
        if not os.path.exists(path):
            raise ServerLaunchError(
                spec.label,
                spec.cmd,
                'os-error',
                detail=f"'{path}' does not exist",
            )
        if not (os.path.isfile(path) and os.access(path, os.X_OK)):
            raise ServerLaunchError(
                spec.label, spec.cmd, 'not-executable', path=path
            )
        return path
    search = (os.environ if env is None else env).get('PATH', os.defpath)
    found = shutil.which(argv0, path=search)
    if found is None:
        raise ServerLaunchError(spec.label, spec.cmd, 'not-found', path=search)
    return found


def check_cwd(spec: ServerSpec) -> None:
    """Raise ServerLaunchError if SPEC's cwd is set but missing."""
    if spec.cwd is not None and not os.path.isdir(spec.cwd):
        raise ServerLaunchError(spec.label, spec.cmd, 'bad-cwd', cwd=spec.cwd)


def check_launchable(spec: ServerSpec) -> str:
    """Check SPEC's cwd and executable without starting anything.

    Return the resolved executable; raise ServerLaunchError."""
    check_cwd(spec)
    return resolve_executable(spec, effective_env(spec))


PR_SET_PDEATHSIG = 1
STREAM_LIMIT = 2**16  # asyncio's default StreamReader limit


def _pdeathsig_hook() -> Callable[[], None] | None:
    """A pre-exec hook asking Linux to SIGTERM the child when rass dies.

    None off Linux or if prctl cannot be found.  The ctypes lookup
    happens here, in the parent: the hook itself runs between fork and
    exec and must do as little as possible."""
    if not sys.platform.startswith('linux'):
        return None
    try:
        prctl = ctypes.CDLL(None, use_errno=True).prctl
    except (OSError, AttributeError):
        return None
    parent = os.getpid()

    def hook() -> None:
        # PDEATHSIG fires when the *thread* that forked exits, not the
        # process.  The fork happens on the event-loop thread, which
        # lives as long as rass; launch() must never run in an executor
        # thread, or children would get SIGTERM when that thread ends.
        try:
            prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
            if os.getppid() != parent:  # rass died before prctl
                os.kill(os.getpid(), signal.SIGTERM)
        except Exception:  # noqa: BLE001, S110 (best effort)
            pass

    return hook


def _process_group_kwargs() -> dict[str, Any]:
    """Popen keyword arguments for a new process group (POSIX)."""
    kwargs: dict[str, Any] = {'process_group': 0}
    if (pdeathsig := _pdeathsig_hook()) is not None:
        kwargs['preexec_fn'] = pdeathsig
    return kwargs


class _ExitProtocol(asyncio.subprocess.SubprocessStreamProtocol):
    """asyncio's stream protocol, plus an event set when the process
    exits, whatever its pipes do."""

    def __init__(self, limit: int, loop: asyncio.AbstractEventLoop):
        super().__init__(limit=limit, loop=loop)
        self.exited = asyncio.Event()

    def process_exited(self) -> None:
        super().process_exited()
        self.exited.set()


class ServerProcess(asyncio.subprocess.Process):
    """A Process whose wait() returns when the process exits.  Before
    Python 3.13 (CPython gh-119710) Process.wait() also waits for the
    pipes to close, so a leftover child holding the server's stdout
    would hide its exit for as long as that child lives."""

    def __init__(
        self,
        transport: asyncio.SubprocessTransport,
        protocol: _ExitProtocol,
        loop: asyncio.AbstractEventLoop,
    ):
        super().__init__(transport, protocol, loop)
        self._exited = protocol.exited

    async def wait(self) -> int:
        await self._exited.wait()
        rc = self.returncode
        assert rc is not None
        return rc


async def launch(
    spec: ServerSpec,
    *,
    new_process_group: bool = os.name == 'posix',
    capture_stderr: bool = True,
) -> asyncio.subprocess.Process:
    """Start SPEC's server with piped stdio (stderr is inherited unless
    CAPTURE_STDERR).

    The child's argv[0] stays cmd[0] while the resolved file is run.
    With NEW_PROCESS_GROUP (the POSIX default) the child leads its own
    process group (not a new session: it keeps the terminal), so a
    terminal Ctrl-C reaches only rass; on Linux it also gets SIGTERM
    when rass dies.  Raise ServerLaunchError if it cannot start."""
    env = effective_env(spec)
    extra = _process_group_kwargs() if new_process_group else {}
    resolved = check_launchable(spec)
    loop = asyncio.get_running_loop()
    try:
        # asyncio.create_subprocess_exec, with our protocol and Process
        transport, protocol = await loop.subprocess_exec(
            lambda: _ExitProtocol(STREAM_LIMIT, loop),
            spec.cmd[0],
            *spec.cmd[1:],
            executable=resolved,
            env=env,
            cwd=spec.cwd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE if capture_stderr else None,
            **extra,
        )
    except OSError as e:
        raise ServerLaunchError(
            spec.label, spec.cmd, 'os-error', detail=str(e)
        ) from e
    return ServerProcess(transport, protocol, loop)
