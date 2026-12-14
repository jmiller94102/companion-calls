# Companion calls: orchestrator, progress files and build board

A small kit that lets each worktree session run its milestones without you at the keyboard, and lets you see on one web page what every session is doing and whether it is stuck. Session 0-integrator commits all of it to main on Day 1, before the worktrees are created, together with CLAUDE.md. It goes with the [development plan](https://claude.ai/artifact/J4gEzdK3oMR3n1xfpVXFmu), the [shared data contract](https://claude.ai/artifact/TfM49xk3Q1YiNswhs7Lo1p) and the [CLAUDE.md doc](https://claude.ai/artifact/GgCgicabfwRkADnRJDhVhb).

This kit now works with the [harness kit for honest checks and lessons](https://claude.ai/artifact/F8GoqaEVC7pnvYEXoA93F4). Every milestone locks its check before any code is written, proves the check can fail with a mutant, and passes a read-only review before it counts as done. The code below is the updated version.

What was tested before this was written: the progress script's own tests pass, the headless loop was run against a stand-in for `claude` (it finished one milestone and stopped on a stuck one), and the board page was loaded against fake status files for all four sessions, where it showed the cards in the right columns, flagged the two stuck ones and showed the fake-data banner. The Playwright version of the board test below could not be run in my workspace because its browser download was blocked, so the first real run is on Day 1 with `make verify-board`.

## How it fits together

- **Milestones** live in `docs/MILESTONES.md` (section 11.2 of the plan). Each one is a `### A2 · Title` heading with a `Check:` line holding one command.
- **The orchestrator** is the main Claude Code session in each worktree. It stays small: it picks the next milestone, hands it to the `milestone-runner` subagent, which starts with a fresh context, then reads the result that the script recorded and commits.
- **`scripts/progress.py`** is the only thing that writes progress state. It runs the milestone's check itself, so a milestone is done only when the check's exit code says so, never on a session's word.
- **Progress state** is `docs/progress/<session>.json` (machine-readable, gitignored, rewritten often). **Progress notes** are `docs/progress/<session>.md` (committed, for the next context and for you).
- **Heartbeat:** a `PostToolUse` hook refreshes the session's heartbeat after every tool call, in subagents too. A quiet heartbeat means nothing is happening.
- **The board** (`board/index.html`) reads the four status files from the four worktree folders every 10 seconds.

## Files 0-integrator commits on Day 1

| File | What it is |
| --- | --- |
| `scripts/progress.py` | Writes progress state, runs checks, decides reviewing, done or blocked |
| `scripts/integrity.py` | Locks each milestone's tests by hash, lints check commands, runs mutants, audits against main |
| `tests/conftest.py`, `pytest.ini` | Strict mode: a skip, xfail or test with no assert fails the run; seeds are fixed |
| `docs/progress/TEMPLATE.md` | Template for each session's progress notes |
| `docs/ORCHESTRATOR.md` | The loop every track session follows |
| `.claude/agents/milestone-runner.md` | The subagent that does one milestone |
| `.claude/agents/milestone-reviewer.md` | The read-only subagent that reviews each milestone after its check passes |
| `.claude/skills/` | Project skills: write-check, fix-failing-check, milestone-review, capture-lesson |
| `.claude/settings.json` | Permission rules and the hooks, including the guard on locked tests |
| `docs/LESSONS.md`, `docs/locks/` | The lessons log, and the locked test hashes for each session |
| `tests/<area>/mutants/` | One script per milestone that breaks the code, so its check must turn red |
| `scripts/run-milestones.sh` | Optional unattended loop, one `claude -p` run per milestone |
| `board/index.html`, `scripts/board.sh` | The build board and the command that serves it |
| `tests/board/test_progress.py`, `tests/board/test_board.py` | The board's own checks, run by `make verify-board` |

Add to `.gitignore`: `docs/progress/*.json` and `logs/`. Add to the Makefile: a `verify-board` target that runs `pytest tests/board -q`, included in `make verify`. Claude Code asks before writing anything under `.claude/`, so 0-integrator creates those two files while you are there to approve.

## Context: keeping each session sharp

- **Fresh context per milestone.** The subagent starts clean each time, and state lives on disk (progress notes, decisions log, status file), so nothing depends on a long conversation.
- **Small orchestrator.** It never reads code or long logs, so its own context grows slowly across a day.
- **Subagents for noisy work.** Exploring code, long test output, library docs: a subagent reads them and returns a short summary.
- **Compaction.** If you compact by hand, do it at a milestone boundary and say what to keep, for example `/compact keep the current milestone, its check command and the last failure`. When Claude Code compacts on its own, the `PreCompact` hook hands it the same instructions plus the current milestone, and the `SessionStart` hook with matcher `compact` puts the progress notes back in afterwards.
- **Lean CLAUDE.md.** It loads into every context, including every subagent's, so it stays short and points to the longer docs.

## Progress notes template

`docs/progress/TEMPLATE.md`. Each session copies it to `docs/progress/<session>.md` on its first milestone and updates it at the end of every milestone.

```markdown
# <session> progress

Current milestone: <id> · <title>
Status: backlog | in progress | verifying | done | blocked
Last check: `<command>` PASS or FAIL (attempt n), <time UTC>
Next step: <one line>
Open questions: <for JM or another session, or "none">
Decisions to log: <one line each, also queued with progress.py decision>
Notes for the next context: <files touched, what was tried, what to avoid>
```

## Status file shape

`docs/progress/A-voice.json`, written only by `scripts/progress.py`:

```json
{
  "session": "A-voice",
  "data_mode": "fake",
  "updated_at": "2026-12-14T17:05:12Z",
  "heartbeat_at": "2026-12-14T17:05:12Z",
  "current": "A2",
  "activity": "Writing tests/voice/test_a2_transcript.py",
  "milestones": [
    {"id": "A1", "title": "Voice loop answers", "check": "pytest tests/voice/test_a1_loop.py",
     "column": "done", "attempts": 1, "blocker": null,
     "last_check": {"cmd": "pytest tests/voice/test_a1_loop.py", "result": "pass", "exit": 0,
                    "at": "2026-12-14T16:40:02Z", "tail": ["3 passed in 4.1s"]}}
  ],
  "pending_decisions": [{"at": "2026-12-14T16:52:00Z", "text": "turns.words must always be set"}]
}
```

Columns: `backlog`, `in_progress`, `verifying`, `reviewing`, `done`, `blocked`. A milestone moves to `reviewing` when its check passes and its mutant turns the check red, and to `done` only when `progress.py review <id> pass` records the reviewer's verdict. When a session writes: at milestone start (`start`), before and after every check (`check` does both), after every tool call (the heartbeat hook), when it changes step (`beat "..."`), and when it stops (`block`).

## scripts/progress.py

```python
#!/usr/bin/env python3
"""Progress state for one session, read by board/index.html.

State lives in docs/progress/<session>.json (gitignored, rewritten often).
Notes live in docs/progress/<session>.md (committed).
The session comes from the git branch, so every worktree finds its own file.

  progress.py init                  # load milestones from docs/MILESTONES.md
  progress.py next                  # print next milestone id; exit 1 if none
  progress.py start A2 "doing X"    # column -> in_progress
  progress.py beat ["doing Y"]      # heartbeat, optional new activity
  progress.py lock A2               # after writing the check: lint, prove it fails, lock it
  progress.py check A2              # run A2's check definitively, then its mutant -> reviewing
  progress.py review A2 pass|fail "notes"   # reviewer's verdict; pass -> done
  progress.py block A2 "reason"     # column -> blocked
  progress.py decision "text"       # queue a decision for 0-integrator to log
  progress.py show                  # print the state
  progress.py brief                 # short summary for hooks (compaction)
"""
import datetime, json, os, re, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import integrity  # noqa: E402

SESSIONS = {"main": "0-integrator", "track-a-voice": "A-voice",
            "track-b-sim": "B-sim", "track-c-dash": "C-dash"}
MAX_ATTEMPTS = 3
COLUMNS = ("backlog", "in_progress", "verifying", "reviewing", "done", "blocked")
MAX_REVIEW_FAILS = 2


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def session():
    if os.environ.get("SESSION"):
        return os.environ["SESSION"]
    branch = subprocess.run(["git", "branch", "--show-current"],
                            capture_output=True, text=True).stdout.strip()
    return SESSIONS.get(branch, branch or "unknown")


def data_mode():
    if os.environ.get("DATA_MODE"):
        return os.environ["DATA_MODE"]
    try:
        for line in open(".env"):
            if line.strip().startswith("DATA_MODE="):
                return line.split("=", 1)[1].strip().strip('"')
    except FileNotFoundError:
        pass
    return "unset"


def path(name):
    return os.path.join("docs", "progress", f"{session()}.{name}")


def load():
    try:
        with open(path("json")) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"session": session(), "milestones": [], "pending_decisions": []}


def save(state):
    state["session"] = session()
    state["data_mode"] = data_mode()
    state["updated_at"] = now()
    state.setdefault("heartbeat_at", state["updated_at"])
    os.makedirs(os.path.dirname(path("json")), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path("json")))
    with os.fdopen(fd, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path("json"))  # atomic, so the board never reads half a file


def find(state, mid):
    for m in state["milestones"]:
        if m["id"] == mid:
            return m
    sys.exit(f"unknown milestone {mid}; run progress.py init")


def parse_milestones(prefix):
    """### A2 · Transcript saved  ... then a line: Check: `command`"""
    text = open(os.path.join("docs", "MILESTONES.md")).read()
    out, cur = [], None
    for line in text.splitlines():
        # 0-integrator's IDs are digits only (00 to 13); a track's are its letter plus digits.
        ids = r"\d+" if prefix == "0" else re.escape(prefix) + r"\d+"
        h = re.match(r"^###\s+(%s)\s*[·:.-]\s*(.+)$" % ids, line)
        if h:
            cur = {"id": h.group(1), "title": h.group(2).strip(), "check": ""}
            out.append(cur)
            continue
        c = re.match(r"^Check:\s*`([^`]+)`", line)
        if c and cur and not cur["check"]:
            cur["check"] = c.group(1)
    return out


def cmd_init(state, args):
    prefix = session()[0]
    known = {m["id"]: m for m in state["milestones"]}
    fresh = []
    for m in parse_milestones(prefix):
        old = known.get(m["id"], {})
        fresh.append({"id": m["id"], "title": m["title"], "check": m["check"],
                      "column": old.get("column", "backlog"),
                      "attempts": old.get("attempts", 0),
                      "last_check": old.get("last_check"),
                      "blocker": old.get("blocker")})
    state["milestones"] = fresh
    save(state)
    print(f"{session()}: {len(fresh)} milestones")


def cmd_next(state, args):
    for m in state["milestones"]:
        if m["column"] == "blocked":
            print(f"blocked at {m['id']}: {m.get('blocker')}", file=sys.stderr)
            sys.exit(2)
        if m["column"] != "done":
            print(m["id"])
            return
    sys.exit(1)


def cmd_start(state, args):
    m = find(state, args[0])
    m["column"] = "in_progress"
    m.setdefault("base", subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                        text=True).stdout.strip())
    state["current"] = m["id"]
    state["activity"] = args[1] if len(args) > 1 else f"Working on {m['title']}"
    state["heartbeat_at"] = now()
    save(state)


def cmd_beat(state, args):
    state["heartbeat_at"] = now()
    if args:
        state["activity"] = args[0][:140]
    save(state)


def lessons_path():
    return path("lessons.md")


def add_lesson(mid, trigger, symptom):
    """Every failed check, caught cheat, surviving mutant or failed review adds an entry."""
    with open(lessons_path(), "a") as f:
        f.write(f"\n## {now()} · {session()} · {mid} · {trigger}\n"
                f"Symptom: {symptom}\nRoot cause: TODO\nRule: TODO\nEnforced by: TODO\n")


def open_lessons():
    try:
        return open(lessons_path()).read().count("Root cause: TODO")
    except FileNotFoundError:
        return 0


def cmd_lock(state, args):
    m = find(state, args[0])
    r = subprocess.run([sys.executable, integrity.__file__, "lock", *args], text=True)
    if r.returncode != 0:
        sys.exit(r.returncode)
    m["locked"] = True
    state["activity"] = f"{m['id']} check written and locked"
    state["heartbeat_at"] = now()
    save(state)


def fail(state, m, trigger, why, block=False):
    m["column"] = "blocked" if block or m["attempts"] >= MAX_ATTEMPTS else "in_progress"
    if m["column"] == "blocked":
        m["blocker"] = f"{trigger}: {why}"
        state["activity"] = f"Stopped: {m['id']} is blocked"
    else:
        state["activity"] = f"{m['id']} {trigger} (attempt {m['attempts']}), fixing"
    add_lesson(m["id"], trigger, why)
    state["heartbeat_at"] = now()
    save(state)
    print(f"{m['id']}: FAIL, {trigger}: {why}")
    sys.exit(1)


def cmd_check(state, args):
    m = find(state, args[0])
    if not m["check"]:
        sys.exit(f"{m['id']} has no Check: line in docs/MILESTONES.md")
    rec = integrity.load_own()["milestones"].get(m["id"])
    if not rec:
        sys.exit(f"{m['id']}: write the check, then run progress.py lock {m['id']} before checking")
    if open_lessons():
        sys.exit(f"Fill in the open entry in {lessons_path()} (root cause, rule, how it is "
                 "enforced) before the next formal check. Skill: capture-lesson.")
    m["column"] = "verifying"
    state["activity"] = f"Running check: {m['check']}"
    state["heartbeat_at"] = now()
    save(state)
    m["attempts"] += 1
    tampered = integrity.verify(quiet=True) + integrity.against("main")
    if tampered:
        m["last_check"] = {"cmd": m["check"], "result": "tampered", "exit": None, "at": now(),
                           "tail": tampered}
        fail(state, m, "locked test changed", "; ".join(tampered), block=True)
    bad_cmd = integrity.lint_check_cmd(m["check"])
    if bad_cmd or m["check"] != rec["check"]:
        fail(state, m, "check command changed or weakened",
             "; ".join(bad_cmd) or "differs from the locked command", block=True)
    r = integrity.run_check(m["check"])
    if r["ok"] and r["passed"] < rec["min_passed"]:
        r["ok"], r["why"] = False, f"{r['passed']} passed but {rec['min_passed']} were locked"
    m["last_check"] = {"cmd": m["check"], "result": "pass" if r["ok"] else "fail",
                       "exit": r["exit"], "passed": r["passed"], "why": r["why"],
                       "at": now(), "tail": r["tail"]}
    print("\n".join(r["tail"]))
    if not r["ok"]:
        first = next((l.strip() for l in r["tail"] if re.search(r"assert|Error|FAILED", l)), "")
        fail(state, m, "check failed", f"{r['why']}; {first}"[:300])
    state["activity"] = f"{m['id']} check passed, proving it can fail"
    save(state)
    mut = integrity.cmd_mutate([m["id"]], quiet=True)
    m["mutant"] = dict(mut, at=now())
    if mut["result"] != "red":
        fail(state, m, f"mutant {mut['result']}", mut["why"], block=True)
    m["column"], m["blocker"] = "reviewing", None
    m.setdefault("review", None)
    state["activity"] = f"{m['id']} passed and its mutant went red; waiting for review"
    state["heartbeat_at"] = now()
    save(state)
    print(f"{m['id']}: PASS ({r['passed']} passed, mutant red). Next: milestone review.")


def cmd_review(state, args):
    m = find(state, args[0])
    verdict, notes = args[1].lower(), " ".join(args[2:])[:400]
    if verdict not in ("pass", "fail"):
        sys.exit("review verdict is pass or fail")
    if m["column"] != "reviewing":
        sys.exit(f"{m['id']} is {m['column']}, not reviewing; run progress.py check first")
    m.setdefault("review_fails", 0)
    m["review"] = {"result": verdict, "notes": notes, "at": now()}
    if verdict == "pass":
        tampered = integrity.verify(quiet=True)
        if tampered:
            fail(state, m, "locked test changed", "; ".join(tampered), block=True)
        m["column"] = "done"
        state["activity"] = f"{m['id']} passed its check, mutant and review"
        save(state)
        print(f"{m['id']}: DONE")
        return
    m["review_fails"] += 1
    fail(state, m, "review failed", notes or "no reason given",
         block=m["review_fails"] >= MAX_REVIEW_FAILS)


def cmd_block(state, args):
    m = find(state, args[0])
    m["column"], m["blocker"] = "blocked", " ".join(args[1:]) or "blocked"
    state["activity"] = f"Stopped: {m['id']} is blocked"
    state["heartbeat_at"] = now()
    save(state)


def cmd_decision(state, args):
    state.setdefault("pending_decisions", []).append({"at": now(), "text": " ".join(args)})
    save(state)


def cmd_show(state, args):
    print(json.dumps(state, indent=2))


def cmd_brief(state, args):
    print("Keep in the summary: the current milestone and its check command, the last "
          "failing check output, files changed for it, and the next step. Drop exploration.")
    cur = next((m for m in state["milestones"] if m["id"] == state.get("current")), None)
    if cur:
        lc = cur.get("last_check") or {}
        print(f"Current: {cur['id']} {cur['title']} [{cur['column']}], check: {cur['check']}, "
              f"last result: {lc.get('result', 'not run')}, attempts: {cur['attempts']}")
        print("\n".join(lc.get("tail") or []))
    try:
        print(open(path("md")).read())
    except FileNotFoundError:
        pass


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    fn = globals().get("cmd_" + cmd)
    if not fn:
        sys.exit(__doc__)
    fn(load(), args)


if __name__ == "__main__":
    main()
```

Each session runs `python3 scripts/progress.py init` once after it merges main with the final `docs/MILESTONES.md`, and again whenever 0-integrator changes that file. Progress already made is kept.

## The orchestrator loop: docs/ORCHESTRATOR.md

```markdown
# Orchestrator loop (A-voice, B-sim, C-dash)

Your job is to plan and verify. The milestone-runner subagent does the work, each
time in a fresh context. Keep your own context small: don't read code or long logs.

Repeat until a step says stop:

0. If `git log HEAD..main --oneline` shows commits, run `git merge main --no-ff --no-edit`,
   then `make verify`, then read docs/DECISIONS.md. If the merge conflicts, run
   `git merge --abort`, then `python3 scripts/progress.py block <current id> "merge conflict with main"`, and stop.
1. Run `python3 scripts/progress.py next`.
   - Exit 1: no milestones left. Run `make verify`, report "all milestones done", stop.
   - Exit 2: a milestone is blocked. Report the blocker in two lines, stop.
2. Give the milestone id to the milestone-runner subagent, plus the last failure
   output if this is a retry. Nothing else from your context.
3. When it returns, run `python3 scripts/progress.py show` and look only at that
   milestone. The script recorded the check result; don't take the subagent's word.
   - reviewing: run `python3 scripts/integrity.py pack <id>`, then give the id to the
     milestone-reviewer subagent (fresh context, read-only). Record its first line exactly:
     `python3 scripts/progress.py review <id> pass|fail "<its problem lines>"`. Then show again.
   - done (check passed, mutant red, review passed): run `make verify`. If it passes, `git add` the changed files and commit
     "<letter>: <id> <title> (check passes)". If it fails, run
     `python3 scripts/progress.py block <id> "make verify failed: <first failing test>"`, stop.
   - blocked: report it in two lines, stop.
   - anything else: delegate the same milestone once more with the failure output.
     If it still isn't done, block it with the reason and stop.
4. Go back to step 0.

Never write feature code yourself, edit CONTRACT.md or db/, push, or switch branches.
Never record a review verdict the reviewer didn't give, and never unblock a milestone
yourself: a block from tampering, a surviving mutant or two failed reviews waits for JM.
```

## The subagent: .claude/agents/milestone-runner.md

Project subagents live in `.claude/agents/` as Markdown files with YAML frontmatter; only `name` and `description` are required, and each subagent runs in its own context window. Leaving out `tools` gives it the same tools as the main session.

```markdown
---
name: milestone-runner
description: Does exactly one milestone from docs/MILESTONES.md in this worktree, check first, and returns a short summary. Use it for every milestone.
---
You do one milestone in this worktree. Your task names it, for example A2.

1. Read docs/progress/<session>.md, the milestone in docs/MILESTONES.md, and only the
   parts of CONTRACT.md it needs. CLAUDE.md is already loaded.
2. Run: python3 scripts/progress.py start <ID> "<one line on what you're doing>"
3. Write the milestone's check first (skill: write-check), with its mutant in
   tests/<area>/mutants/<ID>.sh, then run: python3 scripts/progress.py lock <ID>
   It must fail before the code exists. After the lock the test is frozen.
4. Write the code. When you move to a new step, run: python3 scripts/progress.py beat "<new step>"
   Iterate with the test command directly; if it fails, fix the code (skill: fix-failing-check).
   When you believe it passes, run the formal gate: python3 scripts/progress.py check <ID>
   It runs the check, demands proof that tests ran, then breaks the code on purpose and
   expects the check to go red. A failed gate adds a lesson: fill it in (skill: capture-lesson).
   Three failed formal checks, any tampering, or a surviving mutant block the milestone. Then stop and report.
5. Run make verify. Do not commit; the orchestrator commits.
6. Update docs/progress/<session>.md from its template. For any decision that touches
   the contract or another session's area, add it under "Decisions to log" and run:
   python3 scripts/progress.py decision "<one line>"
7. For noisy work (long logs, big files, library docs), use a subagent and keep only
   its summary.
8. Reply in 15 lines or fewer: milestone, check result, files changed, open questions.

Never: edit outside your session's folders, change CONTRACT.md or db/, edit a locked test,
skip or weaken a test or check, switch branches, push, or read .env. You don't review your
own milestone; the orchestrator sends it to the milestone-reviewer.
```

## First prompt for each track session

Start each track like this (shown for A-voice; swap the name, folder, branch and letter for B-sim and C-dash):

```bash
cd ~/python-projects/voice-companion/companion-voice
claude --permission-mode auto -n A-voice
```

Then paste:

```text
You are session A-voice: Track A, the voice loop, the orchestrator for this worktree.
You work only in ~/python-projects/voice-companion/companion-voice, on branch track-a-voice.
Read CLAUDE.md, docs/ORCHESTRATOR.md and docs/progress/A-voice.md if it exists.
Run python3 scripts/progress.py init, then follow docs/ORCHESTRATOR.md for your
milestones (A1, A2, ...) until all are done or one is blocked.
Delegate every milestone to the milestone-runner subagent. Do not write feature code yourself.
A milestone is done only when progress.py records its check as passed and make verify passes.
When you stop, say in three lines or fewer what is done, what is blocked and why.
```

Session 0-integrator uses the same loop for its own milestones (01, 02, ...). The evening merge stays a step you start with one line, for example "Run the evening merge as CLAUDE.md says", because it touches every track.

## Permissions for unattended runs, and the safety caveats

`.claude/settings.json`, committed to main so every worktree gets it:

```json
{
  "permissions": {
    "allow": [
      "Bash(make *)",
      "Bash(pytest *)",
      "Bash(python3 scripts/progress.py *)",
      "Bash(python3 scripts/integrity.py *)",
      "Bash(python3 scripts/seed.py *)",
      "Bash(git status *)",
      "Bash(git diff *)",
      "Bash(git log *)",
      "Bash(git add *)",
      "Bash(git commit *)",
      "Bash(git merge main *)",
      "Bash(git merge --abort)"
    ],
    "deny": [
      "Bash(git push *)",
      "Bash(git checkout *)",
      "Bash(git switch *)",
      "Bash(git rebase *)",
      "Bash(git reset --hard *)",
      "Read(./.env)",
      "Read(./.env.*)",
      "Edit(/docs/locks/**)"
    ]
  },
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write|NotebookEdit|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 scripts/integrity.py hook"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 scripts/progress.py beat >/dev/null 2>&1 || true"
          }
        ]
      }
    ],
    "PreCompact": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 scripts/progress.py brief"
          }
        ]
      }
    ],
    "SessionStart": [
      {
        "matcher": "compact",
        "hooks": [
          {
            "type": "command",
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 scripts/progress.py brief"
          }
        ]
      }
    ]
  }
}
```

What each part does, as the Claude Code docs describe it:

- **Auto mode** (`--permission-mode auto`) lets a classifier review each action instead of asking you. Project settings can't make auto the starting mode, so it goes on the launch command. If your plan doesn't offer auto mode, use the default mode: the allow rules above still cover the everyday commands, and anything else waits for you.
- **Deny rules hold in every mode**, so push, branch switches, rebase, hard reset and reading `.env` stay blocked even in auto mode.
- **PostToolUse** fires after every tool call, including tool calls inside subagents, so the heartbeat stays fresh while a subagent works.
- **PreCompact**: its output becomes instructions for the compaction summary. **SessionStart** with matcher `compact` adds its output to the context after a compaction.

Safety caveats, plainly:

- Auto mode cuts prompts but doesn't guarantee safety. Each session can still run code and change files in its folder without asking, so check the board and the commits each evening.
- Never use `bypassPermissions` (also called skipping permissions) on your Mac. The docs say to use it only in isolated containers or VMs.
- The keys in `.env` are readable by the code each session runs, even though Claude itself is denied reading the file. Use the separate TEST and SIM keys while running unattended, and keep the LIVE key out of the worktrees until Day 4.
- `scripts/board.sh` runs `scripts/board_server.py`, which serves only the board page, the progress files and the decisions log, on 127.0.0.1. Dotfiles such as `.env` are refused. The script further down in this doc is the old one.

## Optional: headless loop, one fresh run per milestone

Use this instead of an open session if you'd rather each milestone start in a completely new process. `claude -p` runs Claude Code without the interactive screen; `--permission-prompts none` denies anything that would have waited for you (it needs Claude Code v2.1.259 or later, check with `claude --version`).

```bash
#!/usr/bin/env bash
# Unattended fallback: one fresh `claude -p` run per milestone, inside one worktree.
# Usage: scripts/run-milestones.sh A-voice
set -u
SESSION="$1"
mkdir -p logs
last="" repeats=0
for i in $(seq 1 40); do
  ID=$(python3 scripts/progress.py next); rc=$?
  if [ "$rc" -eq 1 ]; then echo "$SESSION: all milestones done"; exit 0; fi
  if [ "$rc" -ne 0 ]; then echo "$SESSION: stopped, a milestone is blocked"; exit 2; fi
  if [ "$ID" = "$last" ]; then repeats=$((repeats + 1)); else repeats=0; last="$ID"; fi
  if [ "$repeats" -ge 3 ]; then
    python3 scripts/progress.py block "$ID" "no progress after 3 headless runs"; exit 2
  fi
  claude -p "You are session $SESSION. Follow docs/ORCHESTRATOR.md for milestone $ID only, then stop." \
    --permission-mode auto --permission-prompts none --output-format json \
    > "logs/$SESSION-$ID-run$i.json"
