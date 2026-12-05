-- SecureScope AI - baseline schema for a fresh Supabase project
--
-- Purpose
--   Creates what the live project already has, so that a new Supabase project
--   can be set up from this repository alone:
--     * the three application tables (projects, scans, jobs) with the columns,
--       primary keys and foreign keys of the live schema;
--     * the six indexes the application relies on;
--     * row level security, enabled but not forced, and the 18 policies;
--     * the table privileges the anon, authenticated and service_role roles
--       hold on the three tables.
--
-- Order
--   This file sorts before 20261203000000_securescope_app_schema.sql and
--   20261203000100_securescope_rls_policies.sql. On an empty database
--   `supabase db push` therefore runs it first; the two later files then find
--   everything in place and change nothing. On a database that was created by
--   the older baseline statements (docs/RELEASE_READINESS.md, Appendix A),
--   the tables already exist, so this file adds no table, no column, no
--   constraint and no policy; the alignment file then adds the columns the
--   older tables lack, together with their indexes.
--
-- Existing databases
--   Every statement is guarded. On a database that already has these tables,
--   columns, indexes and policies, this file creates nothing, alters no
--   column, drops nothing and deletes no row.
--
-- What it does not do
--   It does not create auth.users; Supabase Auth owns that table. It does not
--   change the security model: the policies below are the ones read from the
--   live project on 2026-12-05 (docs/DATABASE.md).
--
-- Notes on the schema
--   * created_at is nullable with a default of now(), as in the live project,
--     where the original table statements created it that way. Rows written by
--     the application always receive the default. Making the column NOT NULL
--     is a separate change that has to be applied to the live project first.
--   * There are no CHECK or UNIQUE constraints besides the primary keys, and
--     no index on jobs.status; this matches the live project. The API
--     validates status values, port numbers, project name length and the shape
--     of findings.
--   * The six *_admin policies are part of the existing model. They test
--     auth.role() = 'admin', which a token issued by Supabase Auth does not
--     satisfy (its role claim is authenticated or anon), so they grant no
--     access to an ordinary request. See docs/SECURITY.md before changing them.

-- ---------------------------------------------------------------------------
-- Tables
-- ---------------------------------------------------------------------------

-- Projects first: scans and jobs reference it.
create table if not exists public.projects (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id),
    name text not null,
    created_at timestamptz default now()
);

create table if not exists public.scans (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id),
    target text not null,
    findings jsonb not null,
    created_at timestamptz default now(),
    project_id uuid references public.projects (id) on delete set null,
    summary jsonb
);

-- jobs.scan_id is nullable so that a job can exist before its scan, and is set
-- to null when the scan is deleted.
create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id),
    status text not null,
    payload jsonb,
    created_at timestamptz default now(),
    project_id uuid references public.projects (id) on delete set null,
    scan_type text not null default 'demo',
    target text,
    error text,
    started_at timestamptz,
    finished_at timestamptz,
    scan_id uuid references public.scans (id) on delete set null
);

-- ---------------------------------------------------------------------------
-- Indexes (the same six the alignment migration creates)
-- ---------------------------------------------------------------------------

-- An index is created only when its column exists. On an empty database all
-- six are created here. On a database built from the older baseline
-- statements, scans.project_id, jobs.project_id and jobs.scan_id do not exist
-- yet; the alignment migration adds those columns and creates the indexes
-- with these names.
do $$
declare
    i record;
begin
    for i in
        select *
          from (values
              ('scans',    'owner_id',   'scans_owner_id_idx'),
              ('scans',    'project_id', 'scans_project_id_idx'),
              ('jobs',     'owner_id',   'jobs_owner_id_idx'),
              ('jobs',     'scan_id',    'jobs_scan_id_idx'),
              ('jobs',     'project_id', 'jobs_project_id_idx'),
              ('projects', 'owner_id',   'projects_owner_id_idx')
          ) as v(table_name, column_name, index_name)
    loop
        if exists (
            select 1
              from information_schema.columns
             where table_schema = 'public'
               and table_name = i.table_name
               and column_name = i.column_name
        ) then
            execute format(
                'create index if not exists %I on public.%I (%I)',
                i.index_name,
                i.table_name,
                i.column_name
            );
        end if;
    end loop;
