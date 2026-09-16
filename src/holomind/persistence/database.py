"""DSN resolution and a connection-owning context manager for the canonical PostgreSQL store.

The HoloMind cluster is a loopback-only, non-default-port installation; every connection path in this
module refuses the port of another local PostgreSQL (5432) and refuses any host that is not the loopback
interface, so a misconfigured DSN can never reach a different database by accident. The DSN must name the
loopback destination itself: a ``host`` or ``hostaddr`` on the loopback interface and the HoloMind port,
nothing that the environment or a service file would have to complete. The refusal covers every shape
libpq itself honours, not just the plain ``host=``/``port=`` keys: a comma-separated fallback list for
``host``, ``hostaddr`` or ``port``; a DSN that omits its port or names no host at all (refused whatever
``PGPORT``, ``PGHOST`` or ``PGHOSTADDR`` say -- libpq would otherwise reach for its Unix-socket default);
``PGHOST``, ``PGHOSTADDR`` or ``PGPORT`` naming anything other than the loopback interface or the
HoloMind port, refused even when the DSN itself is complete; a ``service=`` key anywhere in a DSN, since
a service file may supply ``hostaddr`` and every other parameter libpq honours even when the DSN names a
host; and ``PGSERVICE`` or ``PGSERVICEFILE`` set in the environment at all.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Self

import psycopg
from psycopg import Connection, Cursor
from psycopg.conninfo import conninfo_to_dict

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]

_REFUSED_PORT = 5432
_DEFAULT_PORT = 5433
_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})
_ALLOWED_HOSTADDR = "127.0.0.1"
_KEY_PATTERN = re.compile(r"[A-Z0-9_]+")
_INLINE_COMMENT_PATTERN = re.compile(r"\s#")


def _strip_matching_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_env_file(path: Path) -> dict[str, str]:
    """Read ``.env`` with the same value rules as ``scripts/db_up.sh``: a ``#`` starts a comment only
    when preceded by whitespace, a line with an empty key is ignored, and matching surrounding quotes
    are stripped from the value."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, separator, raw_value = line.partition("=")
        if not separator or key == "" or not _KEY_PATTERN.fullmatch(key):
            continue
        comment = _INLINE_COMMENT_PATTERN.search(raw_value)
        value = raw_value[: comment.start()] if comment else raw_value
        values[key] = _strip_matching_quotes(value.strip())
    return values


def resolve_env(name: str, *, root: Path | None = None) -> str | None:
    """Resolve a configuration variable: the process environment wins; otherwise ``.env`` at ``root``,
    the repository root (``REPOSITORY_ROOT`` as it stands at call time) when none is given."""
    value = os.environ.get(name)
    if value:
        return value
    env_root = root if root is not None else REPOSITORY_ROOT
    return _parse_env_file(env_root / ".env").get(name) or None


def _split(value: object) -> list[str]:
    """libpq accepts a comma-separated list for ``host``, ``hostaddr`` and ``port`` (one value per
    fallback host); every value in the list is checked, not just the first."""
    return [token for token in str(value).split(",")] if value else []


_PORT_TOKEN = re.compile(r"[0-9]+")


def _expected_port() -> int:
    """The HoloMind cluster's own port: 5433 unless ``HOLOMIND_PG_PORT`` says otherwise. An empty value
    says nothing and counts as unset (the same convention ``scripts/db_up.sh`` follows with its default),
    never as a port. A set value obeys the shape rule a DSN port obeys -- plain ASCII digits, nothing
    ``int()`` alone would also admit -- and may not name 5432, so the port a DSN is held to is always one
    a DSN could spell."""
    raw = resolve_env("HOLOMIND_PG_PORT")
    if raw is None:
        return _DEFAULT_PORT
    if _PORT_TOKEN.fullmatch(raw) is None:
        raise ValueError(f"HOLOMIND_PG_PORT is not a plain port number: {raw!r}")
    parsed = int(raw)
    if parsed == _REFUSED_PORT:
        raise ValueError(
            "HOLOMIND_PG_PORT names port 5432, which belongs to another local PostgreSQL; the HoloMind "
            "cluster never uses it"
        )
    return parsed


