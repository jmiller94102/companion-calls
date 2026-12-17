"""Milestone 04: the evening merge on main (plan 11.4 and 12.4).

Marked slow: it runs make verify and make prove-red themselves, so make verify never
runs it inside itself. It is run on main after each evening merge."""
import hashlib
import json
import os
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.slow
ENV = {k: v for k, v in os.environ.items() if k != "SESSION" and not k.startswith("GIT_")}
# Mutants run in a temp copy without .venv; give them the project's pytest on PATH.
if (ROOT / ".venv" / "bin").is_dir():
    ENV["PATH"] = f"{ROOT / '.venv' / 'bin'}:{ENV.get('PATH', '')}"


def run(*cmd, cwd=ROOT):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True)


def newest_merge():
    """The newest merge commit on main as (sha, first parent, second parent)."""
    out = git("rev-list", "--merges", "-n", "1", "main").strip()
    assert out, "main has no merge commit: an evening merge must be made with git merge --no-ff"
    sha = out.splitlines()[0]
    parents = git("rev-list", "--parents", "-n", "1", sha).split()[1:]
    assert len(parents) == 2, f"{sha} is not a two-parent merge commit: {parents}"
    return sha, parents[0], parents[1]


def git(*args, cwd=ROOT):
    r = run("git", *args, cwd=cwd)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def lock_problems(sha, first_parent, cwd=ROOT):
    """Lock hashes the merge changed or dropped from its first parent without a TEST-CHANGE."""
    def locks_at(rev):
        names = run("git", "ls-tree", "--name-only", f"{rev}:docs/locks", cwd=cwd).stdout.split()
        out = {}
        for name in names:
            r = run("git", "show", f"{rev}:docs/locks/{name}", cwd=cwd)
            if r.returncode == 0 and name.endswith(".json"):
                out[name] = json.loads(r.stdout)
        return out

    before, after = locks_at(first_parent), locks_at(sha)
    assert before and after, "no lock files read from the merge's parents"
    # Approvals are read from main before the merge: a heading a merged branch adds cannot
    # approve that same merge's lock rewrite.
    decisions = run("git", "show", f"{first_parent}:docs/DECISIONS.md", cwd=cwd).stdout
    approved = [l for l in decisions.splitlines()
                if l.startswith("## ") and "TEST-CHANGE" in l]
    problems = []
    for name, data in before.items():
        if name not in after:
            problems.append(f"docs/locks/{name}: dropped by the merge")
            continue
        for path, entry in data.get("files", {}).items():
            merged = after[name].get("files", {}).get(path)
            if merged is None:
                problems.append(f"{path}: lock entry dropped by the merge")
            elif merged["sha256"] != entry["sha256"] and not any(path in l for l in approved):
                problems.append(f"{path}: lock hash differs from main with no TEST-CHANGE decision")
    return problems


def test_the_newest_merge_on_main_is_a_no_ff_merge_commit():
    sha, first, second = newest_merge()
    assert first != second
    assert run("git", "merge-base", "--is-ancestor", first, sha).returncode == 0
    # A fast-forward merge makes no merge commit; --no-ff keeps the old main as first parent.
    assert run("git", "merge-base", "--is-ancestor", second, first).returncode != 0, \
        f"{sha}: second parent {second} is already in the first parent {first}"


def test_the_merge_brought_no_unapproved_lock_hash_change():
    sha, first, _ = newest_merge()
    problems = lock_problems(sha, first)
    assert problems == [], "\n".join(problems)


def test_make_verify_passes_on_main_including_audit_main():
    # If the merge itself is wrong, stop here: never run make verify or make prove-red
    # from inside the temporary copy a mutant runs in.
    sha, first, _ = newest_merge()
    assert lock_problems(sha, first) == []
    plan = run("make", "-n", "verify").stdout
    assert "integrity.py audit\n" in plan and "integrity.py audit --against main" in plan, plan
    r = run("make", "verify")
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert out.count("make audit passed") >= 2, out[-3000:]


def test_a_merge_cannot_approve_its_own_lock_rewrite(tmp_path):
    """A branch that adds its own TEST-CHANGE heading and rewrites a lock hash is caught:
    approvals come from the merge's first parent, not from the merge itself."""
    def g(*args):
        r = subprocess.run(["git", *args], cwd=tmp_path, env=ENV, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    def commit(msg):
        g("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qam", msg)

    (tmp_path / "docs" / "locks").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("assert True\n")
    (tmp_path / "docs" / "DECISIONS.md").write_text("# Decisions\n")
    lock = {"milestones": {}, "files": {"tests/test_x.py": {
        "sha256": hashlib.sha256(b"assert True\n").hexdigest(), "milestone": "00"}}}
    (tmp_path / "docs" / "locks" / "0.json").write_text(json.dumps(lock, indent=2, sort_keys=True))
    g("init", "-q", "-b", "main")
    g("add", "-A")
    commit("base")
    base = g("rev-parse", "HEAD").strip()
    g("checkout", "-q", "-b", "bad")
    (tmp_path / "tests" / "test_x.py").write_text("assert True\n# edited\n")
    lock["files"]["tests/test_x.py"]["sha256"] = hashlib.sha256(
        (tmp_path / "tests" / "test_x.py").read_bytes()).hexdigest()
    (tmp_path / "docs" / "locks" / "0.json").write_text(json.dumps(lock, indent=2, sort_keys=True))
    with open(tmp_path / "docs" / "DECISIONS.md", "a") as f:
        f.write("\n## 2026-12-16 · t · TEST-CHANGE tests/test_x.py · self-approved\n")
    commit("edit a locked test and approve it myself")
    g("checkout", "-q", "main")
    g("-c", "user.email=t@example.com", "-c", "user.name=t", "merge", "--no-ff", "--no-edit", "bad")
    merge = g("rev-parse", "HEAD").strip()
    problems = lock_problems(merge, base, cwd=tmp_path)
    assert problems == ["tests/test_x.py: lock hash differs from main with no TEST-CHANGE decision"], \
        problems


def test_make_prove_red_turns_every_mutant_red():
    sha, first, _ = newest_merge()
    assert lock_problems(sha, first) == []
    locked = set()
    for p in sorted((ROOT / "docs" / "locks").glob("*.json")):
        locked.update(json.loads(p.read_text()).get("milestones", {}))
    assert len(locked) >= 5, sorted(locked)
    r = run("make", "prove-red")
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    red = set(re.findall(r"^(\w+) mutant: red\b", out, re.M))
    assert red == locked, f"not red: {sorted(locked - red)}"
