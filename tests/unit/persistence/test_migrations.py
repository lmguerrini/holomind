"""Migrations are idempotent, a version that changed on disk after being recorded is refused, each file
is applied inside one transaction, every file from the convention version on begins with a precondition
block that refuses rows it cannot represent, the pre-convention version 0005 is guarded by the same kind
of block run from code through the real ``apply`` sequence, and ``schema_digest`` is a deterministic
function of the schema's behaviour alone."""

from __future__ import annotations

import hashlib
import secrets
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from holomind.domain.identity import mint_id
from holomind.persistence.database import Database
from holomind.persistence.migrate import (
    _PRE_CONVENTION_PRECONDITIONS,
    MIGRATION_MANIFEST,
    MIGRATIONS_DIR,
    PRECONDITION_CONVENTION_FROM,
    apply,
    check_bundle,
    precondition_block,
    schema_digest,
)

# A precondition block that can never fire, for a scratch migration whose subject is something else.
_VACUOUS_PRECONDITION = (
    "do $$ begin if false then raise exception 'synthetic precondition, never reached'; end if; end $$;\n"
)


@contextmanager
def _probe_schema(database: Database, prefix: str) -> Iterator[str]:
    """A private schema for a test that applies migrations or alters the schema itself, so the shared
    session schema every other test depends on is never disturbed; dropped on the way out."""
    probe_schema = f"t_{prefix}_{secrets.token_hex(8)}"
    with database.transaction() as cursor:
        cursor.execute("select current_schema()")
        (home_schema,) = cursor.fetchone()
        cursor.execute(sql.SQL("create schema {}").format(sql.Identifier(probe_schema)))
        cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(probe_schema)))
    try:
        yield probe_schema
    finally:
        with database.transaction() as cursor:
            cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(home_schema)))
            cursor.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(probe_schema)))


def _copy_migrations(target: Path, *, through: str | None = None) -> Path:
    """The real migration files copied into ``target``; with ``through`` given, only the files up to and
    including that version prefix, so a schema can be built as it stood before a later migration."""
    target.mkdir()
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if through is None or path.stem[:4] <= through:
            shutil.copy(path, target / path.name)
    return target


def test_applying_twice_produces_an_identical_schema_digest(database: Database) -> None:
    first = schema_digest(database)
    assert apply(database) == ()
    second = schema_digest(database)
    assert first == second


def test_schema_digest_changes_when_a_truncate_trigger_is_dropped(database: Database) -> None:
    """``information_schema.triggers`` omits a trigger on TRUNCATE outright (the SQL standard does not
    define one), so refuse_truncate never showed up in the fingerprint at all before ``schema_digest``
    read from ``pg_trigger`` directly; this proves it now does, in a private scratch schema so dropping a
    real trigger here never touches the shared session schema every other test in this tree depends on."""
    probe_schema = f"t_trigger_probe_{secrets.token_hex(8)}"
    with database.transaction() as cursor:
        cursor.execute("select current_schema()")
        (home_schema,) = cursor.fetchone()
        cursor.execute(sql.SQL("create schema {}").format(sql.Identifier(probe_schema)))
        cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(probe_schema)))
    try:
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("drop trigger refuse_truncate on work")
        after = schema_digest(database)
        assert before != after
    finally:
        with database.transaction() as cursor:
            cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(home_schema)))
            cursor.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(probe_schema)))


def test_a_tampered_migration_file_is_refused(database: Database, tmp_path: Path) -> None:
    tampered_dir = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, tampered_dir)
    target = min(tampered_dir.glob("*.sql"))
    original = bytearray(target.read_bytes())
    original[0] ^= 0xFF
    target.write_bytes(bytes(original))

    with pytest.raises(ValueError, match="has changed on disk"):
        apply(database, migrations_dir=tampered_dir, manifest=None)