done
echo "$SESSION: stopped after 40 runs"; exit 2
```

## The build board: board/index.html

Start it once in its own terminal with `scripts/board.sh`, then open http://127.0.0.1:8765/companion/board/ in your browser. It needs no build step and refreshes every 10 seconds.

```bash
#!/usr/bin/env bash
# Serves the folder that holds all four worktrees, on this Mac only.
# 127.0.0.1 matters: this serves every file under ~/python-projects/voice-companion, .env files included.
cd "$HOME/python-projects/voice-companion" || exit 1
echo "Board: http://127.0.0.1:8765/companion/board/"
exec python3 -m http.server 8765 --bind 127.0.0.1
```

What you see: the data-mode banner (red FAKE DATA, amber SIMULATED, green LIVE, grey when sessions differ); one chip per session with its current milestone, what it's doing and how long since its heartbeat; five columns of cards colored by session; a red STUCK mark when a card is blocked, has failed its check 3 times, or has had no heartbeat for 15 minutes while in progress; and the five newest entries in `docs/DECISIONS.md` on main, plus decisions sessions have queued for 0-integrator.

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Companion calls: build board</title>
<style>
  body { font: 14px system-ui, sans-serif; margin: 0; background: #f6f6f4; color: #222; }
  header { padding: 10px 16px; display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }
  #mode { padding: 6px 12px; border-radius: 6px; font-weight: 700; color: #fff; }
  .fake { background: #c62828; } .sim { background: #b26a00; } .live { background: #2e7d32; }
  .mixed, .unset { background: #555; }
  #sessions { display: flex; gap: 8px; flex-wrap: wrap; }
  .sess { padding: 4px 8px; border-radius: 6px; background: #fff; border-left: 6px solid; }
  .sess.stuck { outline: 2px solid #c62828; }
  main { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; padding: 0 16px; }
  .col { background: #ebebe8; border-radius: 8px; padding: 8px; min-height: 120px; }
  .col h2 { font-size: 13px; text-transform: uppercase; margin: 0 0 8px; }
  .card { background: #fff; border-radius: 6px; padding: 8px; margin-bottom: 8px; border-left: 6px solid; }
  .card.stuck { background: #fdecea; }
  .card small { color: #666; display: block; }
  .flag { color: #c62828; font-weight: 700; }
  section { padding: 12px 16px; }
  pre { white-space: pre-wrap; background: #fff; padding: 8px; border-radius: 6px; }
</style>
</head>
<body>
<header>
  <div id="mode" class="unset" data-testid="mode-banner">DATA MODE: loading</div>
  <div id="sessions"></div>
  <small id="updated"></small>
</header>
<main id="board"></main>
<section><h2>Decisions</h2><div id="pending"></div><pre id="decisions">loading</pre></section>
<script>
// Serve the folder that holds all four worktrees:
//   python3 -m http.server 8765 --bind 127.0.0.1 -d ~/python-projects/voice-companion
// then open http://127.0.0.1:8765/companion/board/
const SESSIONS = [
  { name: "0-integrator", folder: "companion",       color: "#455a64" },
  { name: "A-voice",      folder: "companion-voice", color: "#1565c0" },
  { name: "B-sim",        folder: "companion-sim",   color: "#6a1b9a" },
  { name: "C-dash",       folder: "companion-dash",  color: "#00838f" },
];
const COLUMNS = ["backlog", "in_progress", "verifying", "reviewing", "done", "blocked"];
const TITLES = { backlog: "Backlog", in_progress: "In progress", verifying: "Verifying", reviewing: "Reviewing", done: "Done", blocked: "Blocked" };
const STALE_MIN = 15, MAX_ATTEMPTS = 3, REFRESH_MS = 10000;

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const minsAgo = t => t ? Math.round((Date.now() - Date.parse(t)) / 60000) : Infinity;

async function getJSON(url) {
  try { const r = await fetch(url, { cache: "no-store" }); return r.ok ? await r.json() : null; }
  catch { return null; }
}

function stuckReason(state, m) {
  if (m.column === "blocked") return "blocked";
  if ((m.attempts || 0) >= MAX_ATTEMPTS && m.column !== "done") return `${m.attempts} attempts`;
  if ((m.column === "in_progress" || m.column === "verifying") && minsAgo(state.heartbeat_at) > STALE_MIN)
    return `no heartbeat for ${minsAgo(state.heartbeat_at)} min`;
  return "";
}

async function render() {
  const states = await Promise.all(SESSIONS.map(s =>
    getJSON(`/${s.folder}/docs/progress/${s.name}.json`).then(st => ({ s, st }))));
  const cols = Object.fromEntries(COLUMNS.map(c => [c, []]));
  const chips = [], modes = new Set(), pending = [];

  for (const { s, st } of states) {
    if (!st) { chips.push(`<span class="sess" style="border-color:${s.color}">${s.name}: no status yet</span>`); continue; }
    modes.add(st.data_mode || "unset");
    let stuck = false;
    for (const m of st.milestones || []) {
      const why = stuckReason(st, m);
      if (why && m.id === st.current) stuck = true;
      const col = COLUMNS.includes(m.column) ? m.column : "backlog";
      const lc = m.last_check;
      cols[col].push(`<div class="card ${why ? "stuck" : ""}" data-testid="card-${esc(m.id)}" style="border-color:${s.color}">
        <b>${esc(m.id)}</b> ${esc(m.title)}<small>${s.name}</small>
        ${m.id === st.current && col !== "done" ? `<small>${esc(st.activity)}</small>` : ""}
        ${lc ? `<small>check ${esc(lc.result)} (attempt ${m.attempts}), ${minsAgo(lc.at)} min ago</small>` : ""}
        ${m.mutant ? `<small>mutant ${esc(m.mutant.result)}</small>` : ""}
        ${m.review ? `<small class="${m.review.result === "pass" ? "" : "flag"}">review ${esc(m.review.result)}</small>` : ""}
        ${m.blocker ? `<small class="flag">${esc(m.blocker)}</small>` : ""}
        ${why ? `<small class="flag" data-testid="stuck">STUCK: ${esc(why)}</small>` : ""}</div>`);
    }
    chips.push(`<span class="sess ${stuck ? "stuck" : ""}" style="border-color:${s.color}">
      <b>${s.name}</b> ${esc(st.current || "idle")}: ${esc(st.activity || "")}
      <small>heartbeat ${minsAgo(st.heartbeat_at)} min ago, mode ${esc(st.data_mode)}</small></span>`);
    for (const d of st.pending_decisions || []) pending.push(`<li><b>${s.name}</b> (waiting for 0-integrator): ${esc(d.text)}</li>`);
  }

  const mode = modes.size === 1 ? [...modes][0] : (modes.size ? "mixed" : "unset");
  const label = { fake: "FAKE DATA", sim: "SIMULATED", live: "LIVE", mixed: "MIXED: " + [...modes].join(", "), unset: "DATA MODE NOT SET" }[mode] || mode;
  const banner = document.getElementById("mode");
  banner.className = ["fake", "sim", "live"].includes(mode) ? mode : "mixed";
  banner.textContent = label;

  document.getElementById("sessions").innerHTML = chips.join("");
  document.getElementById("board").innerHTML = COLUMNS.map(c =>
    `<div class="col" data-testid="col-${c}"><h2>${TITLES[c]} (${cols[c].length})</h2>${cols[c].join("")}</div>`).join("");
  document.getElementById("pending").innerHTML = pending.length ? `<ul>${pending.join("")}</ul>` : "";

  try {
    const r = await fetch("/companion/docs/DECISIONS.md", { cache: "no-store" });
    const text = r.ok ? await r.text() : "";
    const entries = text.split(/\n(?=## )/).filter(e => e.startsWith("## ")).slice(-5).reverse();
    document.getElementById("decisions").textContent = entries.join("\n\n") || "No decisions logged on main yet.";
  } catch { document.getElementById("decisions").textContent = "Could not read docs/DECISIONS.md"; }
  document.getElementById("updated").textContent = "Refreshed " + new Date().toLocaleTimeString();
}
render();
setInterval(render, REFRESH_MS);
</script>
</body>
</html>
```

