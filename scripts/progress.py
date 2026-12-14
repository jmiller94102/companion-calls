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
  progress.py accept A2 "why"       # JM only: done without a reviewer's pass, and shown so
  progress.py block A2 "reason"     # column -> blocked
  progress.py now "doing what"      # the board's "Working on now" line; --clear when done
  progress.py now --job NAME "what" [--since 2026-01-01T10:00:00Z]   # a background job starts
  progress.py now --done NAME       # it ended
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
                      "blocker": old.get("blocker"),
                      # keep what was recorded: a verdict or a lock must survive a re-init
                      **{k: old[k] for k in ("mutant", "review", "review_fails", "locked", "base")
                         if k in old}})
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


def cmd_accept(state, args):
    """JM accepts a milestone no reviewer passed. It counts as done and never says "pass"."""
    m = find(state, args[0])
    why = " ".join(args[1:]).strip()[:400]
    if not why:
        sys.exit("say why JM accepted it, and where DECISIONS.md records it")
    if (m.get("last_check") or {}).get("result") != "pass" or \
            (m.get("mutant") or {}).get("result") != "red":
        sys.exit(f"{m['id']}: its check must pass and its mutant go red before it can be accepted")
    if integrity.verify(quiet=True):
        sys.exit(f"{m['id']}: a locked file changed; run progress.py check first")
    m["review"] = {"result": "accepted", "notes": why, "at": now()}
    m["column"], m["blocker"] = "done", None
    state["activity"] = f"{m['id']} accepted by JM, not reviewed"
    state["heartbeat_at"] = now()
    save(state)
    print(f"{m['id']}: DONE (accepted by JM, not reviewed)")


def cmd_block(state, args):
    m = find(state, args[0])
    m["column"], m["blocker"] = "blocked", " ".join(args[1:]) or "blocked"
    state["activity"] = f"Stopped: {m['id']} is blocked"
    state["heartbeat_at"] = now()
    save(state)


def cmd_now(state, args):
    """What this session is doing, and its background jobs, each with its start time."""
    jobs = state.setdefault("jobs", {})
    if args[:1] == ["--clear"]:
        state["now"] = None
    elif args[:1] == ["--done"] and len(args) == 2:
        if jobs.pop(args[1], None) is None:
            sys.exit(f"no background job called {args[1]!r}")
    elif args[:1] == ["--job"] and len(args) in (3, 5):
        since = args[4] if args[3:4] == ["--since"] else now()
        jobs[args[1]] = {"text": args[2], "since": since}
    elif len(args) == 1 and not args[0].startswith("--") and args[0].strip():
        state["now"] = {"text": args[0].strip(), "since": now()}
    else:
        sys.exit('usage: progress.py now "doing what" | --clear | --job NAME "what" | --done NAME')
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
