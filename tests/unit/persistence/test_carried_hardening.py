"""Four hardening items carried from the provenance capability's deferred bundle, each proven with its
own negative test:

H1 (``_AppendOnlyRepository.supersede``): ``old_id`` is a lookup key nothing validated before it reached
``_write``, so a NUL-bearing one hit psycopg's bare ``DataError``; it is now refused by name, before any
SQL, and writes no row.

H2 (``migrate.apply``): a migration file's bytes were read twice -- once for the digest, again as text to
execute -- so a file changed between the two reads could execute bytes other than the digest recorded;
each file is now read once into an immutable snapshot that both the digest and the executed text derive
from.

H3 (``database.Dsn.__getstate__``): Python 3.11+ synthesises a default ``__getstate__`` from
``__slots__`` when a class defines none of its own, handing the wrapped conninfo to any direct caller;
``Dsn`` now refuses it the same way ``__reduce__`` already refuses pickling.

H4 (``database._refuse_unsafe_dsn`` / ``Dsn._redacted_fields``): both caught only
``psycopg.ProgrammingError``, but ``conninfo_to_dict`` raises a plain ``UnicodeEncodeError`` (a
``ValueError``) on a lone surrogate, so a surrogate-bearing DSN escaped the refusal with the codec's own
message, and ``repr(Dsn(...))`` raised instead of rendering the redacted form; both now catch
``(psycopg.ProgrammingError, ValueError)``.
"""

from __future__ import annotations

import copy
import hashlib
import pickle
from contextlib import contextmanager

import psycopg
import pytest

from holomind.domain.documentary import Citation
from holomind.domain.identity import mint_id
from holomind.persistence import migrate
from holomind.persistence.database import Database, Dsn, _refuse_unsafe_dsn
from holomind.persistence.repositories import CitationRepository

# ---------------------------------------------------------------------------------------------------
# H1
# ---------------------------------------------------------------------------------------------------