def test_apply_refuses_an_absent_migrations_dir(database: Database, tmp_path: Path) -> None:
    absent_dir = tmp_path / "does-not-exist"
    with pytest.raises(ValueError, match="not a migrations directory"):
        apply(database, migrations_dir=absent_dir, manifest=None)


def test_apply_refuses_an_empty_migrations_dir(database: Database, tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match=r"no \*\.sql"):
        apply(database, migrations_dir=empty_dir, manifest=None)


def test_apply_refuses_an_unreadable_migrations_dir(database: Database, tmp_path: Path) -> None:
    unreadable_dir = tmp_path / "unreadable"
    unreadable_dir.mkdir()
    (unreadable_dir / "0001_x.sql").write_text("select 1;\n", encoding="utf-8")
    unreadable_dir.chmod(0o000)
    try:
        with pytest.raises(ValueError, match="not readable"):
            apply(database, migrations_dir=unreadable_dir, manifest=None)
    finally:
        unreadable_dir.chmod(0o755)


def test_apply_refuses_when_a_recorded_version_has_no_file_on_disk(
    database: Database, tmp_path: Path
) -> None:
    dwindling_dir = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, dwindling_dir)
    # database's own fixture setup already applied and recorded every real migration; removing one from
    # this copy reproduces "a recorded version whose file is gone" without needing a second apply() call.
    victim = min(dwindling_dir.glob("*.sql"))
    victim.unlink()

    with pytest.raises(ValueError, match="no matching file"):
        apply(database, migrations_dir=dwindling_dir, manifest=None)


def test_a_new_migration_in_a_copied_directory_is_applied_once(database: Database, tmp_path: Path) -> None:
    """Runs in its own private schema, on a version prefix ("9999_...") no real migration file will ever
    use, so this never depends on -- and never disturbs -- whatever `database`'s own shared schema and
    ``schema_migrations`` table already carry from other tests, regardless of test execution order."""
    extra_dir = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, extra_dir)
    marker = "9999_synthetic_probe_never_a_real_migration"
    (extra_dir / f"{marker}.sql").write_text(
        _VACUOUS_PRECONDITION + "create table if not exists synthetic_probe (id uuid primary key);\n",
        encoding="utf-8",
    )

    probe_schema = f"t_probe_{secrets.token_hex(8)}"
    with database.transaction() as cursor:
        cursor.execute("select current_schema()")
        (home_schema,) = cursor.fetchone()
        cursor.execute(sql.SQL("create schema {}").format(sql.Identifier(probe_schema)))
        cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(probe_schema)))
    try:
        first = apply(database, migrations_dir=extra_dir, manifest=None)
        assert marker in first
        assert apply(database, migrations_dir=extra_dir, manifest=None) == ()
    finally:
        with database.transaction() as cursor:
            cursor.execute(sql.SQL("set search_path to {}").format(sql.Identifier(home_schema)))
            cursor.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(probe_schema)))


def test_the_manifest_names_exactly_the_shipped_migration_files_with_their_digests() -> None:
    """The manifest and the directory pin each other: a new file needs its manifest row, a row needs its
    file, and every digest is the file's own."""
    shipped = {
        path.stem: hashlib.sha256(path.read_bytes()).hexdigest() for path in MIGRATIONS_DIR.glob("*.sql")
    }
    assert shipped == MIGRATION_MANIFEST
    assert list(MIGRATION_MANIFEST) == sorted(MIGRATION_MANIFEST)


def test_a_fresh_schema_refuses_a_bundle_missing_its_terminal_migration(
    database: Database, tmp_path: Path
) -> None:
    """Nothing is recorded on a fresh schema, so only the manifest can tell that the last file is gone."""
    partial_dir = _copy_migrations(tmp_path / "migrations")
    (partial_dir / max(partial_dir.glob("*.sql")).name).unlink()
    with _probe_schema(database, "partial"):
        with pytest.raises(ValueError, match=r"does not match the manifest: missing \['0013"):
            apply(database, migrations_dir=partial_dir)
        with database.transaction() as cursor:
            cursor.execute("select to_regclass('work')")
            assert cursor.fetchone() == (None,)


