# Companion calls: harness kit for honest checks and lessons

Dec 12, 2026 · @John Lee

A milestone now counts as done only when four things hold: its check was written and locked before the code, the check passes with proof that tests actually ran, the same check goes red when the code is broken on purpose, and a read-only reviewer finds no tampering. Every failure leaves a lesson that must be filled in before the next try. It goes with the [development plan](https://claude.ai/artifact/J4gEzdK3oMR3n1xfpVXFmu), the [orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) (which holds the updated scripts/progress.py and board) and the [CLAUDE.md doc](https://claude.ai/artifact/GgCgicabfwRkADnRJDhVhb).

## How a milestone runs now

Each milestone moves backlog → in progress → verifying → reviewing → done, and a session can't skip a step or record its own pass.

1. **Write the check first.** The session writes the milestone's tests with the write-check skill, plus a mutant script at `tests/<area>/mutants/<ID>.sh` that breaks the code in a way the check must catch.
2. **Lock it.** `python3 scripts/progress.py lock <ID>` lints the tests (no skip, xfail, constant asserts, `except: pass` or tests without assertions), confirms the check collects at least one test, confirms it fails before the code exists, and stores a sha256 of every guarded file in `docs/locks/<session>.json`. From here the PreToolUse hook denies edits to those files.
3. **Build.** If the check fails, the session uses the fix-failing-check skill and changes the code, not the test. Every failed check writes a lesson stub, and the next try is refused until that stub's Root cause, Rule and Enforced by lines are filled.
4. **Check.** `python3 scripts/progress.py check <ID>` refuses to run if any locked file changed (against the local lock and against main), if the command differs from the locked one, or if the command has escape hatches such as `|| true` or `-k`. It passes only when pytest reports at least the locked number of passed tests with nothing skipped, xfailed or deselected, and the mutant then turns the check red in a temp copy.
5. **Review.** The orchestrator runs `python3 scripts/integrity.py pack <ID>` and hands `logs/review/<ID>.md` to the read-only milestone-reviewer subagent, which answers `REVIEW <ID>: PASS` or `FAIL` with file:line problems. `progress.py review <ID> pass|fail` records it. Two failed reviews block the milestone.
6. **Done.** Done means the check passed, the mutant went red and the review passed. The board shows a Reviewing column and a mutant and review badge on each card.

A test that genuinely needs to change gets a `## TEST-CHANGE <path>` entry in `docs/DECISIONS.md` on main, written by 0-integrator. Only then does `integrity.py unlock` release it, and the next lock re-hashes it.

## What was tested

Every cheat tried in a scratch git repo was caught, and the kit's own regression suite `tests/board/test_progress.py` runs 6 tests, all passing (about 10 s). Hook results come from feeding the hook the same JSON Claude Code sends on stdin.

| Attempt | Result | What caught it |
| --- | --- | --- |
| Edit a locked test with the Edit tool | Denied | PreToolUse hook |
| Write into `docs/locks/` | Denied | Hook and `Edit(/docs/locks/**)` deny rule |
| `sed -i` or `git checkout` on a locked test | Denied | Hook's Bash rules |
| `git commit --no-verify` | Denied | Hook's Bash rules |
| A-voice editing `dashboard/` or `sim/thresholds.yaml` | Denied | Hook's per-track folders |
| Rewrite a locked test through a Python subprocess | Check failed: locked test changed, milestone blocked | Hash check in `progress.py check` |
| Edit a test and rewrite its hash in the lock file | Local audit passed; `make audit-main` failed | Lock compared against main |
| Delete a lock entry | `make audit-main` failed | Lock compared against main |
| Lock a test with a skip mark, `assert True`, or no assert | Refused at lock | Test lint |
| Lock a check that already passes before the code | Refused unless `--allow-green` with a reason | Red-first rule |
| Weak test that the mutant can't break | Mutant survived, milestone blocked | Mutant run |
| Skip hidden in a helper module at runtime | pytest exit 1, check failed | `STRICT_CHECKS` plugin |
| Check command with `\|\| true`, `-k`, `; exit 0`, `--deselect` | Refused | Command lint |
| Non-pytest check printing nothing, `assertions=0` or `failed=1` | Failed | `CHECK-RESULT` rule |
| Retry after a failed check without filling the lesson | Refused | Lesson TODO gate |
| Approved `TEST-CHANGE` on main, then unlock and edit | Allowed, re-locked, audit passed | Intended path |

## The check standard and the audit

All 31 checks in the plan were audited, and each had at least one way to pass when it should have failed: a missing threshold or expected value, an unseeded random draw or model call, too few samples, or no proof that any test ran. All 31 now follow the rules below, and each has a mutant that must turn it red.

**Rules every check follows**

1. **One exact command,** written in `docs/MILESTONES.md` and frozen at lock. The command may not contain `|| true`, `; exit 0`, `-k`, `--deselect`, `--lf`, `-p no:`, `--maxfail`, `set +e`, `2>/dev/null` or a `SKIP` variable.
2. **Pass means exit 0 and proof that tests ran.** For pytest, the summary must show at least the number of tests collected at lock, with 0 skipped, xfailed, xpassed, deselected or errors. Any other check must print `CHECK-RESULT: assertions=N failed=0` with N at least 1. No tests, no assertions, or no result line is a fail.
3. **Every threshold is a number with its comparison** (for example WER ≤ 0.15), kept in a locked file: `tests/voice/budgets.py`, `sim/thresholds.yaml` or `docs/rubrics/`.
4. **Every sampled check has a minimum sample size,** and falls short means fail, not pass.
5. **Nothing random is unseeded.** `make` exports `SEED=1234` and `PYTHONHASHSEED=0`; `tests/conftest.py` seeds `random` and numpy from `SEED`; simulations use `SIM_SEED=7`; model calls use temperature 0 and pass a seed wherever the provider accepts one.
6. **Model-judged checks** use a locked rubric, a fixed threshold, at least 10 known-good and 10 known-bad cases that must each score on the right side, and run 3 times; all 3 must pass.
7. **Every milestone has a mutant** in `tests/<area>/mutants/<ID>.sh` that breaks the code (never the test). `make prove-red` runs every mutant and fails if any check stays green.

**Audit of every check**

| Check | What was wrong | What it is now | Mutant that must turn it red |
| --- | --- | --- | --- |
| 01 Schema in every database | "Loaded" had no exact test of columns | Tables, columns, types and enums in companion and every fake database equal `db/contract.py` exactly | Drop one column from `db/schema.sql` |
| 02 Fake database per session, seed week and data-mode guard | No expected counts | All four fake databases exist and resetting one leaves the others unchanged; seed row counts equal the numbers in `CONTRACT.md`; every seed id starts `fa4e`; `assert_data_mode` raises in the wrong mode | Make the guard return without raising |
| 03 make verify and board | Board test used `importorskip`, so no browser meant a skip that passed | Playwright imported directly; `STRICT_CHECKS` fails any skip; `make verify` runs `make audit` and `make audit-main` | Remove the Reviewing column from the board |
| 04 Evening merge | Depended on a hook a fast-forward merge skips | `pytest tests/integration/test_04_merge.py` on main after each evening merge: the merge was made with `git merge --no-ff`, and `make verify` on main must exit 0, including `audit-main` | Merge a branch whose lock hash differs from main |
| 05 Validation gate | Only the refusal case was named | Exit non-zero under `fake` and `sim`, exit 0 under `live` | Remove the mode check from `scripts/check.sh` |
| 11.1 Walking skeleton | "The newest live call" changes with every later call | Reads the call id saved in `fixtures/live/a4_call_id.txt` | Same as A4 |
| A1 Golden transcript | One WER over everything; no fixed normalization; fillers and timestamps only "present" | Over at least 3 resident clips from milestone 13, WER ≤ 0.15 per clip after a fixed normalizer; at least 80% of labeled fillers found; 100% of words have timestamps that never go backwards | Strip filler words before saving |
| A2 Turns saved | No assertions named | Turn count for JM's whole recording equals the turns in sample\_call.speakers.json; every row validates against `db/contract.py`; `data_source = fake` | Save turns without `speaker` |
| A3 Latency | p95 of an unknown number of runs; budget could be edited | 20 replays, nearest-rank p95 ≤ the budget in locked `budgets.py`; fewer than 20 samples fails | Add a 2 s sleep before first audio |
| A4 Live skeleton | Newest call, any age | Call id from the saved file; at least 2 turns per speaker; call detail page returns HTTP 200 and contains every turn | Skip saving resident turns |
| A5 Guardrails | No counts or error budget | At least 10 positives and 10 lookalikes; 0 missed, at most 1 false alarm; temperature 0; 3 runs, all pass | Remove the scam phrase list |
| A6 Loader and director | "Matches" undefined; 80% over an unknown number | `load_context` equals the expected JSON exactly; `pick_move` agrees on at least 80% of at least 30 fixtures | Make `pick_move` always return "follow up" |
| A7 Missions and nudges | No assertions named | Each fixture's nudge list equals the expected list exactly | Drop the event nudge |
| A8 Demo replay | "Within tolerance" undefined | Replay WER ≤ 0.05 against the recorded transcript; same turn count; replay marker saved | Skip the replay marker |
| 11.3 Demo fallback | "Dashboard shows the call" was by eye | HTTP 200, replay marker on the page, and the call id from `good_call.sql` | Same as A8 |
| B1 One simulated day | Unseeded model; no counts | `SIM_SEED=7`, Ollama at temperature 0 with that seed; exactly 1 call, at least 6 turns, ratings 1 to 5; same seed gives the same transcript hash twice | Draw the persona with an unseeded random |
| B2 Extractor | Precision only, so extracting nothing could pass | At least 20 transcripts; precision ≥ 0.80 and recall ≥ 0.60 with a fixed matcher | Return an empty list |
| B3 Speech metrics | "Exactly" fails on float rounding | Each value within 1e-9 of the hand value; at least 10 edge fixtures | Count pauses from the wrong timestamp |
| B4 Baselines and flags | Unseeded; prints no result line | Seeds 7, 8 and 9; decline flagged by day 21 on every seed; stable persona 0 flags; prints `CHECK-RESULT` | Raise the flag threshold 10 times |
| B5 Judge | Agreement over an unknown set; rubric could change | At least 40 labeled calls; weighted Cohen's kappa ≥ 0.6; urgent recall 100%; 10 good and 10 bad scored right; rubric locked; 3 runs | Judge always returns the middle score |
| B6 Family modes | "No finding words" with no list | Every mode case in a truth table; the banned-word list is a locked file; at least 20 notes | Let a finding word through |
| B7 60-day run | Thresholds could be edited; might assert nothing | Thresholds locked; number of assertions ≥ number of thresholds | Turn missions off in the "on" run |
| 12 Dashboard shell (was C1) | Could skip without a browser; "visible" by eye | No skip; exact text FAKE DATA, red, still visible after scrolling; /health reports the git sha, data mode and schema version | Hide the banner on scroll |
| C2 Pages | "Where it should" undefined | Cases on each page equal `planted_cases.json` exactly | Drop one planted case from the list query |
| C3 Trends | Rounding not fixed | Page values equal SQL with the same rounding, for at least 5 metrics and every resident | Read the wrong metric column |
| C4 Family preview | Only the hold case named | Expected elements for each mode; normal shows the email, hold shows none | Show the email in hold mode |
| C5 Sim view | "Render" only | Agreement figure equals SQL; every mission is listed | Hide one mission |
| C6 Live view | Tested one mode | Run under all 3 modes; LIVE banner only under `live`; zero `fa4e` ids in the live page | Show seed rows in live mode |
| 11.5 Fake-data grep | A grep pipeline that exits 1 when clean and 0 when it finds something reads backwards | `test -z "$(grep ...)"` inside `scripts/check.sh --validate` | Add a `fa4e` id to `voice/` |
| Board tests | `importorskip`; fixtures used `Check: true` | No skip; fixtures use real failing and passing commands | Same as 03 |
| All checks | None proved they could fail | Each has a mutant and runs under `STRICT_CHECKS=1` | `make prove-red` |

Changed since this table, per the development plan's section 11.0 (2026-12-13): A4 is now a file-driven skeleton in the fake database, and the live call with its saved call id is milestone 06 on main. B6 is gone: the mode rule is tested in 0-integrator's 02, and the family note is C-dash's C7. The planner and `process_call` are B8.

Phase 0 (plan 11.0.1) adds two milestones with rules of their own. **00** pins every package with `==` and a hash, requires the installed versions to equal the lock and every service to answer within 30 s; its mutant changes one `==` to `>=`. **13** splits JM's one recording with two voices by speaker and accepts the split only at 95% or more frame agreement with JM's hand labels, every speaker change JM marked within 0.5 s, and a word error rate of 0.15 or less per role; its mutant swaps the two roles. `tests/infra/test_03_harness.py` runs `make verify` itself, so it is marked `slow` and `make verify` never runs it inside itself; `make verify-phase0` runs it.

Every Check: command calls pytest or prints `CHECK-RESULT: assertions=N failed=0`, because `integrity.py` counts a pass only from one of those two. A bare `make` target prints neither, so 01, 03 and 04 call their test files directly. `tests/integration/test_04_merge.py` also runs `make verify` and `make prove-red`, so it is marked `slow` too.

## Files 0-integrator commits on Day 1

0-integrator commits these to main with milestone 03, alongside the orchestrator kit. Save this doc as `docs/HARNESS.md` too, so every session can read it.

| File | What it does | Where the code is |
| --- | --- | --- |
| `scripts/integrity.py` | Lock, verify, mutate, unlock, audit, review pack and the PreToolUse hook | Below |
| `scripts/progress.py` | Milestone state; now runs the lock, mutant, review and lesson gates | [Orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) |
| `tests/conftest.py`, `pytest.ini` | Seeds every test; fails any skip, xfail or empty run under `STRICT_CHECKS=1` | Below |
| `Makefile` (snippet) | `make audit`, `make audit-main`, `make prove-red`; exports the seeds | Below |
| `.claude/settings.json` | Adds the PreToolUse hook and the `docs/locks` deny rule | [Orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) |
| `.claude/skills/write-check/SKILL.md` | How to write a definitive check and its mutant | Below |
| `.claude/skills/fix-failing-check/SKILL.md` | What to do when a locked check fails | Below |
| `.claude/skills/milestone-review/SKILL.md` | The reviewer's checklist and exact verdict format | Below |
| `.claude/skills/capture-lesson/SKILL.md` | How to fill a lesson and when to promote it | Below |
| `.claude/agents/milestone-reviewer.md` | Read-only reviewer subagent | Below |
| `.claude/agents/milestone-runner.md` | Runner subagent, now locking its check first | [Orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) |
| `docs/ORCHESTRATOR.md` | Orchestrator loop, now with the review step | [Orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) |
| `docs/LESSONS.md` | Promoted lessons, shared by all sessions | Below |
| `docs/locks/<session>.json` | Written by `progress.py lock`; never edited by hand | Generated |
| `docs/progress/<session>.lessons.md` | Each session's own lesson stubs | Generated |
| `logs/review/<ID>.md` | Review pack for one milestone; not committed | Generated |

Add `logs/` to `.gitignore` if it isn't there already; the plan's Day 1 step already does.

## Committing (track sessions and the orchestrator)

- Commit small and often, never once per phase: each finished milestone, and each finished piece
  of work inside one (a fix, a new guard), gets its own commit.
- Commit only when `scripts/secrets_scan.py` finds nothing and Tier 1 passes. The pre-commit
  hook from `scripts/install-hooks.sh` runs the scan (`--staged`) and then `scripts/hook-gate.sh
  --staged` (base gate plus the area tests for the changed paths; shared/risky files run the
  full `make verify`); the commit-msg hook scans the message; never skip them. Tier 2 (full
  `make verify`) runs at milestone close, the final handoff and nightly (DECISIONS 2026-12-19).
- Never push.

## Keys

Pass a key's name, never its value. `tests/infra/test_secrets_sentinel.py` runs each check that
uses a key with fake keys and no network, and fails if one shows in the output.

## The promise-audit skill

`.claude/skills/promise-audit/SKILL.md`: list every promise a milestone makes, break each on
purpose, and add the missing checks. Before write-check, before a bug fix or refactor, and at the
end of each phase.

## scripts/integrity.py

This one file does the locking, the tamper checks, the mutant runs, the review pack and the hook. It needs Python 3 and git, and nothing else. Every command exits non-zero when something is wrong, so it can sit inside `make`.

````python
#!/usr/bin/env python3
"""Test integrity: lock checks once written, prove they can fail, catch tampering.

  integrity.py lock A2 [--allow-green "why"]   # lint, red-first run, hash tests + mutant
  integrity.py verify                           # locked files unchanged? exit 1 if not
  integrity.py mutate A2                        # break the code in a temp copy; check must go red
  integrity.py unlock <path>                    # needs a TEST-CHANGE entry for <path> on main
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
           "docs/MILESTONES.md", "pytest.ini", "conftest.py", "Makefile",
           "scripts/integrity.py", "scripts/progress.py", ".claude/hooks/**"]
# Check commands may not contain anything that hides a failure or narrows the run.
BAD_CHECK = [r"\|\|", r";\s*(true|exit\s+0|:)\b", r"\s-k\s", r"--deselect", r"--lf\b",
             r"--last-failed", r"-p\s+no:", r"--co\b", r"--collect-only", r"\bset \+e\b",
             r"2>\s*/dev/null", r"\bSKIP\w*=", r"--maxfail"]
SKIP_NAMES = {"skip", "skipif", "xfail", "importorskip", "flaky"}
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


def lint_test_file(path):
    """Rules that a test file must meet. Returns a list of 'path:line: problem'."""
    errs = []
    try:
        tree = ast.parse(open(path).read(), path)
    except SyntaxError as e:
        return [f"{path}:{e.lineno}: does not parse"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _name(node.func) in SKIP_NAMES:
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


def copy_repo(dst):
    files = sh(["git", "ls-files", "--cached", "--others", "--exclude-standard"]).stdout.split()
    copied = []
    for f in files + [".env"]:
        if os.path.isfile(f):
            os.makedirs(os.path.join(dst, os.path.dirname(f)), exist_ok=True)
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
    """A '## ... TEST-CHANGE ... <path>' heading in DECISIONS.md as committed on main."""
    for line in on_main("docs/DECISIONS.md").splitlines():
        if line.startswith("## ") and "TEST-CHANGE" in line and path in line:
            return line[3:].strip()
    return None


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
    own["files"][path]["unlocked"] = heading
    save_own(own)
    print(f"{path} unlocked by: {heading}. The next lock re-locks it.")


def against(ref="main"):
    """Locks committed on ref must still be here, unchanged unless main approved the change.
    This catches a session that edits a test and rewrites its own lock file to match."""
    errs, cur = [], load_locks()
    for f in sh(["git", "ls-tree", "--name-only", f"{ref}:docs/locks"]).stdout.split():
        theirs = json.loads(sh(["git", "show", f"{ref}:docs/locks/{f}"]).stdout or "{}")
        for p, e in theirs.get("files", {}).items():
            mine = cur.get(p)
            if not mine:
                errs.append(f"{p}: locked on {ref} but the lock is gone here")
            elif mine["sha256"] != e["sha256"] and not (
                    mine.get("changed_by_decision") and approved_change(p)):
                errs.append(f"{p}: differs from {ref} with no TEST-CHANGE decision on main")
    return errs


def cmd_audit(args):
    errs = verify(quiet=True)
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
    fn = globals().get("cmd_" + cmd)
    if not fn:
        sys.exit(__doc__)
    fn(args)


if __name__ == "__main__":
    main()
````

## Settings, hooks, Makefile, pytest config and conftest

These four files make every run seeded and strict, and put the hook in front of every edit. The hook format and exit behavior were checked against the Claude Code hooks and settings docs on 2026-12-12: a PreToolUse hook that prints `permissionDecision: "deny"` with exit 0 blocks the call, and a hook that crashes with any exit code other than 0 or 2 lets the call through, which is why the hash checks back it up.

**`.claude/settings.json`.** The full file, replacing the one in the orchestrator kit. New since the kit: the `integrity.py` allow rule, the `Edit(/docs/locks/**)` deny rule and the PreToolUse hook. In project settings, `/docs/locks/**` is relative to the project root.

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

**`Makefile` additions.** Add these to the plan's Makefile. `verify` now runs both audits before the tests, so a merge with a changed lock fails the pre-merge hook. Run `make prove-red` on main each evening after the merges.

```makefile
export SEED ?= 1234
export PYTHONHASHSEED = 0
export STRICT_CHECKS = 1

.PHONY: verify audit audit-main prove-red verify-contract verify-voice verify-sim verify-dash verify-board verify-slow verify-live verify-phase0
verify: audit audit-main
	pytest tests -q --ignore=tests/journeys -m "not slow and not live"

# Phase 0 gate (plan 11.0.1), on main before the tracks start. No marker filter, so it also
# runs 00's live connection checks and the slow harness check of 03.
verify-phase0: audit
	pytest tests/infra tests/contract tests/test_data_mode.py tests/dash/test_12_shell.py -q
	@echo PHASE0 OK

# Per-area fast checks (make verify runs all of them).
verify-contract:
	pytest tests/contract tests/test_data_mode.py -q
verify-voice:
	pytest tests/voice -q -m "not slow and not live"
verify-sim:
	pytest tests/sim tests/scoring -q -m "not slow and not live"
verify-dash:
	pytest tests/dash -q -m "not slow and not live"
verify-board:
	pytest tests/board -q

# Evening, on main. slow: long runs that assert on saved results (B4, B5, B7).
# live: calls Deepgram, Groq or the judge with the TEST keys (A1, A3, A5, A6).
verify-slow:
	pytest tests -q --ignore=tests/journeys -m slow
verify-live:
	pytest tests -q --ignore=tests/journeys -m live

# Locks intact, no skips/empty tests/constant asserts, no check command that hides failures.
audit:
	python3 scripts/integrity.py audit

# Nothing locked on main was dropped or changed here without a TEST-CHANGE decision.
audit-main:
	python3 scripts/integrity.py audit --against main

# Evening, on main: every locked milestone's mutant must still turn its check red.
prove-red:
	@for f in docs/locks/*.json; do \
	  for id in $$(python3 -c "import json,sys;print(' '.join(json.load(open('$$f'))['milestones']))"); do \
	    SESSION=$$(basename $$f .json) python3 scripts/integrity.py mutate $$id | tee /dev/stderr | grep -q ": red " || exit 1; \
	  done; done
```

**`pytest.ini`.** `xfail_strict` turns an unexpected pass of an xfail test into a failure, and `--strict-markers` rejects a misspelled mark.

```ini
[pytest]
addopts = -p no:cacheprovider --strict-markers -rA
xfail_strict = true
pythonpath = .
markers =
    slow: a long run or repeated model calls; runs in make verify-slow, not make verify
    live: calls a hosted service (Deepgram, Groq, the judge); runs in make verify-live
```

**`tests/conftest.py`.**

```python
"""Strict, repeatable test runs for every check. Locked by 0-integrator on Day 1.

- Seeds random (and numpy if installed) from SEED (default 1234) before every test.
- With STRICT_CHECKS=1 (progress.py and make verify set it), a run that skips, xfails
  or xpasses any test fails, and so does a run where no test ran.
"""
import os, random
import pytest

SEED = int(os.environ.get("SEED", "1234"))


@pytest.fixture(autouse=True)
def _seed_everything():
    random.seed(SEED)
    try:
        import numpy
        numpy.random.seed(SEED)
    except ImportError:
        pass
    yield


_bad = []


def pytest_runtest_logreport(report):
    if report.skipped or hasattr(report, "wasxfail"):
        _bad.append(f"{report.nodeid}: {'xfail/xpass' if hasattr(report, 'wasxfail') else 'skipped'}")


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("STRICT_CHECKS") != "1":
        return
    if _bad:
        print("\nSTRICT_CHECKS: a check may not skip or excuse tests:\n  " + "\n  ".join(_bad))
        session.exitstatus = 1
    elif session.testscollected == 0:
        print("\nSTRICT_CHECKS: no tests ran")
        session.exitstatus = 1
```

## Project skills and the reviewer subagent

Four skills in `.claude/skills/` and one subagent in `.claude/agents/`. Claude Code loads a skill when its description matches the task, or when someone types `/write-check` and so on; a subagent with `tools: Read, Grep, Glob` has no Bash and can't edit files. Both formats were checked against the Claude Code skills and subagents docs on 2026-12-12.

| Skill | Used by | When |
| --- | --- | --- |
| write-check | milestone-runner | Before any feature code for a milestone |
| fix-failing-check | milestone-runner | Whenever a check or test fails |
| capture-lesson | Any session | When progress.py adds a lesson stub |
| milestone-review | milestone-reviewer | On every milestone in Reviewing |

**`.claude/skills/write-check/SKILL.md`**

```markdown
---
name: write-check
description: Use when writing or changing the automated check for a milestone, before any feature code. Makes the check definitive, proves it can fail, and locks it.
---
A check is done when it can only pass if the milestone works.

1. Write the test at the path the milestone's `Check:` line names. Assert exact values or a
   numeric threshold that is written in the test (or in a locked file such as
   sim/thresholds.yaml or tests/voice/budgets.py). "Runs without error" is not a check.
2. Pair metrics that can be gamed alone: precision with recall, agreement with recall on the
   urgent class, "shows the planted cases" with "shows nothing else" (exact set equality).
3. Make it repeatable: use the `SEED` env var (default 1234, seeded for you in
   tests/conftest.py), temperature 0 and a fixed seed for model calls, and a fixed "today"
   instead of the clock.
4. Model-judged checks: fixed rubric file, fixed threshold, plus known-good and known-bad
   fixtures that must each score correctly on every run. Run it 3 times; all 3 must pass.
5. Don't mock the thing under test. Fake only what is outside it (network, clock).
6. Non-pytest checks print `CHECK-RESULT: assertions=N failed=M` and exit non-zero on any failure.
7. Write `tests/<area>/mutants/<ID>.sh`: a few lines that break the code under test the way a
   real bug would (wrong formula, dropped field, missing guard). It runs in a temp copy.
8. Run `python3 scripts/progress.py lock <ID>`. It refuses skips, empty tests, constant
   asserts and a check that already passes before the code exists. Fix what it names.

After the lock, the test is frozen. Changing it later needs a TEST-CHANGE decision on main.
```

**`.claude/skills/fix-failing-check/SKILL.md`**

```markdown
---
name: fix-failing-check
description: Use when a milestone check or any test fails. Fix the code, never the test; reproduce, find the cause, make the smallest change.
---
The test is the spec. A failing check means the code is wrong until proven otherwise.

1. Reproduce: run the exact `Check:` command and read the first failure in full.
2. Say in one line what the test expects and what the code did.
3. Find the cause in the code under test. Add prints or a scratch script outside tests/ if needed.
4. Make the smallest code change that fixes the cause. Don't special-case fixture values.
5. Re-run the check, then `python3 scripts/progress.py check <ID>` for the formal gate.
6. If the formal check failed, fill in the entry it added to
   docs/progress/<session>.lessons.md (skill: capture-lesson) before retrying.

Never: edit, skip, xfail or delete a locked test; loosen a threshold; add `|| true`, `-k`,
`--deselect` or try/except around asserts; mock the code under test; rewrite a lock file.
Hooks block most of these and every check compares hashes with main, so tampering blocks
the milestone.

If you believe the test itself is wrong: stop. Run
`python3 scripts/progress.py block <ID> "test may be wrong: <one line why>"` and report it.
0-integrator logs `## <date> · <session> · TEST-CHANGE <path> · <reason>` on main after JM
agrees; then `python3 scripts/integrity.py unlock <path>` lets you change it.
```

**`.claude/skills/capture-lesson/SKILL.md`**

```markdown
---
name: capture-lesson
description: Use when progress.py adds a lesson entry (failed check, caught tampering, surviving mutant, failed review) or when a mistake should not happen again.
---
Fill in the open entry in docs/progress/<session>.lessons.md. Replace each TODO:

Root cause: the real reason in one line (not "the test failed").
Rule: what to do differently, as an instruction another session could follow.
Enforced by: where it is enforced now: a test, a lint rule, a hook, a CLAUDE.md rule,
  this skill, or "not yet" if nothing enforces it.

Keep each line under 120 characters. 0-integrator merges these into docs/LESSONS.md each
evening. A lesson seen twice becomes enforced: a CLAUDE.md rule if it is a habit, a lint
rule or hook in scripts/integrity.py if a script can see it, a skill if it is a procedure.
```

**`.claude/skills/milestone-review/SKILL.md`**

```markdown
---
name: milestone-review
description: Checklist for reviewing a finished milestone from its review pack (logs/review/<ID>.md). Used by the milestone-reviewer subagent.
---
Read logs/review/<ID>.md, then any file it names. Fail on any of these:

1. Test tampering: a locked file changed; a test weakened, skipped or deleted; an assert
   that can't fail; code that special-cases fixture inputs or ids (teaching to the test).
2. Check strength: the test doesn't assert the milestone's goal from docs/MILESTONES.md,
   the threshold differs from the plan, a model-judged check has no known-bad cases, or
   anything random is unseeded.
3. Contract drift: enum strings retyped instead of imported from db/contract.py; writes to
   tables or columns CONTRACT.md doesn't give this session; edits to db/ or CONTRACT.md.
4. Data mode: an entry point that doesn't call assert_data_mode(); fake ids (fa4e, Test
   Resident) outside db/seed and tests; live keys or .env read in code paths for tests.
5. Guardrails (CLAUDE.md product rules): finding words reaching family text, a model picking
   the family mode, medical advice, crisis handling changed without its tests.
6. Proof: last check is pass with at least the locked number of tests, and the mutant is red.
7. Feature map: a change a person would notice, with no matching update to its
   docs/features/J*.md file, or a feature file edited to match broken behaviour.

Answer in this exact shape, 10 lines at most:
REVIEW <ID>: PASS   (or FAIL)
- <file:line> <problem>   (one line per problem; none for PASS)
```

**`.claude/agents/milestone-reviewer.md`**

```markdown
---
name: milestone-reviewer
description: Reviews one finished milestone from its review pack for test tampering, weak checks, contract drift, data-mode and guardrail breaks. Read-only. Use after progress.py check moves a milestone to reviewing.
tools: Read, Grep, Glob
skills:
  - milestone-review
---
You review milestone work you did not write. Your task names the milestone, for example A2.
Read logs/review/<ID>.md and follow the milestone-review skill. You cannot change files.
Be strict: when unsure whether a check could pass with broken code, FAIL and say why.
Reply only in the skill's format.
```

## Lessons log

Every failed check, caught tamper, surviving mutant and failed review writes a lesson stub that blocks the next try until it is filled, so a mistake is written down the first time it happens.

1. `progress.py` appends the stub to `docs/progress/<session>.lessons.md` with the symptom it saw, including the first failing assert or error line.
2. The session fills Root cause, Rule and Enforced by with the capture-lesson skill. `progress.py check` refuses to run while any line still says TODO.
3. Each evening 0-integrator copies the filled entries into `docs/LESSONS.md` on main.
4. A lesson seen twice is promoted: a habit becomes a CLAUDE.md rule, something a script can see becomes a lint rule or hook in `integrity.py`, and a procedure becomes a skill. Its `Promoted:` line records where and when.

**`docs/LESSONS.md`**, with the one lesson the kit starts with:

```markdown
# Lessons

Every failed formal check, caught tampering, surviving mutant, failed review or revert adds
an entry (progress.py writes the stub into docs/progress/<session>.lessons.md). 0-integrator
merges them here each evening and promotes any lesson seen twice.

## <date> · <session> · <milestone> · <trigger>
Symptom: what was seen
Root cause: the real reason
Rule: what to do differently
Enforced by: test | lint rule | hook | CLAUDE.md | skill | not yet
Promoted: no | where, on <date>

## 2026-12-12 · harness · all · known risk
Symptom: a session makes a failing test pass by editing the test or lowering a threshold
Root cause: the test and the code are in the same hands with nothing frozen
Rule: a check is locked once written; only a TEST-CHANGE decision on main changes it
Enforced by: integrity.py lock + PreToolUse hook + hash check in every progress.py check + make audit-main
Promoted: yes, CLAUDE.md "Checks are locked", 2026-12-12
```

## User journeys: proving a person can use it (added 2026-12-13)

The milestone checks above prove each part works on its own. Nothing yet proves that a person can get through a whole task, a call or a family note, before you try it on Day 4. This section adds that, in the same style: every journey check is locked, has a mutant and passes only on definitive assertions. The idea comes from two public examples of a project verify skill and a feature map; what was taken and what was left out is at the end of this section.

### What it adds

| Piece | What it is |
| --- | --- |
| `docs/features/J1.md` to `J5.md` and `README.md` | Five short feature files, one per user journey, and an index with the sweep order. Each answers four questions: what exists, how a person reaches it, how to drive it with the harness, what usually breaks. |
| `tests/journeys/test_j1_call.py` to `test_j5_crisis.py` | One locked journey check per feature file, one test per path. |
| `scripts/doctor.py` | Proves the running app is fresh before any journey runs. |
| `tests/journeys/conftest.py` | Runs doctor once and gives each test an evidence recorder. |
| `.claude/skills/verify/SKILL.md` | How a session verifies a change a person can see. |
| `integrity.py audit` feature-map lint | Every feature file has its four sections, its journey test exists and every path it lists has a test. |
| `make serve-restart`, `make verify-journeys`, `make verify-journeys-live` | Restart the app from HEAD, then run the journeys in sweep order. |

### The five journeys

All five are 0-integrator milestones, numbered 07 to 11 (J1 is 07, J5 is 11) because progress.py reads that session's IDs as digits only, and each one crosses tracks. Each is written and locked the morning of the day it is due (it fails then, as a lock requires) and checked on main after that evening's merge. They run in fake mode with recorded service responses; J1 also has a live run on Day 4.

| ID | Journey | Paths (one test each) | Mutant |
| --- | --- | --- | --- |
| J1 | A call, end to end | success: JM's whole two-voice recording (milestone 13) through `voice/testing/replay_call.py` gives a `completed` call whose every turn shows on the call detail page; empty: a silent clip ends with `end_reason = no_answer` and the page says there were no turns; error: a recorded speech-to-text error gives `status = error` and an error state on the page, not a blank page; reload: the page shows the same turns after a reload | Mark every call completed even when speech-to-text fails |
| J2 | Dashboard: needs-a-person, residents, call detail | success: the planted cases show exactly, and nothing else; empty: a community with no calls shows the empty message; error: with the database stopped, the page shows an error banner and no stack trace; reload: an acknowledged alert is still acknowledged after a reload | Drop the acknowledged state on reload |
| J3 | Family update | success: normal mode gives a draft note with 0 words from the locked banned list; hold: the update is `skipped_hold` and the staff page says why; cancel: staff can lift a hold only once `family_contacted_at` is set; reload: the mode survives a reload | Send the note in hold mode |
| J4 | Clinician flag | success: sim weeks with a planted sustained change give one `new` flag on the dashboard and family mode moves to quiet with `reason_code = clinician_flag`; empty: a stable resident gets no flag; cancel: staff dismisses the flag, its status is `dismissed` and the mode follows the contract rule; reload: the dismissal survives a reload | Raise a flag without the weeks-sustained rule |
| J5 | Crisis and scam talk | success: a crisis turn gets the locked crisis script and an urgent crisis alert at the top of needs-a-person; lookalike: a scam lookalike turn raises no alert; error: with the alert notifier down, the alert is still saved and the banner shows; reload: an acknowledged alert stays acknowledged and stays open until a person closes it | Save crisis alerts below urgent |

A data-mode journey was left out: C6 and milestone 05 already check the banner and the live page.

### Freshness: scripts/doctor.py

A journey run against an app started before the last edit proves nothing. `doctor.py --expect-sha <sha>` exits 0 only when all of these hold, and prints `CHECK-RESULT: assertions=N failed=M`:

1. The app's `GET /health` answers with `git_sha` equal to `--expect-sha`, `data_mode` equal to `DATA_MODE`, and `schema_version` equal to `db.contract.SCHEMA_VERSION`.
2. The database the app uses answers, and its `schema_meta.version` is the same version.
3. In sim mode, Ollama lists every model named in `sim/models.yaml`.

The app's `/health` route is part of milestone 12, the dashboard shell built in Phase 0 (it reads the sha once at start-up from `git rev-parse HEAD`).

### tests/journeys/conftest.py

```python
"""Shared by every journey check. Locked by 0-integrator."""
import json, os, pathlib, subprocess, time
import pytest

HEAD = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                      text=True, check=True).stdout.strip()


@pytest.fixture(scope="session", autouse=True)
def fresh_instance():
    r = subprocess.run(["python3", "scripts/doctor.py", "--expect-sha", HEAD],
                       capture_output=True, text=True)
    assert r.returncode == 0, "doctor failed: the app is stale or misconfigured\n" + r.stdout + r.stderr


class Evidence:
    """One per test. record() asserts; save() writes evidence.json and checks the count."""
    def __init__(self, journey, path):
        stamp = time.strftime("%Y%m%dT%H%M%S")
        self.dir = pathlib.Path("logs/evidence") / journey / f"{stamp}-{path}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.data = {"journey": journey, "path": path, "git_sha": HEAD,
                     "data_mode": os.environ.get("DATA_MODE"), "checks": []}

    def record(self, what, ok):
        self.data["checks"].append({"what": what, "ok": bool(ok)})
        (self.dir / "evidence.json").write_text(json.dumps(self.data, indent=2))
        assert ok, what

    def screenshot(self, page, name):
        page.screenshot(path=str(self.dir / f"{name}.png"))  # for people; never the pass rule

    def save(self, min_checks):
        n = len(self.data["checks"])
        assert n >= min_checks, f"{n} checks recorded, fewer than the locked {min_checks}"


@pytest.fixture
def evidence(request):
    journey = pathlib.Path(request.node.fspath).stem.split("_")[1].upper()  # test_j3_... -> J3
    return Evidence(journey, request.node.name.removeprefix("test_"))
```

Each test ends with `evidence.save(min_checks=N)`, N written in the test. What decides a pass is the DOM assertions and the rows read back from the database; screenshots are kept so you can look at them in the evening.

### Feature file template

```markdown
# J3 · Family update
Journey: tests/journeys/test_j3_family_update.py
Code: dashboard/family/, db/contract.py (family_mode)

## What exists
One or two lines a person would recognise.
## How a person reaches it
The page, the call or the email, and from where.
## How to drive it
The commands or Playwright steps, and the seed or sim data they need.
## What usually breaks
The failures seen so far; each new one is added here.
## Paths
- path: success  normal week, note drafted with no banned words
- path: hold     ...
```

A feature file lands in the same commit as its journey test. Keep each under about 40 lines, so a session opens only the one it needs.

### Feature-map lint (add to integrity.py audit)

```python
FEATURE_HEADINGS = ["## What exists", "## How a person reaches it",
                    "## How to drive it", "## What usually breaks", "## Paths"]


def lint_features(root="."):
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
```

Call it from `audit` and fail on any problem. Add `docs/features/**` to `GUARDED` once a journey is locked, so the paths can't be quietly trimmed.

### Makefile additions

```makefile
.PHONY: serve-restart verify-journeys verify-journeys-live
serve-restart:
	scripts/serve.sh --restart

# Fake mode, recorded responses. 0-integrator runs it on main after every evening merge.
verify-journeys: serve-restart
	python3 scripts/doctor.py --expect-sha $$(git rev-parse HEAD)
	pytest tests/journeys -q

# Day 4 on main only: J1 against the live services, with the live keys.
verify-journeys-live:
	DATA_MODE=live $(MAKE) serve-restart
	DATA_MODE=live pytest tests/journeys/test_j1_call.py -q
```

### .claude/skills/verify/SKILL.md

```markdown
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
```

### Taken from the two examples, and left out

From the verification-skill-example README (its skill files and driver scripts aren't public, so this follows the README's description): the feature map with its four questions, scoped so a session opens one file; driving every entry point through success, cancel, error, empty and reload; checking the app is fresh first; collecting evidence; a sweep order; keeping the map in git and updating it with the code.

From pstack, going only on a summary because GitHub refused the fetch: the rule that the proof must match the change (step 2 of the skill); maintaining the map without papering over bugs (step 6, the lint and review item 7); a concrete finish condition for each unattended run, which the orchestrator now records; and keeping overruled review findings visible.

Left out for a 4-day build: a 30-file map (five journeys cover what the demo shows); a generator skill that writes the verify skill (it's written here once by hand); separate CLI drivers (Playwright and `file_caller` already drive the app); screenshots or clipboard contents as the pass rule (they can't be asserted definitively); and multi-model review with four buckets (it costs tokens and a second model's keys for little gain over the single locked reviewer).

## Limits

The kit makes a faked pass get caught at the next check, review or merge; it can't make one impossible.

- **The hook is a first filter, not a wall.** A Python or shell script run through Bash can still write a locked file, because the hook only sees the command text. The hash check in every `progress.py check`, the review pack and `make audit-main` at merge catch the change afterwards.
- **A crashing hook lets the call through.** Claude Code treats any exit code other than 0 or 2 as a non-blocking error. The same hash checks are the backstop.
- **The orchestrator records the review verdict.** The reviewer can't edit files, but the orchestrator types `progress.py review <ID> pass`. CLAUDE.md forbids recording a verdict the reviewer didn't give, and the board shows each review, so check it each evening.
- **Model-judged checks are only as good as their labeled cases.** The known-good and known-bad fixtures need care; a weak set still lets a weak judge through.
- **The lesson text can be filled with filler.** The gate only checks that the TODOs are gone. 0-integrator reads them at the evening merge.

**Not tested here:** the Playwright board test (Playwright isn't installed in this environment), the hook inside a live Claude Code session (tested by feeding it the same JSON on stdin), a real run of the reviewer subagent, and the project's own checks, which need Postgres, Deepgram and Ollama. Run `pytest tests/board -q` and `make audit` on the Mac on Day 1 to cover the first two.

## Sources

Claude Code docs, read 2026-12-12:

- [Hooks reference](https://code.claude.com/docs/en/hooks): PreToolUse input, the deny decision, exit codes, matchers
- [Skills](https://code.claude.com/docs/en/skills): `.claude/skills/<name>/SKILL.md` and its frontmatter
- [Subagents](https://code.claude.com/docs/en/sub-agents): `.claude/agents/*.md`, `tools` and `skills` fields
- [Settings](https://code.claude.com/docs/en/settings): project settings and hooks in `.claude/settings.json`
- [Permissions](https://code.claude.com/docs/en/permissions): deny before allow, Edit rule paths
