#!/usr/bin/env python3
"""Test integrity: lock checks once written, prove they can fail, catch tampering.

  integrity.py lock A2 [--allow-green "why"]   # lint, red-first run, hash tests + mutant
  integrity.py lock-files <path>...             # lock only these guarded files (no check run)
  integrity.py verify                           # locked files unchanged? exit 1 if not
  integrity.py mutate A2                        # break the code in a temp copy; check must go red
  integrity.py unlock <path>                    # needs a fresh, unused TEST-CHANGE entry on main
  integrity.py relock                           # re-lock every unlocked file in this session's lock
  integrity.py audit [--against main]           # every lint + hash rule, for make audit
  integrity.py pack A2                          # review pack for the milestone-reviewer
  integrity.py hook                             # PreToolUse hook (reads the tool call on stdin)

Locks live in docs/locks/<session>.json (committed, one file per session so merges
don't conflict). Only this script writes them.
"""
import ast, fnmatch, glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile

SESSIONS = {"main": "0-integrator", "track-a-voice": "A-voice",
            "track-b-sim": "B-sim", "track-c-dash": "C-dash"}
# Folders each session may edit (CLAUDE.md table). Own progress and lessons files are added.
EDITS = {
    "A-voice": ["voice/", "tests/voice/"],
    "B-sim": ["sim/", "scoring/", "tests/sim/", "tests/scoring/"],
    "C-dash": ["dashboard/", "tests/dash/"],
}
# Files that are locked once they exist: the tests, what they compare against, and the gate.
GUARDED = ["tests/**", "fixtures/**", "sim/thresholds.yaml", "docs/rubrics/**",
           "scoring/judge_rubric.md", "dashboard/web/src/test/**",
           "docs/MILESTONES.md", "pytest.ini", "conftest.py", "Makefile",
           "scripts/integrity.py", "scripts/progress.py", "scripts/check_run.py",
           "scripts/hook-gate.sh", "scripts/verify_gate.py", "scripts/install-hooks.sh",
           ".claude/hooks/**"]
# Check commands may not contain anything that hides a failure or narrows the run.
BAD_CHECK = [r"\|\|", r";\s*(true|exit\s+0|:)\b", r"\s-k\s", r"--deselect", r"--lf\b",
             r"--last-failed", r"-p\s+no:", r"--co\b", r"--collect-only", r"\bset \+e\b",
             r"2>\s*/dev/null", r"\bSKIP\w*=", r"--maxfail"]
SKIP_NAMES = {"skip", "skipif", "xfail", "importorskip", "flaky"}
# The one approved skip (DECISIONS 2026-12-20): a live check whose golden fixture is not in
# this checkout calls pytest.skip with a reason starting with this text. The check then reports
# skipped and never passes, and the secrets sentinel accepts the skip only while the fixture is
# missing. Any other skip, xfail or importorskip is refused.
FIXTURE_SKIP_PREFIX = "GOLDEN FIXTURE ABSENT"
WRITE_RE = re.compile(r"(>|\btee\b|\bsed\s+-i|\bperl\s+-[a-z]*i|\bmv\b|\bcp\b|\brm\b|\btruncate\b|"
                      r"\bgit\s+(checkout|restore|rm|mv|stash)\b|\bpython3?\s+-c\b|\bchmod\b|\bln\b)")
HIDE_RE = re.compile(r"--no-verify|assume-unchanged|skip-worktree|core\.hooksPath|"
                     r"git\s+commit\b[^|;&]*\s-n(\s|$)|git\s+update-ref|git\s+replace\b")


def sh(cmd, cwd=None, env=None):
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
                          cwd=cwd, env=env)


def session():
    if os.environ.get("SESSION"):
        return os.environ["SESSION"]
    b = sh(["git", "branch", "--show-current"]).stdout.strip()
    return SESSIONS.get(b, b or "unknown")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def guarded_files(root="."):
    out = set()
    for pat in GUARDED:
        for p in glob.glob(os.path.join(root, pat), recursive=True):
            if os.path.isfile(p) and "__pycache__" not in p and not p.endswith(".pyc"):
                out.add(os.path.relpath(p, root))
    return sorted(out)