def test_a_fresh_schema_refuses_a_tampered_file_before_anything_is_applied(
    database: Database, tmp_path: Path
) -> None:
    tampered_dir = _copy_migrations(tmp_path / "migrations")
    first = min(tampered_dir.glob("*.sql"))
    first.write_text(
        first.read_text(encoding="utf-8") + "\n-- a comment appended after shipping\n", encoding="utf-8"
    )
    with _probe_schema(database, "tampered"):
        with pytest.raises(ValueError, match=r"carries changed file\(s\) \['0001"):
            apply(database, migrations_dir=tampered_dir)
        with database.transaction() as cursor:
            cursor.execute("select to_regclass('work')")
            assert cursor.fetchone() == (None,)


def test_a_bundle_with_a_stray_file_is_refused_by_the_manifest(tmp_path: Path) -> None:
    stray_dir = _copy_migrations(tmp_path / "migrations")
    (stray_dir / "9999_stray.sql").write_text("select 1;\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"stray \['9999_stray'\]"):
        check_bundle(stray_dir, MIGRATION_MANIFEST)


def test_the_shipped_bundle_satisfies_the_manifest() -> None:
    check_bundle(MIGRATIONS_DIR, MIGRATION_MANIFEST)


def test_every_migration_from_the_convention_version_on_begins_with_a_precondition_block() -> None:
    paths = sorted(MIGRATIONS_DIR.glob("*.sql"))
    subject = [path for path in paths if path.stem >= PRECONDITION_CONVENTION_FROM]
    assert [path.stem[:4] for path in subject] == ["0006", "0007", "0008", "0009", "0010", "0011", "0012", "0013"]
    for path in subject:
        block = precondition_block(path.read_text(encoding="utf-8"))
        assert block.startswith("do $$")
        assert "raise exception" in block


def test_precondition_block_refuses_a_file_that_begins_with_a_statement() -> None:
    with pytest.raises(ValueError, match="does not begin with a do"):
        precondition_block(
            "-- a comment\ncreate table t (id text);\ndo $$ begin raise exception 'x'; end $$;\n"
        )


def test_precondition_block_refuses_a_block_that_never_raises() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin perform 1; end $$;\ncreate table t (id text);\n")


def test_precondition_block_refuses_a_block_whose_only_raise_is_in_a_line_comment() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  -- raise exception 'only in a comment';\n  perform 1;\nend $$;\n")


def test_precondition_block_refuses_a_block_whose_only_raise_is_in_a_block_comment() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block(
            "do $$ begin\n  /* raise exception\n     'only in a comment'; */\n  perform 1;\nend $$;\n"
        )


def test_precondition_block_refuses_a_block_whose_only_raise_is_in_a_nested_block_comment() -> None:
    """PostgreSQL nests block comments: the inner close does not end the outer comment."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block(
            "do $$ begin\n  /* outer /* inner */ raise exception 'still inside the outer comment'; */\n"
            "  perform 1;\nend $$;\n"
        )


def test_precondition_block_refuses_a_block_whose_only_raise_is_inside_a_quoted_string() -> None:
    """A quoted sentence that merely mentions raising is text, not a statement."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform 'raise exception not executable';\nend $$;\n")


def test_precondition_block_refuses_a_raise_inside_a_string_with_a_doubled_quote() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform 'it''s a raise exception in words';\nend $$;\n")


def test_precondition_block_refuses_a_block_whose_only_raise_is_inside_a_dollar_quoted_string() -> None:
    """A tagged dollar-quoted string is a string: the words inside it never execute."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block(
            "do $$ begin perform $msg$raise exception not executable$msg$; end $$;\ncreate table t (id text);\n"
        )


def test_precondition_block_refuses_a_raise_inside_a_tagged_string_around_a_bare_dollar_pair() -> None:
    """Only its own tag closes a tagged string: a bare ``$$`` pair inside it neither closes the string
    nor opens a new one, so the raise between the bare pair is still text."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block(
            "do $$ begin\n  perform $q$ $$ raise exception 'nested' $$ $q$;\n  perform 1;\nend $$;\n"
        )


