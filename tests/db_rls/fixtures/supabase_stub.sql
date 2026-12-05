-- Test-only: the parts of a Supabase project that the migrations depend on.
--
-- A Supabase project already has all of this. It is recreated here so that the
-- SQL in ``supabase/migrations`` can be applied to an isolated PostgreSQL server
-- and exercised the way PostgREST reaches it:
--
-- * the three API roles (``anon``, ``authenticated`` and ``service_role``);
-- * the ``auth`` schema with ``auth.users`` and the ``auth.uid()`` and
--   ``auth.role()`` helpers, which read the request's JWT claims from the
--   ``request.jwt.claims`` setting that PostgREST sets for each request;
-- * Supabase's default privileges in the ``public`` schema, where every table a
--   migration creates is fully accessible to the three API roles and row level
--   security decides which rows a request sees.
--
-- Nothing in this file is applied to any project by the application.

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'service_role') then
        create role service_role nologin bypassrls;
    end if;
end $$;

create schema if not exists auth;

create table if not exists auth.users (
    id uuid primary key,
    email text unique,
    created_at timestamptz not null default now()
);

-- The subject of the request's token, or null when there is no token.
create or replace function auth.uid() returns uuid
    language sql stable
    as $$ select (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid $$;

-- The role claim of the request's token, or null when there is no token.
create or replace function auth.role() returns text
    language sql stable
    as $$ select nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'role' $$;

grant usage on schema auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
grant execute on function auth.role() to anon, authenticated, service_role;

grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;
