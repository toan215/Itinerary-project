-- Keeps which source records make up each place, so a reload keeps place ids.
-- Source: backend/db/schema.sql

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