def test_precondition_block_refuses_a_raise_inside_a_bare_dollar_pair_in_the_body() -> None:
    """A bare ``$$`` pair inside the body is where PostgreSQL ends the do block itself: everything the
    block then holds is the text up to that pair, and the raise after it is not part of the block."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin perform $$raise exception$$; end $$;\n")


def test_precondition_block_refuses_a_raise_after_an_unterminated_dollar_quoted_string() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform $q$ open;\n  raise exception 'after';\nend $$;\n")


def test_precondition_block_refuses_a_raise_inside_an_escape_string_with_a_backslash_quote() -> None:
    """``E'...'`` honours a backslash-escaped quote: the literal runs past ``\\'`` to its real close, so
    the raise between the two is text; a standard-literal rule would end the string at the escaped quote
    and read the rest as SQL."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform E'it\\'s a raise exception in words';\nend $$;\n")


def test_precondition_block_refuses_a_raise_inside_an_escape_string_with_a_lower_case_prefix() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform e'it\\'s a raise exception in words';\nend $$;\n")


def test_precondition_block_refuses_a_raise_inside_an_escape_string_without_an_escape() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform E'a raise exception in words';\nend $$;\n")


def test_precondition_block_accepts_a_raise_whose_message_is_a_dollar_quoted_string() -> None:
    block = "do $$ begin\n  raise exception $msg$named, with a bare $$ pair inside$msg$;\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_accepts_a_raise_whose_message_is_an_escape_string() -> None:
    block = "do $$ begin\n  raise exception E'named\\'s message';\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_accepts_a_raise_after_an_identifier_ending_in_e_before_a_quote() -> None:
    """The escape-string rule applies to a bare ``E`` prefix only: ``like'x'`` is an identifier and a
    standard literal, so the raise after it is executable."""
    block = "do $$ begin\n  if 'a' like'a' then raise exception 'named'; end if;\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_refuses_a_raise_after_an_unterminated_standard_literal() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform 'open;\n  raise exception here;\nend $$;\n")


def test_precondition_block_accepts_a_raise_after_a_dollar_followed_by_a_digit() -> None:
    """A dollar-quote tag never begins with a digit: ``$1`` opens no string, so the raise after it is
    executable as far as the shape check can tell."""
    block = "do $$ begin\n  perform $1;\n  raise exception 'named';\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_accepts_a_raise_whose_message_is_a_quoted_string() -> None:
    block = "do $$ begin\n  /* a /* nested */ comment */ raise exception 'named';\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_accepts_a_raise_after_an_escape_string_with_a_backslash_quote() -> None:
    """The backslash escapes the quote inside ``E'…'``, so the string ends at the real closing quote and
    the raise that follows it is seen; a scanner that ended the string at the escaped quote would swallow
    the raise into a second, phantom literal."""
    block = "do $$ begin\n  perform E'it\\'s';\n  raise exception 'named';\nend $$;"
    assert precondition_block(block + "\n") == block


def test_precondition_block_refuses_a_raise_inside_an_escape_string_after_an_escaped_quote() -> None:
    with pytest.raises(ValueError, match="never raises"):
        precondition_block("do $$ begin\n  perform E'it\\'s a raise exception in words';\nend $$;\n")