def _citation(manifestation_id: str, **overrides: object) -> Citation:
    fields: dict[str, object] = {
        "id": mint_id(),
        "manifestation_id": manifestation_id,
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 10,
        "quoted_text": "Synthetic evidence witness.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    fields.update(overrides)
    return Citation(**fields)


def _citation_row_count(database: Database) -> int:
    with database.transaction() as cursor:
        cursor.execute("select count(*) from citation")
        return cursor.fetchone()[0]


def test_supersede_refuses_a_nul_bearing_old_id_before_any_sql_and_writes_no_row(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    poisoned_old_id = "hm.citation.old\x00x"
    before = _citation_row_count(database)
    with pytest.raises(ValueError, match="old_id carries a NUL character"):
        citations.supersede(poisoned_old_id, _citation(stored_manifestation_id))
    assert _citation_row_count(database) == before


def test_supersede_with_a_nul_free_unknown_old_id_still_reaches_the_foreign_key(
    database: Database, stored_manifestation_id: str
) -> None:
    citations = CitationRepository(database)
    unknown_old_id = mint_id()
    before = _citation_row_count(database)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        citations.supersede(unknown_old_id, _citation(stored_manifestation_id))
    assert _citation_row_count(database) == before


# ---------------------------------------------------------------------------------------------------
# H2
# ---------------------------------------------------------------------------------------------------


class _DriftingPath:
    """A stand-in for ``pathlib.Path`` whose ``read_bytes()`` returns different content on successive
    calls, and whose ``read_text()`` traps a call outright: a fix that reads a file's bytes exactly once
    and derives both the digest and the executed text from that one snapshot never calls either a second
    time, nor calls ``read_text()`` at all -- a reimplementation that reads bytes and text separately
    does one or the other, and this stand-in catches it."""

    def __init__(self, stem: str, variants: tuple[bytes, ...]) -> None:
        self.stem = stem
        self._variants = variants
        self.read_bytes_calls = 0

    def read_bytes(self) -> bytes:
        content = self._variants[min(self.read_bytes_calls, len(self._variants) - 1)]
        self.read_bytes_calls += 1
        return content

    def read_text(self, encoding: str = "utf-8") -> str:
        raise AssertionError(
            "apply() must derive the executed text from the same read_bytes() snapshot it digests, "
            "never from a separate read_text() call"
        )


class _FakeDir:
    def __init__(self, paths: list[_DriftingPath]) -> None:
        self._paths = paths

    def is_dir(self) -> bool:
        return True

    def glob(self, pattern: str) -> list[_DriftingPath]:
        assert pattern == "*.sql"
        return list(self._paths)


class _FakeCursor:
    def __init__(self, calls: list[tuple[str, object]]) -> None:
        self._calls = calls
        self._kind: str | None = None
        self._value: object = None

    def execute(self, statement: str, params: object = None) -> None:
        self._calls.append((statement, params))
        stripped = statement.strip()
        if stripped.startswith("select version from schema_migrations"):
            self._kind, self._value = "fetchall", []
        elif stripped.startswith("select sha256 from schema_migrations where version"):
            self._kind, self._value = "fetchone", None
        else:
            self._kind, self._value = None, None

    def fetchall(self) -> list[object]:
        return self._value if self._kind == "fetchall" else []

    def fetchone(self) -> object:
        return self._value if self._kind == "fetchone" else None


class _FakeDatabase:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    @contextmanager
    def transaction(self):
        yield _FakeCursor(self.calls)


def test_apply_derives_the_digest_and_the_executed_text_from_one_byte_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = b"create table if not exists synthetic_h2_first (id text primary key);\n"
    second = b"create table if not exists synthetic_h2_second (id text primary key);\n"
    path = _DriftingPath("0001_synthetic_h2_probe", (first, second))
    fake_dir = _FakeDir([path])
    monkeypatch.setattr("holomind.persistence.migrate.os.access", lambda *_args, **_kwargs: True)
    db = _FakeDatabase()

    monkeypatch.setattr(migrate, "MIGRATION_MANIFEST", {path.stem: hashlib.sha256(first).hexdigest()})
    applied = migrate.apply(db, migrations_dir=fake_dir)

    assert applied == ("0001_synthetic_h2_probe",)
    # Exactly one read: read_text() would have raised, and a second read_bytes() call would have handed
    # back ``second`` instead -- neither happened.
    assert path.read_bytes_calls == 1

    executed = [statement for statement, _params in db.calls if statement == first.decode("utf-8")]
    assert executed == [first.decode("utf-8")]
    assert second.decode("utf-8") not in [statement for statement, _params in db.calls]

    (recorded_params,) = [
        params
        for statement, params in db.calls
        if isinstance(statement, str) and statement.strip().startswith("insert into schema_migrations")
    ]
    _version, recorded_digest = recorded_params
    assert recorded_digest == hashlib.sha256(first).hexdigest()


# ---------------------------------------------------------------------------------------------------
# H3
# ---------------------------------------------------------------------------------------------------

_FAKE_USER = "synthetic_user"
_FAKE_PASSWORD = "synthetic_password"
# Assembled so no credential-shaped token appears in the tracked file (see test_database.py).
_FAKE_DSN = "postgresql:" + "//" + _FAKE_USER + ":" + _FAKE_PASSWORD + "@" + "127.0.0.1:5433/holomind_test"


def test_dsn_getstate_raises_the_same_type_error_as_reduce() -> None:
    dsn = Dsn(_FAKE_DSN)
    with pytest.raises(TypeError, match="cannot be pickled"):
        dsn.__getstate__()


def test_dsn_copy_and_deepcopy_still_raise() -> None:
    dsn = Dsn(_FAKE_DSN)
    with pytest.raises(TypeError, match="cannot be pickled"):
        copy.copy(dsn)
    with pytest.raises(TypeError, match="cannot be pickled"):
        copy.deepcopy(dsn)
    with pytest.raises(TypeError, match="cannot be pickled"):
        pickle.dumps(dsn)


# ---------------------------------------------------------------------------------------------------
# H4
# ---------------------------------------------------------------------------------------------------

_SURROGATE = "\ud800"
_SURROGATE_USER = "synthetic_surrogate_user"
_SURROGATE_PASSWORD = "synthetic_surrogate_password"


def _surrogate_dsn() -> str:
    # Assembled so no credential-shaped token appears in the tracked file; the lone surrogate makes
    # the whole conninfo unencodable, which is the condition under test.
    base = (
        "postgresql:"
        + "//"
        + _SURROGATE_USER
        + ":"
        + _SURROGATE_PASSWORD
        + "@"
        + "127.0.0.1:5433/holomind_test"
    )
    return base + "?options=" + _SURROGATE


def test_refuse_unsafe_dsn_refuses_a_lone_surrogate_with_the_parse_message() -> None:
    with pytest.raises(ValueError, match="the DSN could not be parsed") as excinfo:
        _refuse_unsafe_dsn(_surrogate_dsn())
    assert _SURROGATE_USER not in str(excinfo.value)
    assert _SURROGATE_PASSWORD not in str(excinfo.value)


def test_dsn_repr_renders_the_redacted_form_for_a_lone_surrogate_without_raising() -> None:
    dsn = Dsn(_surrogate_dsn())
    rendered = repr(dsn)
    assert rendered == "Dsn(host=None, port=None, dbname=None)"
    assert _SURROGATE_USER not in rendered
    assert _SURROGATE_PASSWORD not in rendered
