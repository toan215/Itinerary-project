-- How many AI answers each caller, and the whole app, used on a day.
-- Source: backend/db/schema.sql

create table if not exists public.ai_usage (
    day     date not null,
    subject text not null,
    used    integer not null default 0,
    primary key (day, subject)
);

-- Only the backend reads it; no policy means the web keys see nothing
alter table public.ai_usage enable row level security;
revoke all on public.ai_usage from anon, authenticated;