def test_precondition_block_refuses_a_block_whose_only_raise_is_a_double_quoted_identifier() -> None:
    """``"raise exception"`` is a name, not a statement; a block that only names it never raises."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block(
            'do $$ declare "raise exception" int := 1; begin perform "raise exception"; end $$;\n'
        )


def test_precondition_block_refuses_a_raise_in_the_middle_of_a_double_quoted_identifier() -> None:
    """The whole identifier is a name, not only its first character: a raise anywhere inside the quotes
    is still a name."""
    with pytest.raises(ValueError, match="never raises"):
        precondition_block('do $$ declare "x raise exception y" int := 1; begin perform 1; end $$;\n')


def test_precondition_block_accepts_a_raise_after_a_double_quoted_identifier_with_a_doubled_quote() -> None:
    block = 'do $$ declare "a""b" int := 1; begin raise exception \'named\'; end $$;'
    assert precondition_block(block + "\n") == block


def test_precondition_block_accepts_a_raise_that_follows_a_comment_on_an_earlier_line() -> None:
    block = "do $$ begin\n  -- a comment first\n  raise exception 'real';\nend $$;"
    assert precondition_block(block + "\nselect 1;\n") == block


def test_precondition_block_accepts_a_comment_led_file_and_returns_only_the_block() -> None:
    text = (
        "-- one\n\n  -- two\ndo $$\nbegin\n  raise exception 'named';\nend $$;\ncreate table t (id text);\n"
    )
    assert precondition_block(text) == "do $$\nbegin\n  raise exception 'named';\nend $$;"


@pytest.mark.parametrize("version", ["9999", PRECONDITION_CONVENTION_FROM])
def test_apply_refuses_a_convention_era_migration_without_a_precondition_block(
    database: Database, tmp_path: Path, version: str
) -> None:
    """A later version and the convention's first version alike: the boundary itself is subject."""
    bare_dir = _copy_migrations(tmp_path / "migrations")
    if version == PRECONDITION_CONVENTION_FROM:
        for path in bare_dir.glob(f"{version}_*.sql"):
            path.unlink()
    (bare_dir / f"{version}_synthetic_without_precondition.sql").write_text(
        "create table if not exists synthetic_bare (id text primary key);\n", encoding="utf-8"
    )
    with _probe_schema(database, "bare"):
        with pytest.raises(
            ValueError, match=f"{version}_synthetic_without_precondition is refused: .*does not begin"
        ):
            apply(database, migrations_dir=bare_dir, manifest=None)
        with database.transaction() as cursor:
            cursor.execute("select to_regclass('synthetic_bare')")
            assert cursor.fetchone() == (None,)


def test_a_file_that_fails_on_its_second_statement_leaves_its_first_statement_unapplied(
    database: Database, tmp_path: Path
) -> None:
    """Each file runs inside one transaction: the table its first statement created is absent after
    its second statement fails, and the version is not recorded."""
    failing_dir = _copy_migrations(tmp_path / "migrations")
    (failing_dir / "9999_synthetic_fails_on_its_second_statement.sql").write_text(
        _VACUOUS_PRECONDITION
        + "create table synthetic_first_statement (id text primary key);\n"
        + "select 1 / 0;\n",
        encoding="utf-8",
    )
    with _probe_schema(database, "halfway"):
        with pytest.raises(psycopg.errors.DivisionByZero):
            apply(database, migrations_dir=failing_dir, manifest=None)
        with database.transaction() as cursor:
            cursor.execute("select to_regclass('synthetic_first_statement')")
            assert cursor.fetchone() == (None,)
            cursor.execute("select version from schema_migrations where version like '9999%'")
            assert cursor.fetchall() == []


def _legacy_schema(database: Database, tmp_path: Path) -> None:
    """The schema as it stood through 0004, the state in which 0005 could fail half-way."""
    legacy_dir = _copy_migrations(tmp_path / "legacy", through="0004")
    assert [path.stem[:4] for path in sorted(legacy_dir.glob("*.sql"))] == ["0001", "0002", "0003", "0004"]
    apply(database, migrations_dir=legacy_dir, manifest=None)


def _retroactive_precondition() -> str:
    (path,) = [path for path in MIGRATIONS_DIR.glob("*.sql") if path.stem.startswith("0006")]
    return precondition_block(path.read_text(encoding="utf-8"))


