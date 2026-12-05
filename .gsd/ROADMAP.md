---
milestone: glassmorphism-redesign
version: 1.0.0
updated: 2026-12-04
---

# Roadmap

> **Current Phase:** H - Regression testing and production build
> **Status:** complete

## Must-Haves (from SPEC)

- [x] Existing functionality unchanged (auth, OAuth, sessions, API, scans, jobs, findings, reports)
- [x] Real backend data only
- [x] Compatible licences only (MIT / ISC / OFL)
- [x] Build passes after every phase; browser regression run passes at the end
- [x] Reduced motion, reduced transparency, mobile layouts

---

## Phases

### Phase A: Research, checkpoint, plan
**Status:** ✅ Complete
**Objective:** Inspect the repositories' real code and licences, record the baseline,
create a Git checkpoint, write the component research report and this plan.

### Phase B: Design system
**Status:** ✅ Complete
**Objective:** Tokens (colour, glass, type, radius, shadow, motion), base styles,
buttons, inputs, badges, cards, focus states, reduced-motion / reduced-transparency rules.

### Phase C: Shell, navigation, background
**Status:** ✅ Complete
**Objective:** Application shell (sidebar, header, mobile drawer), lazy aurora backdrop,
network field, cursor light, page transitions.

### Phase D: Dashboard
**Status:** ✅ Complete
**Objective:** Overview stats, severity distribution, risk score visualisation, recent
scans, recent findings, quick scan, active scan progress, findings panel, history.

### Phase E: Projects, scans, findings, jobs, reports
**Status:** ✅ Complete
**Objective:** Redesign each page in place, keep every action and API call; add the scan
details panel; confirm dialogs for deletes.

### Phase F: Authentication pages
**Status:** ✅ Complete
**Objective:** Login, Register, Forgot Password, OAuth callback, password reset on the
same background; Google button and all messages unchanged.

### Phase G: Motion, responsive, accessibility
**Status:** ✅ Complete
**Objective:** Tune entrances, counters, hover depth, skeletons, scan progress; mobile
drawer; keyboard and screen-reader checks.

### Phase H: Regression testing and production build
**Status:** ✅ Complete
**Objective:** Build, lint, backend tests, end-to-end script, browser regression run,
screenshots of every page, final report.

---

## Progress Summary

| Phase | Status | Complete |
|-------|--------|----------|
| A | ✅ | 2026-12-04 |
| B | ✅ | 2026-12-04 |
| C | ✅ | 2026-12-04 |
| D | ✅ | 2026-12-04 |
| E | ✅ | 2026-12-04 |
| F | ✅ | 2026-12-04 |
| G | ✅ | 2026-12-04 |
| H | ✅ | 2026-12-04 |

## Verification (2026-12-04)

- `npm run lint`: 0 errors, 0 warnings. `npm run build`: exit 0.
- `pytest`: 264 passed, 1 skipped, 1 xfailed.
- Browser checks against the local Supabase stand-in and the real backend:
  OAuth harness 44 of 44, layout and reduced-motion checks 11 of 11,
  functional checks 18 of 18.
- Not run here: `scripts/supabase_e2e_test.py` against the real Supabase
  project, and real Google sign-in (the sandbox cannot reach `*.supabase.co`).

---

## Planned milestone: Leon (not started)

**Status:** Not started. This is a roadmap entry only; nothing for Leon was
implemented in the pre-release hardening phase (2026-12-04).

Leon is the planned assistant that explains a user's own scan results. The
constraints below were fixed for it and are the ones a later phase has to
plan against:

| Constraint | Decision |
|---|---|
| Budget | ₹0 additional software or API budget. |
| Models | Ollama and open-source models are preferred. |
| Data access | Read-only access to the authenticated user's own scans, findings, jobs, projects and reports. Nothing else, and no writes. |
| Knowledge | General cybersecurity and networking knowledge. |
| Findings | Leon explains the findings that exist. It must never invent scan findings. |
| Languages | English first. Hindi and Hinglish later. |

Model choice, hosting, prompts and evaluation are decided in the phase that
builds Leon, not here.
