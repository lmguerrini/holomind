"""Forward-only SQL migrations: apply pending files in order, each inside one transaction, and a
deterministic digest of the schema they produce.

Precondition convention: every migration file from ``PRECONDITION_CONVENTION_FROM`` on begins with a
``do $$ ... $$;`` block that raises a named exception when the database holds rows the migration cannot
represent, so a migration that would fail half-way refuses instead, before changing anything -- and
because each file is applied inside a single transaction, a refused precondition leaves nothing of that
file applied. ``precondition_block`` is the parser that pins the convention; ``apply`` refuses a file
that is subject to it and does not satisfy it.

``0005`` predates the convention and, like every earlier file, is never edited, so its preconditions live
here as code (``_PRE_CONVENTION_PRECONDITIONS``) and ``apply`` runs them inside ``0005``'s own transaction
immediately before its text: a refusal leaves ``0005`` unapplied and unrecorded. ``0006`` states the same
two checks retroactively at the top of its file; after ``0005`` they are satisfied by construction, and
they remain as a guard for a database migrated by hand.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

from .database import Database

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

# The migration files this build ships, by stem, with their sha256: the bundle a database is brought up
# from must be exactly this set, so that a bundle missing its terminal file, carrying a stray file, or
# carrying a file whose bytes changed is refused BEFORE anything is applied — on a fresh database as much
# as on one with history. A new migration is added here together with its file (a test pins the two to
# each other); the recorded sha256 in schema_migrations still guards a change after application.
MIGRATION_MANIFEST: dict[str, str] = {
    "0001_canonical_records": "3a01fa34156c0761a3d6755d297cfa5c5d50f85c2c9cb371dcaa38c0260ac057",
    "0002_operational_pointer": "53004ad6bb361162030242a3c3f5451daa489454b72614c01136fb63fb6cccf2",
    "0003_job_queue": "aefe24b4eaac9b5855390a1667a81ec73f0c83ec936065a91c7fed20d2198910",
    "0004_storage_uri_allowlist": "3a73fb432f558e0962e25f9cbc5d5213aeb6bb9dd2afa656766cce085eb421fa",
    "0005_outbox_and_canonical_identifiers": "52fe0092aca7559de96aa1794c4835d01008e540473e561a83887823ef6e97ee",
    "0006_supersession_and_identifier_class": "6f8b1abb5935806d9de4be4a042f5760b1815f9495f7bfa0644eb08fb9fbf7eb",
    "0007_source_registry": "80374f1e8d29e4ac341bb0f11456a129fb0dd03583090568205e57987d6f7393",
    "0008_distillation_runtime": "3f2e3296f6ed40e3589cc165c62142dc78bd70d26c0c0499f0892b330de62bd3",
    "0009_assertion_candidates": "5e770de98545d03cbdada3d70de76ba342ca360b55b1a69d49938606dc321e37",
    "0010_passage_index": "34fa119dbcb69eda7bf73cc0e32aafe528900f32cbe5653316b7dd67c59c948e",
    "0011_projection_record": "91adcc505093123a9756bbed3dc188c677069a312a157662d06743c1d29d9487",
    "0012_human_decision_pause": "9be1db4f95334f2d1cb67daef962271bd7dbd3ab6ee914d5bb076ddfcc24eaeb",
    "0013_decision_submitted": "482cf53c2ff46d01a9f911367a1026a3af14edee301146d67835c05a465c278b",
}
_DEFAULT_MANIFEST = object()


def check_bundle(
    migrations_dir: Path, manifest: Mapping[str, str], snapshots: Mapping[str, bytes] | None = None
) -> None:
    """Refuse ``migrations_dir`` unless its ``*.sql`` files are exactly the versions of ``manifest`` with
    exactly its digests; the refusal names every missing, stray or changed file."""
    present = (
        {stem: None for stem in snapshots}
        if snapshots is not None
        else {path.stem: path for path in sorted(migrations_dir.glob("*.sql"))}
    )
    missing = sorted(set(manifest) - set(present))
    stray = sorted(set(present) - set(manifest))
    if missing or stray:
        raise ValueError(
            f"the migration bundle does not match the manifest: missing {missing}, stray {stray}"
        )
    changed = sorted(
        stem
        for stem, path in present.items()
        if hashlib.sha256(snapshots[stem] if snapshots is not None else path.read_bytes()).hexdigest()
        != manifest[stem]
    )
    if changed:
        raise ValueError(f"the migration bundle carries changed file(s) {changed}; nothing was applied")


# The first version required to begin with a precondition block. 0005 predates the convention and, like
# every earlier file, is never edited; its preconditions are carried from code below, and 0006 states
# them retroactively as well.
PRECONDITION_CONVENTION_FROM = "0006"

# The preconditions of the one version that predates the file convention, keyed by its four-digit version
# number and run by apply() inside that version's own transaction, immediately before the file's text.
# 0005 added three not-null record columns to projection_event without a default and validated a stricter
# storage_uri allowlist at once, so a schema still holding an outbox row written before those columns
# existed, or a manifestation whose storage_uri the allowlist refuses, made it fail half-way with a bare
# constraint violation; this block refuses the same two shapes by name before 0005 changes anything.
_PRE_CONVENTION_PRECONDITIONS: dict[str, str] = {
    "0005": """