def _seed_legacy_outbox_row(database: Database) -> None:
    with database.transaction() as cursor:
        cursor.execute(
            "insert into projection_event (id, kind, payload) values (%s, 'graph_snapshot', %s)",
            (mint_id(), Jsonb({})),
        )


def _seed_manifestation_with_a_dots_only_name(database: Database) -> None:
    # A trailing name made only of dots passed 0004's allowlist and is refused since 0005.
    dots_only_name = "." * 2
    with database.transaction() as cursor:
        cursor.execute(
            """
            insert into digital_manifestation (
              id, edition_id, sha256, storage_uri, availability, rights_statement, rights_evidence,
              public_export_allowed, rights_class, format
            ) values (
              %s, %s, %s, %s, 'available', 'synthetic evidence', 'synthetic evidence', false,
              'RIGHTS_REVIEW_REQUIRED', 'text/plain'
            )
            """,
            (mint_id(), mint_id(), "a" * 64, "holomind://raw/" + "a" * 64 + "/" + dots_only_name),
        )


def _recorded_versions(database: Database) -> list[str]:
    with database.transaction() as cursor:
        cursor.execute("select version from schema_migrations order by version")
        return [row[0][:4] for row in cursor.fetchall()]


def test_the_code_side_0005_precondition_is_a_precondition_block_by_the_file_convention() -> None:
    """The block ``apply`` runs before 0005 is held to the same shape as a file's: it parses as a
    precondition block, and it raises the two refusals 0006's retroactive block states by name."""
    block = precondition_block(_PRE_CONVENTION_PRECONDITIONS["0005"])
    retroactive = _retroactive_precondition()
    for message in (
        "written before the record columns existed; drain or migrate them before applying 0005",
        "carry a storage_uri outside the allowlist; correct them before applying 0005",
    ):
        assert message in block
        assert message in retroactive


def test_applying_the_real_sequence_over_a_legacy_outbox_row_stops_at_0004_with_the_refusal_named(
    database: Database, tmp_path: Path
) -> None:
    """Through ``apply`` itself, not an extracted block: on a 0001-0004 schema holding an outbox row
    written before the record columns existed, the upgrade is refused inside 0005 by name -- never with
    a bare not-null violation -- and 0005 is neither applied nor recorded."""
    with _probe_schema(database, "seq_outbox"):
        _legacy_schema(database, tmp_path)
        _seed_legacy_outbox_row(database)
        before = schema_digest(database)
        with pytest.raises(
            psycopg.errors.RaiseException,
            match="projection_event holds 1 event\\(s\\) written before the record columns existed",
        ):
            apply(database, migrations_dir=MIGRATIONS_DIR)
        assert _recorded_versions(database) == ["0001", "0002", "0003", "0004"]
        assert schema_digest(database) == before
        with database.transaction() as cursor:
            cursor.execute("select count(*) from projection_event")
            assert cursor.fetchone() == (1,)


def test_applying_the_real_sequence_over_a_manifestation_outside_the_allowlist_stops_at_0004(
    database: Database, tmp_path: Path
) -> None:
    with _probe_schema(database, "seq_uri"):
        _legacy_schema(database, tmp_path)
        _seed_manifestation_with_a_dots_only_name(database)
        before = schema_digest(database)
        with pytest.raises(
            psycopg.errors.RaiseException,
            match="1 manifestation\\(s\\) carry a storage_uri outside the allowlist",
        ):
            apply(database, migrations_dir=MIGRATIONS_DIR)
        assert _recorded_versions(database) == ["0001", "0002", "0003", "0004"]
        assert schema_digest(database) == before
        with database.transaction() as cursor:
            cursor.execute("select count(*) from digital_manifestation")
            assert cursor.fetchone() == (1,)