def _check_port(raw: str, expected: int) -> None:
    # Plain ASCII digits only, the shape libpq itself parses: ``int()`` would also admit a sign, an
    # underscore or non-ASCII digits, which libpq refuses -- fail closed on the same shapes it does.
    if not isinstance(raw, str) or _PORT_TOKEN.fullmatch(raw) is None:
        raise ValueError(f"refusing a DSN whose port is not a plain number: {raw!r}")
    parsed = int(raw)
    # 5432 is refused unconditionally, whatever ``expected`` says.
    if parsed == _REFUSED_PORT:
        raise ValueError("refusing a DSN on port 5432 -- that port belongs to another local PostgreSQL")
    if parsed != expected:
        raise ValueError(f"refusing a DSN on port {parsed}; the HoloMind cluster uses port {expected}")


def _refuse_unsafe_environment(expected_port: int) -> None:
    """The libpq environment fallbacks are judged on their own, whatever the DSN says: a ``PGPORT``,
    ``PGHOST`` or ``PGHOSTADDR`` naming anything but the HoloMind port or the loopback interface is
    refused even when the DSN is complete and would override it, and ``PGSERVICE`` or ``PGSERVICEFILE``
    is refused outright -- a service file supplies parameters the DSN string never shows."""
    for name in ("PGSERVICE", "PGSERVICEFILE"):
        if os.environ.get(name) is not None:
            raise ValueError(
                f"refusing to connect while {name} is set in the environment; a service file would "
                "supply connection parameters the DSN itself does not show"
            )
    env_port = os.environ.get("PGPORT")
    if env_port is not None:
        for token in _split(env_port):
            try:
                _check_port(token, expected_port)
            except ValueError as error:
                raise ValueError(f"refusing to connect while PGPORT names {token!r}: {error}") from error
    env_host = os.environ.get("PGHOST")
    if env_host is not None:
        for token in _split(env_host):
            if token not in _ALLOWED_HOSTS:
                raise ValueError(f"refusing to connect while PGHOST names a non-loopback host: {token!r}")
    env_hostaddr = os.environ.get("PGHOSTADDR")
    if env_hostaddr is not None:
        for token in _split(env_hostaddr):
            if token != _ALLOWED_HOSTADDR:
                raise ValueError(
                    f"refusing to connect while PGHOSTADDR names a non-loopback address: {token!r}"
                )


def _refuse_unsafe_dsn(dsn: str) -> None:
    """Refuse ``dsn`` with a ``ValueError`` naming the rule it breaks; return when it names the loopback
    destination itself and the environment adds nothing. A parse failure is raised with neither
    ``__cause__`` nor ``__context__`` and after this frame's own copy of the conninfo is dropped: libpq
    quotes the offending token in its message, and a DSN malformed at a credential token would otherwise
    render that token in the traceback."""
    try:
        info = conninfo_to_dict(dsn)
    except (psycopg.ProgrammingError, ValueError):
        # conninfo_to_dict raises ProgrammingError for a malformed conninfo string, and a plain
        # UnicodeEncodeError (a ValueError) for one that parses but carries a lone surrogate the codec
        # cannot encode; both name an unparseable DSN, not a DSN this function can go on to judge.
        info = None
    if info is None:
        del dsn
        raise ValueError("the DSN could not be parsed") from None

    # service= resolves its destination, and every other parameter libpq honours, from pg_service.conf,
    # outside this DSN string entirely -- with or without a host of its own alongside.
    if "service" in info:
        raise ValueError(
            "refusing a DSN that uses service=; the DSN must name the loopback destination itself, a "
            "service file never completes it"
        )

    expected_port = _expected_port()
    _refuse_unsafe_environment(expected_port)
    port_tokens = _split(info.get("port"))
    if not port_tokens:
        # libpq would fall back to PGPORT, else its compiled-in default of 5432; neither is allowed to
        # complete a DSN, so an omitted port is refused outright, whatever the environment says.
        raise ValueError(
            "refusing a DSN that omits its port; the DSN must name the HoloMind port itself, the "
            "environment never completes it"
        )
    for token in port_tokens:
        _check_port(token, expected_port)

    host_tokens = _split(info.get("host"))
    hostaddr_tokens = _split(info.get("hostaddr"))
    for token in host_tokens:
        if token not in _ALLOWED_HOSTS:
            raise ValueError(
                f"refusing a DSN whose host is not loopback: {token!r} is not 127.0.0.1 or localhost"
            )
    for token in hostaddr_tokens:
        if token != _ALLOWED_HOSTADDR:
            raise ValueError(f"refusing a DSN whose hostaddr is not loopback: {token!r} is not 127.0.0.1")

    if not host_tokens and not hostaddr_tokens:
        # libpq falls back to PGHOST/PGHOSTADDR when a DSN names no host at all, and with neither set it
        # reaches for its compiled-in Unix-socket directory; none of those is the loopback TCP endpoint
        # this module admits, so a DSN that names no host is refused whatever the environment says.
        if os.environ.get("PGHOST") is not None or os.environ.get("PGHOSTADDR") is not None:
            raise ValueError(
                "refusing a DSN with no host while PGHOST or PGHOSTADDR is set in the environment"
            )
        raise ValueError(
            "refusing a DSN that omits its host; the DSN must name the loopback destination itself, the "
            "environment never completes it"
        )