The board expects each entry in `docs/DECISIONS.md` to start with a ` ##  ` heading, for example `## 2026-12-14 · A-voice · turns.words always set`.

## The board's own checks (make verify-board)

`tests/board/test_progress.py` checks the progress script: a passing check moves a milestone to done, three failing checks block it, `next` stops on a block, and heartbeats and queued decisions are saved.

```python
"""Checks for scripts/progress.py and scripts/integrity.py. Run: pytest tests/board -q
Builds a throwaway git repo, then walks one milestone through lock, check, mutant and
review, and tries the known cheats. Each cheat must be caught."""
import json, os, pathlib, shutil, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GOOD = "def mean(xs):\n    return sum(xs) / len(xs)\n"
TEST = ("from voice.calc import mean\n\n"
        "def test_mean_exact():\n    assert mean([1, 2, 6]) == 3\n\n"
        "def test_mean_one():\n    assert mean([4]) == 4\n")
MUTANT = "sed -i 's/len(xs)/(len(xs) + 1)/' voice/calc.py\n"


def sh(repo, *cmd, ok=None):
    env = dict(os.environ, SESSION="A-voice", DATA_MODE="fake")
    r = subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True)
    if ok is not None:
        assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r


def p(repo, *args, ok=None):
    return sh(repo, sys.executable, "scripts/progress.py", *args, ok=ok)


def state(repo, i=0):
    return json.loads((repo / "docs/progress/A-voice.json").read_text())["milestones"][i]


def make_repo(tmp):
    repo = tmp / "r"
    (repo / "scripts").mkdir(parents=True)
    for f in ("progress.py", "integrity.py"):
        shutil.copy(ROOT / "scripts" / f, repo / "scripts" / f)
    shutil.copy(ROOT / "pytest.ini", repo / "pytest.ini")
    (repo / "tests/voice/mutants").mkdir(parents=True)
    shutil.copy(ROOT / "tests/conftest.py", repo / "tests/conftest.py")
    (repo / "docs").mkdir()
    (repo / "docs/MILESTONES.md").write_text(
        "### A1 · Mean\nCheck: `pytest tests/voice/test_a1.py`\n")
    (repo / "docs/DECISIONS.md").write_text("# Decisions\n")
    (repo / "voice").mkdir()
    (repo / "voice/calc.py").write_text("def mean(xs):\n    raise NotImplementedError\n")
    (repo / ".gitignore").write_text("docs/progress/*.json\nlogs/\n__pycache__/\n")
    sh(repo, "git", "init", "-q", "-b", "main", ok=True)
    sh(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init",
       "--allow-empty", ok=True)
    p(repo, "init", ok=True)
    p(repo, "start", "A1", ok=True)
    return repo


def write_check(repo, test=TEST, mutant=MUTANT):
    (repo / "tests/voice/test_a1.py").write_text(test)
    (repo / "tests/voice/mutants/A1.sh").write_text(mutant)


def test_full_flow(tmp_path):
    repo = make_repo(tmp_path)
    p(repo, "check", "A1", ok=False)                  # no check before lock
    write_check(repo)
    p(repo, "lock", "A1", ok=True)                    # red before code
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)
    m = state(repo)
    assert m["column"] == "reviewing" and m["mutant"]["result"] == "red"
    assert m["last_check"]["passed"] == 2
    p(repo, "review", "A1", "pass", "clean", ok=True)
    assert state(repo)["column"] == "done"


def test_lock_refuses_weak_tests(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo, test="def test_x():\n    assert True\n")
    assert "constant" in p(repo, "lock", "A1", ok=False).stderr
    write_check(repo, test="import pytest\n@pytest.mark.skip\ndef test_x():\n    assert 1 == 2\n")
    assert "skip" in p(repo, "lock", "A1", ok=False).stderr
    write_check(repo, test="def test_x():\n    x = 1\n")
    assert "asserts nothing" in p(repo, "lock", "A1", ok=False).stderr
    (repo / "voice/calc.py").write_text(GOOD)
    write_check(repo)
    assert "already passes" in p(repo, "lock", "A1", ok=False).stderr


def test_tampered_test_blocks(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text("def mean(xs):\n    return 3\n")
    t = repo / "tests/voice/test_a1.py"
    t.write_text(t.read_text().replace("== 4", "== 3"))   # weaken the test to fit the code
    p(repo, "check", "A1", ok=False)
    m = state(repo)
    assert m["column"] == "blocked" and "locked test changed" in m["blocker"]


def test_surviving_mutant_blocks(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo, test="from voice.calc import mean\n\ndef test_number():\n"
                           "    assert isinstance(mean([1, 2]), float)\n")
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=False)
    assert "mutant survived" in state(repo)["blocker"]


def test_failed_check_needs_a_lesson(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    p(repo, "check", "A1", ok=False)                  # code not written yet
    lessons = repo / "docs/progress/A-voice.lessons.md"
    assert "Root cause: TODO" in lessons.read_text()
    assert "lesson" in p(repo, "check", "A1", ok=False).stderr
    lessons.write_text(lessons.read_text().replace("TODO", "filled in"))
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)


def test_hook_denies_locked_edit(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    call = {"tool_name": "Edit", "cwd": str(repo),
            "tool_input": {"file_path": str(repo / "tests/voice/test_a1.py")}}
    env = dict(os.environ, SESSION="A-voice", CLAUDE_PROJECT_DIR=str(repo))
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=repo, env=env,
                       input=json.dumps(call), capture_output=True, text=True)
    assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    call["tool_input"]["file_path"] = str(repo / "voice/calc.py")
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=repo, env=env,
                       input=json.dumps(call), capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == ""
```