def test_a_legacy_schema_with_no_legacy_rows_upgrades_through_0005_and_0006_to_the_same_schema(
    database: Database, tmp_path: Path
) -> None:
    """The guard never refuses a clean upgrade: a 0001-0004 schema with no legacy rows applies every
    later file in one call and digests identically to a schema built from every file at once."""
    with _probe_schema(database, "seq_clean"):
        _legacy_schema(database, tmp_path)
        assert [version[:4] for version in apply(database, migrations_dir=MIGRATIONS_DIR)] == [
            "0005",
            "0006",
            "0007",
            "0008",
            "0009",
            "0010",
            "0011",
            "0012",
            "0013",
        ]
        assert _recorded_versions(database) == [
            "0001",
            "0002",
            "0003",
            "0004",
            "0005",
            "0006",
            "0007",
            "0008",
            "0009",
            "0010",
            "0011",
            "0012",
            "0013",
        ]
        upgraded = schema_digest(database)
    with _probe_schema(database, "seq_fresh"):
        apply(database, migrations_dir=MIGRATIONS_DIR)
        assert schema_digest(database) == upgraded


def test_0006s_retroactive_block_in_isolation_refuses_a_schema_holding_a_legacy_outbox_row(
    database: Database, tmp_path: Path
) -> None:
    """The SQL block at the top of 0006, run by hand on a 0001-0004 schema: the guard for a database
    migrated past 0005 by hand, separate from the code-side block ``apply`` runs before 0005."""
    with _probe_schema(database, "legacy_outbox"):
        _legacy_schema(database, tmp_path)
        _seed_legacy_outbox_row(database)
        before = schema_digest(database)
        with (
            pytest.raises(
                psycopg.errors.RaiseException,
                match="projection_event holds 1 event\\(s\\) written before the record columns existed",
            ),
            database.transaction() as cursor,
        ):
            cursor.execute(_retroactive_precondition())
        assert schema_digest(database) == before
        with database.transaction() as cursor:
            cursor.execute("select count(*) from projection_event")
            assert cursor.fetchone() == (1,)


def test_0006s_retroactive_block_in_isolation_refuses_a_manifestation_outside_the_allowlist(
    database: Database, tmp_path: Path
) -> None:
    # Isolated from the outbox clause by leaving projection_event empty.
    with _probe_schema(database, "legacy_uri"):
        _legacy_schema(database, tmp_path)
        _seed_manifestation_with_a_dots_only_name(database)
        before = schema_digest(database)
        with (
            pytest.raises(
                psycopg.errors.RaiseException,
                match="1 manifestation\\(s\\) carry a storage_uri outside the allowlist",
            ),
            database.transaction() as cursor,
        ):
            cursor.execute(_retroactive_precondition())
        assert schema_digest(database) == before


def test_two_fresh_schemas_migrated_from_the_same_files_digest_identically(database: Database) -> None:
    digests: list[str] = []
    for prefix in ("twin_a", "twin_b"):
        with _probe_schema(database, prefix):
            apply(database)
            digests.append(schema_digest(database))
    assert digests[0] == digests[1]


def test_schema_digest_changes_when_job_single_claim_is_dropped(database: Database) -> None:
    with _probe_schema(database, "index_probe"):
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("drop index job_single_claim")
        assert schema_digest(database) != before


def test_schema_digest_changes_when_a_column_is_added(database: Database) -> None:
    with _probe_schema(database, "column_probe"):
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("alter table work add column synthetic_probe text")
        assert schema_digest(database) != before


def test_schema_digest_changes_when_a_trigger_function_body_is_altered(database: Database) -> None:
    """The same trigger name, timing and event, with a different body: only the function source tells
    the altered schema from the original."""
    with _probe_schema(database, "body_probe"):
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute(
                """
                create or replace function stamp_recorded_at() returns trigger as $$
                begin
                  new.recorded_at := now();
                  return new;
                end;
                $$ language plpgsql
                """
            )
        assert schema_digest(database) != before


