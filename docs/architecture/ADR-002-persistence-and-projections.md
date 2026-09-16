# ADR-002: Persistence and projections

## Context

ADR-001 fixed a storage-independent canonical model. It still needs a durable store that cannot silently
rewrite history, a way to notify projections of new canonical facts, background work that survives a
restart, and an honest answer when a cited source is unreachable.

## Decision

PostgreSQL is the canonical store. Every table that carries a domain record kind is append-only: a
trigger refuses `update`, `delete` and `truncate` outright, so the only way to correct a record is to
insert a new row whose `supersedes` column names the one it corrects. A lineage's history is read back
by walking `supersedes` from any row in the chain up to its root, then collecting every row that descends
from that root — not only the rows descending from the entry row itself, so a branched lineage answers
the same rows from any entry point — in breadth-first order from the root: the root, then every direct
successor of the root ordered by `recorded_at, id`, then their successors, level by level, so an
unbranched chain reads oldest first. Within a level `recorded_at` orders the rows and `id` breaks a tie
(two rows stamped the same `clock_timestamp()`) deterministically but not by insertion order: a UUIDv7 id
is time-ordered at millisecond granularity only, and a dotted-slug id carries no time at all. A row never
names itself as the row it corrects — the repository refuses that before writing and a check constraint
refuses it in SQL — and a longer cycle, which the self-referencing foreign key alone admits when every
row of it arrives in one multi-row insert, terminates the walk with an error naming the cycle rather
than looping. The row being corrected is never touched, so its own `recorded_at` never changes. Record
identity is minted independently of content (`holomind.domain.identity.mint_id`), never derived from it,
so two rows with identical content still get different ids.

A reference a repository writes with no foreign key behind it is checked inside the writing transaction,
before the insert, against the rows the store holds, and refused by name when any is absent: an
assertion's `evidence` (an array of citation ids) and its provenance's `distillation_run_id`, a
citation's `manifestation_id` and `translation_segment_id`, a manifestation's `edition_id`, and an
outbox event's `source_id`, which names a canonical record in whichever canonical table holds it (the
event carries no table of its own, so every canonical record table is consulted). Storage is
append-only, so a row that exists at write time exists for ever, and the check inside the transaction is
the whole guarantee: a reader never meets a reference the writer did not see stored. A participant's
`entity_id` and a provenance `reviewer_id` name things no table of this schema holds, so they are not
checked against it; `Configuration` has no repository yet and writes nothing. An assertion's evidence in
particular is persisted by reference alone: the `evidence` column stores the array of citation ids a
caller's `Assertion` carries, `AssertionRepository` checks every one against the citations the store
already holds before the insert, and reads each citation back from its own stored row — the citation
rows are the authoritative content, and a caller's embedded citation is never re-persisted alongside the
assertion that cites it.

An `id` — and `supersedes`, and every `*_id` column this schema carries — is a plain text identifier: the
domain's `CanonicalId`, which admits a dotted-slug id such as `hm.assertion.light-projection` (the shape
every contract fixture and every imported document actually carries) alongside a minted one, not a uuid
column that only the latter shape can satisfy. `mint_id` producing a UUIDv7 is a property of records the
application builds from fields, never a constraint the storage layer itself imposes on an id. The check
constraint on every such column mirrors the domain's identifier pattern exactly — at least one character,
none of which is a space, a control whitespace (tab, newline, carriage return, form feed, vertical tab,
U+0085), U+00A0, U+1680, U+2000–U+200A, U+2028, U+2029, U+202F, U+205F, U+3000 or U+FEFF — rather than
the broader "no whitespace" a `\S` class would spell, which admits U+0085 and U+FEFF.