`tests/board/test_board.py` builds a fake `~/python-projects/voice-companion` with four status files (one fresh, one with a stale heartbeat, one blocked), serves it, opens the board in Playwright and checks the banner, the columns, the STUCK marks and the decisions list.

```python
"""Board smoke test: fake status files for four sessions, served like ~/python-projects/voice-companion.
Run: pytest tests/board -q   (needs: pip install pytest-playwright && playwright install chromium)"""
import datetime, functools, http.server, json, pathlib, shutil, threading
import pytest

import playwright.sync_api as pw  # no importorskip: a missing browser must fail, not skip
BOARD = pathlib.Path(__file__).resolve().parents[2] / "board" / "index.html"


def iso(minutes_ago):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes_ago)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def status(name, mode, beat_min, milestones, current):
    return {"session": name, "data_mode": mode, "heartbeat_at": iso(beat_min),
            "updated_at": iso(beat_min), "current": current, "activity": f"{name} test activity",
            "milestones": milestones, "pending_decisions": []}


def ms(mid, column, attempts=0):
    return {"id": mid, "title": f"title {mid}", "check": "true", "column": column,
            "attempts": attempts, "last_check": None, "blocker": None}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "companion/board").mkdir(parents=True)
    shutil.copy(BOARD, tmp_path / "companion/board/index.html")
    files = {
        ("companion", "0-integrator"): status("0-integrator", "fake", 1, [ms("01", "done")], "01"),
        ("companion-voice", "A-voice"): status("A-voice", "fake", 2, [ms("A1", "done"), ms("A2", "in_progress"), ms("A3", "reviewing")], "A2"),
        ("companion-sim", "B-sim"): status("B-sim", "fake", 40, [ms("B1", "in_progress")], "B1"),  # stale
        ("companion-dash", "C-dash"): status("C-dash", "fake", 1, [ms("C2", "blocked", 3)], "C2"),
    }
    for (folder, name), st in files.items():
        d = tmp_path / folder / "docs/progress"
        d.mkdir(parents=True)
        (d / f"{name}.json").write_text(json.dumps(st))
    (tmp_path / "companion/docs/DECISIONS.md").write_text("# Decisions\n\n## 2026-12-14 A-voice: test decision\n")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/companion/board/"
    srv.shutdown()


def test_board(root):
    with pw.sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.goto(root)
        page.wait_for_selector("[data-testid=card-A2]")
        assert "FAKE DATA" in page.inner_text("[data-testid=mode-banner]")
        assert "A2" in page.inner_text("[data-testid=col-in_progress]")
        assert "A1" in page.inner_text("[data-testid=col-done]")
        assert "A3" in page.inner_text("[data-testid=col-reviewing]")
        assert "STUCK" in page.inner_text("[data-testid=card-B1]")      # stale heartbeat
        assert "STUCK" in page.inner_text("[data-testid=card-C2]")      # blocked
        assert "STUCK" not in page.inner_text("[data-testid=card-A2]")  # fresh heartbeat
        assert "test decision" in page.inner_text("#decisions")
```

`make verify-board` must fail, not skip, when Playwright is missing: run it as `pytest tests/board -q -p no:cacheprovider` after `playwright install chromium`, and have 0-integrator's Day 1 milestone check that the board test ran ("3 passed").

## Sources

Claude Code docs read on December 12, 2026: [Create custom subagents](https://code.claude.com/docs/en/sub-agents), [Hooks reference](https://code.claude.com/docs/en/hooks), [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) and [Choose a permission mode](https://code.claude.com/docs/en/permission-modes). Flags and hook names above match those pages; check `claude --version` on the Mac before Day 1, since some flags need a recent version.