def test_schema_digest_changes_when_a_trigger_is_disabled(database: Database) -> None:
    """``alter table ... disable trigger`` leaves name, timing, events and function untouched; only
    ``tgenabled`` tells the switched-off schema from the original."""
    with _probe_schema(database, "disabled_probe"):
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("alter table work disable trigger refuse_mutation")
        assert schema_digest(database) != before


def test_schema_digest_changes_when_a_trigger_is_rebound_to_another_function(database: Database) -> None:
    """The same trigger name, timing and events on the same table, bound to a different function: the
    second function is created first and digested, so the change measured is the binding alone."""
    with _probe_schema(database, "rebind_probe"):
        apply(database)
        with database.transaction() as cursor:
            cursor.execute(
                """
                create function synthetic_other_refusal() returns trigger as $$
                begin
                  raise exception 'synthetic refusal';
                end;
                $$ language plpgsql
                """
            )
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("drop trigger refuse_mutation on work")
            cursor.execute(
                "create trigger refuse_mutation before update or delete on work "
                "for each row execute function synthetic_other_refusal()"
            )
        assert schema_digest(database) != before


def test_schema_digest_changes_when_a_foreign_key_action_changes(database: Database) -> None:
    """The same constraint name and type with a different on-delete action: only the deparsed
    definition tells the cascading schema from the original."""
    with _probe_schema(database, "fk_probe"):
        apply(database)
        before = schema_digest(database)
        with database.transaction() as cursor:
            cursor.execute("alter table work drop constraint work_supersedes_fkey")
            cursor.execute(
                "alter table work add constraint work_supersedes_fkey "
                "foreign key (supersedes) references work (id) on delete cascade"
            )
        assert schema_digest(database) != before


def _schema_through_0005(database: Database, tmp_path: Path) -> None:
    """The schema as it stood through 0005: the not-self check did not exist yet and the identifier
    check was still the broader \\S class, so both shapes 0006's own precondition refuses can be seeded."""
    legacy_dir = _copy_migrations(tmp_path / "through_0005", through="0005")
    assert [path.stem[:4] for path in sorted(legacy_dir.glob("*.sql"))][-1] == "0005"
    apply(database, migrations_dir=legacy_dir, manifest=None)


def _assert_0006_not_applied(database: Database, digest_before: str) -> None:
    assert schema_digest(database) == digest_before
    with database.transaction() as cursor:
        cursor.execute("select version from schema_migrations where version like '0006%'")
        assert cursor.fetchall() == []


def test_applying_0006_over_a_self_superseding_row_is_refused_by_name_and_applies_nothing(
    database: Database, tmp_path: Path
) -> None:
    with _probe_schema(database, "self_row"):
        _schema_through_0005(database, tmp_path)
        row_id = mint_id()
        with database.transaction() as cursor:
            cursor.execute(
                "insert into work (id, supersedes, record) values (%s, %s, %s)", (row_id, row_id, Jsonb({}))
            )
        before = schema_digest(database)
        with pytest.raises(psycopg.errors.RaiseException, match="1 row\\(s\\) in work supersede themselves"):
            apply(database)
        _assert_0006_not_applied(database, before)


def test_applying_0006_over_an_identifier_outside_the_class_is_refused_by_name_and_applies_nothing(
    database: Database, tmp_path: Path
) -> None:
    # U+FEFF passes the \S class 0005 installed and fails the domain class 0006 installs.
    with _probe_schema(database, "wide_id"):
        _schema_through_0005(database, tmp_path)
        with database.transaction() as cursor:
            cursor.execute(
                "insert into work (id, record) values (%s, %s)", ("hm.work." + chr(0xFEFF), Jsonb({}))
            )
        before = schema_digest(database)
        with pytest.raises(
            psycopg.errors.RaiseException,
            match="1 identifier\\(s\\) in work.id fall outside the identifier class",
        ):
            apply(database)
        _assert_0006_not_applied(database, before)
