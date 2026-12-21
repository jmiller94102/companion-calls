# Workflow detail

The long form of rules CLAUDE.md states in short lines. CLAUDE.md is the rule; read a section here only
when you need the how or why.

## Merging (0-integrator only)
- In ~/python-projects/voice-companion/companion, every evening and optionally at lunch.
- Order: contract and decisions log first, then B, then A, then C.
- The verify gate is change-scoped (DECISIONS 2026-12-19). Tier 1 runs on every commit and
  every merge: scripts/hook-gate.sh runs the base gate (both audits, sentinel/key rules,
  tests/infra, tests/contract, root tests), then scripts/verify_gate.py runs the area tests
  for the changed paths (make verify-voice | verify-sim | verify-dash | verify-contract |
  verify-board; dashboard/web pages and test files run only the vitest files mapped to them
  in scripts/verify_gate.py (WEB_PAGE_TESTS) plus tsc and the build, while shared web files
  (lib/, theme, App, shared components, config, an unmapped page) and merges run verify-dash
  and the whole vitest suite). Shared or
  risky files (db/contract.py, db/schema.sql, db/seed/**, any conftest.py other than
  tests/conftest.py or a root conftest.py, pytest.ini,
  Makefile, requirements*, scripts/check_run.py, scripts/progress.py,
  scripts/secrets_scan.py, scripts/hook-gate.sh,
  scripts/install-hooks.sh, scripts/seed*.py, .claude/**, docs/rubrics/**, fixtures/**) or a
  path that maps to no area run the full suite (make verify); scripts/integrity.py,
  scripts/verify_gate.py and tests/conftest.py (or a root conftest.py) add no area target and
  run the base gate (which runs the integrity, sentinel and gate tests, the root tests,
  tests/infra and tests/contract) plus the area tests for any other changed path (JM
  2026-12-20); docs-only changes run the base gate alone. `make verify-gate` runs the same Tier 1 gate by hand (--auto: merge, else
  staged, else the branch against main, else HEAD~1). Show a gate run on the board with
  progress.py now --job verify-gate "..." / now --done verify-gate.
- Tier 2: full make verify runs at milestone close (progress.py check 04, evening merge,
  before locking a milestone), the final handoff and nightly. Stop at the first failure.
- Merge with git merge --no-ff: the pre-merge-commit hook runs scripts/hook-gate.sh --merge
  (Tier 1 for the merged paths). Full make verify before and after a merge that touches
  shared/risky files or when Tier 1 says full.
- Afterwards every track merges main (the orchestrator loop does it): git merge main --no-ff --no-edit
  (its pre-merge hook runs Tier 1 for the merged paths).

## Work milestone by milestone
- Phase 0 (infrastructure, plan 11.0.1) is green before any feature milestone starts:
  make verify-phase0 passes on main. If it fails on main, tracks stop merging main until fixed.
- Take the next milestone for your session in docs/MILESTONES.md (A1, A2, ...). IDs are your
  session's letter plus digits; 0-integrator's are digits only (00 to 13).
- Write its automated check first (skill: write-check), then lock it: progress.py lock <ID>.
  The lock proves the check fails before the code exists, lints the command and hashes the tests.
- Then write the code and run progress.py check <ID>. The check must pass, then its mutant
  (tests/<area>/mutants/<ID>.sh) must turn it red.
- Then the milestone-reviewer subagent reviews it (skill: milestone-review). Record only the
  verdict it gave: progress.py review <ID> pass|fail "notes".
- Never mark a milestone done, and never start the next, until check, mutant and review pass.
  A person looking at it is not a check.
- Commit small and often, never once per phase. Each finished milestone gets its own commit
  ("A: A2 transcript saved, check, mutant and review pass"), and so does each finished piece of
  work inside one, such as a fix or a new guard.
- Commit only when the key-leak check (scripts/secrets_scan.py) finds nothing and Tier 1
  (scripts/hook-gate.sh, the pre-commit hook) passes; full make verify (Tier 2) runs at
  milestone close, the final handoff and nightly, and before a commit that touches
  shared/risky files (Tier 1 runs it for you when it says full). Never skip a hook.
- Never push.
- Log any decision with a ripple effect (see Decisions log).

## Orchestrator, progress and the build board
- Track sessions follow docs/ORCHESTRATOR.md: hand each milestone to the milestone-runner
  subagent (fresh context), then trust only what scripts/progress.py recorded.
- Keep the board's "Working on now" line true: progress.py now "plain words" at each step,
  now --job NAME "what" when a background job starts, now --done NAME when it ends, and
  now --clear when nothing is running. A Tier 1 gate run shows as the job verify-gate
  (progress.py now --job verify-gate "make verify-gate: <what changed>").
- progress.py runs the check itself: start <ID> at the start, check <ID> as the formal gate,
  beat "<step>" when you change step. Three failed checks block the milestone: stop and say why.
- Update docs/progress/<session>.md at the end of every milestone (template in docs/progress/).
- Keep context small: subagents for noisy work (long logs, big files, library docs).
  If you compact by hand, do it between milestones and say what to keep.
- Never edit another session's progress files, and never fake a heartbeat or a check result.
- Before running unattended, write a "Finish when:" line in docs/progress/<session>.md: a
  command that exits 0 only when the run's work is done, such as the last milestone's check.
- A reviewer problem you think is wrong is never dropped quietly: ask 0-integrator, who logs
  it in docs/DECISIONS.md as DISMISSED <ID> <problem> and why, after JM agrees.

## Checks are locked (docs/HARNESS.md)
- Never edit, skip, delete or weaken a locked test, fixture, threshold or check command.
  The hook refuses it, and the hashes in docs/locks/ catch it on every check and on main.
- A failing check means the code is wrong. Fix the code (skill: fix-failing-check).
- If a test itself is wrong, stop and ask 0-integrator for a TEST-CHANGE entry in
  docs/DECISIONS.md. Only main unlocks a test.
- A check passes only when it is definitive. pytest must show N passed, with N at least the
  locked count, and 0 skipped, xfailed, xpassed, deselected or errors. Any other check prints
  CHECK-RESULT: assertions=N failed=0. No assertions, or no tests run, is a fail.
- Seed anything random (SEED=1234, PYTHONHASHSEED=0). A model-judged check uses a fixed
  threshold, a fixed rubric, and known-good and known-bad cases.
- Every failed check, caught cheat, surviving mutant or failed review adds an entry to
  docs/progress/<session>.lessons.md. Fill in root cause, rule and how it is enforced before
  the next check (skill: capture-lesson). 0-integrator copies lasting rules into docs/LESSONS.md.

## Commands
    make verify-gate                               # Tier 1: change-scoped gate (base gate + area tests for changed paths); same as the commit and merge hooks
    make verify                                    # Tier 2: full offline suite; milestone close, final handoff, nightly
    make verify-phase0                             # Phase 0 gate (plan 11.0.1); main, before the tracks start
    python scripts/split_speakers.py               # milestone 13: split JM's two-voice recording by speaker
    make verify-contract | verify-voice | verify-sim | verify-dash | verify-board
    make verify-slow | verify-live                 # long runs, hosted services; main, each evening
    python scripts/seed.py --reset --shift-to-today  # fake week into this session's FAKE_DB
    python -m voice.run --resident <id>            # live call (A-voice)
    python -m sim.run --resident <id> --days 60 --missions on   # simulation (B-sim)
    python -m dashboard.app                        # dashboard on localhost:8000 (C-dash)
    scripts/demo.sh                                # demo; refuses unless DATA_MODE=live
    python3 scripts/progress.py next|start|beat|lock|check|review|block|decision|show
    python3 scripts/progress.py accept <ID> "why"  # only when JM says so: done, shown as accepted, not reviewed
    python3 scripts/integrity.py audit [--against main]|mutate <ID>|pack <ID>   # hashes; prove a check can fail; review pack
    make audit | audit-main | prove-red            # tamper checks (in make verify); all mutants red, each evening
    make verify-journeys                           # J1 to J5 on a fresh app, main, each evening
    python3 scripts/doctor.py --expect-sha $(git rev-parse HEAD)   # is the running app fresh?
    scripts/board.sh                               # build board on 127.0.0.1:8765/companion/board/
Module names are planned; 0-integrator updates this list if they change.

## Reference docs (read only when needed)
- docs/plan.md: architecture, day-by-day, git steps, demo fallback. When unsure of scope.
- docs/KIT.md: orchestrator, progress files, hooks, permissions, board. When the loop or board misbehaves.
- docs/HARNESS.md: locked checks, mutants, review, lessons, skills. When a check, lock or review blocks you.
  Its User journeys section has the verify skill, doctor.py and the feature file template.
- docs/architecture-future.md: later features (matchmaker interview, archetypes found later, matching
  residents). Out of scope for the hackathon: build none of it. Read it before changing the
  resident profile, the companion config, load_context's shape or engagement logging.
- CONTRACT.md: tables, enums, events, data mode, seed. Before touching data.
- docs/speech-research.md: speech metrics, baselines, flag rules. B-sim for metrics,
  C-dash for trend views.
- docs/family-update.md: note sections, prompt, guardrails, normal/quiet/hold.
  C-dash for the family job.
- docs/operations.md: judge rubric, ten guardrails, alert levels, operator dashboard.
  B-sim for the judge, A-voice for the live crisis check, C-dash for panels.
