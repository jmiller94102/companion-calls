# Companion calls

An AI voice companion that calls an older adult every day for a 5 to 10 minute chat,
remembers them over weeks, and notices gentle changes for a clinician to review.
4-day hackathon. Research prototype, not a medical device.

## Read first, every session
CONTRACT.md wins over every other doc. Read by section, never a long doc whole.
- Track sessions: docs/ORCHESTRATOR.md, then only what its "What to read" list names for you.
- 0-integrator: docs/progress/0-integrator.md, docs/DECISIONS.md, docs/LESSONS.md.
- docs/DECISIONS.md: Read at start and after every merge of main.

## Stack
- Python 3.11; Pipecat voice loop; LiteLLM to Groq and Ollama; Kokoro voice; Postgres 17 + pgvector
- Deepgram speech-to-text with filler_words=true and word timestamps
- Brain and director: Groq openai/gpt-oss-20b. Judge: Groq qwen/qwen3.8-27b, always another family
- Simulation and bulk tests: local Ollama (llama3.1:8b, nomic-embed-text)
- Every dependency pinned with a hash in requirements.lock; install only from it
- Dashboard: a simple web page reading Postgres; Playwright smoke tests

## Sessions, folders, branches
| Session      | Folder (under ~/python-projects/voice-companion) | Branch | Edits only | Prefix |
|--------------|----------------|---------------|------------------------------------------------|----|
| 0-integrator | companion       | main          | db/, CONTRACT.md, CLAUDE.md, AGENTS.md, docs/, scripts/, board/, .claude/, Makefile, merges | 0: |
| A-voice      | companion-voice | track-a-voice | voice/, tests/voice/                           | A: |
| B-sim        | companion-sim   | track-b-sim   | sim/, scoring/, tests/sim/, tests/scoring/     | B: |
| C-dash       | companion-dash  | track-c-dash  | dashboard/, tests/dash/                        | C: |

- Stay in your folder and on your branch. Never switch branches. Never merge into main.
- Also write your own docs/progress/<session>.md; its .json only via scripts/progress.py.
- Only 0-integrator merges: --no-ff, make verify before and after, contract first, then B, A, C;
  stop at the first failure. Tracks then `git merge main --no-ff --no-edit && make verify`.
  (docs/WORKFLOW.md "Merging")

## Milestones (docs/WORKFLOW.md "Work milestone by milestone")
- Phase 0 green first (make verify-phase0 on main). If it fails there, tracks stop merging main.
- Take your next one in docs/MILESTONES.md. Write its check first (skill write-check), then
  progress.py lock <ID>. Then code, progress.py check <ID>, and its mutant must turn it red.
- Then the milestone-reviewer subagent; record only the verdict it gave (progress.py review).
- Never mark done or start the next until check, mutant and review pass. A person looking is not a check.
- Keep the board's line true: progress.py now "...", now --job/--done, now --clear.
- progress.py start <ID>, beat "<step>"; three failed checks block: stop and say why.
- Update your progress .md after every milestone. Subagents for noisy work.
- Never edit another session's progress files or fake a heartbeat or check result.
- Before running unattended, write a "Finish when:" command in your progress .md.
- A reviewer finding you think is wrong: ask 0-integrator (DISMISSED entry, after JM agrees).
- End every final message, subagents too, with "Done, nothing waiting on you" or "Stopped, needs you
  for: <reason>" as the last line (docs/ORCHESTRATOR.md "Status line").

## Commits
- Commit small and often, never once per phase. One per finished milestone, one per fix or guard.
- The verify gate is change-scoped (DECISIONS 2026-12-19). Tier 1 runs on every commit
  (pre-commit hook) and every merge into main (pre-merge hook), and by hand with
  make verify-gate: scripts/hook-gate.sh runs the base gate (both audits, the sentinel/key
  rules and the rest of tests/infra, tests/contract, the root tests), then
  scripts/verify_gate.py runs the area tests for the changed paths (make verify-voice |
  verify-sim | verify-dash | verify-contract | verify-board; dashboard/web pages and test
  files run only their mapped vitest files plus tsc and the build, while shared web files
  (lib/, theme, App, shared components, config) and merges run verify-dash and the whole
  vitest suite). Shared or risky files (db/contract.py, db/schema.sql,
  tests/conftest.py, Makefile, scripts/integrity.py, .claude/ ...) or a path that maps to no
  area run the full suite (make verify). Docs-only changes run the base gate alone. The
  pre-commit hook runs scripts/secrets_scan.py first; never skip a hook. The audit and the
  scan run on every commit, always.
- Tier 2, full make verify: at milestone close (progress.py check 04, evening merge, before
  locking a milestone), the final handoff, and nightly. Run it before merging a branch that
  touches shared/risky files or when Tier 1 says full.
- Re-run scripts/install-hooks.sh after changing the hooks.
- Before asking 0-integrator to merge your branch, run scripts/premerge.sh on it (after
  git merge main): a ~1 minute gate with the audit, sentinel, contract and data-mode checks
  that otherwise fail the merge hook on main.
- Before make verify, git merge main or scripts/seed.py --reset, run scripts/wait-quiet.sh:
  it waits for other sessions' runs. A `pgrep -f` wait loop matches its own command line and
  never exits.
- After merging a branch that changes a locked file: unlock before the merge, then re-lock
  (integrity.py relock, or the next lock) and commit the lock file at once; committed main's
  lock must never be left stale, or every track's git merge main fails make audit.
- Never push.