do $$
declare
  legacy_events bigint;
  offending bigint;
begin
  if not exists (
    select 1 from information_schema.columns
    where table_schema = current_schema()
      and table_name = 'projection_event' and column_name = 'source_id'
  ) then
    execute 'select count(*) from projection_event' into legacy_events;
    if legacy_events > 0 then
      raise exception 'projection_event holds % event(s) written before the record columns existed; drain or migrate them before applying 0005',
        legacy_events;
    end if;
  end if;

  select count(*) into offending from digital_manifestation
  where storage_uri !~ '^holomind://[a-z][a-z0-9_-]*/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$'
     or storage_uri ~ '/\\.+$';
  if offending > 0 then
    raise exception '% manifestation(s) carry a storage_uri outside the allowlist; correct them before applying 0005',
      offending;
  end if;
end $$;
""",
}

_LEADING_COMMENTS = re.compile(r"\A(?:[ \t]*(?:--[^\n]*)?\n)*")
_PRECONDITION_BLOCK = re.compile(r"\A[ \t]*do\s+\$\$.*?\$\$\s*;", re.DOTALL | re.IGNORECASE)
_RAISE_EXCEPTION = re.compile(r"\braise\s+exception\b", re.IGNORECASE)
# A dollar-quote delimiter: ``$$`` bare, or ``$tag$`` with a tag shaped like an unquoted identifier (a
# letter or underscore, then letters, digits or underscores; never a dollar sign), so a ``$`` followed by
# a digit opens nothing.
_DOLLAR_QUOTE = re.compile(r"\$(?:[^\W\d]\w*)?\$")


def _is_identifier_char(char: str) -> bool:
    return char.isalnum() or char == "_"


def _strip_sql_comments_and_strings(text: str) -> str:
    """``text`` with every ``--`` line comment, every ``/* */`` block comment (nested, as PostgreSQL
    nests them), every standard ``'...'`` literal (``''`` escapes included), every escape-string literal
    (``E'...'``, where a backslash escapes the character after it, a quote included) and every
    dollar-quoted string (``$tag$ ... $tag$``, closed only by its own tag, so a bare ``$$`` pair inside a
    tagged body is part of the string) and every double-quoted identifier (``"..."``, ``""`` escapes
    included — a name, never a statement) removed, so that a search over the remainder sees only
    executable SQL, never a comment, a quoted sentence or a name. A literal that never closes is removed
    to the end of ``text``: an unterminated string hides everything after it."""
    out: list[str] = []
    i, n, depth = 0, len(text), 0
    while i < n:
        two = text[i : i + 2]
        if depth:
            if two == "/*":
                depth += 1
                i += 2
            elif two == "*/":
                depth -= 1
                i += 2
            else:
                i += 1
            continue
        dollar = _DOLLAR_QUOTE.match(text, i) if text[i] == "$" else None
        if two == "/*":
            depth = 1
            i += 2
        elif two == "--":
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text[i] == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if text[j : j + 2] == "''":
                        j += 2
                        continue
                    break
                j += 1
            out.append("''")
            i = j + 1
        elif text[i] == '"':
            # A double-quoted identifier is a name, never a statement: the token inside it is not
            # executable, so the identifier is replaced by an empty one before the search.
            j = i + 1
            while j < n:
                if text[j] == '"':
                    if text[j : j + 2] == '""':
                        j += 2
                        continue
                    break
                j += 1
            out.append('""')
            i = j + 1
        elif two.upper() == "E'" and (i == 0 or not _is_identifier_char(text[i - 1])):
            j = i + 2
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "'":
                    if text[j : j + 2] == "''":
                        j += 2
                        continue
                    break
                j += 1
            out.append("''")
            i = j + 1
        elif dollar is not None:
            tag = dollar.group(0)
            end = text.find(tag, dollar.end())
            out.append(tag + tag)
            i = n if end < 0 else end + len(tag)
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def precondition_block(text: str) -> str:
    """The precondition block ``text`` (a migration file) begins with: after any leading ``--`` comment
    or blank lines, a ``do $$ ... $$;`` block whose body -- the text between its outer ``$$``
    delimiters -- contains at least one ``raise exception`` token outside a ``--`` comment, a (nested)
    ``/* */`` comment, a standard or escape-string literal, or a dollar-quoted string. Refused, with the
    defect named, when the file begins with anything else or no such token exists -- a raise that lives
    only in a comment or a string does not count.

    This pins the convention's shape, nothing more: that the block opens the file and holds an
    executable ``raise exception`` token. Whether the block raises for the rows it should is what the
    block itself decides when ``apply`` runs it inside the file's transaction; the shape check is not a
    proof of the block's logic."""
    body = text[_LEADING_COMMENTS.match(text).end() :]
    match = _PRECONDITION_BLOCK.match(body)
    if match is None:
        raise ValueError("the migration does not begin with a do $$ ... $$; precondition block")
    block = match.group(0)
    # The block's own delimiters are the first and last ``$$`` of the match; between them the stripper
    # sees the body's strings as strings, where the opening ``$$`` would otherwise read as a string of
    # its own that runs to the next bare pair.
    inner = block[block.index("$$") + 2 : block.rindex("$$")]
    if _RAISE_EXCEPTION.search(_strip_sql_comments_and_strings(inner)) is None:
        raise ValueError("the migration's precondition block never raises an exception")
    return block


