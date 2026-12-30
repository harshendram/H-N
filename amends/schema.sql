-- The ledger. Written once while the agents work, never changed by a recall.

create table if not exists sources (
  world        text not null,
  id           text not null,
  version      int  not null,
  kind         text not null,               -- bulletin, policy, flight, message, prompt, advisory ...
  title        text not null,
  body         text not null,
  params       jsonb not null default '{}', -- numbers that code needs, e.g. {"meal_cap": 30}
  published_at timestamptz not null,
  primary key (world, id, version)
);

create table if not exists subjects (
  world text not null,
  id    text not null,
  name  text not null,
  meta  jsonb not null default '{}',
  primary key (world, id)
);

create table if not exists cases (
  world      text not null,
  id         text not null,
  subject_id text not null,
  opened_at  timestamptz not null,
  meta       jsonb not null default '{}',
  primary key (world, id)
);

-- Every distinct model request, stored by the hash of its exact content.
create table if not exists requests (
  hash   text primary key,
  model  text not null,
  effort text not null,
  system text not null,
  "user" text not null,
  schema jsonb not null
);

create table if not exists steps (
  world        text not null,
  id           text not null,
  case_id      text not null,
  subject_id   text not null,
  agent        text not null,
  occurred_at  timestamptz not null,
  request_hash text not null references requests(hash),
  output       jsonb not null,             -- what the model answered
  passed_on    jsonb not null,             -- the part later steps are allowed to read
  outcome      jsonb,                      -- what the person receives (decision steps only)
  primary key (world, id)
);
create index if not exists steps_case on steps(world, case_id);
create index if not exists steps_subject on steps(world, subject_id, occurred_at);

-- What each step read. This is the dependency graph.
create table if not exists reads (
  world       text not null,
  step_id     text not null,
  pos         int  not null,
  slot        text not null,
  kind        text not null check (kind in ('source', 'step')),
  ref_id      text not null,
  ref_version int,
  primary key (world, step_id, pos)
);
create index if not exists reads_ref on reads(world, kind, ref_id, ref_version);

-- Repeated answers to the same request. Shared by every recall, so no answer is paid for twice.
-- "truth" answers are kept apart: the benchmark judges methods with answers that no method has seen.
create table if not exists samples (
  request_hash text not null references requests(hash),
  pool         text not null default 'live' check (pool in ('live', 'truth')),
  idx          int  not null,
  output       jsonb not null,
  tokens_in    int not null default 0,
  tokens_out   int not null default 0,
  latency_ms   int not null default 0,
  created_at   timestamptz not null default now(),
  primary key (request_hash, pool, idx)
);

-- A recall. Its results live beside the ledger, never in it. They are a pure function of the ledger and
-- the samples, so after a crash another worker starts from the top and arrives at the same place.
create table if not exists recalls (
  id           text primary key,
  world        text not null,
  purpose      text not null default 'visitor',   -- visitor, showcase, bench
  title        text not null,
  correction   jsonb not null,                    -- {edits: [{source_id, version, body, params}]}
  subjects     text[],                            -- limit to these people; null means everyone
  status       text not null default 'queued',    -- queued, running, review, failed
  stats        jsonb not null default '{}',
  error        text,
  worker       text,
  killed       boolean not null default false,
  crash        boolean not null default false,    -- the visitor asked for the worker to die halfway
  lease_until  timestamptz,
  attempts     int not null default 0,
  asked        int not null default 0,            -- new answers bought so far, for the progress line
  created_at   timestamptz not null default now(),
  finished_at  timestamptz
);
create index if not exists recalls_queue on recalls(status, created_at);

create table if not exists recall_steps (
  recall_id  text not null references recalls(id) on delete cascade,
  world      text not null,
  step_id    text not null,
  wave       int  not null,
  verdict    text,    -- null until settled, then: same_input, unaffected, changed, carried, unstable, cannot_replay
  via        text,    -- direct (read the wrong source) or knock_on (reached only through earlier decisions)
  passed_on  jsonb,   -- what later steps read in the corrected world
  outcome    jsonb,   -- what the person should have received
  evidence   jsonb,   -- counts in both worlds, p-value, answers used
  primary key (recall_id, step_id)
);

create table if not exists recall_events (
  recall_id text not null references recalls(id) on delete cascade,
  seq       bigserial,
  kind      text not null,
  data      jsonb not null default '{}',
  at        timestamptz not null default now(),
  primary key (recall_id, seq)
);

create table if not exists remedies (
  recall_id    text not null references recalls(id) on delete cascade,
  subject_id   text not null,
  amount int  not null,
  grp          text not null,
  detail       jsonb not null,
  state        text not null default 'draft',     -- draft, approved, paid, no_payment, needs_person
  primary key (recall_id, subject_id)
);

-- Payments wait here until the bank confirms. One key per recall and person.
create table if not exists outbox (
  key          text primary key,
  recall_id    text not null references recalls(id) on delete cascade,
  subject_id   text not null,
  amount int not null check (amount > 0),
  state        text not null default 'pending',   -- pending, sent
  worker       text,
  lease_until  timestamptz,
  attempts     int not null default 0,
  crash        boolean not null default false     -- die after the bank has paid, before we note it down
);

-- The bank of the demo desk. It has its own table and accepts each key once.
create table if not exists bank_transfers (
  key          text primary key,
  subject_id   text not null,
  amount int not null,
  at           timestamptz not null default now()
);

create table if not exists spend (
  day     date not null,
  purpose text not null,
  calls   bigint not null default 0,
  usd     numeric(12, 6) not null default 0,
  primary key (day, purpose)
);

create table if not exists limiter (
  model      text primary key,
  tokens     double precision not null,
  per_minute double precision not null,
  updated_at timestamptz not null default now()
);

-- The recall crew: agents that take one complaint to the point where a person has to decide.
create table if not exists crews (
  id           text primary key,
  world        text not null,
  purpose      text not null default 'visitor',   -- visitor, showcase, watch
  report       text not null,                     -- the complaint, in the reporter's own words
  status       text not null default 'queued',    -- queued, working, waiting (for the recall), ready, declined, failed
  correction   jsonb,                             -- what the crew wants to correct, once it is accepted by code
  recall_id    text references recalls(id) on delete set null,
  error        text,
  worker       text,
  killed       boolean not null default false,
  lease_until  timestamptz,
  attempts     int not null default 1,
  created_at   timestamptz not null default now(),
  finished_at  timestamptz
);
create index if not exists crews_queue on crews(status, created_at);

-- Everything the crew did, in order. It is the trace that people read, and also the crew's memory: whoever takes over
-- after a crash finds each finished piece of work under its key and goes on with the next one.
create table if not exists crew_log (
  crew_id text not null references crews(id) on delete cascade,
  seq     bigserial,
  key     text not null,
  agent   text not null,                          -- investigator, engine, challenger, examiner, correspondent ...
  kind    text not null,                          -- think, tool, hand, note, worker_died
  say     text not null default '',
  data    jsonb not null default '{}',
  worker  text,
  at      timestamptz not null default now(),
  primary key (crew_id, key)
);
create index if not exists crew_log_order on crew_log(crew_id, seq);

create table if not exists kv (key text primary key, value jsonb not null, at timestamptz not null default now());

-- Columns added after the first release.
alter table recalls add column if not exists asked int not null default 0;
alter table recalls add column if not exists crash boolean not null default false;
alter table outbox add column if not exists crash boolean not null default false;