class Dsn:
    """An opaque wrapper around a raw libpq conninfo string: ``repr``/``str`` show only ``host``,
    ``port`` and ``dbname``, never ``user`` or ``password``, so a refused or failed connection's error
    message never renders a secret. The raw conninfo travels wrapped through ``resolve_env`` (indirectly,
    via the caller), ``connect`` and ``Database``, and is unwrapped only at the point it is handed to the
    connection entry point itself."""

    __slots__ = ("_conninfo",)

    def __init__(self, conninfo: str) -> None:
        self._conninfo = conninfo

    def unwrap(self) -> str:
        """The raw conninfo this value wraps; called only immediately before ``psycopg.connect``."""
        return self._conninfo

    def _redacted_fields(self) -> tuple[str | None, str | None, str | None]:
        try:
            info = conninfo_to_dict(self._conninfo)
        except (psycopg.ProgrammingError, ValueError):
            # Same two failure shapes _refuse_unsafe_dsn catches: a malformed conninfo (ProgrammingError)
            # and one a lone surrogate makes unencodable (UnicodeEncodeError, a ValueError) -- neither
            # leaves anything to redact, and repr/str must still render rather than raise.
            return (None, None, None)
        host = _split(info.get("host"))
        port = _split(info.get("port"))
        return (host[0] if host else None, port[0] if port else None, info.get("dbname"))

    def __repr__(self) -> str:
        host, port, dbname = self._redacted_fields()
        return f"Dsn(host={host!r}, port={port!r}, dbname={dbname!r})"

    __str__ = __repr__

    def __reduce__(self) -> tuple[object, ...]:
        # Pickling would serialise the slot -- conninfo and all -- into bytes a tracker could store; a
        # Dsn is a process-local value and refuses to leave the process that way.
        raise TypeError("a Dsn cannot be pickled: it wraps the raw conninfo")

    def __getstate__(self) -> tuple[object, ...]:
        # Python 3.11+ falls back to a default __getstate__ that returns the slot state directly when a
        # class defines none of its own, which would hand the conninfo to any consumer that calls this
        # method itself, pickle or not; refuse it the same way __reduce__ already refuses pickling.
        raise TypeError("a Dsn cannot be pickled: it wraps the raw conninfo")


def _dsn_refusal(wrapped: Dsn) -> str | None:
    """The message ``_refuse_unsafe_dsn`` refuses ``wrapped`` with, or ``None`` when it may be handed to
    the connection entry point. The raise itself is left to ``connect``: this frame and every frame
    below it hold the conninfo, and all of them have returned by the time the refusal is raised, so the
    failure's traceback never reaches a frame that held it."""
    try:
        _refuse_unsafe_dsn(wrapped.unwrap())
    except ValueError as error:
        return str(error)
    return None


def validate_dsn(dsn: str | Dsn | None = None) -> Dsn:
    """Return an opaque DSN only after the canonical local-database checks.

    Consumers that must hand the conninfo to a library-owned connection
    factory use this before doing so; it preserves the same 5432, loopback,
    service-file, and environment refusal boundary as :func:`connect`.
    """
    resolved = dsn if dsn is not None else resolve_env("HOLOMIND_DSN")
    if not resolved:
        raise ValueError("HOLOMIND_DSN is not configured (set the environment variable or .env)")
    wrapped = resolved if isinstance(resolved, Dsn) else Dsn(resolved)
    del dsn, resolved
    refusal = _dsn_refusal(wrapped)
    if refusal is not None:
        del wrapped
        raise ValueError(refusal)
    return wrapped


