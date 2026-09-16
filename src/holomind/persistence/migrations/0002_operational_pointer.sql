-- the only mutable table: a named pointer (such as "current graph snapshot") that a projector repoints
-- by upsert; nothing about the records it points at is mutable, only the pointer itself.
create table if not exists operational_pointer (
  name text primary key,
  value uuid null,
  updated_at timestamptz not null default now()
);
