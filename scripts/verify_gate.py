#!/usr/bin/env python3
"""Tier 1 change-scoped verify gate (JM's decision 2026-12-19): run the area tests a change
set needs instead of the full 15-minute make verify on every commit and merge.

  scripts/hook-gate.sh [--staged|--merge|--auto]   runs the base gate (both audits, root
                                                   tests, tests/infra, tests/contract), then
                                                   this script for the area tests
  python3 scripts/verify_gate.py [--staged|--merge|--auto|--base REF]
                                 [--paths PATH ...] [--dry-run] [--full]
  make verify-gate                                 the whole Tier 1 gate for the current change
                                                   set (hook-gate.sh --auto)

Changed paths:
  --staged   what the commit about to be made stages (pre-commit hook)
  --merge    everything that differs between HEAD and MERGE_HEAD (pre-merge-commit hook)
  --base REF the merge-base of REF and HEAD up to the working tree (a branch against main)
  --auto     merge if MERGE_HEAD exists, else staged if anything is staged, else --base main
             on a track branch, else HEAD~1 on main
  --paths    name the changed paths yourself (dry runs, tests)

What runs (the plan):
  - a shared or risky file forces the FULL suite (make verify): db/contract.py, db/schema.sql,
    db/seed/**, any conftest.py, pytest.ini, Makefile, requirements*, scripts/integrity.py,
    scripts/check_run.py, scripts/progress.py, scripts/secrets_scan.py, scripts/hook-gate.sh,
    scripts/verify_gate.py, scripts/install-hooks.sh, .claude/**, docs/rubrics/**, fixtures/**
  - a code path that maps to no area also forces the full suite (safe default)
  - area map: voice/ tests/voice/ -> verify-voice; sim/ scoring/ tests/sim/ tests/scoring/ ->
    verify-sim; dashboard/ tests/dash/ -> verify-dash (+ the dashboard/web vitest suite and
    build when dashboard/web/ changed); db/ tests/contract/ CONTRACT.md -> verify-contract;
    board/ tests/board/ scripts/board_server.py scripts/board.sh -> verify-board
  - already in the base gate, no extra target: tests/test_*.py, tests/infra/,
    tests/contract/; not run by make verify at all: tests/journeys/, tests/integration/
  - docs only (docs/**, *.md outside an area, logs/) runs no area tests

Tier 2 (full make verify) stays at milestone close, the final handoff and nightly.
Never skips the audits or the secrets scan: the audit runs in hook-gate.sh before this
script, and the pre-commit hook runs scripts/secrets_scan.py --staged first.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Shared or risky files: a change here can affect every area, so the full suite runs.
RISKY_FILES = {
    "db/contract.py", "db/schema.sql", "tests/conftest.py", "conftest.py", "pytest.ini",
    "Makefile", "requirements.lock", "requirements.txt", "requirements-dev.txt",
    "scripts/integrity.py", "scripts/check_run.py", "scripts/progress.py",
    "scripts/secrets_scan.py", "scripts/hook-gate.sh", "scripts/verify_gate.py",
    "scripts/install-hooks.sh", "scripts/seed.py", "scripts/seed_story.py",
    "scripts/seed_cohort.py", "scripts/seed_history.py",
}
RISKY_PREFIXES = (".claude/", "db/seed/", "docs/rubrics/", "fixtures/", ".github/")

# Areas in canonical run order: (name, path prefixes, make target).
AREAS = [
    ("voice", ("voice/", "tests/voice/"), "verify-voice"),
    ("sim", ("sim/", "scoring/", "tests/sim/", "tests/scoring/"), "verify-sim"),
    ("dash", ("dashboard/", "tests/dash/"), "verify-dash"),
    ("contract", ("db/", "tests/contract/", "CONTRACT.md"), "verify-contract"),
    ("board", ("board/", "tests/board/", "scripts/board_server.py", "scripts/board.sh"),
     "verify-board"),
]
WEB_PREFIX = "dashboard/web/"

# Paths the base gate already runs (tests/test_*.py, tests/infra, tests/contract) or that
# make verify never runs (journeys, live integration); they add no area target.
BASE_COVERED = ("tests/infra/", "tests/contract/", "tests/journeys/", "tests/integration/")
DOC_PREFIXES = ("docs/", "logs/", "redesign/")


def is_risky(path):
    return (path in RISKY_FILES or path.startswith(RISKY_PREFIXES)
            or os.path.basename(path) == "conftest.py")


def plan(changed):
    """Map changed paths to the Tier 1 plan: {full, reason, targets, web, notes}."""
    full_reason, notes = None, []
    areas, web = set(), False
    for raw in changed:
        path = raw.strip().replace("\\", "/")
        while path.startswith("./"):
            path = path[2:]
        if not path:
            continue
        if is_risky(path):
            full_reason = full_reason or f"{path} is a shared/risky file"
            continue
        if path.startswith(BASE_COVERED) or (
                path.startswith("tests/") and path.count("/") == 1 and path.startswith("tests/test_")):
            notes.append(f"{path}: base gate")
            continue
        hit = next((name for name, prefixes, _ in AREAS if path.startswith(prefixes)), None)
        if hit:
            areas.add(hit)
            if path.startswith(WEB_PREFIX):
                web = True
            continue
        if path.startswith(DOC_PREFIXES) or path.endswith(".md"):
            notes.append(f"{path}: docs only")
            continue
        full_reason = full_reason or f"{path} maps to no area"
    if full_reason:
        targets = ["verify"]
    else:
        targets = [target for name, _, target in AREAS if name in areas]
    return {"full": bool(full_reason), "reason": full_reason, "targets": targets,
            "web": web, "notes": notes}


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout


def changed_paths(mode, base=None):
    """The changed paths for a mode; None when git cannot tell (the caller then runs full)."""
    if mode == "merge":
        out = git("diff", "--name-only", "HEAD", "MERGE_HEAD")
        return out.split() if out is not None else None
    if mode == "staged":
        out = git("diff", "--cached", "--name-only")
        return out.split() if out is not None else None
    if mode == "base":
        ref = base or "main"
        mb = git("merge-base", ref, "HEAD")
        if mb is None:
            return None
        out = git("diff", "--name-only", mb.strip())
        return out.split() if out is not None else None
    # auto
    if git("rev-parse", "-q", "--verify", "MERGE_HEAD") is not None:
        return changed_paths("merge")
    staged = git("diff", "--cached", "--name-only")
    if staged is None:
        return None
    if staged.strip():
        return staged.split()
    branch = (git("branch", "--show-current") or "").strip()
    if branch and branch != "main" and git("rev-parse", "-q", "--verify", "main") is not None:
        return changed_paths("base", "main")
    out = git("diff", "--name-only", "HEAD~1")
    if out is None:
        return None
    return out.split()


def ensure_web_modules():
    """dashboard/web/node_modules is gitignored; link a sibling worktree's when this checkout
    has none. Returns the link created (to remove afterwards) or None."""
    nm = os.path.join(ROOT, "dashboard", "web", "node_modules")
    if os.path.isdir(nm):
        return None
    src = os.environ.get("WEB_NODE_MODULES") or os.path.join(
        os.path.dirname(ROOT), "companion-dash", "dashboard", "web", "node_modules")
    if not os.path.isdir(src):
        sys.exit("verify-gate: dashboard/web/node_modules not found (run npm ci in "
                 "dashboard/web or set WEB_NODE_MODULES); cannot run the vitest suite")
    os.symlink(src, nm)
    return nm


def run(cmd, cwd):
    print(f"verify-gate: run: {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        print(f"verify-gate: FAILED ({' '.join(cmd)} exited {r.returncode})", file=sys.stderr)
        sys.exit(r.returncode)


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--base", metavar="REF")
    ap.add_argument("--paths", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args(argv)
    mode = "merge" if a.merge else "staged" if a.staged else "base" if a.base else "auto"
    if a.paths is not None:
        changed, how = a.paths, "paths"
    else:
        changed, how = changed_paths(mode, a.base), mode
    if changed is None:
        print("verify-gate: git could not tell what changed; running the full suite")
        changed, how = ["Makefile"], "fallback"
    p = plan(changed)
    if a.full:
        p = {"full": True, "reason": "--full asked for it", "targets": ["verify"], "web": True,
             "notes": p["notes"]}
    steps = [f"make {t}" for t in p["targets"]]
    if p["web"]:
        steps.append("vitest (dashboard/web: --web-all --build)")
    print(f"verify-gate: mode={how} changed={len(changed)}")
    if p["reason"]:
        print(f"verify-gate: full suite: {p['reason']}")
    print("verify-gate: plan: " + (" + ".join(steps) if steps else "base gate only (no area tests)"))
    if a.dry_run:
        return 0
    for target in p["targets"]:
        run(["make", target], ROOT)
    if p["web"]:
        link = ensure_web_modules()
        try:
            run([sys.executable, "scripts/check_run.py", "--web-all", "--build"], ROOT)
        finally:
            if link:
                os.unlink(link)
    print("verify-gate: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
