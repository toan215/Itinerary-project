-- Connection test table. Anyone may read it; nobody can write it through the API.
create table public.todos (
    id         bigint generated always as identity primary key,
    title      text not null,
    created_at timestamptz not null default now()
);

alter table public.todos enable row level security;

revoke all on public.todos from anon, authenticated;
grant select on public.todos to anon, authenticated;

create policy "Anyone can read todos"
    on public.todos for select
    to anon, authenticated
    using (true);

insert into public.todos (title) values ('Hello from LocalMate');
