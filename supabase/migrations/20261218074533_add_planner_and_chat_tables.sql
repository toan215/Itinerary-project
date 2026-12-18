-- Trip planner drafts and chat memory, needed by the serverless backend (commit c76c94e).
-- Only the backend reads and writes them.
create table if not exists public.planner_plans (
    user_id     text not null,
    plan_id     text not null,
    data        jsonb not null,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    primary key (user_id, plan_id)
);

-- user_id is the account id, or "anon:<session id>" for a guest
create table if not exists public.chat_sessions (
    user_id     text not null,
    session_id  text not null,
    messages    jsonb not null default '[]'::jsonb,
    created_at  timestamptz not null default now(),
    primary key (user_id, session_id)
);

alter table public.planner_plans enable row level security;
alter table public.chat_sessions enable row level security;

revoke all on public.planner_plans, public.chat_sessions from anon, authenticated;
