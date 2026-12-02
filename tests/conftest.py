"""Session-wide database fixture shared by every persistence-backed test, and the stored rows a record
under test may need to name.

Isolated: each test session gets its own schema, named at random, dropped at exit; no test here ever
touches a schema it did not create, or a database other than the one ``HOLOMIND_TEST_DSN`` names. A test
that needs the database fails explicitly when none is configured -- it never skips. The schema's
lifetime is ``_schema_lifetime``: ``create schema`` runs before the ``try`` whose ``finally`` drops the
schema, so the drop runs only for a schema this fixture created -- a schema of the same name that
already existed makes the creation itself fail and is left alone -- and everything after the creation
(the ``search_path``, ``apply()``, the ``yield``) runs inside that ``try``, so a broken migration never
leaks a schema behind. The ``schema_lifetime`` fixture hands the same context manager to a test that
exercises it on a schema of its own.

Every test that requests the ``database`` fixture is marked ``database`` at collection time, so a run
without the dedicated test database can leave the whole class out (``-m "not database"``) by the marker
alone, and a run that selects it (``-m database``) still fails, never skips, when the DSN is unset.

The ``stored_*_id`` fixtures write one row each of a table a repository checks references against
(``holomind.persistence.repositories._refuse_absent``) and hand back its id, so a test can build a
record whose references the store actually holds.
Collected test order can be shuffled with ``--shuffle-seed`` for reproducible runs.
"""

from __future__ import annotations

import random
import secrets
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from holomind.corpus.persistence import ManifestationRegistryRepository, SourceRegistryRepository
from holomind.corpus.registry import CanonicalRegistry, SourceRecord
from holomind.domain.identity import mint_id
from holomind.persistence.database import Database, Dsn, resolve_env
from holomind.persistence.migrate import apply
from holomind.persistence.repositories import ManifestationRepository


_SHUFFLE_SEED = pytest.StashKey[int]()


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("holomind")
    group.addoption(
        "--shuffle-seed",
        dest="shuffle_seed",
        default=None,
        metavar="SEED",
        help="Shuffle the collected tests with a reproducible seed (an integer, or 'random' to draw one).",
    )


def pytest_configure(config: pytest.Config) -> None:
    value = config.getoption("shuffle_seed")
    if value is None:
        return
    if value == "random":
        seed = secrets.randbelow(2**32)
    else:
        try:
            seed = int(value)
        except ValueError:
            raise pytest.UsageError("--shuffle-seed must be a non-negative integer or 'random'") from None
        if seed < 0:
            raise pytest.UsageError("--shuffle-seed must be a non-negative integer or 'random'")
    config.stash[_SHUFFLE_SEED] = seed


def pytest_report_header(config: pytest.Config) -> str | None:
    seed = config.stash.get(_SHUFFLE_SEED, None)
    if seed is None:
        return None
    return f"holomind: test order shuffled, shuffle seed={seed}"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if "database" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.database)
    seed = config.stash.get(_SHUFFLE_SEED, None)
    if seed is not None:
        random.Random(seed).shuffle(items)


def pytest_terminal_summary(terminalreporter, exitstatus, config: pytest.Config) -> None:
    seed = config.stash.get(_SHUFFLE_SEED, None)
    if seed is not None and exitstatus != 0:
        terminalreporter.write_line(f"holomind: reproduce this order with --shuffle-seed={seed}")


@contextmanager
def _schema_lifetime(db: Database, schema: str) -> Iterator[None]:
    """Create ``schema`` (refused by the server when the name is already taken), make it the search
    path and run the caller's block, then drop it -- the drop runs only once the creation has succeeded,
    and runs whether the block completed or raised."""
    with db.transaction() as cursor:
        cursor.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
    try:
        with db.transaction() as cursor:
            cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(schema)))
        yield
    finally:
        with db.transaction() as cursor:
            cursor.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(schema)))


@pytest.fixture(scope="session")
def database() -> Iterator[Database]:
    dsn = resolve_env("HOLOMIND_TEST_DSN")
    if not dsn:
        pytest.fail("HOLOMIND_TEST_DSN is unset; configure the dedicated test database (see .env.example)")
    schema = f"t_{secrets.token_hex(8)}"
    with Database(Dsn(dsn)) as db, _schema_lifetime(db, schema):
        apply(db)
        yield db


@pytest.fixture
def schema_lifetime() -> Callable[[Database, str], AbstractContextManager[None]]:
    return _schema_lifetime


def _stored_record_row(database: Database, table: str) -> str:
    """A minimal row of a canonical table that stores its record as one jsonb column, with a fresh id."""
    row_id = mint_id()
    with database.transaction() as cursor:
        cursor.execute(
            sql.SQL("insert into {} (id, record) values (%s, %s)").format(sql.Identifier(table)),
            (row_id, Jsonb({})),
        )
    return row_id


@pytest.fixture
def stored_edition_id(database: Database) -> str:
    return _stored_record_row(database, "edition")


@pytest.fixture
def stored_translation_segment_id(database: Database) -> str:
    return _stored_record_row(database, "translation_segment_revision")


@pytest.fixture
def stored_distillation_run_id(database: Database) -> str:
    return _stored_record_row(database, "distillation_run")


@pytest.fixture
def stored_manifestation_id(database: Database, stored_edition_id: str) -> str:
    manifestation = ManifestationRepository(database).insert(
        edition_id=stored_edition_id,
        sha256="0" * 64,
        storage_uri="holomind://manifestation/" + "0" * 64,
        availability="AVAILABLE",
        rights_statement="Synthetic stored manifestation.",
        rights_evidence="https://example.invalid/rights",
        public_export_allowed=False,
        rights_class="RIGHTS_REVIEW_REQUIRED",
        format="text",
    )
    return manifestation.id


@pytest.fixture
def canonical_registry_factory(database: Database):
    """Persist a synthetic registry witness before it is used at an authority boundary.

    This fixture deliberately has no in-memory authority shortcut: CAP-006
    acquisition and contract tests exercise the same append-only registry join
    that production admission uses. The random suffix keeps the session-scoped
    isolated schema free of identity collisions between otherwise similar tests.
    """
    sources = SourceRegistryRepository(database)
    manifestations = ManifestationRegistryRepository(database)

    def persist(source: SourceRecord) -> tuple[SourceRecord, CanonicalRegistry]:
        suffix = secrets.token_hex(8)
        source_id = f"{source.source_id}.{suffix}"
        source_copy = source.model_copy(update={"source_id": source_id, "manifestations": ()})
        sources.insert(source_copy)
        for item in source.manifestations:
            manifestations.insert(
                item.model_copy(update={"manifestation_id": f"{item.manifestation_id}.{suffix}"}),
                source_id=source_id,
            )
        registry = CanonicalRegistry(sources, manifestations)
        return registry.source(source_id), registry

    return persist