## Skills (.claude/skills/)
write-check, fix-failing-check, capture-lesson, milestone-review, verify, promise-audit, ux-review
(promise-audit: before write-check, before any bug fix or refactor, and at each phase end;
ux-review: before changing a dashboard screen's layout, navigation, colour or charts).

## Checks are locked (docs/HARNESS.md "The check standard and the audit")
- Never edit, skip, delete or weaken a locked test, fixture, threshold or check command.
- A failing check means the code is wrong (skill fix-failing-check).
- A wrong test: stop and ask 0-integrator for a TEST-CHANGE in docs/DECISIONS.md. Only main unlocks.
- Pass means N passed, N at least the locked count, 0 skipped, xfailed, xpassed, deselected or
  errors; other checks print CHECK-RESULT: assertions=N failed=0. No assertions is a fail.
- Seed anything random (SEED=1234, PYTHONHASHSEED=0). Model-judged checks: fixed threshold and
  rubric, known-good and known-bad cases.
- Every failed check, cheat, surviving mutant or failed review: fill its lesson in
  docs/progress/<session>.lessons.md before the next check (skill capture-lesson).

## Done means
Locked check passes, mutant turns it red, reviewer passes it, make verify passes, decisions are
logged. A change a person would notice also needs the verify skill (fresh app per
scripts/doctor.py, evidence folders named). A green build alone is not verified.

## The data contract
- db/schema.sql, db/contract.py, db/seed/, CONTRACT.md change only on main, by 0-integrator.
  Need a change? Stop and say what and why.
- Write only the tables and columns CONTRACT.md gives your session.
- Import enums, event models and insert() from db/contract.py. Never retype enum strings.
- Times are UTC timestamptz. Resolve "yesterday" to a real date when she says it.

## Data mode: fake, sim or live (CONTRACT.md "Data mode: fake, sim or live")
- DATA_MODE in .env. fake uses only this session's FAKE_DB (companion_fake_0, _a, _b, _c);
  sim and live use companion.
- Every entry point calls assert_data_mode() first and logs its one line.
- Fake data looks fake: Test Resident Alpha to Delta, ids fa4e, example.com.
- Validation and demo need live. A call or family email also checks the resident is live.
- The dashboard always shows the mode banner. Never hide it.
- tests/test_data_mode.py must pass. Never skip or weaken it.
- No persona, character or archetype field. Never delete turns or hobby and preference facts.

## Decisions log
- docs/DECISIONS.md on main.
- Anything another session relies on (function, event, column, threshold, file) or that touches
  the contract is logged and merged by 0-integrator first. Until then, don't build on it.
- Entry: date, session, decision, why, what it affects, contract change yes/no.

## Product rules (never break)
- Family emails carry moments, never findings: no scores, flags, trends, health, memory or
  decline words. Every sentence traces to a moment id; quotes match the transcript. Mode is
  normal, quiet or hold from family_update_status; code takes the stricter, a model never picks.
- Clinician flags are a research prototype reporting "changes in conversation". Never a
  diagnosis, never told to the resident, shared only as her consents row allows.
- Numbers come from plain code. Models only summarize them, quoting her words.
- The companion gives no medical, financial or legal advice, never claims to be human, never
  uses guilt or pressure, and encourages real-world contact.
- Crisis, abuse or scam talk triggers the fixed script (988 or 911 guidance) and an urgent
  alert to a person. Only a person closes a safety alert.
- private and sensitive memories never reach the family update.
- Made-up personas only. No real resident's recording or real names in fixtures or git.
  JM's sample (fixtures/golden/raw/sample_call.wav) is a sanitized call JM approved (DECISIONS 2026-12-13).

## Keys, quotas and servers
- Keys live in .env, never committed. Separate configs for LIVE, TEST and SIM.
- Pass a key's name, never its value, into any function, log, error message, URL or subagent
  prompt. The function reads the value from the environment where it uses it.
- No key is ever printed, logged, committed or served. A new file that uses a key needs a check
  that tests/infra/test_secrets_sentinel.py runs.
- Track folders get TEST and SIM keys only (.env.tracks). LIVE keys stay in main's .env.
- Simulation and bulk tests use local Ollama, never the Groq live key.
- Spend Deepgram credit only on golden audio tests and live calls.
- Every server listens on 127.0.0.1 only. The board server keeps refusing dotfiles.

## Commands (all of them: docs/WORKFLOW.md "Commands")
    make verify-gate                   # Tier 1: the change-scoped gate (same as the commit and merge hooks)
    make verify                        # Tier 2: the full suite (milestone close, final handoff, nightly)
    make verify-voice | verify-sim | verify-dash | verify-contract | verify-board
    python scripts/seed.py --reset --shift-to-today   # fake week into your FAKE_DB
    python3 scripts/progress.py next|start|beat|now|lock|check|review|block|decision|show
    python3 scripts/integrity.py audit|mutate <ID>|pack <ID>
    scripts/wait-quiet.sh [seconds]    # wait until no other session's verify, test, mutant, seed or merge runs
    scripts/premerge.sh                # tracks: fast main-side gate before asking for a merge
    scripts/merge-queue.sh b1 [b2...]  # 0-integrator: unattended ordered merges, stops on first failure

## Reference docs (read one section, only when needed)
docs/plan.md scope · docs/KIT.md loop and board · docs/HARNESS.md checks and journeys ·
docs/speech-research.md metrics · docs/family-update.md family note · docs/operations.md judge and
alerts · docs/architecture-future.md out of scope: build none of it, but read it before changing
the resident profile, companion config, load_context's shape or engagement logging.
