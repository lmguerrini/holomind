-- Append-only candidate and review-event ledger for CAP-010.
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'assertion_candidate'
  ) then
    raise exception 'assertion_candidate already exists without 0009 migration history';
  end if;
  if exists (
    select 1 from information_schema.tables
    where table_schema = current_schema() and table_name = 'candidate_event'
  ) then
    raise exception 'candidate_event already exists without 0009 migration history';
  end if;
end $$;

create table assertion_candidate (
  id text primary key constraint assertion_candidate_id_identifier_check
    check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  recorded_at timestamptz not null default now(),
  disposition text not null check (disposition in ('proposed', 'accepted', 'rejected', 'deferred', 'UNDETERMINED')),
  record jsonb not null
);
create index assertion_candidate_disposition_idx on assertion_candidate (disposition);

create table candidate_event (
  id text primary key constraint candidate_event_id_identifier_check
    check (id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  candidate_id text not null references assertion_candidate(id) constraint candidate_event_candidate_id_identifier_check
    check (candidate_id ~ '^[^ \t\n\r\f\v\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000\uFEFF]+$'),
  kind text not null check (kind in ('PROPOSED', 'VALIDATED', 'REFUSED', 'REVIEW_DECIDED', 'APPROVED')),
  recorded_at timestamptz not null default now(),
  record jsonb not null
);
create index candidate_event_candidate_id_idx on candidate_event (candidate_id);

create trigger stamp_recorded_at before insert on assertion_candidate
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on assertion_candidate
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on assertion_candidate
  for each row execute function refuse_canonical_mutation();

create trigger stamp_recorded_at before insert on candidate_event
  for each row execute function stamp_recorded_at();
create trigger refuse_truncate before truncate on candidate_event
  for each statement execute function refuse_canonical_mutation();
create trigger refuse_mutation before update or delete on candidate_event
  for each row execute function refuse_canonical_mutation();

-- An assertion row is a store invariant, not merely an application-layer promise: approval requires an
-- active, transaction-scoped approval context naming the very row being written (set only by
-- ``holomind.distiller.review.approve``, and gone again at commit or rollback), a validated candidate row
-- with no recorded refusals, and an accepted review decision naming both the candidate and its reviewer --
-- so a caller composing repositories directly (or a raw SQL insert) cannot state an approval the review
-- path never made.
create or replace function refuse_unreviewed_approval() returns trigger as $$
begin
  if new.status = 'approved' and not (
    current_setting('holomind.review_verified', true) = new.id
    and exists (
      select 1 from assertion_candidate
      where id = new.id
        and disposition = 'proposed'
        and jsonb_array_length(record->'refusals') = 0
    )
    and exists (
      select 1 from review_decision
      where record->>'candidate_id' = new.id
        and record->>'decision' = 'accepted'
        and record->>'reviewer_id' = new.provenance->>'reviewer_id'
    )
  ) then
    raise exception 'assertion % is approved without an active, reviewed approval', new.id;
  end if;
  return new;
end;
$$ language plpgsql;

create trigger refuse_unreviewed_approval before insert or update on assertion
  for each row execute function refuse_unreviewed_approval();
