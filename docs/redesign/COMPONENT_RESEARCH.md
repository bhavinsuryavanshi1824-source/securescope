# Component research — glassmorphism redesign

Researched 2026-12-04. Every repository below was inspected through its source
(archive or file contents), package manifest and licence file; none was judged
from screenshots. Sizes are measured with esbuild (bundled, minified, gzip).

## 1. Repositories reviewed

### The five repositories named in the request

| Repository | Licence | Activity | What the code actually is | Verdict |
|---|---|---|---|---|
| [GLINCKER/glinui](https://github.com/GLINCKER/glinui) (redirects to `glincker/glinui`) | MIT | 43 stars, pushed 2026-11-09 | 150+ components in `packages/ui`, Tailwind CSS + Radix UI + `class-variance-authority` + its own `@glinui/motion`; React 18/19 peer | **Reuse individual patterns** (glass surface recipe, cursor spotlight card, aurora blobs, count-up accessibility). The package is not installed: it would pull Tailwind, Radix, CVA and an icon set. |
| [viberdy-dev/ui](https://github.com/viberdy-dev/ui) | MIT **with Commons Clause** (not OSI) | 4 stars, pushed 2026-10-24 | 181 component files, shadcn registry, Tailwind v4 + Framer Motion | **Reviewed for ideas only, no code copied.** The Commons Clause forbids selling the software as a component library, UI kit or template; it needs the user's approval first. |
| [shadcndashboard/shadcndashboard](https://github.com/shadcndashboard/shadcndashboard) | MIT | 546 stars, pushed 2026-11-14 | Full admin template: React 19, Vite 8, Tailwind 4, shadcn/ui, Recharts 3.8, Motion 12, Lucide; ships mock data | **Layout patterns only** (sidebar header / content / footer, stat cards, chart card with header). Not cloned. Confirms that Motion 12, Lucide and Recharts 3 run on React 19 + Vite 8. |
| [itsjwill/motion-primitives-website](https://github.com/itsjwill/motion-primitives-website) | **No licence file**; README says "MIT — use however you want" | 42 stars, pushed 2026-09-17 | 155+ components for Next.js 16 with Framer Motion 11, GSAP, three.js, Tailwind 3 | **Not used.** The licence exists only as a README sentence, which is not a clear licence grant, and the components are Next.js-specific with heavy dependencies. The original project, `ibelick/motion-primitives`, is used instead. |
| [godwire/react-aurora-background](https://github.com/godwire/react-aurora-background) | MIT | 0 stars, pushed 2026-09-04, v0.3.1 | WebGL1 fragment shader: simplex noise (Ashima Arts reference, MIT) + fractal Brownian motion, cursor swirl, adaptive quality, viewport observer, reduced motion; no tests; renders nothing when WebGL is missing | **Reviewed, not selected.** No fallback for browsers without WebGL and no test suite. |

### Discovered repositories

| Repository | Licence | Activity | What the code actually is | Verdict |
|---|---|---|---|---|
| [TheNaubit/react-aurora-background](https://github.com/TheNaubit/react-aurora-background) (npm `@nauverse/react-aurora-background` 2.0.1) | MIT | 9 stars, pushed 2026-12-02 | One WebGL shader: gaussian colour blobs averaged by weight, dithering, low resolution, FPS cap, pauses off-screen, CSS fallback that matches the first frame, still image for reduced motion; Vitest suite; React 18/19 peer; 29 kB min / 12.1 kB gz | **Selected** for the aurora layer, lazy-loaded. |
| [magicuidesign/magicui](https://github.com/magicuidesign/magicui) | MIT | 23,875 stars, pushed 2026-12-01 | Copy-paste components in a shadcn registry; the ones inspected use `motion` or plain CSS | **Selected**: BorderBeam, NumberTicker, BlurFade, Ripple. Particles reviewed, not used (re-renders on every mouse move, no reduced-motion or pause handling). |
| [ibelick/motion-primitives](https://github.com/ibelick/motion-primitives) | MIT (`LICENCE.md`) | 7,094 stars, pushed 2026-09-28 | Motion primitives on `motion` 11; Tailwind classes | **Selected**: AnimatedGroup (stagger presets) and the AnimatedNumber spring; adapted to plain CSS classes. |
| [CruxGarden/plasma-ui](https://github.com/CruxGarden/plasma-ui) | MIT | 347 stars, pushed 2026-11-01, v0.8.0 | WebGL "liquid" panels that refract and fuse; README: pre-1.0, GPU-heavy, does not run well on mobile | **Not used.** Pre-1.0 and too heavy for a production dashboard. |
| [rdev/liquid-glass-react](https://github.com/rdev/liquid-glass-react), [iyinchao/liquid-glass-studio](https://github.com/iyinchao/liquid-glass-studio), [bilalgursen/liquid-glass](https://github.com/bilalgursen/liquid-glass), [amarnath3003/quickLiquid](https://github.com/amarnath3003/quickLiquid) | MIT | 402–6,865 stars | WebGL refraction / lens effects | **Not used.** GPU-heavy; the brief asks for few blur layers and mobile support. Glass is done with CSS `backdrop-filter`. |
| [ybouane/liquidglass](https://github.com/ybouane/liquidglass), [huozhi/vaso](https://github.com/huozhi/vaso), [themesberg/glass-ui](https://github.com/themesberg/glass-ui) | No licence | — | Liquid glass / glass CSS | **Excluded** (no licence). |
| Aceternity UI | No licensed component repository found | — | `aceternity/*` repositories carry no licence | **Excluded** (unclear licence). |
| [recharts/recharts](https://github.com/recharts/recharts) | MIT | 27,883 stars, pushed 2026-12-03 | React chart library on D3 | **Not used**: 522 kB min / 148 kB gz for the components needed, more than the whole current bundle (82 kB gz). |
| [d3/d3](https://github.com/d3/d3) → `d3-shape` 3.2.1 | ISC | 114,077 stars, pushed 2026-11-23 | Arc, pie, line, area and curve generators | **Selected**: 24.6 kB min / 6.0 kB gz for the functions used. |
| [tremorlabs/tremor](https://github.com/tremorlabs/tremor) (Apache-2.0, last push 2025-10-10), [airbnb/visx](https://github.com/airbnb/visx) (MIT, last push 2026-06-22), [chartjs/Chart.js](https://github.com/chartjs/Chart.js) + [react-chartjs-2](https://github.com/reactchartjs/react-chartjs-2) (MIT) | — | — | Chart libraries | Reviewed; not used (weight, or Tailwind-bound). |
| [motiondivision/motion](https://github.com/motiondivision/motion) 14.14.0 | MIT | 36,064 stars, pushed 2026-12-04 | Animation library for React; React 18/19 peer | **Selected** (`motion/react`): 51 kB gz for the `motion` component, 11.7 kB gz for the hooks alone. |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) (`lucide-react` 1.87.0) | ISC | 26,268 stars, pushed 2026-12-03 | Icon set | **Selected**: 36 icons cost 22.6 kB min / 8.2 kB gz. |
| Fontsource packages: `@fontsource-variable/inter`, `@fontsource-variable/space-grotesk`, `@fontsource-variable/jetbrains-mono` | OFL-1.1 | 5.3.0 | Self-hosted variable fonts (no CDN) | **Selected**. |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | MIT | 129,932 stars | Component source, Tailwind | **Selected**: the Skeleton pattern only. |
| [tsparticles/tsparticles](https://github.com/tsparticles/tsparticles) 4.6.0 | MIT | 9,149 stars, pushed 2026-12-04 | Particle engine; engine 1.26 MB and slim bundle 974 kB unpacked | **Not used** (weight). A small canvas network field is written for this app. |
| [vasturiano/react-force-graph](https://github.com/vasturiano/react-force-graph) | MIT | 3,387 stars | Force-directed graphs | Reviewed; not used. |
| [prowler-cloud/prowler](https://github.com/prowler-cloud/prowler) (Apache-2.0), [DependencyTrack/dependency-track](https://github.com/DependencyTrack/dependency-track) (Apache-2.0), [opensearch-project/OpenSearch-Dashboards](https://github.com/opensearch-project/OpenSearch-Dashboards) (Apache-2.0), [DefectDojo/django-DefectDojo](https://github.com/DefectDojo/django-DefectDojo) (BSD-3-Clause) | — | — | Security platforms and dashboards | **Design reference only** (severity and status conventions). No code. Wazuh (GPL-2.0), Grafana (AGPL-3.0) and Graylog (SSPL) were excluded by licence. |

## 2. Components selected

| Component / effect | Repository | Intended use | Licence | Compatibility |
|---|---|---|---|---|
| Aurora backdrop | TheNaubit/react-aurora-background (npm) | Ambient background behind the whole app | MIT | React 18/19, one small dependency, CSS fallback, reduced-motion still frame, lazy-loaded |
| Glass surface recipe | glinui (`card.tsx`, `surface.ts`, `theme.css`) | Cards, panels, sidebar, dialogs | MIT | Tailwind utilities rewritten as CSS variables; `prefers-reduced-transparency` fallback kept |
| Cursor spotlight card | glinui `spotlight-card.tsx` | Hover depth on cards | MIT | CSS variables + mask-composite; the motion-engine dependency removed |
| Aurora blob fallback / motion-reduce pattern | glinui `aurora-background.tsx`, `gradient-mesh.tsx` | Static fallback and reduced-motion rules | MIT | Plain CSS |
| Count-up accessibility pattern | glinui `count-up.tsx` | Counters readable by assistive tech | MIT | Final value exposed, animated digits hidden |
| Border beam | Magic UI `border-beam.tsx` | Scan in progress, quick scan card | MIT | `motion` + CSS `offset-path` |
| Number ticker | Magic UI `number-ticker.tsx` + motion-primitives `animated-number.tsx` | Animated counters | MIT | `motion` hooks; combined with the count-up accessibility pattern |
| Blur fade | Magic UI `blur-fade.tsx` | Page and section entrances | MIT | `motion` |
| Stagger group | motion-primitives `animated-group.tsx` | List entrances | MIT | `motion` variants |
| Ripple | Magic UI `ripple.tsx` | Scan progress animation | MIT | CSS keyframes |
| Skeleton | shadcn/ui `skeleton.tsx` | Loading placeholders | MIT | CSS |
| Shell and card layout | shadcndashboard | Sidebar, header, stat cards, chart cards | MIT | Structure only, restyled |
| Severity donut, risk gauge, score bars, activity bars | d3-shape (ISC) + Motion (MIT) | Dashboard visualisations | ISC / MIT | SVG, no canvas, real API data |
| Icons | lucide-react | Navigation, actions, status | ISC | Tree-shaken |
| Typography | Fontsource: Inter, Space Grotesk, JetBrains Mono | UI, display, technical values | OFL-1.1 | Self-hosted woff2 |
| Network field | Written for this app (informed by the tsparticles links preset and Magic UI Particles) | Faint node / link overlay | — | Canvas 2D, capped count, pauses off-screen, off for reduced motion |
| Cursor light | Written for this app (informed by glinui SpotlightCard) | Ambient cursor-following light | — | CSS variable + `requestAnimationFrame` |

## 3. Licence and attribution

- MIT and ISC require the copyright notice and permission notice to travel with
  copies of the software. Each adapted file carries a header with its source and
  licence; the full texts are in `frontend/THIRD_PARTY_NOTICES.md`.
- OFL-1.1 fonts are redistributed unmodified inside the build.
- Nothing under GPL, AGPL, SSPL, Commons Clause or without a licence is used.

## 4. Dependencies added

| Package | Version | Licence | Purpose |
|---|---|---|---|
| `motion` | 14.14.0 | MIT | Transitions, entrances, counters, border beam |
| `lucide-react` | 1.87.0 | ISC | Icons |
| `d3-shape` | 3.2.1 | ISC | Chart arcs and paths |
| `@nauverse/react-aurora-background` | 2.0.1 | MIT | Aurora backdrop |
| `@fontsource-variable/inter` | 5.3.0 | OFL-1.1 | UI typeface |
| `@fontsource-variable/space-grotesk` | 5.3.0 | OFL-1.1 | Display typeface |
| `@fontsource-variable/jetbrains-mono` | 5.3.0 | OFL-1.1 | Technical values |
| `@types/d3-shape` | 3.2.0 | MIT | Types (development) |
