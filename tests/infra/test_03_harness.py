"""Milestone 03 (plan 11.0.1): the hook, skills, lessons, make verify and the board all work.

Marked slow: it runs make verify itself, so make verify never runs it."""
import functools
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time

import pytest
from playwright.sync_api import sync_playwright

from db import contract  # noqa: F401  puts the data-mode settings, and no key, in os.environ

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.slow
ENV = {k: v for k, v in os.environ.items() if k != "SESSION" and not k.startswith("GIT_")}


def run(*cmd, cwd=ROOT, **kwargs):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, **kwargs)


def test_make_verify_passes_in_under_180_seconds():
    start = time.monotonic()
    r = run("make", "verify")
    took = time.monotonic() - start
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    assert took < 180, took
    plan = run("make", "-n", "verify").stdout
    assert "integrity.py audit\n" in plan and "integrity.py audit --against main" in plan


def test_make_verify_board_passes():
    r = run("make", "verify-board")
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def test_audit_passes():
    r = run(sys.executable, "scripts/integrity.py", "audit")
    assert r.returncode == 0 and "make audit passed" in r.stdout, r.stdout + r.stderr


def scratch_clone(tmp):
    repo = tmp / "clone"
    listed = run("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
    for name in [f for f in listed.split("\0") if f]:  # never .env: its settings are in ENV
        if (ROOT / name).is_file():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, repo / name)
    return repo


def test_pre_merge_hook_refuses_a_merge_with_a_failing_test(tmp_path):
    assert run("bash", "scripts/install-hooks.sh").returncode == 0
    hook = ROOT / run("git", "rev-parse", "--git-path", "hooks/pre-merge-commit").stdout.strip()
    assert hook.is_file() and os.access(hook, os.X_OK)

    repo = scratch_clone(tmp_path)

    def git(*args, ok=True):
        r = run("git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args, cwd=repo)
        if ok:
            assert r.returncode == 0, r.stdout + r.stderr
        return r

    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "base")
    assert run("bash", "scripts/install-hooks.sh", cwd=repo).returncode == 0
    for branch, body in [("good", "assert 1 + 1 == 2"), ("bad", "assert 1 + 1 == 3")]:
        git("checkout", "-q", "-b", branch, "main")
        (repo / f"tests/test_zz_{branch}.py").write_text(
            f"def test_{branch}():\n    value = 1\n    {body}\n")
        git("add", "-A")
        # Tier 1 now runs the root tests in the pre-commit hook too, so the failing "bad"
        # branch could not be committed normally; this test is about the MERGE hook.
        git("commit", "-qm", branch, "--no-verify")
    git("checkout", "-q", "main")
    git("commit", "-q", "--allow-empty", "-m", "main moves on")
    # A merge that passes goes through, so the refusal below is about the failing test.
    git("merge", "--no-ff", "good", "-m", "merge good")
    head = git("rev-parse", "HEAD").stdout
    refused = git("merge", "--no-ff", "bad", "-m", "merge bad", ok=False)
    assert refused.returncode != 0
    assert "test_zz_bad" in refused.stdout + refused.stderr
    assert git("rev-parse", "HEAD").stdout == head


def hook_says(tool, tool_input):
    call = {"tool_name": tool, "tool_input": tool_input, "cwd": str(ROOT)}
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=ROOT,
                       env=dict(ENV, CLAUDE_PROJECT_DIR=str(ROOT)), input=json.dumps(call),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    if not r.stdout:
        return "allow"
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]


def test_edit_guard_refuses_writes_to_a_locked_file():
    locked = "tests/infra/test_00_deps.py"
    assert hook_says("Edit", {"file_path": str(ROOT / locked)}) == "deny"
    assert hook_says("Write", {"file_path": str(ROOT / "docs/locks/0-integrator.json")}) == "deny"
    assert hook_says("Bash", {"command": f"sed -i 's/a/b/' {locked}"}) == "deny"
    assert hook_says("Bash", {"command": "git commit --no-verify -m x"}) == "deny"
    assert hook_says("Edit", {"file_path": str(ROOT / "db/contract.py")}) == "allow"
    settings = json.loads((ROOT / ".claude/settings.json").read_text())
    commands = [h["command"] for e in settings["hooks"]["PreToolUse"] for h in e["hooks"]]
    assert any("integrity.py hook" in c for c in commands)


@pytest.mark.parametrize("path,name", [
    (".claude/skills/verify/SKILL.md", "verify"),
    (".claude/skills/milestone-review/SKILL.md", "milestone-review"),
    (".claude/agents/milestone-runner.md", "milestone-runner"),
    (".claude/agents/milestone-reviewer.md", "milestone-reviewer"),
])
def test_skills_and_agents_have_their_headers(path, name):
    front = (ROOT / path).read_text().split("---\n")
    assert front[0] == "" and len(front) >= 3
    fields = dict(l.split(":", 1) for l in front[1].splitlines() if ":" in l and l[0] != " ")
    assert fields["name"].strip() == name and len(fields["description"].strip()) > 20
    if name == "milestone-reviewer":  # it stays read-only and follows the checklist
        assert {t.strip() for t in fields["tools"].split(",")} == {"Read", "Grep", "Glob"}
        assert "\nskills:\n  - milestone-review\n" in front[1]


def test_lessons_log_has_its_template():
    text = (ROOT / "docs/LESSONS.md").read_text()
    template = text.split("\n## <date> · <session> · <milestone> · <trigger>\n")
    assert len(template) == 2, "the entry template is gone"
    lines = template[1].split("\n\n")[0].splitlines()
    assert [line.split(":")[0] for line in lines] == ["Symptom", "Root cause", "Rule",
                                                     "Enforced by", "Promoted"]


def test_audit_refuses_an_incomplete_feature_map(tmp_path):
    repo = scratch_clone(tmp_path)
    audit = [sys.executable, "scripts/integrity.py", "audit"]
    assert run(*audit, cwd=repo).returncode == 0
    sections = ["## What exists", "## How a person reaches it", "## How to drive it",
                "## What usually breaks", "## Paths"]
    feature = repo / "docs/features/J9_probe.md"
    journey = repo / "tests/journeys/test_j9_probe.py"
    journey.parent.mkdir(parents=True, exist_ok=True)
    journey.write_text("def test_success():\n    assert len('a') == 1\n")
    head = "# J9\nJourney: tests/journeys/test_j9_probe.py\n"
    feature.write_text(head + "\n".join(sections) + "\n- path: success  works\n")
    good = run(*audit, cwd=repo)
    assert good.returncode == 0, good.stdout
    for body, complaint in [
            (head + "\n".join(sections[1:]) + "\n- path: success  works\n", "## What exists"),
            (head + "\n".join(sections) + "\n- path: hold  missing\n", "test_hold"),
            ("# J9\n" + "\n".join(sections) + "\n", "Journey line")]:
        feature.write_text(body)
        r = run(*audit, cwd=repo)
        assert r.returncode != 0 and complaint in r.stdout, (complaint, r.stdout)


def test_board_shows_every_column():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{srv.server_port}/board/")
            page.wait_for_selector("main .col")
            titles = [t.lower() for t in page.locator("main .col h2").all_inner_texts()]
            browser.close()
    finally:
        srv.shutdown()
    assert [t.split(" (")[0].strip() for t in titles] == [
        "backlog", "in progress", "verifying", "reviewing", "done", "blocked"]