def connect(dsn: str | Dsn | None = None) -> Connection:
    """Open a connection to the configured PostgreSQL cluster.

    ``dsn`` wins when given; otherwise ``HOLOMIND_DSN`` is resolved from the environment, else ``.env``.
    Any DSN naming port 5432 or a non-loopback host is refused before a connection is attempted. A DSN
    passed as a plain ``str`` is wrapped in a ``Dsn`` immediately and unwrapped only at the call to
    ``psycopg.connect`` below; a connection ``psycopg.connect`` itself refuses or fails to open never
    surfaces the raw conninfo -- whatever ``psycopg.Error`` it raises (an ``OperationalError`` for a
    refused or failed connection, a ``ProgrammingError`` for an option value libpq rejects, any other
    subclass) is caught there and replaced outright by a ``RuntimeError`` that names the redacted
    destination and the error class only, whose ``__context__`` and ``__cause__`` are both ``None``.

    The frames of the failure hold no conninfo: every refusal and the ``RuntimeError`` alike are raised
    from this frame after every local that holds or wraps the conninfo (``dsn``, ``resolved``,
    ``wrapped``) has been deleted, and the helper frames that held it have all returned, so a walk over
    the traceback's frames finds no raw conninfo, no ``Dsn`` to unwrap and no attribute that carries
    either. The caller's own objects are the caller's: a ``Dsn`` or string the caller keeps a reference
    to is not this function's to delete -- ``Database.__enter__`` is such a caller, its frame holds
    ``self`` and ``self`` holds the ``Dsn`` -- and a ``Dsn`` stays opaque wherever it lives:
    ``repr``, ``str`` and ``format`` render only the redacted destination, it has no ``__dict__`` for an
    attribute walk to read, and it refuses to be pickled, so a rendering of any frame, local or attribute
    never reaches the conninfo; ``unwrap()`` -- a deliberate call on an object one already holds -- is
    the only way in.
    """
    resolved = dsn if dsn is not None else resolve_env("HOLOMIND_DSN")
    if not resolved:
        raise ValueError("HOLOMIND_DSN is not configured (set the environment variable or .env)")
    wrapped = resolved if isinstance(resolved, Dsn) else Dsn(resolved)
    del dsn, resolved
    # _refuse_unsafe_dsn parses with conninfo_to_dict, a local, in-memory parse that never opens a
    # socket, and it runs before psycopg.connect below, so a refused DSN never reaches a server at all.
    refusal = _dsn_refusal(wrapped)
    if refusal is not None:
        del wrapped
        raise ValueError(refusal)
    try:
        return psycopg.connect(wrapped.unwrap())
    except psycopg.Error as error:
        # Every psycopg failure class, not only OperationalError: an option value libpq rejects raises a
        # ProgrammingError from the same call, and an escaping exception would leave this frame's locals
        # -- the Dsn among them -- reachable from its traceback.
        kind = type(error).__name__
        host, port, dbname = wrapped._redacted_fields()
    # Raised outside the except block on purpose: a raise inside it would attach the psycopg error --
    # and with it the raw conninfo -- as __context__, whatever the exception's own attributes say.
    del wrapped
    raise RuntimeError(
        f"could not connect to the configured database at {host}:{port}/{dbname} "
        f"(the connection entry point raised {kind})"
    )


class Database:
    """A connection-owning context manager over the canonical store.

    ``with Database(dsn) as db:`` opens a connection for the block and closes it on exit;
    ``db.transaction()`` yields a cursor scoped to a single transaction, committing on a clean exit and
    rolling back on an unhandled exception.
    """

    def __init__(self, dsn: str | Dsn | None = None) -> None:
        self._dsn = dsn if dsn is None or isinstance(dsn, Dsn) else Dsn(dsn)
        self._connection: Connection | None = None

    def __enter__(self) -> Self:
        self._connection = connect(self._dsn)
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    @property
    def connection(self) -> Connection:
        if self._connection is None:
            raise RuntimeError("Database is not open; use it as a context manager")
        return self._connection

    @contextmanager
    def transaction(self) -> Iterator[Cursor]:
        connection = self.connection
        with connection.transaction(), connection.cursor() as cursor:
            yield cursor
