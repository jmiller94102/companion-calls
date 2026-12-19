---
name: orchestrate-forks
description: Use when orchestrating parallel forks or sub-agents on the dashboard redesign (or any work split across sessions in this repo): board visibility, decision routing, file ownership, briefs, demo servers and real-call safety.
---

# Orchestrating forks

The orchestrator session is the single window JM watches. Every fork follows these rules; the
orchestrator enforces them and relays answers back.

## 1. Board first — no invisible work

The build board (http://127.0.0.1:8765/companion/board/) reads `<worktree>/docs/progress/<session>.json`.
Run `progress.py` from the worktree the work lives in (e.g. `companion-dash` for C-dash):

    python3 scripts/progress.py now "headline of what the session is doing"
    python3 scripts/progress.py now --job <name> "what is running right now"   # only while it runs
    python3 scripts/progress.py beat "what just landed"                        # heartbeat + news line
    python3 scripts/progress.py now --done <name>                              # when the job ends
    python3 scripts/progress.py init                                           # after editing docs/MILESTONES.md

- `--job` is only for work actually in flight. Finished news goes in `beat "..."`; mark the job
  `--done` at once. A stale or finished job on the board is a bug.
- The kanban draws cards **only** from milestones in `docs/MILESTONES.md` (headings `### C12 · title`
  with a `Check:` line). Work not in that file has no card — add a milestone (or a draft for
  0-integrator) so in-flight work shows in In Progress via `progress.py start <ID> "activity"`.
- Never write a check, lock, mutant or review result that did not really happen.
- At every fork start, phase change and finish: update the board.

## 2. Decisions come to the orchestrator

- A fork with a question for JM does not wait in its own window. It messages the orchestrator
  session id (its `parent` for direct forks) with: the question in one line, 2–4 realistic
  options, its recommendation in one sentence, and what is blocked.
- The orchestrator presents the question to JM **as an input card, never as prose**: call
  `AskUserQuestion` (the "Needs your input" dialog) the moment the question arrives — 1–4
  questions, 2–4 concrete options each, the recommended option first with "(Recommended)" and
  the reason in its description, and a question text that stands alone because JM may only
  see the dialog. For a single decision at the end of a turn, `wrap_up` with `ask` + reply
  `actions` draws the box instead. Never end a reply with a question mark in prose
  ("Should X be Y?"); if it is worth asking, make it a card. Never self-answer a question a
  fork says is for JM — even "your call" on a procedural point is a card, or say plainly it is
  a process rule with no choice and tell the fork so. Then relay the answer back.
- The orchestrator tells every new fork this rule in its brief, and tells existing forks once.

## 3. One worktree, many editors — and parallel paths

- **Parallelise everything that has no dependency.** When two pieces of work do not need each
  other's result and do not touch the same files (e.g. two independent fixes on different
  pages, docs vs code, a check on one port vs a build on another), start them at the same
  time as separate forks or sub-agents — do not queue them one after another. Sequence only
  when one needs the other's output or they edit the same file.
- Before launching, write the dependency list and file ownership; give each parallel fork
  its own files and a distinct job name on the board; verify after the parallel pieces land.
- Several forks share one folder and one fake DB. Before launching a second fork on the same
  worktree, assign file and DB ownership (who owns which components, CSS, tests, pages).
- Only one builder at a time on shared files (`theme.variantD.css`, `lib/types.ts`,
  `portfolio.py`, `api_v2.py`, `ResidentPage.tsx`). Others hold `npm run build` until the
  shared-file editor finishes, then build and screenshot.
- Two forks proposing edits to the same file must talk to each other directly
  (`mcp__ccd_session_mgmt__send_message` with the session id) and confirm before editing.
- When another session resets the shared fake DB mid-run, verify on a scratch DB
  (`DATA_MODE=fake FAKE_DB=companion_fake_pN PORT=80NN`) and drop it afterwards.

## 4. Briefs carry current state

- A fork's context is cut at fork time. Before briefing, check what other forks changed since:
  list what is already fixed, which files are taken, and what remains.
- Reconcile duplicate fixes before acting (a fork's option list may name already-fixed defects).

## 5. Demo servers and real calls

Keep the port table current (also in `redesign/CONSOLIDATED-STATUS.md`):

| Port | Mode | DB | Shows |
|---|---|---|---|
| 8013 | fake | `companion_fake_c` | full 100-resident Today view; Call again on Howard maps to the live twin and launches the real call |
| 8012 | live | `companion` | live Today (light `live_today`), 4 households |

- Start: `PORT=8013 .venv/bin/python -m dashboard.app` (fake is the default mode) and
  `PORT=8012 DATA_MODE=live .venv/bin/python -m dashboard.app`.
- **Never place a real call from a script or headless test.** Only a human presses Call again in
  a browser and allows the mic. In Playwright never click Call again on Howard (fake or live) —
  mock `/api/v2/demo/call` instead. A curl POST spawns the child and dies "failed" with no page.
- After any `seed.py --reset` in the demo DB re-run the overlay chain:
  `scripts/seed_story.py`, `scripts/seed_cohort.py`, `scripts/seed_history.py` (f101 + overlay).
- Stop only servers you started, by pid; a server another session restarted is theirs.

## 6. Commits and handoff

- Work stays uncommitted for 0-integrator unless JM says otherwise; tracks do not commit
  main-owned files (`CONTRACT.md`, `db/`, `docs/`, `.claude/`) — list any such edit in
  `redesign/HANDOFF-to-0-integrator.md` for 0-integrator to take or replace.
- Locked tests are never edited without a TEST-CHANGE note for 0-integrator.

## 7. Tool calls

Compose every tool call's arguments fully before sending (a placeholder caption or a repeated
body is a bug). When a send lands wrong, stop and fix it rather than retrying the same body.
