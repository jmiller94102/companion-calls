#!/usr/bin/env python3
"""Refuse real key values and key-shaped strings (CLAUDE.md "Keys and quotas").

  secrets_scan.py                 every file in this folder, ignored ones too (make verify)
  secrets_scan.py --staged        what is about to be committed (pre-commit hook)
  secrets_scan.py --message FILE  a commit message (commit-msg hook)

It reads .env and .env.* only to compare values, and never prints a value."""
import os
import pathlib
import re
import subprocess
import sys

SHAPES = {"Groq key": rb"gsk_[A-Za-z0-9]{20,}",
          "Google key": rb"AIza[0-9A-Za-z_\-]{35}|\bAQ\.[A-Za-z0-9_\-]{30,}",
          "secret key": rb"\bsk-[A-Za-z0-9_\-]{32,}"}
# A Deepgram token is 40 hex characters, like a git id: anything git doesn't know is refused.
HEX40 = re.compile(rb"(?<![0-9a-fA-F])[0-9a-f]{40}(?![0-9a-fA-F])")
# Commit ids the harness records; in a fresh copy git may not know them.
RECORDED_ID = re.compile(rb'"(head|base)": "[0-9a-f]{40}"')
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD")
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__"}


def git(*args, **kw):
    return subprocess.run(["git", *args], capture_output=True, **kw)


def is_env_file(path):
    name = os.path.basename(path)
    return name == ".env" or name.startswith(".env.")


def real_values(root):
    """Secret values from this worktree's env files and the main worktree's."""
    roots = {root}
    common = git("rev-parse", "--git-common-dir", cwd=root, text=True)
    if common.returncode == 0:
        roots.add((root / common.stdout.strip()).resolve().parent)
    found = {}
    for folder in roots:
        for path in folder.glob(".env*"):
            if not path.is_file():
                continue
            for line in path.read_text(errors="replace").splitlines():
                name, eq, value = line.strip().removeprefix("export ").partition("=")
                value = value.strip().strip("\"'")
                if eq and SECRET_NAME.search(name) and len(value) >= 8:
                    found[value.encode()] = name.strip()
    return found


def unknown_ids(root, ids):
    if not ids:
        return set()
    out = git("cat-file", "--batch-check", cwd=root, input=b"\n".join(ids) + b"\n").stdout
    return {line.split()[0] for line in out.splitlines() if line.endswith(b" missing")}


def scan(root, items):
    """items: (label, bytes). Returns problems as text, never including the value."""
    values, problems, hexes = real_values(root), [], []
    for label, data in items:
        for number, line in enumerate(data.split(b"\n"), 1):
            for value, name in values.items():
                if value in line:
                    problems.append(f"{label}:{number}: the value of {name}")
            for kind, shape in SHAPES.items():
                if re.search(shape, line):
                    problems.append(f"{label}:{number}: looks like a {kind}")
            for token in HEX40.findall(RECORDED_ID.sub(b"", line)):
                hexes.append((f"{label}:{number}", token))
    unknown = unknown_ids(root, sorted({t for _, t in hexes}))
    problems += [f"{where}: looks like a Deepgram token" for where, t in hexes if t in unknown]
    return sorted(set(problems))


def tree(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = pathlib.Path(folder, name)
            if not is_env_file(name) and path.is_file() and not path.is_symlink():
                yield str(path.relative_to(root)), path.read_bytes()


def main(argv):
    root = pathlib.Path(git("rev-parse", "--show-toplevel", text=True, check=True)
                        .stdout.strip()).resolve()
    problems = []
    if argv[:1] == ["--message"]:
        items = [("commit message", pathlib.Path(argv[1]).read_bytes())]
    elif argv == ["--staged"]:
        names = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT", cwd=root,
                    check=True).stdout.decode().split("\0")
        names = [n for n in names if n]
        problems += [f"{n}: env files are never committed" for n in names if is_env_file(n)]
        items = [(n, git("show", f":{n}", cwd=root, check=True).stdout) for n in names]
    elif not argv:
        tracked = git("ls-files", "-z", cwd=root, check=True).stdout.decode().split("\0")
        problems += [f"{n}: env files are never committed" for n in tracked if n and is_env_file(n)]
        if git("check-ignore", "-q", ".env", cwd=root).returncode != 0:
            problems.append(".gitignore: .env is not ignored")
        items = tree(root)
    else:
        sys.exit(__doc__)
    problems += scan(root, items)
    if problems:
        print("secrets scan FAILED:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print("secrets scan passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
