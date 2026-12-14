# Companion calls

An AI voice companion that calls an older adult every day for a 5 to 10 minute chat,
remembers them over weeks, and notices gentle changes for a clinician to review.
4-day hackathon. Research prototype, not a medical device.

## Read first, every session
1. CONTRACT.md: tables, enums, events, data mode, seed. It wins over every other doc.
2. docs/MILESTONES.md: your session's milestones and the check that proves each one.
3. docs/DECISIONS.md: decisions other sessions made. Read at start and after every merge of main.
4. docs/progress/<your session>.md: where you left off. Track sessions: docs/ORCHESTRATOR.md.
5. docs/LESSONS.md: mistakes already made and the rule that now stops each one.
Read the reference docs at the bottom only when your task needs them.

## Stack
- Python 3.11; Pipecat for the live voice loop; LiteLLM as one interface to Groq and Ollama
- Deepgram speech-to-text with filler_words=true and word timestamps
- Groq openai/gpt-oss-20b (free plan) for the brain and director; the judge is Groq qwen/qwen3.8-27b (free plan), always a different family from the companion's
- Ollama on this Mac for simulation and bulk tests (llama3.1:8b, nomic-embed-text)
- Kokoro local voice; Postgres 17 with pgvector
- Every dependency pinned with a hash in requirements.lock (uv pip compile); install only from it
- Dashboard: a simple web page reading Postgres; Playwright smoke tests

## Sessions, folders, branches
| Session      | Folder                      | Branch        | Edits only                                          | Prefix |
|--------------|-----------------------------|---------------|-----------------------------------------------------|--------|
| 0-integrator | ~/python-projects/voice-companion/companion       | main          | db/, CONTRACT.md, CLAUDE.md, AGENTS.md, docs/, scripts/, board/, .claude/, Makefile, merges | 0: |
| A-voice      | ~/python-projects/voice-companion/companion-voice | track-a-voice | voice/, tests/voice/                                | A:     |
| B-sim        | ~/python-projects/voice-companion/companion-sim   | track-b-sim   | sim/, scoring/, tests/sim/, tests/scoring/          | B:     |
| C-dash       | ~/python-projects/voice-companion/companion-dash  | track-c-dash  | dashboard/, tests/dash/                             | C:     |

Stay in your folder and on your branch. Never switch branches. Never merge into main.
Every session also writes its own docs/progress/<session>.md, and its .json via scripts/progress.py only.

## Merging (0-integrator only)
- In ~/python-projects/voice-companion/companion, every evening and optionally at lunch.
- Order: contract and decisions log first, then B, then A, then C.
- make verify must pass before and after each merge. Stop at the first failure.
- Merge with git merge --no-ff so the pre-merge-commit hook runs make verify.
- Afterwards every track merges main (the orchestrator loop does it): git merge main --no-ff --no-edit && make verify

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
- Commit only when make verify passes and the key-leak check (scripts/secrets_scan.py) finds
  nothing. The pre-commit hook runs it (scripts/install-hooks.sh); never skip it.
- Never push.
- Log any decision with a ripple effect (see Decisions log).

## Orchestrator, progress and the build board
- Track sessions follow docs/ORCHESTRATOR.md: hand each milestone to the milestone-runner
  subagent (fresh context), then trust only what scripts/progress.py recorded.
- Keep the board's "Working on now" line true: progress.py now "plain words" at each step,
  now --job NAME "what" when a background job starts, now --done NAME when it ends, and
  now --clear when nothing is running.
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

## Skills (.claude/skills/)
write-check, fix-failing-check, capture-lesson, milestone-review, verify, and promise-audit:
use it before write-check at the start of each milestone, before any bug fix or refactor, and at
the end of each phase.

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

## Done means
A milestone is done only when its locked check passes definitively, its mutant turns the
check red, the milestone-reviewer passes it, make verify passes (it runs make audit and
make audit-main), and any decision it made is in docs/DECISIONS.md.
A change a person would notice also needs the verify skill: the proof matches the kind of
change, its journey paths pass on an app that scripts/doctor.py proves is fresh, and the
evidence folders are named in the result. A green build alone is not verified.

## The data contract
- db/schema.sql, db/contract.py, db/seed/ and CONTRACT.md change only on main, by
  0-integrator. If you need a change, stop and say what and why.
- Write only the tables and columns CONTRACT.md gives your session.
- Import enums, event models and insert() from db/contract.py. Never retype enum strings.
- Times are UTC timestamptz. Resolve "yesterday" to a real date when she says it.

## Data mode: fake, sim or live
- DATA_MODE=fake|sim|live in .env. fake uses this session's own fake database (FAKE_DB in .env:
  companion_fake_0, _a, _b or _c), never another session's;
  sim and live use companion.
- Every entry point calls assert_data_mode() first and logs one line:
  DATA_MODE=live db=companion rows: fake=0 sim=1240 live=3
- Fake data must look fake: Test Resident Alpha to Delta, ids starting fa4e, example.com.
- Validation and the demo run only with DATA_MODE=live. Placing a call or sending a
  family email also checks the resident is live.
- The dashboard always shows the mode banner. Never hide it.
- tests/test_data_mode.py must pass. Never skip or weaken it.
- No persona, character or archetype field (JM). Never delete turns or hobby and preference
  facts: archetypes are found from them later, not predefined.

## Decisions log
- docs/DECISIONS.md on main. Read it at start and after every merge of main.
- A decision that touches the contract or another session's area (a shared function,
  event, column, threshold or file another session reads) is logged and merged through
  0-integrator before anyone relies on it. Until then, don't build on it.
- Entry: date, session, decision, why, what it affects, contract change yes/no.

## Product rules (never break)
- Family emails carry moments, never findings: no scores, flags, trends, health, memory
  or decline words. Every sentence traces to a moment id; quotes match the transcript.
  Mode is normal, quiet or hold from family_update_status; code takes the stricter one,
  a model never picks it.
- Clinician flags are a research prototype that reports "changes in conversation".
  Never a diagnosis, never told to the resident, shared only as her consents row allows.
- Numbers come from plain code. Models only summarize them, quoting her words.
- The companion gives no medical, financial or legal advice, never claims to be human,
  never uses guilt or pressure, and encourages real-world contact.
- Crisis, abuse or scam talk triggers the fixed script (988 or 911 guidance) and an
  urgent alert to a person. Only a person closes a safety alert.
- private and sensitive memories never reach the family update.
- Made-up personas only. No real resident's recording and no real names in fixtures or git.
  JM's sample (fixtures/golden/raw/sample_call.wav) is acted by both voices.

## Keys and quotas
- Keys live in .env, never committed. Separate configs for LIVE, TEST and SIM.
- Pass a key's name, never its value, into any function, log, error message, URL or subagent
  prompt. The function reads the value from the environment where it uses it.
- No key is ever printed, logged, committed or served. A new file that uses a key needs a check
  that tests/infra/test_secrets_sentinel.py runs.
- Track folders get TEST and SIM keys only (from .env.tracks). LIVE keys stay in main's .env.
- Simulation and bulk tests run on local Ollama. Never point them at the Groq live key.
- Spend Deepgram credit only on golden audio tests and live calls.

## Commands
    make verify                                    # fast offline checks; required before any commit or merge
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