end $$;

-- ---------------------------------------------------------------------------
-- Row level security
-- ---------------------------------------------------------------------------

-- Enabled, not forced: the table owner and service_role bypass it, and the API
-- reaches the tables as the caller's role (anon or authenticated).
alter table public.scans enable row level security;
alter table public.jobs enable row level security;
alter table public.projects enable row level security;

-- One row per policy: table, name, command, role, USING expression, WITH CHECK
-- expression (null when the policy has none). A policy that already exists
-- under the same name is left exactly as it is.
do $$
declare
    p record;
begin
    for p in
        select *
          from (values
              -- scans
              ('scans', 'owner_select',        'select', 'public',        'owner_id = auth.uid()', null),
              ('scans', 'scans_owner_insert',  'insert', 'authenticated', null, 'owner_id = auth.uid()'),
              ('scans', 'scans_update_user',   'update', 'public',        'owner_id = auth.uid()', 'owner_id = auth.uid()'),
              ('scans', 'scans_update_admin',  'update', 'public',        'auth.role() = ''admin''', 'auth.role() = ''admin'''),
              ('scans', 'scans_delete_user',   'delete', 'public',        'owner_id = auth.uid()', null),
              ('scans', 'scans_delete_admin',  'delete', 'public',        'auth.role() = ''admin''', null),
              -- jobs
              ('jobs', 'jobs_owner_select',    'select', 'authenticated', 'owner_id = auth.uid()', null),
              ('jobs', 'jobs_owner_insert',    'insert', 'authenticated', null, 'owner_id = auth.uid()'),
              ('jobs', 'jobs_owner_update',    'update', 'authenticated', 'owner_id = auth.uid()', 'owner_id = auth.uid()'),
              ('jobs', 'jobs_owner_delete',    'delete', 'authenticated', 'owner_id = auth.uid()', null),
              -- projects
              ('projects', 'projects_select_user',  'select', 'public', 'owner_id = auth.uid()', null),
              ('projects', 'projects_select_admin', 'select', 'public', 'auth.role() = ''admin''', null),
              ('projects', 'projects_insert_user',  'insert', 'public', null, 'owner_id = auth.uid()'),
              ('projects', 'projects_insert_admin', 'insert', 'public', null, 'auth.role() = ''admin'''),
              ('projects', 'projects_update_user',  'update', 'public', 'owner_id = auth.uid()', 'owner_id = auth.uid()'),
              ('projects', 'projects_update_admin', 'update', 'public', 'auth.role() = ''admin''', 'auth.role() = ''admin'''),
              ('projects', 'projects_delete_user',  'delete', 'public', 'owner_id = auth.uid()', null),
              ('projects', 'projects_delete_admin', 'delete', 'public', 'auth.role() = ''admin''', null)
          ) as v(table_name, policy_name, command, role_name, using_expr, check_expr)
    loop
        if not exists (
            select 1
              from pg_policies
             where schemaname = 'public'
               and tablename = p.table_name
               and policyname = p.policy_name
        ) then
            execute format(
                'create policy %I on public.%I for %s to %s%s%s',
                p.policy_name,
                p.table_name,
                p.command,
                p.role_name,
                case when p.using_expr is null then '' else ' using (' || p.using_expr || ')' end,
                case when p.check_expr is null then '' else ' with check (' || p.check_expr || ')' end
            );
        end if;
    end loop;
end $$;

-- ---------------------------------------------------------------------------
-- Privileges
-- ---------------------------------------------------------------------------

-- These are the privileges the live project has: every table privilege for
-- anon, authenticated and service_role. Row level security, not the grants,
-- is what restricts rows; the anonymous role has no policy that can be true.
grant usage on schema public to anon, authenticated, service_role;

grant select, insert, update, delete, references, trigger, truncate
   on public.scans, public.jobs, public.projects
   to anon, authenticated, service_role;

-- Refresh PostgREST's schema cache so the tables are visible immediately.
notify pgrst, 'reload schema';
