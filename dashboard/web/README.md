# companion-dash redesigned frontend (`/app/`)

React 19 + TypeScript + Vite + Tailwind v4 + shadcn-style components on Base UI + Recharts.
Read-only screens over `/api/v2` (see `redesign/02-api-contract.md`). The build output in
`dashboard/v2_static/` is served by FastAPI at `/app/` (`dashboard/app.py: add_v2_routes`); the
original dashboard stays at `/`.

## Run

```bash
cd companion-dash
.venv/bin/python scripts/seed.py --reset        # plain fake week
.venv/bin/python scripts/seed_story.py          # 60-day story overlay (fake only)
.venv/bin/python scripts/seed_cohort.py         # 100-resident cohort overlay (fake only)
DATA_MODE=fake PORT=8012 .venv/bin/python -m dashboard.app
# open http://127.0.0.1:8012/app/
```

Dev server (proxies `/api` to `127.0.0.1:8012`):

```bash
cd dashboard/web
npm install
npm run dev        # http://localhost:5173/app/
npm run build      # typecheck + build to dashboard/v2_static
npm test           # vitest (component/render tests)
```

## Areas

| Route | Area | Serves |
| --- | --- | --- |
| `/` | Story | Landing: hero minutes, proof row, 60-day story card, collapsed detail |
| `/everyone`, `/everyone/:id` | Everyone | 100-resident All Residents view for the executive director (contract §6) |
| `/residents`, `/residents/:id` | Residents | The four story residents; deltas first, 14-day rhythm, collapsed transcript |
| `/alerts`, `/flags/:id` | Alerts & flags | Alerts, clinician flags, flag evidence (trust screen) |
| `/analytics` | Analytics | Latency, judge distribution, guardrails, agreement, timing, deferred cost |
| `/sim` | Sim & dev | Overlay status + links to the existing sim/lab pages |

The guided demo is URL-addressable as `?demo=1..5` on any screen (the nav "Guided demo" button
starts at step 1). Motion is limited to the Story landing (hero count-up, story-card reveal) and
guided-demo transitions; `prefers-reduced-motion` turns it off.

Fonts (Bricolage Grotesque, Inter) are self-hosted woff2 files in `src/assets/fonts/`.
