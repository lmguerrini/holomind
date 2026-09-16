-- canonical, append-only records: every table below is written by insert alone; refuse_canonical_mutation
-- raises on update or delete so no later migration can quietly turn a canonical table mutable.
create or replace function refuse_canonical_mutation() returns trigger as $$
begin
  raise exception 'canonical records are append-only: % on % is refused', tg_op, tg_table_name;
end;
$$ language plpgsql;

create table if not exists work (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references work(id),
  record jsonb not null
);

create table if not exists author (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references author(id),
  record jsonb not null
);

create table if not exists tradition (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references tradition(id),
  record jsonb not null
);

create table if not exists edition (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references edition(id),
  record jsonb not null
);

create table if not exists digital_manifestation (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references digital_manifestation(id),
  edition_id uuid not null,
  sha256 char(64) not null,
  storage_uri text not null check (
    storage_uri not like '/%' and storage_uri not like '~%' and storage_uri !~ '^[A-Za-z]:'
  ),
  availability text not null,
  rights_statement text not null,
  rights_evidence text not null,
  public_export_allowed boolean not null,
  rights_class text not null,
  licence_id text null,
  format text not null,
  aliases jsonb not null default '[]'::jsonb
);

create table if not exists passage_revision (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references passage_revision(id),
  record jsonb not null
);

create table if not exists translation_segment_revision (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references translation_segment_revision(id),
  record jsonb not null
);

create table if not exists citation (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references citation(id),
  valid_from timestamptz null,
  valid_to timestamptz null,
  temporal_answer text not null default 'undetermined',
  manifestation_id uuid not null,
  content_digest char(64) not null,
  start_byte bigint not null check (start_byte >= 0),
  end_byte bigint not null check (end_byte > start_byte),
  human_anchor jsonb null,
  quoted_text text not null,
  language text not null,
  translation_segment_id uuid null,
  work text not null,
  edition text not null,
  rights_class text not null,
  public_export_allowed boolean not null default false,
  licence_id text null,
  rights_statement text null,
  rights_evidence text null,
  aliases jsonb not null default '[]'::jsonb
);
create index if not exists citation_manifestation_id_idx on citation (manifestation_id);

create table if not exists assertion (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references assertion(id),
  valid_from timestamptz null,
  valid_to timestamptz null,
  temporal_answer text not null default 'undetermined',
  statement text not null,
  predicate jsonb not null,
  participants jsonb not null,
  claim_type text not null,
  reading_layer text not null,
  grounding_mode text not null,
  axes jsonb not null,
  noetic_facet text null,
  evidence jsonb not null default '[]'::jsonb,
  provenance jsonb not null,
  status text not null,
  interpretation_boundary text not null,
  visibility text not null,
  rights_class text not null,
  public_export_allowed boolean not null,
  aliases jsonb not null default '[]'::jsonb
);

create table if not exists configuration (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references configuration(id),
  valid_from timestamptz null,
  valid_to timestamptz null,
  temporal_answer text not null default 'undetermined',
  record jsonb not null
);

create table if not exists review_decision (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references review_decision(id),
  valid_from timestamptz null,
  valid_to timestamptz null,
  temporal_answer text not null default 'undetermined',
  record jsonb not null
);

create table if not exists specification_record (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references specification_record(id),
  record jsonb not null
);

create table if not exists corpus_revision (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references corpus_revision(id),
  record jsonb not null
);

create table if not exists distillation_run (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references distillation_run(id),
  record jsonb not null
);

create table if not exists derived_artifact (
  id uuid primary key,
  recorded_at timestamptz not null default now(),
  supersedes uuid null references derived_artifact(id),
  record jsonb not null
);

-- outbox: a downstream projector drains pending events; consumption is recorded by inserting into
-- projection_event_consumption rather than updating a consumed_at column, so no canonical table is ever
-- the target of an update statement.
create table if not exists projection_event (
  id uuid primary key,
  kind text not null,
  payload jsonb not null,
  recorded_at timestamptz not null default now()
);

create table if not exists projection_event_consumption (
  id uuid primary key,
  projection_event_id uuid not null references projection_event(id),
  consumed_at timestamptz not null default now()
);
create index if not exists projection_event_consumption_event_id_idx
  on projection_event_consumption (projection_event_id);

drop trigger if exists refuse_mutation on work;
create trigger refuse_mutation before update or delete on work
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on author;
create trigger refuse_mutation before update or delete on author
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on tradition;
create trigger refuse_mutation before update or delete on tradition
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on edition;
create trigger refuse_mutation before update or delete on edition
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on digital_manifestation;
create trigger refuse_mutation before update or delete on digital_manifestation
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on passage_revision;
create trigger refuse_mutation before update or delete on passage_revision
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on translation_segment_revision;
create trigger refuse_mutation before update or delete on translation_segment_revision
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on citation;
create trigger refuse_mutation before update or delete on citation
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on assertion;
create trigger refuse_mutation before update or delete on assertion
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on configuration;
create trigger refuse_mutation before update or delete on configuration
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on review_decision;
create trigger refuse_mutation before update or delete on review_decision
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on specification_record;
create trigger refuse_mutation before update or delete on specification_record
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on corpus_revision;
create trigger refuse_mutation before update or delete on corpus_revision
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on distillation_run;
create trigger refuse_mutation before update or delete on distillation_run
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on derived_artifact;
create trigger refuse_mutation before update or delete on derived_artifact
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on projection_event;
create trigger refuse_mutation before update or delete on projection_event
  for each row execute function refuse_canonical_mutation();

drop trigger if exists refuse_mutation on projection_event_consumption;
create trigger refuse_mutation before update or delete on projection_event_consumption
  for each row execute function refuse_canonical_mutation();
