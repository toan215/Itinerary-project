-- LocalMate database schema (Supabase). Safe to run more than once.
-- Only the backend reads and writes these tables: row level security is on with no policies,
-- and the anon / authenticated API roles have no privileges.

create schema if not exists extensions;
create extension if not exists postgis with schema extensions;
create extension if not exists vector with schema extensions;

set search_path = public, extensions;

create table if not exists public.profiles (
    id          uuid primary key references auth.users (id) on delete cascade,
    email       text unique,
    full_name   text not null default '',
    phone       text,
    role        text not null default 'tourist' check (role in ('tourist', 'driver', 'admin')),
    locale      text not null default 'vi_VN',
    avatar_url  text,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now()
);

create table if not exists public.itineraries (
    id           uuid primary key default gen_random_uuid(),
    user_id      uuid not null references public.profiles (id) on delete cascade,
    title        text not null,
    start_date   date,
    end_date     date,
    total_days   integer not null check (total_days >= 1),
    total_budget numeric,
    currency     text not null default 'VND',
    meta         jsonb,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now()
);
create index if not exists itineraries_user_idx on public.itineraries (user_id);

create table if not exists public.itinerary_stops (
    id            uuid primary key default gen_random_uuid(),
    itinerary_id  uuid not null references public.itineraries (id) on delete cascade,
    day_index     integer not null check (day_index >= 1),
    order_index   integer not null check (order_index >= 1),
    place_id      text not null,
    arrival_time  timestamptz,
    stay_minutes  integer,
    notes         text,
    tags          jsonb default '[]'::jsonb,
    snapshot      jsonb,
    created_at    timestamptz not null default now(),
    updated_at    timestamptz not null default now()
);
create index if not exists itinerary_stops_itinerary_idx
    on public.itinerary_stops (itinerary_id, day_index, order_index);

create table if not exists public.places_metadata (
    place_id     text primary key,
    name         text not null,
    name_vi      text,
    category     text,
    address      text,
    rating       numeric,
    price_min    numeric,
    price_max    numeric,
    lat          double precision not null,
    lng          double precision not null,
    coordinates  extensions.geography(point, 4326) generated always as (
        extensions.st_setsrid(extensions.st_makepoint(lng, lat), 4326)::extensions.geography
    ) stored,
    tags         text[] not null default '{}',
    raw_data     jsonb not null default '{}'::jsonb,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now()
);
create index if not exists places_metadata_location_idx
    on public.places_metadata using gist (coordinates);
create index if not exists places_metadata_category_idx on public.places_metadata (category);

-- No vector index: with a few thousand rows an exact scan is fast and finds every match.
create table if not exists public.place_text_embeddings (
    id            uuid primary key default gen_random_uuid(),
    place_id      text not null references public.places_metadata (place_id) on delete cascade,
    embedding     extensions.vector(768) not null,
    content_type  text not null default 'master',
    source_text   text,
    content_hash  text,
    metadata      jsonb default '{}'::jsonb,
    created_at    timestamptz not null default now(),
    unique (place_id, content_type)
);

-- Trip planner drafts and chat memory. They live here because the API runs as serverless
-- functions, which keep nothing between requests.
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

alter table public.planner_plans         enable row level security;
alter table public.chat_sessions         enable row level security;
alter table public.profiles              enable row level security;
alter table public.itineraries           enable row level security;
alter table public.itinerary_stops       enable row level security;
alter table public.places_metadata       enable row level security;
alter table public.place_text_embeddings enable row level security;

revoke all on
    public.profiles,
    public.itineraries,
    public.itinerary_stops,
    public.places_metadata,
    public.place_text_embeddings,
    public.planner_plans,
    public.chat_sessions
from anon, authenticated;

-- Which source records make up each place, so a reload keeps place ids
alter table public.places_metadata add column if not exists is_published boolean not null default true;

create table if not exists public.place_sources (
    source      text not null,
    source_id   text not null,
    place_id    text not null references public.places_metadata (place_id) on delete cascade,
    payload     jsonb not null,
    license     text not null,
    fetched_at  timestamptz not null,
    primary key (source, source_id)
);
create index if not exists place_sources_place_idx on public.place_sources (place_id);

alter table public.place_sources enable row level security;
revoke all on public.place_sources from anon, authenticated;

-- How many AI answers each caller, and the whole app, used on a day
create table if not exists public.ai_usage (
    day     date not null,
    subject text not null,
    used    integer not null default 0,
    primary key (day, subject)
);

-- Only the backend reads it; no policy means the web keys see nothing
alter table public.ai_usage enable row level security;
revoke all on public.ai_usage from anon, authenticated;

-- Public bucket for user photos used by /upload/image
do $$
begin
    if to_regclass('storage.buckets') is not null then
        insert into storage.buckets (id, name, public)
        values ('image', 'image', true)
        on conflict (id) do nothing;
    end if;
end
$$;