The HoloMind cluster is a loopback-only installation on its own port, 5433 unless `HOLOMIND_PG_PORT` names
another. A DSN must name the loopback destination itself: a `host` of `127.0.0.1` or `localhost` and/or a
`hostaddr` of `127.0.0.1`, and a `port` equal to the HoloMind port — every value of a comma-separated
fallback list included — with no `service=` key. Every connection path refuses, before any socket is
opened: a port of 5432, outright, even if `HOLOMIND_PG_PORT` itself names it; any other port than the
HoloMind port; a port that is not a plain run of ASCII digits (the shape libpq parses -- a sign, an
underscore, a decimal point or a non-ASCII digit is refused although `int()` would read it), a rule
`HOLOMIND_PG_PORT` itself obeys, so the port a DSN is held to is always one a DSN could spell; a DSN that
omits its port regardless of `PGPORT`; a `host` that
is not `127.0.0.1` or `localhost`, or a `hostaddr` that is not `127.0.0.1`, in any position of a fallback
list; a DSN with no `host` and no `hostaddr` at all, whatever `PGHOST`/`PGHOSTADDR` say (libpq would
otherwise reach for its Unix-socket default) — the environment is never allowed to complete a DSN; a
`service=` key anywhere in a DSN, with or without a host alongside, since a service file may supply
`hostaddr` and every other parameter libpq honours; and a DSN `conninfo_to_dict` cannot parse. Independently
of the DSN, a `PGPORT`, `PGHOST` or `PGHOSTADDR` in the environment that names anything other than the
HoloMind port or the loopback interface is refused even when the DSN is complete and would override it,
and `PGSERVICE` or `PGSERVICEFILE` set in the environment is refused outright, by name.

A refused or failed connection never surfaces the raw conninfo. A DSN travels wrapped in an opaque `Dsn`
(`repr`/`str` show host, port and dbname only; `unwrap()` is the only way in), and the frames of the
failure hold no conninfo: every refusal, and the `RuntimeError` that replaces a failed
`psycopg.connect`, is raised from `connect`'s frame after every local that holds or wraps the conninfo
has been deleted and after every helper frame that held it has returned, with `__cause__` and
`__context__` both `None` — a parse failure in particular, whose libpq message quotes the offending
token, is raised `from None` outside the `except`. The caller's own objects are the caller's: a string or
`Dsn` the caller keeps is not deleted for it, and stays opaque where it is.

Records that carry world validity (a `valid_from`/`valid_to` window and a `temporal_answer`) keep that
axis separate from `recorded_at`, the moment the row itself was written — the two vary independently, as
in the domain model. `valid_from`/`valid_to` are persisted twice: verbatim, as the domain's own ISO-shaped
string, in a `_text` column (`valid_from_text`/`valid_to_text`) — a caller's `"2026"`, `"2026-05"` or a BCE
year such as `"-0300"` round-trips unchanged, because that column, not the derived one, is the record —
and as a `timestamptz` column widened to a comparable instant for range queries only, `NULL` whenever the
domain value has no real calendar instant to widen to (a BCE year).

`recorded_at` on a persisted row is always server time: a `before insert` trigger on every canonical table
(and `job`/`job_event`) replaces whatever value the incoming row carries with `clock_timestamp()`, the
instant the insert statement itself runs — not the instant its transaction commits, and not a value a
caller, including raw SQL that names the column explicitly, can override. A producer's own claimed time
for an imported document is not this column; that time is provenance a later pipeline stage will carry
separately, alongside the record it describes.

Downstream projections (full-text and vector indexes, the graph snapshot) never read the canonical tables
directly for change notification. Every write that a projection cares about also inserts an outbox row
into `projection_event`; a projector drains `pending()` and records what it consumed by inserting into
`projection_event_consumption`, never by updating the event itself. This keeps the outbox append-only
too, at the cost of computing "consumed" as a join rather than a column read.

`operational_pointer` is the one exception: a small table of named pointers (for example, the current
graph snapshot) that a projector repoints in place. Nothing about the records a pointer names is mutable,
only the pointer.

Background work — acquisition, extraction, embedding, projection — runs through a job queue table. A
worker claims a job of a given kind with `select ... for update skip locked` and records the claim as an
insert into `job_event`; a partial unique index on `job_event (job_id) where event_type = 'claimed'` is the
authority that keeps two concurrent workers from claiming the same job — the lock skip alone does not,
because a claim is decided by the event row, so a worker that loses the race sees a unique violation and
retries its selection. Every later state (completed, failed) is its own insert-only row rather than an
update of the job. The retry path is hot under contention rather than exceptional — a probe of six
connections draining 300 jobs saw retries in the low hundreds (the figure varies run to run) — and bounded by `_MAX_CLAIM_ATTEMPTS` (32), so a claimer
that loses that many races in a row raises instead of claiming: the liveness margin is that constant,
not a guarantee.

