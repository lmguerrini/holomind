-- Append-only node ledger and resumable workflow checkpoints for CAP-006.
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'distillation_event'
  ) then
    raise exception 'distillation_event already exists without 0008 migration history';
  end if;
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'workflow_checkpoint'
  ) then
    raise exception 'workflow_checkpoint already exists without 0008 migration history';
  end if;
end $$;

create table distillation_event (
  id text primary key constraint distillation_event_id_identifier_check check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  run_id text not null references distillation_run(id) constraint distillation_event_run_id_identifier_check check (run_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  sequence integer not null check (sequence >= 0),
  kind text not null check (kind in ('RUN_STARTED', 'NODE_COMPLETED', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED')),
  node_name text null check (node_name is null or node_name in ('nigredo_acquire', 'nigredo_verify', 'albedo_extract', 'albedo_normalise', 'human_review_interrupt', 'citrinitas', 'rubedo')),
  state text not null check (state in ('RUNNING', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED')),
  derivation_key char(64) not null unique check (derivation_key ~ '^[0-9a-f]{64}$'),
  source_id text not null references source_record(id) constraint distillation_event_source_id_identifier_check check (source_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  manifestation_id text not null references manifestation_record(id) constraint distillation_event_manifestation_id_identifier_check check (manifestation_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  rights_class text not null,
  storage_uri text null check (storage_uri is null or storage_uri ~ '^holomind://(raw|derived|quarantine|archive)/[0-9a-f]{64}(/[A-Za-z0-9._-]+)?$'),
  content_digest char(64) null check (content_digest is null or content_digest ~ '^[0-9a-f]{64}$'),
  expected_sha256 char(64) null check (expected_sha256 is null or expected_sha256 ~ '^[0-9a-f]{64}$'),
  byte_size bigint null check (byte_size is null or byte_size >= 0),
  mime_type text null,
  review_required boolean not null default false,
  reason text null,
  decision_reference text null constraint distillation_event_decision_reference_identifier_check check (decision_reference is null or decision_reference ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  recorded_at timestamptz not null default now(),
  record jsonb not null,
  unique (run_id, sequence)
);

create table workflow_checkpoint (
  id text primary key constraint workflow_checkpoint_id_identifier_check check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  run_id text not null references distillation_run(id) constraint workflow_checkpoint_run_id_identifier_check check (run_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  event_id text not null references distillation_event(id) constraint workflow_checkpoint_event_id_identifier_check check (event_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  node_name text not null check (node_name in ('nigredo_acquire', 'nigredo_verify', 'albedo_extract', 'albedo_normalise', 'human_review_interrupt', 'citrinitas', 'rubedo')),
  state text not null check (state in ('RUNNING', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED')),
  last_sequence integer not null check (last_sequence >= 0),
  derivation_key char(64) not null check (derivation_key ~ '^[0-9a-f]{64}$'),
  recorded_at timestamptz not null default now(),
  record jsonb not null,
  unique (run_id, last_sequence)
);

create trigger stamp_recorded_at before insert on distillation_event
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on distillation_event
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on distillation_event
  for each row execute function refuse_canonical_mutation();

create trigger stamp_recorded_at before insert on workflow_checkpoint
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on workflow_checkpoint
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on workflow_checkpoint
  for each row execute function refuse_canonical_mutation();