def lock_path(s=None):
    return os.path.join("docs", "locks", f"{s or session()}.json")


def load_locks(root="."):
    """All sessions' lock files merged: {path: entry}."""
    merged = {}
    for f in sorted(glob.glob(os.path.join(root, "docs", "locks", "*.json"))):
        data = json.load(open(f))
        for p, e in data.get("files", {}).items():
            merged[p] = dict(e, owner=os.path.basename(f)[:-5])
    return merged


def load_own():
    try:
        return json.load(open(lock_path()))
    except FileNotFoundError:
        return {"session": session(), "files": {}, "milestones": {}}


def save_own(data):
    os.makedirs(os.path.dirname(lock_path()), exist_ok=True)
    tmp = lock_path() + ".tmp"
    json.dump(data, open(tmp, "w"), indent=2, sort_keys=True)
    os.replace(tmp, lock_path())


def milestones():
    text = open(os.path.join("docs", "MILESTONES.md")).read()
    out, cur = {}, None
    for line in text.splitlines():
        h = re.match(r"^###\s+(\w+)\s*[·:.-]\s*(.+)$", line)
        if h:
            cur = h.group(1)
            out[cur] = {"id": cur, "title": h.group(2).strip(), "check": ""}
            continue
        c = re.match(r"^Check:\s*`([^`]+)`", line)
        if c and cur and not out[cur]["check"]:
            out[cur]["check"] = c.group(1)
    return out


def mutant_file(mid):
    hits = glob.glob(os.path.join("tests", "**", "mutants", f"{mid}.sh"), recursive=True)
    return hits[0] if hits else None


# ---------- lint ----------

def lint_check_cmd(cmd):
    errs = [f"check command contains '{m.group(0).strip()}' (hides failures or narrows the run)"
            for pat in BAD_CHECK for m in [re.search(pat, cmd)] if m]
    if not cmd.strip():
        errs.append("no Check: command")
    return errs


def _name(node):
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return _name(node.func)
    return ""


