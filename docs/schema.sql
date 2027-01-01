-- Scan history. Row level security makes sure people only see their own rows.
create table if not exists public.user_history (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  rri_score integer not null check (rri_score >= 0),
  created_at timestamptz not null default now()
);

alter table public.user_history enable row level security;

create policy "Read own scans" on public.user_history
  for select to authenticated using ((select auth.uid()) = user_id);

create policy "Add own scans" on public.user_history
  for insert to authenticated with check ((select auth.uid()) = user_id);
