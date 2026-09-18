-- Append-only hybrid retrieval index over admitted passage derivatives.
-- tsv carries the passage's lexemes with positions by design (a search index, not the passage text).
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'passage_index'
  ) then
    raise exception 'passage_index already exists without 0010 migration history';
  end if;
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'index_build'
  ) then
    raise exception 'index_build already exists without 0010 migration history';
  end if;
end $$;

create extension if not exists vector with schema public;

create table passage_index (
  id text primary key constraint passage_index_id_identifier_check
    check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  passage_id text not null constraint passage_index_passage_id_identifier_check
    check (passage_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  derivation_key char(64) not null check (derivation_key ~ '^[0-9a-f]{64}$'),
  manifestation_id text not null references manifestation_record(id) constraint passage_index_manifestation_id_identifier_check
    check (manifestation_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  source_id text not null references source_record(id) constraint passage_index_source_id_identifier_check
    check (source_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  content_digest char(64) not null check (content_digest ~ '^[0-9a-f]{64}$'),
  start_byte bigint not null check (start_byte >= 0),
  end_byte bigint not null check (end_byte > start_byte),
  language text not null,
  tier text not null,
  rights_class text not null,
  public_export_allowed boolean not null,
  tsv tsvector not null,
  embedding public.vector(384) not null,
  index_fingerprint char(64) not null check (index_fingerprint ~ '^[0-9a-f]{64}$'),
  record jsonb not null,
  recorded_at timestamptz not null default now(),
  unique (derivation_key, index_fingerprint)
);
create index passage_index_tsv_idx on passage_index using gin (tsv);
create index passage_index_embedding_hnsw_idx on passage_index using hnsw (embedding public.vector_cosine_ops)
  with (m = 16, ef_construction = 64);
create index passage_index_fingerprint_idx on passage_index (index_fingerprint);

create table index_build (
  id text primary key constraint index_build_id_identifier_check
    check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  index_fingerprint char(64) not null check (index_fingerprint ~ '^[0-9a-f]{64}$'),
  corpus_revision_digest char(64) not null check (corpus_revision_digest ~ '^[0-9a-f]{64}$'),
  row_count bigint not null check (row_count >= 0),
  parameters jsonb not null,
  record jsonb not null,
  recorded_at timestamptz not null default now(),
  unique (index_fingerprint, corpus_revision_digest)
);
create index index_build_fingerprint_idx on index_build (index_fingerprint);

create trigger stamp_recorded_at before insert on passage_index
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on passage_index
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on passage_index
  for each row execute function refuse_canonical_mutation();

create trigger stamp_recorded_at before insert on index_build
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on index_build
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on index_build
  for each row execute function refuse_canonical_mutation();
