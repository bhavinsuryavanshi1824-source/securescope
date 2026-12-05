# Security policy

## Reporting a vulnerability

If you find a security problem in this repository or in the hosted demo, please report it privately. Do not open a public issue that contains the details.

GitHub's private vulnerability reporting is not enabled on this repository (checked on 2026-12-05). Until it is enabled, use one of these routes:

1. **Contact the repository owner through their GitHub profile:** <https://github.com/bhavinsuryavanshi1824-source>. Use any contact option the profile offers. Do not post the details in a public place.
2. **Open a public issue that asks for a private channel.** Say only that you have a security report. Do not include the vulnerability, the affected files, the steps to reproduce it or screenshots.

## What to include

- What the problem is and which component it affects (frontend, API, database, Leon, deployment configuration).
- The steps needed to reproduce it.
- The impact you observed or expect.
- Whether the hosted demo is affected.
- A suggested fix, if you have one.

## Please do not

- Test against the hosted demo with accounts or data that are not your own.
- Create accounts on the live Supabase project for testing.
- Scan any network you do not own or have permission to assess. The scanner in this project is restricted to loopback addresses for that reason.
- Run automated scanners, load tests or denial-of-service tests against the hosted demo.
- Disclose the problem publicly before it has been addressed.

## What to expect

- There is no guaranteed response time. The maintainer reviews reports when they are able to.
- If a private channel is available, the report will be discussed there.
- Please allow a reasonable time for a fix before publishing the details.

## Scope

| In scope | Out of scope |
| --- | --- |
| The code in this repository | Vulnerabilities in Supabase, Vercel, Render, Groq or Ollama themselves; report those to the provider |
| The hosted demo at `https://securescope-delta.vercel.app` and its API at `https://securescope-api-et4p.onrender.com` | Missing headers and other limitations already listed in [docs/SECURITY.md](docs/SECURITY.md) |
| The database schema and row level security policies described in [docs/DATABASE.md](docs/DATABASE.md) | Problems that require the account holder's own credentials |
| | Findings from scanning a network you are not authorised to scan |

## Security documentation

- [docs/SECURITY.md](docs/SECURITY.md): implemented protections, threat model, known limitations and what has not been verified.
- [docs/DATABASE.md](docs/DATABASE.md): tables, ownership and row level security policies.
- [SECURESCOPE_SECURITY_AUDIT.md](SECURESCOPE_SECURITY_AUDIT.md): the read-only audit of 2026-12-05, with 35 findings.
