# Documentation index

SecureScope AI `1.6.0` is released on `main` (tag `v1.6.0`). These documents were written on the branch `arena/e57bb86c-securescope` and describe the code as it was on 2026-12-05; the release is that branch merged into `main` by pull request #1 (merge commit `358cd76`). Where a document records a past event, the date is stated in the document.

## Start here

| Document | What it covers | Read it when |
| --- | --- | --- |
| [../README.md](../README.md) | Purpose, features, setup, limitations | You are new to the project |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, request flows, job lifecycle, Leon integration | You want to understand how the system works |
| [SECURITY.md](SECURITY.md) | Implemented protections, threat model, known security limitations | You are reviewing the security posture |

## Reference

| Document | What it covers |
| --- | --- |
| [API.md](API.md) | Every HTTP endpoint: method, path, authentication, parameters, request and response shapes, status codes |
| [DATABASE.md](DATABASE.md) | The three tables and their columns, relationships, row level security policies, indexes, migrations, and the limits of a fresh setup |
| [TESTING.md](TESTING.md) | Test organisation, how to run the checks, recorded results with their date, and what is not covered |
| [DECISIONS.md](DECISIONS.md) | The main technical decisions with the evidence behind them, their trade-offs and their limits |
| [ROADMAP.md](ROADMAP.md) | What is implemented, what still needs verification, and what is planned |

## Operations and records

| Document | What it covers | Status |
| --- | --- | --- |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Environment variables, backend and frontend deployment, Supabase and Google configuration, Nmap, single-process jobs | Current guide. The opening paragraph describes the hosted instance (Vercel frontend, Render API) and what the guide does not record about it. Section 5 records the project's URL configuration as it was read, read-only, on 2026-12-05. |
| [RELEASE_READINESS.md](RELEASE_READINESS.md) | Test results, database and migration status, security findings and release steps for release candidate 1 | Dated record of 2026-12-04 at commit `4eca8d5`. It predates the Leon commits and the hosted deployment; a note added after the release says which of its statements are historical. Appendix A holds the baseline table-creation SQL. |
| [BASELINE.md](BASELINE.md) | Backend, frontend and database baselines, and what they showed was wrong or missing | Dated record of 2026-12-05 at commit `c1ea3f1`, before the Phase 2 changes. |
| [redesign/COMPONENT_RESEARCH.md](redesign/COMPONENT_RESEARCH.md) | Third-party interface components that were reviewed, with licences and bundle sizes | Current |
| [../SECURESCOPE_SECURITY_AUDIT.md](../SECURESCOPE_SECURITY_AUDIT.md) | Read-only security audit: 123 recorded checks and 35 findings | Dated record of 2026-12-05 at commit `67500b2` |
| [../SECURITY.md](../SECURITY.md) | How to report a vulnerability | Current |
| [../frontend/THIRD_PARTY_NOTICES.md](../frontend/THIRD_PARTY_NOTICES.md) | Licences and attribution for frontend dependencies | Current |

## How to read the status words

| Word | Meaning in these documents |
| --- | --- |
| Implemented | The code is in the repository and is covered by at least one offline test or by a read of the live configuration. |
| Needs verification | The code is in the repository, but the behaviour has not been exercised against a live service. |
| Planned | Not in the repository. Described so that the direction is clear; no date is promised. |
| Historical | A result recorded on a past date. It is not a current result. |

## What these documents do not claim

- That the application detects vulnerabilities. It discovers open ports and applies rule-based triage.
- That real scans can reach a private network. They are restricted to loopback addresses.
- That row level security is proven against Supabase itself. The policies are tested on an isolated PostgreSQL server (`tests/db_rls`); no request from one real account against another account's rows has been made through Supabase Auth and PostgREST.
- That Leon has been used with a live provider. No request has been sent to Groq or Ollama from this project.
- Any test coverage percentage, user count, uptime or performance figure. None has been measured.
