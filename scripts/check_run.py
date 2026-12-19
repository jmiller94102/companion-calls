#!/usr/bin/env python3
"""Run a milestone check across pytest and the dashboard web (vitest), then print the one
line scripts/integrity.py reads for a non-pytest check:

    CHECK-RESULT: assertions=N failed=M

  python3 scripts/check_run.py [--tests FILE ...] [--web FILE ...] [--web-all] [--build]

  --tests FILE ...   run the locked venv's pytest on these test files (each must pass;
                     nothing skipped, xfailed, xpassed, deselected or errored)
  --web FILE ...     run vitest in dashboard/web on these test files
  --web-all          run the whole vitest suite in dashboard/web (no files named)
  --build            also run the production build (tsc -b && vite build) in dashboard/web

assertions = tests that passed in both runners; failed = tests that failed plus one per
runner or build that exited non-zero without a failed count. Exits non-zero on any failure,
including a runner that collected nothing. No key, no network, no paid service.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "dashboard", "web")
COUNT = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed|deselected)")


def pytest_bin():
    venv = os.path.join(ROOT, ".venv", "bin", "pytest")
    return venv if os.path.exists(venv) else "pytest"


def parse_counts(line):
    """{'passed': n, 'failed': n, ...} from one summary line."""
    out = {}
    for n, word in COUNT.findall(line):
        key = "error" if word.startswith("error") else word
        out[key] = out.get(key, 0) + int(n)
    return out


def run(cmd, cwd, parse):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    text = r.stdout + r.stderr
    lines = text.strip().splitlines()
    print(f"$ {' '.join(cmd)}  (exit {r.returncode})")
    print("\n".join(lines[-15:]))
    passed = failed = bad = 0
    if parse:
        summary = [l for l in lines if COUNT.search(l) and
                   (" passed" in l or " failed" in l or " error" in l)]
        # pytest: its last summary line; vitest: the "Tests  ..." line, not "Test Files".
        pick = None
        for l in summary:
            if parse == "vitest" and re.match(r"^\s*Tests\s", l):
                pick = l
            elif parse == "pytest" and not re.match(r"^\s*Tests\s", l):
                pick = l
        c = parse_counts(pick) if pick else {}
        passed, failed = c.get("passed", 0), c.get("failed", 0)
        bad = sum(v for k, v in c.items() if k not in ("passed", "failed"))
    ok = r.returncode == 0 and failed == 0 and bad == 0
    if ok and parse and passed < 1:
        ok = False  # nothing ran
    return ok, passed, failed, bad


def main(argv):
    tests, web, web_all, build = [], [], False, False
    mode = None
    for a in argv:
        if a in ("--tests", "--web"):
            mode = a
        elif a == "--web-all":
            web_all, mode = True, None
        elif a == "--build":
            build, mode = True, None
        elif a.startswith("--"):
            sys.exit(f"check_run: unknown option {a}")
        elif mode == "--tests":
            tests.append(a)
        elif mode == "--web":
            web.append(a)
        else:
            sys.exit(f"check_run: {a} is not under --tests or --web")
    if not (tests or web or web_all or build):
        sys.exit(__doc__)
    total_passed = total_failed = 0
    all_ok = True
    if tests:
        ok, p, f, bad = run([pytest_bin(), "-q", *tests], ROOT, "pytest")
        all_ok &= ok
        total_passed += p
        total_failed += f + bad + (0 if f or bad or ok else 1)
    if web or web_all:
        cmd = ["npx", "vitest", "run", *([] if web_all else web)]
        ok, p, f, bad = run(cmd, WEB, "vitest")
        all_ok &= ok
        total_passed += p
        total_failed += f + bad + (0 if f or bad or ok else 1)
    if build:
        ok, p, f, bad = run(["npm", "run", "build"], WEB, None)
        all_ok &= ok
        total_failed += 0 if ok else 1
    print(f"CHECK-RESULT: assertions={total_passed} failed={total_failed}")
    sys.exit(0 if all_ok and total_passed >= 1 and total_failed == 0 else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
