-- Test-only: the six statements that created the live project's tables and
-- first policies, as recorded in docs/RELEASE_READINESS.md, Appendix A
-- ("Read from the remote history on 2026-12-04. They are not in this
-- repository.").
--
-- They are kept here so a test can build the "database that existed before
-- this repository's migrations" and compare it with what the baseline
-- migration creates on an empty database.

-- 20261126141056 create_scans_table
CREATE TABLE scans (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), target text NOT NULL, findings jsonb NOT NULL, created_at timestamp with time zone DEFAULT now());

-- 20261126141249 policy_scans_select
CREATE POLICY owner_select ON public.scans FOR SELECT USING (owner_id = auth.uid());

-- 20261127114514 create_projects_table
CREATE TABLE IF NOT EXISTS public.projects (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), name text NOT NULL, created_at timestamp with time zone DEFAULT now());

-- 20261127114542 create_jobs_table
CREATE TABLE IF NOT EXISTS public.jobs (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES auth.users (id), status text NOT NULL, payload jsonb, created_at timestamp with time zone DEFAULT now());

-- 20261127114556 rls_projects
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
CREATE POLICY projects_select_user ON public.projects FOR SELECT USING (owner_id = auth.uid());
CREATE POLICY projects_select_admin ON public.projects FOR SELECT USING (auth.role() = 'admin');
CREATE POLICY projects_insert_user ON public.projects FOR INSERT WITH CHECK (owner_id = auth.uid());
CREATE POLICY projects_insert_admin ON public.projects FOR INSERT WITH CHECK (auth.role() = 'admin');
CREATE POLICY projects_update_user ON public.projects FOR UPDATE USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid());
CREATE POLICY projects_update_admin ON public.projects FOR UPDATE USING (auth.role() = 'admin') WITH CHECK (auth.role() = 'admin');
CREATE POLICY projects_delete_user ON public.projects FOR DELETE USING (owner_id = auth.uid());
CREATE POLICY projects_delete_admin ON public.projects FOR DELETE USING (auth.role() = 'admin');

-- 20261127114619 rls_scans_update_delete
ALTER TABLE public.scans ENABLE ROW LEVEL SECURITY;
CREATE POLICY scans_update_user ON public.scans FOR UPDATE USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid());
CREATE POLICY scans_update_admin ON public.scans FOR UPDATE USING (auth.role() = 'admin') WITH CHECK (auth.role() = 'admin');
CREATE POLICY scans_delete_user ON public.scans FOR DELETE USING (owner_id = auth.uid());
CREATE POLICY scans_delete_admin ON public.scans FOR DELETE USING (auth.role() = 'admin');
