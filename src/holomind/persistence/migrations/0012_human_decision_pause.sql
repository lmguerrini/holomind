-- Widens the CAP-006 workflow ledger's kind/state vocabularies so a distillation run can pause for a
-- recorded decision and resume: HUMAN_DECISION_REQUIRED is a paused state, not a terminal one, and
-- HUMAN_DECISION_RECORDED is the only event a HUMAN_DECISION_REQUIRED one admits next.
do $$
begin
  if exists (
    select 1 from pg_constraint
    where conname = 'distillation_event_kind_check' and conrelid = 'distillation_event'::regclass
      and pg_get_constraintdef(oid) like '%HUMAN_DECISION_REQUIRED%'
  ) then
    raise exception 'distillation_event_kind_check already admits HUMAN_DECISION_REQUIRED without 0012 migration history';
  end if;
end $$;

alter table distillation_event drop constraint distillation_event_kind_check;
alter table distillation_event add constraint distillation_event_kind_check
  check (kind in (
    'RUN_STARTED', 'NODE_COMPLETED', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED',
    'HUMAN_DECISION_REQUIRED', 'HUMAN_DECISION_RECORDED'
  ));

alter table distillation_event drop constraint distillation_event_state_check;
alter table distillation_event add constraint distillation_event_state_check
  check (state in ('RUNNING', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED', 'HUMAN_DECISION_REQUIRED'));

alter table workflow_checkpoint drop constraint workflow_checkpoint_state_check;
alter table workflow_checkpoint add constraint workflow_checkpoint_state_check
  check (state in ('RUNNING', 'QUARANTINED', 'REVIEW_REQUIRED', 'COMPLETED', 'HUMAN_DECISION_REQUIRED'));
