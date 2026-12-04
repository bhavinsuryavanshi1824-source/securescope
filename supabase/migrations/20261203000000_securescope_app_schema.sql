-- SecureScope AI – application schema alignment
--
-- Run this once in the Supabase SQL Editor (or with `supabase db push`).
-- It is safe to run again: every change is guarded and nothing is dropped.
--
-- What it adds
--   scans.project_id            a scan can belong to a project
--   scans.summary, created_at    only if they are missing
--   jobs.scan_type, target, project_id, error, started_at, finished_at
--                               a job describes and tracks one scan execution
--   jobs.scan_id                created (nullable, typed like scans.id) when it
--                               is missing; otherwise only made nullable, so a
--                               job can exist before its scan
--
-- It does not change any RLS policy. See the separate, optional file
-- 20261203000100_securescope_rls_policies.sql for that.

do $$
declare
    projects_id_type text;
begin
    select format_type(a.atttypid, a.atttypmod)
      into projects_id_type
      from pg_attribute a
     where a.attrelid = 'public.projects'::regclass
       and a.attname = 'id'
       and a.attnum > 0
       and not a.attisdropped;

    if projects_id_type is null then
        raise exception 'public.projects.id was not found. Create the projects table before running this migration.';
    end if;

    -- The column type is copied from projects.id so the foreign key is valid
    -- whether project ids are uuid, bigint or text.
    if not exists (
        select 1 from information_schema.columns
         where table_schema = 'public' and table_name = 'scans' and column_name = 'project_id'
    ) then
        execute format(
            'alter table public.scans add column project_id %s references public.projects(id) on delete set null',
            projects_id_type
        );
    end if;

    if not exists (
        select 1 from information_schema.columns
         where table_schema = 'public' and table_name = 'jobs' and column_name = 'project_id'
    ) then
        execute format(
            'alter table public.jobs add column project_id %s references public.projects(id) on delete set null',
            projects_id_type
        );
    end if;
end $$;

alter table public.scans add column if not exists summary jsonb;
alter table public.scans add column if not exists created_at timestamptz not null default now();

alter table public.jobs add column if not exists scan_type text not null default 'demo';
alter table public.jobs add column if not exists target text;
alter table public.jobs add column if not exists error text;
alter table public.jobs add column if not exists started_at timestamptz;
alter table public.jobs add column if not exists finished_at timestamptz;
alter table public.jobs add column if not exists created_at timestamptz not null default now();

-- jobs.scan_id: created with the type of scans.id when it is missing. An
-- existing column is only made nullable.
do $$
declare
    scans_id_type text;
begin
    select format_type(a.atttypid, a.atttypmod)
      into scans_id_type
      from pg_attribute a
     where a.attrelid = 'public.scans'::regclass
       and a.attname = 'id'
       and a.attnum > 0
       and not a.attisdropped;

    if scans_id_type is null then
        raise exception 'public.scans.id was not found. Create the scans table before running this migration.';
    end if;

    if not exists (
        select 1 from information_schema.columns
         where table_schema = 'public' and table_name = 'jobs' and column_name = 'scan_id'
    ) then
        execute format(
            'alter table public.jobs add column scan_id %s references public.scans(id) on delete set null',
            scans_id_type
        );
    else
        alter table public.jobs alter column scan_id drop not null;
    end if;
end $$;

alter table public.projects add column if not exists created_at timestamptz not null default now();

create index if not exists scans_project_id_idx on public.scans (project_id);
create index if not exists scans_owner_id_idx on public.scans (owner_id);
create index if not exists jobs_owner_id_idx on public.jobs (owner_id);
create index if not exists jobs_scan_id_idx on public.jobs (scan_id);
create index if not exists jobs_project_id_idx on public.jobs (project_id);
create index if not exists projects_owner_id_idx on public.projects (owner_id);

-- Refresh PostgREST's schema cache so the new columns are visible immediately.
notify pgrst, 'reload schema';