_BOOTSTRAP_SCHEMA_MIGRATIONS = """
create table if not exists schema_migrations (
  version text primary key,
  applied_at timestamptz not null default now(),
  sha256 char(64) not null
)
"""


def apply(
    db: Database,
    migrations_dir: Path = MIGRATIONS_DIR,
    *,
    manifest: Mapping[str, str] | None | object = _DEFAULT_MANIFEST,
) -> tuple[str, ...]:
    """Apply every ``*.sql`` file in ``migrations_dir`` that is not yet recorded, in filename order.

    ``schema_migrations`` itself is bootstrapped directly (it is the bookkeeping table, not a tracked
    migration). A version already recorded with a different sha256 than the file on disk is refused —
    a migration is never silently reapplied over a change. ``migrations_dir`` itself is refused outright
    when it is not a directory, is unreadable, or holds no ``*.sql`` file at all, and applying is refused
    when ``schema_migrations`` names a version whose file no longer exists in ``migrations_dir`` — a
    removed historical migration is never silently skipped. Each file runs inside one transaction
    together with its ``schema_migrations`` row, so a file that fails on any statement leaves nothing
    applied; a file subject to the precondition convention (``PRECONDITION_CONVENTION_FROM`` on) is
    refused before it runs when it does not begin with a precondition block, and a version named in
    ``_PRE_CONVENTION_PRECONDITIONS`` has that block run first, inside its own transaction, so a
    refusal leaves it unapplied and unrecorded. With ``manifest`` (the shipped ``MIGRATION_MANIFEST`` by
    default) the bundle is checked against it before anything runs — a missing, stray or changed file is
    refused even on a fresh database, where ``schema_migrations`` holds nothing to compare with yet; a
    caller building a deliberately partial or synthetic bundle passes ``manifest=None`` and keeps only the
    history-relative checks.
    """
    if manifest is _DEFAULT_MANIFEST:
        manifest = MIGRATION_MANIFEST
    if not migrations_dir.is_dir():
        raise ValueError(f"{migrations_dir} is not a migrations directory")
    if not os.access(migrations_dir, os.R_OK):
        raise ValueError(f"{migrations_dir} is not readable")
    paths = sorted(migrations_dir.glob("*.sql"))
    if not paths:
        raise ValueError(f"{migrations_dir} contains no *.sql migration files")
    snapshots = {path.stem: path.read_bytes() for path in paths}
    if manifest is not None:
        check_bundle(migrations_dir, manifest, snapshots)

    with db.transaction() as cursor:
        cursor.execute(_BOOTSTRAP_SCHEMA_MIGRATIONS)
        cursor.execute("select version from schema_migrations")
        recorded_versions = {row[0] for row in cursor.fetchall()}
    missing = recorded_versions - {path.stem for path in paths}
    if missing:
        raise ValueError(
            f"schema_migrations records {sorted(missing)} with no matching file in {migrations_dir}"
        )

    applied: list[str] = []
    for path in paths:
        version = path.stem
        # One read, one immutable snapshot: the digest recorded and the text executed both derive from
        # the same bytes, so a file changed between two separate reads can never execute bytes other than
        # the ones its recorded digest names.
        raw = snapshots[version]
        digest = hashlib.sha256(raw).hexdigest()
        with db.transaction() as cursor:
            cursor.execute("select sha256 from schema_migrations where version = %s", (version,))
            row = cursor.fetchone()
            if row is not None:
                if row[0].strip() != digest:
                    raise ValueError(f"migration {version} has changed on disk since it was applied")
                continue
            text = raw.decode("utf-8")
            if version >= PRECONDITION_CONVENTION_FROM:
                try:
                    precondition_block(text)
                except ValueError as error:
                    raise ValueError(f"migration {version} is refused: {error}") from error
            precondition = _PRE_CONVENTION_PRECONDITIONS.get(version[:4])
            if precondition is not None:
                cursor.execute(precondition)
            cursor.execute(text)
            cursor.execute(
                "insert into schema_migrations (version, applied_at, sha256) values (%s, now(), %s)",
                (version, digest),
            )
        applied.append(version)
    return tuple(applied)


