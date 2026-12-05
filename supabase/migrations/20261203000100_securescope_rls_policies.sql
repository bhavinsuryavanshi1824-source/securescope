-- SecureScope AI – row level security (RLS changes, read the notes first)
--
-- The backend forwards the signed-in user's JWT to PostgREST, so these
-- policies are what keeps one user's rows invisible to every other user.
-- The API's own ownership checks are a second line of defence, not a
-- replacement for them.
--
-- What it does
--   1. Enables RLS on scans, jobs and projects. A table that already has it
--      is not affected.
--   2. For each table and command (select, insert, update, delete) it creates
--      one owner policy when no policy for that table and command already
--      limits rows to `owner_id = auth.uid()`. Existing policies are never
--      dropped, replaced or altered, and are not duplicated under another
--      name.
--
-- Why it is needed on the current database
--   * jobs has RLS disabled and no policies, so every signed-in user (and
--     the anonymous role) can read and change every job.
--   * scans has no INSERT policy, so a scan cannot be stored at all.
--
-- The new policies apply to the `authenticated` role only; the anonymous
-- role gets no access to these tables. Administrators are not granted
-- cross-user access by this file.
--
-- It is safe to run again.

alter table public.scans enable row level security;
alter table public.jobs enable row level security;
alter table public.projects enable row level security;

do $$
declare
    r record;
begin
    for r in
        select *
          from (values
              ('scans',    'select', 'using (owner_id = auth.uid())'),
              ('scans',    'insert', 'with check (owner_id = auth.uid())'),
              ('scans',    'update', 'using (owner_id = auth.uid()) with check (owner_id = auth.uid())'),
              ('scans',    'delete', 'using (owner_id = auth.uid())'),
              ('jobs',     'select', 'using (owner_id = auth.uid())'),
              ('jobs',     'insert', 'with check (owner_id = auth.uid())'),
              ('jobs',     'update', 'using (owner_id = auth.uid()) with check (owner_id = auth.uid())'),
              ('jobs',     'delete', 'using (owner_id = auth.uid())'),
              ('projects', 'select', 'using (owner_id = auth.uid())'),
              ('projects', 'insert', 'with check (owner_id = auth.uid())'),
              ('projects', 'update', 'using (owner_id = auth.uid()) with check (owner_id = auth.uid())'),
              ('projects', 'delete', 'using (owner_id = auth.uid())')
          ) as v(table_name, command, clause)
    loop
        -- A policy for this table and command that already restricts rows to
        -- the owner is left alone, whatever it is called.
        if not exists (
            select 1
              from pg_policies
             where schemaname = 'public'
               and tablename = r.table_name
               and lower(cmd) in (r.command, 'all')
               and (
                   coalesce(qual, '') ilike '%owner_id = auth.uid()%'
                   or coalesce(with_check, '') ilike '%owner_id = auth.uid()%'
               )
        ) then
            execute format(
                'create policy %I on public.%I for %s to authenticated %s',
                r.table_name || '_owner_' || r.command,
                r.table_name,
                r.command,
                r.clause
            );
        end if;
    end loop;
end $$;
