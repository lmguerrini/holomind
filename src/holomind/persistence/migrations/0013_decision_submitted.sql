-- Widens the candidate event vocabulary so a human's review decision can be submitted to a
-- distillation run before RUBEDO applies it: DECISION_SUBMITTED is an append-only candidate event
-- whose record is the decision document, never a canon write of its own.
do $$
begin
  if exists (
    select 1 from pg_constraint
    where conname = 'candidate_event_kind_check' and conrelid = 'candidate_event'::regclass
      and pg_get_constraintdef(oid) like '%DECISION_SUBMITTED%'
  ) then
    raise exception 'candidate_event_kind_check already admits DECISION_SUBMITTED without 0013 migration history';
  end if;
end $$;

alter table candidate_event drop constraint candidate_event_kind_check;
alter table candidate_event add constraint candidate_event_kind_check
  check (kind in ('PROPOSED', 'VALIDATED', 'REFUSED', 'DECISION_SUBMITTED', 'REVIEW_DECIDED', 'APPROVED'));