Raw source bytes live outside the database, addressed by a content-addressed `holomind://<class>/<digest>`
locator and read through a `BlobReader` port. Quote-lint verifies a citation against its cited
manifestation: the manifestation's stored digest must equal the citation's `content_digest`, and the
NFC-normalised, whitespace-collapsed bytes at `[start_byte, end_byte)` must match `quoted_text` after the
same normalisation. Either mismatch is `RED` with the specific fault named; an unreachable root or a
missing blob is `SOURCE_BLOB_OFFLINE`, never a generic filesystem error, and never blocks a normalised
query against the database itself — a citation's canonical row is legible whether or not its source is
mounted. The reader validates the storage uri before it judges availability: a string that is not a
`holomind://` storage uri is a `ValueError` naming the failing clause whatever the root, never an offline
outcome, and an offline message names the logical uri only, never a physical location.

Quote-lint addresses the manifestation it reads by `content_digest` alone, not by `storage_uri`, under
the same `holomind://manifestation/<digest>` convention every blob read uses. That digest-only address
stands until a manifestation registry exists to map a `storage_uri` to the location it names; that
registry, and the lookup it would enable, is a later decision.

Migrations are plain, forward-only SQL files, applied in filename order and recorded by the sha256 of the
file that produced each version; a file that changes after being recorded is refused rather than
silently reapplied. Each file is applied inside one transaction together with its `schema_migrations`
row, so a file that fails on any statement leaves nothing of itself applied. A migration that cannot
represent the rows a database already holds refuses to run, by name, before changing anything: every
migration file from `0006` on begins with a `do $$ ... $$;` precondition block that raises a named exception
for such rows (`holomind.persistence.migrate.PRECONDITION_CONVENTION_FROM`; `precondition_block` parses
it and `apply` refuses a file that lacks it). What `precondition_block` pins is the convention's shape:
the block opens the file and holds an executable `raise exception` token — one outside every `--` and
`/* */` comment, every standard and escape-string literal and every dollar-quoted string. The refusal
itself is what the block does when it runs inside the file's transaction; the shape check is not a proof
of the block's logic. Earlier files are never edited. `0005` predates the
convention, so its preconditions — no outbox row written before the record columns existed, no
manifestation outside the storage-uri allowlist — are guarded from code: `apply` runs the block
`migrate._PRE_CONVENTION_PRECONDITIONS` holds for `0005` inside `0005`'s own transaction, immediately
before the file's text, so a refusal leaves `0005` unapplied and unrecorded and the upgrade stops at
`0004` with the refusal named. `0006` states the same two checks retroactively at the top of its file;
after `0005` they are satisfied by construction, and they remain as a guard for a database migrated by
hand. `schema_digest` gives a deterministic fingerprint of the applied schema — tables, columns,
constraints, indexes, triggers and trigger function bodies, nothing that varies between two schemas built
from the same files — so that applying the same migrations twice is provably a no-op and two schemas
built from the same files digest identically. Constraints and triggers are fingerprinted by behaviour as
the catalog deparses it, not by name and type alone: `pg_get_constraintdef` (a foreign key's columns,
target, actions and deferrability; a check's clause) and `pg_get_triggerdef` together with `tgenabled`
(timing, events, the bound function, and whether the trigger is enabled), so a disabled trigger, a
trigger rebound to another function or a changed foreign-key action changes the digest.

## Consequences

A corrected record is always a new row, so every past reading of a lineage remains reproducible. A
projection can be rebuilt from the canonical tables and the outbox alone. A missing or corrupted source
blob degrades a citation's provenance check without taking down anything that does not need the source
bytes. A job queue survives a process restart, since its state lives entirely in committed rows.

## What this does not decide

Full-text and vector indexes, a graph database, and the snapshot projector are not built here — only the
outbox and pointer they will read from. A BCE `valid_from`/`valid_to` value has no derived `timestamptz`
instant to range-query against — that column is `NULL` — while its own `_text` column still carries the
value verbatim, so a range query over BCE-dated records, not the record of the value itself, is what
remains a later decision. `evidence` on an
`assertion` row is a plain array of citation ids, not a foreign key the database enforces: the
repository's check at write time is what guards it, and a row written past the repository is guarded on
read alone. A PROV-O export is mapped in `docs/architecture/prov_mapping.md` but not produced; no RDF store
exists. The rights gate that decides what may leave the private corpus is a later decision.

`digital_manifestation.storage_uri` is checked against the `holomind://<class>/<digest>[/<name>]` allowlist
alone; the domain's broader `SafeUrlOrId` shape is not this column's type here, and a dedicated storage-uri
type is a later capability's decision, not this one's.
