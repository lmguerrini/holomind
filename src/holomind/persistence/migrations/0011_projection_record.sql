-- Append-only, keys-only projection ledger for CAP-021 RUBEDO: a CAP-015 plan derivation key per
-- touched node, and a CAP-016 bundle derivation key when facet computation is integrated at this base
-- -- never projection content; the projection itself stays regenerable from the same approved canon.
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'projection_record'
  ) then
    raise exception 'projection_record already exists without 0011 migration history';
  end if;
end $$;

create table projection_record (
  id text primary key constraint projection_record_id_identifier_check
    check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  run_id text not null references distillation_run(id) constraint projection_record_run_id_identifier_check
    check (run_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  node_id text not null constraint projection_record_node_id_identifier_check
    check (node_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  mode text not null,
  plan_derivation_key char(64) not null check (plan_derivation_key ~ '^[0-9a-f]{64}$'),
  bundle_derivation_key char(64) null check (bundle_derivation_key is null or bundle_derivation_key ~ '^[0-9a-f]{64}$'),
  bundle_status text not null check (bundle_status in (
    'recorded', 'unavailable: facet computation not integrated at this base'
  )),
  recorded_at timestamptz not null default now(),
  constraint projection_record_bundle_status_matches_key check (
    (bundle_status = 'recorded' and bundle_derivation_key is not null)
    or (bundle_status <> 'recorded' and bundle_derivation_key is null)
  ),
  unique (run_id, node_id, mode, plan_derivation_key, bundle_status)
);
create index projection_record_node_id_idx on projection_record (node_id);

create trigger stamp_recorded_at before insert on projection_record
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on projection_record
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on projection_record
  for each row execute function refuse_canonical_mutation();
