# SPEC.md — Glassmorphism redesign of the SecureScope AI frontend

> **Status**: `FINALIZED`
>
> Source: the user's request of 2026-12-04 ("SecureScope AI — Premium Glassmorphism Redesign Using Open-Source GitHub Resources").

## Vision
Turn the working SecureScope AI frontend into a premium, futuristic cybersecurity
platform (deep midnight navy, frosted glass surfaces, cyan / electric blue / violet
accents, ambient aurora, refined motion) by reusing compatible open-source components,
without changing any behaviour the application already relies on.

## Goals
1. **Reuse, do not reinvent** — inspect real source code, maintenance, dependencies and
   licences of the named and discovered repositories; select MIT / Apache-2.0 / ISC / OFL
   components; adapt individual components instead of installing whole templates.
2. **One cohesive visual system** — a design-token layer (colour, glass, type, radius,
   shadow, motion), one background system (aurora + faint network + cursor light), glass
   used selectively with readable contrast.
3. **Every page redesigned** — Login, Register, Forgot Password, OAuth callback, password
   reset, Dashboard, Projects, Scans (+ scan details), Findings, Jobs, Reports.
4. **Real data only** — every number, chart and list comes from the existing API.
5. **Motion with restraint** — transitions, entrances, counters, chart reveals, scan
   progress; `prefers-reduced-motion` and `prefers-reduced-transparency` respected.
6. **Performance** — no heavy dependencies, few blur layers, capped particle counts,
   lazy-loaded background, mobile support.

## Non-Goals (Out of Scope)
- No backend, scanner, risk-engine, database, RLS or report-generation changes.
- No new API endpoints and no change to API contracts or authentication logic.
- No mock data, fake progress, fake counts or placeholder projects.
- No Next.js-only components; no full template or application cloned into the project.
- No GPL, AGPL, SSPL, Commons-Clause or unlicensed code.
- No destructive Git commands; no deletion of existing functionality.

## Constraints
- React 19 + TypeScript 6 + Vite 8; FastAPI backend; Supabase Auth and PostgreSQL.
- Preserve: email/password and Google OAuth, Supabase sessions, protected routes, API
  authorisation, projects CRUD, demo and real scans, job polling, findings, risk scoring
  and remediation, CSV/PDF reports, RLS isolation.
- Frontend-only changes; API or auth code only if strictly necessary, with the reason
  stated before the change.
- Incremental, page by page; build and verify after each phase.
- Never edit secrets or expose `.env` files.

## Success Criteria
- [ ] `npm run build` succeeds and the bundle stays reasonable (no heavy chart or
      particle library).
- [ ] The existing browser regression run (password login, sign-up, password reset,
      Google OAuth start / callback / cancel / errors, session persistence, protected
      API calls) still passes.
- [ ] Backend tests and the end-to-end script are unchanged and still pass.
- [ ] Every redesigned page is checked in a real browser with real backend data and has
      a screenshot; no console errors.
- [ ] Responsive layouts work at desktop and mobile widths; reduced motion and reduced
      transparency are honoured.
- [ ] Research report, licences, attribution, changed files and remaining issues are
      delivered.

## Technical Requirements

| Requirement | Priority | Notes |
|-------------|----------|-------|
| Design tokens in CSS variables | Must-have | One source of truth for colour, glass, type, motion |
| Background system | Must-have | Aurora (lazy) + network field + cursor light; off for reduced motion |
| Glass cards with cursor spotlight | Must-have | Selective use; solid surfaces where contrast needs it |
| Dashboard overview | Must-have | Stats, severity distribution, risk score, recent scans, recent findings, quick scan |
| Animated counters and chart entrances | Should-have | `motion`; final values exposed to assistive tech |
| Accessible dialogs, focus states, labels | Must-have | Keyboard and screen-reader usable |
| Lazy-loaded workspace and background | Should-have | Login page stays light |

---
*Last updated: 2026-12-04*
