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
    db/seed/**, any conftest.py other than tests/conftest.py or a root conftest.py, pytest.ini,
    Makefile, requirements*, scripts/check_run.py, scripts/progress.py,
    scripts/secrets_scan.py, scripts/hook-gate.sh, scripts/install-hooks.sh, .claude/**,
    docs/rubrics/**, fixtures/**
  - the base-gate scripts scripts/integrity.py and scripts/verify_gate.py and
    tests/conftest.py (and a root conftest.py) add no area target and do not force the full
    suite (JM 2026-12-20): the base gate runs on every commit and already runs the tests that
    cover them (tests/infra: integrity, sentinel, gate tests; the root tests, tests/infra and
    tests/contract import tests/conftest.py), plus the area tests for any other changed path
  - a code path that maps to no area also forces the full suite (safe default)
  - area map: voice/ tests/voice/ -> verify-voice; sim/ scoring/ tests/sim/ tests/scoring/ ->
    verify-sim; dashboard/ tests/dash/ -> verify-dash; db/ tests/contract/ CONTRACT.md ->
    verify-contract; board/ tests/board/ scripts/board* -> verify-board
  - dashboard/web is narrowed (JM 2026-12-19): a change to a page under src/pages/ or to a
    vitest file under src/test/ runs only the vitest files mapped to it (WEB_PAGE_TESTS) plus
    the build (tsc -b && vite build), and not verify-dash. Any other web file (lib/,
    components/, App.tsx, theme/css, configs, test helpers and fixtures) is shared: it runs
    verify-dash and the whole vitest suite (--web-all --build), as does any web change in a
    merge. A page with no entry in the table is treated as shared.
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
    "db/contract.py", "db/schema.sql", "pytest.ini",
    "Makefile", "requirements.lock", "requirements.txt", "requirements-dev.txt",
    "scripts/check_run.py", "scripts/progress.py",
    "scripts/secrets_scan.py", "scripts/hook-gate.sh",
    "scripts/install-hooks.sh", "scripts/seed.py", "scripts/seed_story.py",
    "scripts/seed_cohort.py", "scripts/seed_history.py",
}
# Base-gate scripts (JM 2026-12-20, DECISIONS): a change to any of these runs the base gate,
# which already runs the tests that cover them (tests/infra: test_integrity_unlock.py,
# test_integrity_relock.py, test_secrets_sentinel*.py, test_verify_gate.py, test_prove_red.py;
# the root tests, tests/infra and tests/contract import tests/conftest.py), plus the area
# tests for any other changed path. They do not force the full make verify. Any other
# conftest.py still forces the full suite through the basename rule in is_risky.
BASE_GATE_SCRIPTS = {"scripts/integrity.py", "scripts/verify_gate.py",
                     "tests/conftest.py", "conftest.py"}
RISKY_PREFIXES = (".claude/", "db/seed/", "docs/rubrics/", "fixtures/", ".github/")

# Areas in canonical run order: (name, path prefixes, make target).
AREAS = [
    ("voice", ("voice/", "tests/voice/"), "verify-voice"),
    ("sim", ("sim/", "scoring/", "tests/sim/", "tests/scoring/"), "verify-sim"),
    ("dash", ("dashboard/", "tests/dash/"), "verify-dash"),
    ("contract", ("db/", "tests/contract/", "CONTRACT.md"), "verify-contract"),
    # scripts/board* covers board_server.py, board.sh and board_tonight.py (and future board
    # scripts): they belong to the board area and run verify-board, not the full suite
    # (DECISIONS 2026-12-20).
    ("board", ("board/", "tests/board/", "scripts/board"), "verify-board"),
]
WEB_PREFIX = "dashboard/web/"

# dashboard/web is narrowed (JM 2026-12-19): a change to a page or a test file runs only the
# vitest files mapped to it plus the build (tsc -b && vite build), and not verify-dash. Any
# other web file (lib/, components/, App.tsx, main.tsx, theme/css, configs, test helpers and
# fixtures) is shared: it runs verify-dash and the whole vitest suite, as does any web change
# in a merge (mode "merge"). A page not in this table is treated as shared (safe default).
# Keys are relative to dashboard/web/; values are vitest files relative to dashboard/web/.
WEB_PAGE_TESTS = {
    "src/pages/TodayPage.tsx": ["src/test/today.test.tsx", "src/test/rhythm.test.tsx",
                                "src/test/ledger.test.tsx", "src/test/ia.test.tsx"],
    "src/pages/TodayVariantBPage.tsx": ["src/test/today-variant-b.test.tsx"],
    "src/pages/TodayVariantCPage.tsx": ["src/test/today-variant-c.test.tsx"],
    "src/pages/TodayVariantDPage.tsx": ["src/test/today-variant-d.test.tsx",
                                        "src/test/today-variant-d-panels.test.tsx",
                                        "src/test/call-toast.test.tsx",
                                        "src/test/real-call-overlay.test.tsx",
                                        "src/test/journey-wiring.test.tsx"],
    "src/pages/QuietPages.tsx": ["src/test/alerts-desk.test.tsx", "src/test/drifting-desk.test.tsx",
                                 "src/test/missions-desk.test.tsx", "src/test/pulse-desk.test.tsx",
                                 "src/test/family-desk.test.tsx", "src/test/live-alerts.test.tsx",
                                 "src/test/call-toast.test.tsx",
                                 "src/test/journey-wiring.test.tsx"],
    "src/pages/StoryPage.tsx": ["src/test/story.test.tsx"],
    "src/pages/ResidentsPage.tsx": ["src/test/residents.test.tsx", "src/test/journey-wiring.test.tsx"],
    "src/pages/ResidentPage.tsx": ["src/test/residents.test.tsx", "src/test/journey-wiring.test.tsx",
                                   "src/test/call-toast.test.tsx"],
    "src/pages/EveryonePage.tsx": ["src/test/everyone.test.tsx", "src/test/journey-wiring.test.tsx"],
    "src/pages/CohortResidentPage.tsx": ["src/test/everyone.test.tsx",
                                         "src/test/journey-wiring.test.tsx"],
    "src/pages/CallTranscriptPage.tsx": ["src/test/call-toast.test.tsx",
                                         "src/test/real-call-overlay.test.tsx",
                                         "src/test/journey-wiring.test.tsx"],
    "src/pages/AlertsPage.tsx": ["src/test/alerts-desk.test.tsx", "src/test/live-alerts.test.tsx"],
}

# Paths the base gate already runs (tests/test_*.py, tests/infra, tests/contract) or that
# make verify never runs (journeys, live integration); they add no area target.
BASE_COVERED = ("tests/infra/", "tests/contract/", "tests/journeys/", "tests/integration/")
DOC_PREFIXES = ("docs/", "logs/", "redesign/")


def is_risky(path):
    return (path in RISKY_FILES or path.startswith(RISKY_PREFIXES)
            or os.path.basename(path) == "conftest.py")


def web_tests_for(rel, merge=False):
    """For a dashboard/web path: ("full", None) when the whole vitest suite must run, else
    ("related", [test files]) or ("none", None) for a page with no test in the table."""
    if merge:
        return "full", None
    if rel.startswith("src/test/") and rel.endswith(".test.tsx"):
        return "related", [rel]
    if rel in WEB_PAGE_TESTS:
        return "related", list(WEB_PAGE_TESTS[rel])
    return "full", None


def plan(changed, mode=None):
    """Map changed paths to the Tier 1 plan:
    {full, reason, targets, web ("none"|"related"|"full"), web_files, notes}."""
    full_reason, notes = None, []
    areas, web_full, web_tests = set(), False, []
    merge = mode == "merge"
    for raw in changed:
        path = raw.strip().replace("\\", "/")
        while path.startswith("./"):
            path = path[2:]
        if not path:
            continue
        if path in BASE_GATE_SCRIPTS:
            notes.append(f"{path}: base gate (integrity, sentinel and gate tests run there)")
            continue
        if is_risky(path):
            full_reason = full_reason or f"{path} is a shared/risky file"
            continue
        if path.startswith(BASE_COVERED) or (
                path.startswith("tests/") and path.count("/") == 1 and path.startswith("tests/test_")):
            notes.append(f"{path}: base gate")
            continue
        if path.startswith(WEB_PREFIX):
            kind, files = web_tests_for(path[len(WEB_PREFIX):], merge)
            if kind == "full":
                web_full = True
                areas.add("dash")
                notes.append(f"{path}: shared web file, full web suite" if not merge
                             else f"{path}: web change on a merge, full web suite")
            elif files:
                web_tests.extend(files)
                notes.append(f"{path}: web tests " + ", ".join(files))
            else:
                notes.append(f"{path}: web page with no mapped test")
            continue
        hit = next((name for name, prefixes, _ in AREAS if path.startswith(prefixes)), None)
        if hit:
            areas.add(hit)
            continue
        if path.startswith(DOC_PREFIXES) or path.endswith(".md"):
            notes.append(f"{path}: docs only")
            continue
        full_reason = full_reason or f"{path} maps to no area"
    if full_reason:
        targets = ["verify"]
    else:
        targets = [target for name, _, target in AREAS if name in areas]
    web = "full" if web_full else ("related" if web_tests else "none")
    return {"full": bool(full_reason), "reason": full_reason, "targets": targets,
            "web": web, "web_files": sorted(set(web_tests)), "notes": notes}


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout


def changed_paths(mode, base=None):
    """The changed paths for a mode; None when git cannot tell (the caller then runs full)."""
    if mode == "merge":
        out = git("diff", "--name-only", "HEAD", "MERGE_HEAD")
        if out is None:
            # pre-merge-commit runs before git writes MERGE_HEAD (git 2.39, DECISIONS 2026-12-20):
            # the merge result is staged against HEAD, so the staged paths are the merged paths.
            out = git("diff", "--cached", "--name-only")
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
    p = plan(changed, mode)
    if a.full:
        p = {"full": True, "reason": "--full asked for it", "targets": ["verify"], "web": "full",
             "web_files": [], "notes": p["notes"]}
    steps = [f"make {t}" for t in p["targets"]]
    if p["web"] == "full":
        steps.append("vitest (dashboard/web: --web-all --build)")
    elif p["web"] == "related":
        steps.append("vitest (" + " ".join(p["web_files"]) + ") + build")
    print(f"verify-gate: mode={how} changed={len(changed)}")
    if p["reason"]:
        print(f"verify-gate: full suite: {p['reason']}")
    print("verify-gate: plan: " + (" + ".join(steps) if steps else "base gate only (no area tests)"))
    if a.dry_run:
        return 0
    for target in p["targets"]:
        run(["make", target], ROOT)
    if p["web"] != "none":
        link = ensure_web_modules()
        try:
            web = (["--web-all"] if p["web"] == "full" else ["--web", *p["web_files"]])
            run([sys.executable, "scripts/check_run.py", *web, "--build"], ROOT)
        finally:
            if link:
                os.unlink(link)
    print("verify-gate: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