def schema_digest(db: Database) -> str:
    """A deterministic sha256 over the active schema's tables, columns, constraints, indexes, triggers
    and trigger function bodies: two schemas migrated from the same files digest identically, and a
    dropped index, a changed constraint or an altered trigger body changes the digest. Constraints and
    triggers are fingerprinted by their behaviour as the catalog deparses it -- ``pg_get_constraintdef``
    (a foreign key's columns, target, actions and deferrability, a check's clause) and
    ``pg_get_triggerdef`` together with ``tgenabled`` (timing, events, the bound function, and whether
    the trigger is enabled at all) -- not by name and type alone.

    "Active schema" is ``current_schema()`` -- the first entry of ``search_path`` -- so the digest is
    meaningful both for the real ``public`` schema and for a test's isolated per-session schema; nothing
    that varies between two schemas built from the same files (the schema's own name, an OID) is hashed.
    """
    with db.transaction() as cursor:
        cursor.execute(
            """
            select table_name, column_name, data_type, is_nullable, column_default,
                   character_maximum_length
            from information_schema.columns
            where table_schema = current_schema()
            order by table_name, ordinal_position
            """
        )
        columns = cursor.fetchall()
        # pg_get_constraintdef deparses the whole constraint -- a foreign key's columns, target table,
        # actions and deferrability, a check's clause -- where information_schema exposed a check's clause
        # only, so a changed on-delete action was invisible. Not-null constraints (contype 'n', which the
        # catalog materialises from a release on) are left out: is_nullable from the columns query above
        # is what pins nullability. A deparsed definition may schema-qualify a table it names; the
        # schema's own name is stripped so two schemas built from the same files digest identically.
        cursor.execute(
            """
            select c.relname, con.conname, con.contype,
                   replace(pg_get_constraintdef(con.oid), current_schema() || '.', '')
            from pg_constraint con
            join pg_class c on c.oid = con.conrelid
            join pg_namespace n on n.oid = con.connamespace
            where n.nspname = current_schema() and con.contype <> 'n'
            order by c.relname, con.conname
            """
        )
        constraints = cursor.fetchall()
        # indexdef schema-qualifies the indexed table; the schema's own name is stripped so two schemas
        # built from the same files digest identically.
        cursor.execute(
            """
            select tablename, indexname, replace(indexdef, current_schema() || '.', '')
            from pg_indexes
            where schemaname = current_schema()
            order by tablename, indexname
            """
        )
        indexes = cursor.fetchall()
        # information_schema.triggers omits a trigger on TRUNCATE outright -- the SQL standard does not
        # define one -- so refuse_truncate (0004) never showed up in the fingerprint at all; pg_trigger,
        # joined to pg_class for the table name and filtered to non-internal rows (excluding the ones
        # PostgreSQL creates itself to enforce a foreign key), sees every trigger including that one.
        # pg_get_triggerdef deparses timing, events, level and the function the trigger is bound to, so a
        # trigger rebound to another function changes the digest; tgenabled is not part of that text, so
        # it is hashed alongside -- a trigger switched off with alter table ... disable trigger keeps its
        # definition and would otherwise be invisible. The deparsed text schema-qualifies the table; the
        # schema's own name is stripped as it is for an index.
        cursor.execute(
            """
            select c.relname, t.tgname, t.tgenabled,
                   replace(pg_get_triggerdef(t.oid), current_schema() || '.', '')
            from pg_trigger t
            join pg_class c on c.oid = t.tgrelid
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = current_schema() and not t.tgisinternal
            order by c.relname, t.tgname
            """
        )
        triggers = cursor.fetchall()
        # A trigger's behaviour is its function body: pg_trigger names the function, pg_proc holds the
        # source, and a body rewritten by a later migration would otherwise leave the digest unchanged.
        cursor.execute(
            """
            select proname, prosrc
            from pg_proc
            where pronamespace = current_schema()::regnamespace and prorettype = 'trigger'::regtype
            order by proname
            """
        )
        trigger_functions = cursor.fetchall()
    description = {
        "columns": columns,
        "constraints": constraints,
        "indexes": indexes,
        "triggers": triggers,
        "trigger_functions": trigger_functions,
    }
    encoded = json.dumps(description, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
