---
name: verify
description: Use before calling a change done when it touches anything a person sees or does (a call, a dashboard page, a family note, an alert), and for the evening sweep on main. Matches the check to the change, proves the app is fresh, runs every path and keeps the evidence.
---
A milestone check proves a part works. This proves a person can use it.
A green build or green unit tests alone never count as verified.

1. Map the change. List the changed files (git diff --name-only main...HEAD) and open only
   the docs/features/J*.md files whose Code: line covers them. If none match and a person
   would notice the change, tell 0-integrator a journey path is missing.
2. Match the proof to the kind of change:
   - page or flow: walk the flow through every path in the feature file
   - page or layout (anything with CSS): run
     `.venv/bin/python scripts/check_dashboard_ui.py --base <url>/app --out logs/evidence/<name>`
     and READ the saved PNGs at 1280 and 1570 px yourself. jsdom/vitest tests are green on a
     mashed layout (2026-12-18: squeezed columns and a dropped card passed 119 frontend tests);
     a page is not verified until a real-browser screenshot has been looked at
   - stored data: write it, reload, and read it back from the database
   - bug fix: re-run the exact reproduction first and see it fail, then see it pass
   - speed: record before and after numbers from the same command (A3's replay)
   - prompt or model change: the locked known-good and known-bad cases, 3 runs
3. Fresh app. Run make serve-restart, then python3 scripts/doctor.py --expect-sha
   $(git rev-parse HEAD). It must exit 0. Never verify against an app started before
   your last edit.
4. Run the journey: pytest tests/journeys/<file> -q. Every path runs: success, empty,
   error, reload, and cancel where the feature has one.
5. Evidence. Each path writes logs/evidence/<J>/<time>-<path>/evidence.json. Read it;
   a check with ok false or a missing file is a failure, not a note. Name the evidence
   folders in your result.
6. If the behaviour changed on purpose, update the feature file in the same commit.
   If a journey fails, fix the code. Never edit a feature file or a journey test to
   match broken behaviour; a journey test is locked like any check.

In a track worktree, a journey that needs another track's code can't run yet. Say so and
leave it for main after the merge. Never stub the other track to make it pass.