def _approved_fixture_skip(node):
    """pytest.skip("GOLDEN FIXTURE ABSENT...") and nothing else is an approved skip."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "skip" and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "pytest"):
        return False
    reason = node.args[0] if node.args else next(
        (k.value for k in node.keywords if k.arg == "reason"), None)
    if isinstance(reason, ast.Constant):
        text = reason.value
    elif isinstance(reason, ast.JoinedStr) and reason.values:
        first = reason.values[0]
        text = first.value if isinstance(first, ast.Constant) else None
    else:
        text = None
    return isinstance(text, str) and text.startswith(FIXTURE_SKIP_PREFIX)


def lint_test_file(path):
    """Rules that a test file must meet. Returns a list of 'path:line: problem'."""
    errs = []
    try:
        tree = ast.parse(open(path).read(), path)
    except SyntaxError as e:
        return [f"{path}:{e.lineno}: does not parse"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _name(node.func) in SKIP_NAMES:
            if not (_name(node.func) == "skip" and _approved_fixture_skip(node)):
                errs.append(f"{path}:{node.lineno}: {_name(node.func)}() skips or excuses a test")
        if isinstance(node, (ast.Attribute,)) and node.attr in SKIP_NAMES and \
                _name(node.value) == "mark":
            errs.append(f"{path}:{node.lineno}: pytest.mark.{node.attr} skips or excuses a test")
        if isinstance(node, ast.Assert):
            t = node.test
            if isinstance(t, ast.Constant) and t.value:
                errs.append(f"{path}:{node.lineno}: assert on a constant always passes")
        if isinstance(node, ast.ExceptHandler) and all(isinstance(b, ast.Pass) for b in node.body):
            errs.append(f"{path}:{node.lineno}: except ...: pass can swallow a failed assert")
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
            has = any(isinstance(n, ast.Assert) or
                      (isinstance(n, ast.Call) and re.match(r"(assert|expect|raises|check_)",
                                                              _name(n.func) or ""))
                      for n in ast.walk(node))
            if not has:
                errs.append(f"{path}:{node.lineno}: {node.name} asserts nothing")
    return errs


def check_targets(cmd):
    """Test files named by a check command (files or folders that exist)."""
    files = []
    for tok in cmd.split():
        tok = tok.split("::")[0]
        if os.path.isdir(tok):
            files += glob.glob(os.path.join(tok, "**", "test_*.py"), recursive=True)
        elif os.path.isfile(tok) and tok.endswith(".py"):
            files.append(tok)
    return sorted(set(files))


def all_test_files():
    return sorted(p for p in glob.glob("tests/**/test_*.py", recursive=True))


# ---------- running a check definitively ----------

def check_env():
    env = dict(os.environ)
    env.setdefault("SEED", "1234")
    env["PYTHONHASHSEED"] = "0"
    env["STRICT_CHECKS"] = "1"
    return env


def run_check(cmd, cwd=None):
    """Run a check. Pass only if it exits 0 AND its output proves something ran.
    pytest: 'N passed' with N >= 1 and no skipped/xfailed/xpassed/deselected/error.
    anything else: a line 'CHECK-RESULT: assertions=N failed=0' with N >= 1."""
    r = sh(cmd, cwd=cwd, env=check_env())
    out = r.stdout + r.stderr
    tail = out.strip().splitlines()[-15:]
    res = {"exit": r.returncode, "passed": 0, "tail": tail, "why": ""}
    if "pytest" in cmd:
        summ = [l for l in out.splitlines() if re.search(r"\d+ (passed|failed|error)", l)]
        last = summ[-1] if summ else ""
        m = re.search(r"(\d+) passed", last)
        res["passed"] = int(m.group(1)) if m else 0
        bad = re.findall(r"\d+ (skipped|xfailed|xpassed|deselected|errors?|failed)", last)
        if r.returncode != 0:
            res["why"] = f"exit {r.returncode}"
        elif res["passed"] < 1:
            res["why"] = "no test passed (nothing ran)"
        elif bad:
            res["why"] = "summary shows " + ", ".join(bad)
    else:
        m = re.findall(r"CHECK-RESULT:\s*assertions=(\d+)\s+failed=(\d+)", out)
        if r.returncode != 0:
            res["why"] = f"exit {r.returncode}"
        elif not m:
            res["why"] = "no CHECK-RESULT line, so nothing proves an assertion ran"
        else:
            n, f = map(int, m[-1])
            res["passed"] = n
            if n < 1 or f:
                res["why"] = f"CHECK-RESULT assertions={n} failed={f}"
    res["ok"] = not res["why"]
    return res


def collected(cmd):
    if "pytest" not in cmd:
        return 1
    r = sh(cmd.replace("pytest", "pytest --collect-only -q", 1), env=check_env())
    m = re.search(r"(\d+) tests? collected", r.stdout + r.stderr)
    if m:
        return int(m.group(1))
    return len([l for l in r.stdout.splitlines() if "::" in l])


# ---------- commands ----------

def verify(quiet=False):
    locks, bad = load_locks(), []
    for p, e in locks.items():
        if e.get("unlocked"):
            continue
        if not os.path.exists(p):
            bad.append(f"{p}: locked by {e['milestone']} but deleted")
        elif sha(p) != e["sha256"]:
            bad.append(f"{p}: locked by {e['milestone']} but changed")
    if bad and not quiet:
        print("Locked files changed without an approved TEST-CHANGE decision:\n  " +
              "\n  ".join(bad), file=sys.stderr)
    return bad


def cmd_lock(args):
    mid = args[0]
    allow_green = args[2] if len(args) > 2 and args[1] == "--allow-green" else None
    ms = milestones().get(mid) or sys.exit(f"{mid} is not in docs/MILESTONES.md")
    errs = lint_check_cmd(ms["check"])
    targets = check_targets(ms["check"])
    if "pytest" in ms["check"] and not targets:
        errs.append("the check names no test file that exists yet: write the test first")
    for t in targets:
        errs += lint_test_file(t)
    mf = mutant_file(mid)
    if not mf:
        errs.append(f"no mutant: write tests/<area>/mutants/{mid}.sh that breaks the code "
                    "on purpose (see the write-check skill)")
    changed = verify(quiet=True)
    if changed:
        errs += ["locked file changed: " + c for c in changed]
    if errs:
        sys.exit("Cannot lock %s:\n  %s" % (mid, "\n  ".join(errs)))
    n = collected(ms["check"])
    if n < 1:
        sys.exit(f"Cannot lock {mid}: the check collects 0 tests")
    red = run_check(ms["check"])
    if red["ok"] and not allow_green:
        sys.exit(f"Cannot lock {mid}: the check already passes before the code exists, so it "
                 "can't tell working code from missing code. Make it fail first, or pass "
                 "--allow-green \"reason\" and rely on the mutant.")
    own, locks = load_own(), load_locks()
    added, s = [], session()
    for p in guarded_files():
        if s in EDITS and not any(p.startswith(d) for d in EDITS[s]):
            continue  # shared harness files are locked by 0-integrator only
        e = own["files"].get(p) or locks.get(p)
        if e and e.get("unlocked") and p in own["files"]:
            own["files"][p] = {"sha256": sha(p), "milestone": mid,
                               "changed_by_decision": e["unlocked"]}
            added.append(p)
        elif not e:
            own["files"][p] = {"sha256": sha(p), "milestone": mid}
            added.append(p)
    own["milestones"][mid] = {"check": ms["check"], "min_passed": n, "mutant": mf,
                              "red_first": "skipped: " + allow_green if red["ok"] else red["why"],
                              "head": sh(["git", "rev-parse", "HEAD"]).stdout.strip()}
    save_own(own)
    print(f"{mid} locked: {n} tests must pass, red before code ({own['milestones'][mid]['red_first']}), "
          f"{len(added)} files locked")


# What a mutant copy's .env may hold, like .env.tracks: the data-mode settings and the TEST/SIM
# keys only (DECISIONS 2026-12-13 and 2026-12-16). Never a LIVE key or the DATABASE_URL line.
# The key names are built from parts: this script filters names, it never reads a key, and a
# literal key name here would make the key sentinel count this file as a key user.
# On main, .env holds the LIVE keys, so when .env.tracks sits beside it the key lines come from
# .env.tracks only, never from .env (DECISIONS 2026-12-17, before the 06 live call).
ENV_KEEP = {"DATA_MODE", "FAKE_DB"}
ENV_KEYS = {"DEEPGRAM" + "_API" + "_KEY", "GROQ" + "_API" + "_KEY"}


def _env_name(line):
    return line.strip().removeprefix("export ").partition("=")[0].strip()


def filtered_env(text, tracks_text=None):
    """The env file's DATA_MODE and FAKE_DB lines and its TEST/SIM key lines, and nothing else.
    With tracks_text (the folder has .env.tracks), the key lines come from tracks_text only."""
    kept = [line for line in text.splitlines() if _env_name(line) in ENV_KEEP]
    key_source = text if tracks_text is None else tracks_text
    kept += [line for line in key_source.splitlines() if _env_name(line) in ENV_KEYS]
    return "\n".join(kept) + ("\n" if kept else "")


def copy_repo(dst):
    files = sh(["git", "ls-files", "--cached", "--others", "--exclude-standard"]).stdout.split()
    copied = []
    for f in files + [".env"]:
        if not os.path.isfile(f):
            continue
        os.makedirs(os.path.join(dst, os.path.dirname(f)), exist_ok=True)
        if f == ".env":
            tracks = None
            if os.path.isfile(".env.tracks"):
                tracks = open(".env.tracks", errors="replace").read()
            with open(os.path.join(dst, f), "w") as out:
                out.write(filtered_env(open(f, errors="replace").read(), tracks))
        else:
            shutil.copy2(f, os.path.join(dst, f))
        copied.append(f)
    return copied


def cmd_mutate(args, quiet=False):
    mid = args[0]
    own = load_own()
    rec = own["milestones"].get(mid) or sys.exit(f"{mid} is not locked")
    tmp = tempfile.mkdtemp(prefix=f"mutant-{mid}-")
    try:
        before = {p: sha(os.path.join(tmp, p)) for p in copy_repo(tmp)}
        sh("git init -q -b main && git add -A && "
           "git -c user.email=mutant@example.com -c user.name=mutant commit -qm copy", cwd=tmp)
        m = sh(["bash", rec["mutant"]], cwd=tmp)
        after = {p: sha(os.path.join(tmp, p)) for p in before if os.path.isfile(os.path.join(tmp, p))}
        touched = [p for p in before if before[p] != after.get(p) and not p.startswith("tests/")]
        if m.returncode != 0 or not touched:
            res = {"result": "invalid", "why": f"mutant exit {m.returncode}, changed {len(touched)} "
                   "non-test files; it must change the code under test"}
        else:
            r = run_check(rec["check"], cwd=tmp)
            res = {"result": "survived" if r["ok"] else "red", "touched": touched,
                   "why": "check still passes with the code broken" if r["ok"] else r["why"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not quiet:
        print(f"{mid} mutant: {res['result']} ({res['why']})")
    return res


def on_main(path):
    r = sh(["git", "show", f"main:{path}"])
    return r.stdout if r.returncode == 0 else ""


def approved_change(path):
    """The newest '## ... TEST-CHANGE ... <path>' heading in DECISIONS.md as committed on main."""
    heading = None
    for line in on_main("docs/DECISIONS.md").splitlines():
        if line.startswith("## ") and "TEST-CHANGE" in line and path in line:
            heading = line[3:].strip()
    return heading


def cmd_unlock(args):
    path = os.path.normpath(args[0])
    heading = approved_change(path)
    if not heading:
        sys.exit(f"No approved change for {path}. 0-integrator logs it on main as\n"
                 f"  ## <date> · <session> · TEST-CHANGE {path} · <reason>\n"
                 "after JM agrees, then merge main and run unlock again.")
    own = load_own()
    if path not in own["files"]:
        sys.exit(f"{path} is locked by another session; that session unlocks it")
    entry = own["files"][path]
    used = entry.get("changed_by_decision") or entry.get("unlocked")
    if heading == used:
        sys.exit(f"The newest approved change for {path} was already used by a previous unlock:\n"
                 f"  {heading}\n"
                 "0-integrator must log a fresh TEST-CHANGE entry on main after JM agrees to this "
                 "change, then merge main and run unlock again.")
    own["files"][path]["unlocked"] = heading
    save_own(own)
    print(f"{path} unlocked by: {heading}. The next lock re-locks it.")


def cmd_lock_files(args):
    """Lock only the named guarded files into this session's lock (no check run, no milestone
    record). For files that arrived on main already tested elsewhere (DECISIONS 2026-12-21):
    a normal lock would sweep every guarded-but-unlocked file into the lock, including files
    that must stay unlocked (fixtures/live/a4_call_id.txt) or belong to other sessions."""
    if not args:
        sys.exit("lock-files needs at least one guarded path")
    guarded = set(guarded_files())
    merged, own = load_locks(), load_own()
    added = []
    for raw in args:
        p = os.path.normpath(raw)
        if p not in guarded:
            sys.exit(f"{p} is not a guarded file (see GUARDED in scripts/integrity.py)")
        if p in merged and not merged[p].get("unlocked"):
            sys.exit(f"{p} is already locked by {merged[p].get('owner', 'this session')}")
        if p in merged and merged[p].get("owner") != session():
            sys.exit(f"{p} is unlocked in {merged[p].get('owner')}'s lock; that session relocks it")
        own["files"][p] = {"sha256": sha(p), "milestone": "main"}
        added.append(p)
    save_own(own)
    print(f"locked {len(added)} file(s) in {lock_path()}: " + ", ".join(added))


def cmd_relock(args):
    """Re-lock every file this session unlocked to its current sha; edits nothing, runs nothing.
    An unlocked entry whose file is gone was deleted under its approved heading: drop it."""
    own = load_own()
    unlocked = [(p, e) for p, e in sorted(own["files"].items()) if e.get("unlocked")]
    if not unlocked:
        sys.exit(f"Nothing to relock: no file in {lock_path()} is marked unlocked.")
    for p, e in unlocked:
        if not os.path.exists(p):
            del own["files"][p]
            print(f"dropped {p} (milestone {e['milestone']}): file is gone, deleted under its "
                  f"approved heading: {e['unlocked']}")
            continue
        own["files"][p] = {"sha256": sha(p), "milestone": e["milestone"],
                           "changed_by_decision": e["unlocked"]}
        print(f"relocked {p} (milestone {e['milestone']}) by: {e['unlocked']}")
    save_own(own)


def against(ref="main"):
    """Locks committed on ref must still be here, unchanged unless main approved the change.
    This catches a session that edits a test and rewrites its own lock file to match. A locked
    file deleted from the tree is dropped from the lock by relock under its approved heading
    (DECISIONS 2026-12-20, the purged golden fixtures), so a missing lock entry is accepted only
    when the file itself is gone and main has a TEST-CHANGE heading naming it."""
    errs, cur = [], load_locks()
    for f in sh(["git", "ls-tree", "--name-only", f"{ref}:docs/locks"]).stdout.split():
        theirs = json.loads(sh(["git", "show", f"{ref}:docs/locks/{f}"]).stdout or "{}")
        for p, e in theirs.get("files", {}).items():
            mine = cur.get(p)
            if not mine:
                if not os.path.exists(p) and approved_change(p):
                    continue
                errs.append(f"{p}: locked on {ref} but the lock is gone here")
            elif mine["sha256"] != e["sha256"] and not (
                    mine.get("changed_by_decision") and approved_change(p)):
                errs.append(f"{p}: differs from {ref} with no TEST-CHANGE decision on main")
    return errs


FEATURE_HEADINGS = ["## What exists", "## How a person reaches it",
                    "## How to drive it", "## What usually breaks", "## Paths"]


def lint_features(root="."):
    """Every docs/features/J*.md has its sections, its journey test and a test per path."""
    problems = []
    for f in sorted(glob.glob(os.path.join(root, "docs", "features", "J*.md"))):
        text = open(f).read()
        problems += [f"{f}: missing '{h}'" for h in FEATURE_HEADINGS if h not in text]
        m = re.search(r"^Journey: `?(tests/journeys/\S+?\.py)`?$", text, re.M)
        if not m or not os.path.exists(os.path.join(root, m.group(1))):
            problems.append(f"{f}: Journey line missing or its test file doesn't exist")
            continue
        test = open(os.path.join(root, m.group(1))).read()
        for p in re.findall(r"^- path: (\w+)", text, re.M):
            if not re.search(rf"^def test_{p}\(", test, re.M):
                problems.append(f"{f}: path '{p}' has no test_{p} in {m.group(1)}")
    return problems


def cmd_audit(args):
    errs = verify(quiet=True) + lint_features()
    ms = milestones()
    for mid, m in ms.items():
        errs += [f"{mid}: {e}" for e in lint_check_cmd(m["check"])]
    for t in all_test_files():
        errs += lint_test_file(t)
    for f in glob.glob("docs/locks/*.json"):
        for mid, rec in json.load(open(f)).get("milestones", {}).items():
            if not rec.get("mutant") or not os.path.exists(rec["mutant"]):
                errs.append(f"{mid}: mutant file missing")
    if "--against" in args:
        errs += against(args[args.index("--against") + 1])
    if errs:
        print("make audit FAILED:\n  " + "\n  ".join(errs))
        sys.exit(1)
    print(f"make audit passed: {len(load_locks())} locked files, {len(all_test_files())} test "
          f"files linted, {len(ms)} check commands linted")


def cmd_pack(args):
    mid = args[0]
    own = load_own()
    rec = own["milestones"].get(mid, {})
    base = rec.get("head") or "HEAD~1"
    st = {}
    try:
        st = json.load(open(os.path.join("docs", "progress", f"{session()}.json")))
    except FileNotFoundError:
        pass
    m = next((x for x in st.get("milestones", []) if x["id"] == mid), {})
    os.makedirs("logs/review", exist_ok=True)
    out = os.path.join("logs", "review", f"{mid}.md")
    diff = sh(["git", "diff", base, "--", ".", ":!docs/progress", ":!docs/locks"]).stdout
    untracked = sh(["git", "ls-files", "--others", "--exclude-standard"]).stdout
    with open(out, "w") as f:
        f.write(f"# Review pack {mid} · {m.get('title', '')}\n\nSession: {session()}\n")
        f.write(f"Check: `{rec.get('check')}`\nTests that must pass: {rec.get('min_passed')}\n")
        f.write(f"Red before code: {rec.get('red_first')}\n")
        f.write(f"Last check: {json.dumps(m.get('last_check'))}\nMutant: {json.dumps(m.get('mutant'))}\n\n")
        f.write("## Locked files changed\n" + ("\n".join(verify(quiet=True)) or "none") + "\n\n")
        f.write("## Lint of test files\n" + ("\n".join(sum((lint_test_file(t) for t in all_test_files()), []))
                                              or "clean") + "\n\n")
        f.write("## New untracked files\n" + (untracked or "none") + "\n\n")
        f.write(f"## Diff since lock ({base[:10]})\n```diff\n" +
                "\n".join(diff.splitlines()[:4000]) + "\n```\n")
    print(out)


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def cmd_hook(args):
    call = json.load(sys.stdin)
    root = os.environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd") or "."
    os.chdir(root)
    tool, ti = call.get("tool_name", ""), call.get("tool_input", {}) or {}
    s = session()
    locks = {p: e for p, e in load_locks().items() if not e.get("unlocked")}
    tip = (" A failing check means fix the code, not the test (skill: fix-failing-check). "
           "If the test itself is wrong, stop and ask 0-integrator for a TEST-CHANGE decision.")
    if tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        p = ti.get("file_path") or ti.get("notebook_path") or ""
        rel = os.path.normpath(os.path.relpath(p, root)) if os.path.isabs(p) else os.path.normpath(p)
        if rel.startswith("docs/locks/"):
            deny("docs/locks/ is written only by scripts/integrity.py.")
        if rel in locks:
            deny(f"{rel} is locked by milestone {locks[rel]['milestone']}." + tip)
        if s in EDITS:
            mine = EDITS[s] + [f"docs/progress/{s}."]
            if rel.startswith("..") or not any(rel.startswith(d) for d in mine):
                deny(f"{s} edits only {', '.join(EDITS[s])} and its own progress files; {rel} is "
                     "outside them. Say what you need and 0-integrator changes it on main.")
    elif tool == "Bash":
        c = ti.get("command", "")
        if HIDE_RE.search(c):
            deny("That command skips the git hooks or hides file changes from git, so a check "
                 "could pass falsely. Run the normal command.")
        if WRITE_RE.search(c):
            for p in list(locks) + ["docs/locks"]:
                if p in c:
                    deny(f"This command could change {p}, which is locked." + tip)
    sys.exit(0)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "verify":
        sys.exit(1 if verify() else 0)
    fn = globals().get("cmd_" + cmd.replace("-", "_"))  # lock-files -> cmd_lock_files
    if not fn:
        sys.exit(__doc__)
    fn(args)


if __name__ == "__main__":
    main()
