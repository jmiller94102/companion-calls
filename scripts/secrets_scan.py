#!/usr/bin/env python3
"""Refuse real key values and key-shaped strings (CLAUDE.md "Keys and quotas").

  secrets_scan.py                 every file in this folder, ignored ones too (make verify)
  secrets_scan.py --staged        what is about to be committed (pre-commit hook)
  secrets_scan.py --message FILE  a commit message (commit-msg hook)

It reads .env and .env.* (also nested and *.env) only to compare values, and never prints a value.
A value is found whole, split over two lines or quoted concatenation, or base64-encoded."""
import base64
import bisect
import os
import pathlib
import re
import subprocess
import sys

SHAPES = {"Groq key": rb"gsk_[A-Za-z0-9]{20,}",
          "Google key": rb"AIza[0-9A-Za-z_\-]{35}|\bAQ\.[A-Za-z0-9_\-]{30,}",
          "secret key": rb"\bsk-[A-Za-z0-9_\-]{32,}"}
# A Deepgram token is 40 hex characters, like a git id (either case): anything git doesn't know is refused.
HEX40 = re.compile(rb"(?<![0-9a-fA-F])[0-9a-fA-F]{40}(?![0-9a-fA-F])")
# Commit ids the harness records in its lock files; in a fresh copy git may not know them.
RECORDED_ID = re.compile(rb'"(head|base)": "[0-9a-f]{40}"')
LOCK_FILE = re.compile(r"docs/locks/[^/]+\.json$")
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|DSN", re.I)
URL_NAME = re.compile(r"URL|URI|DSN|DATABASE|CONNECTION", re.I)
URL_PASSWORD = re.compile(r"^[a-z][a-z0-9+.-]*://[^/\s:@]*:([^/\s@]+)@", re.I)
SHORT_WORD = re.compile(r"[A-Za-z]+")
B64_BLOB = re.compile(rb"[A-Za-z0-9+/]{16,}={0,2}")
STRIP_WS = re.compile(rb"\s")
STRIP_CONCAT = re.compile(rb"[\s\"'\\+]")
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__"}
SKIP_ENV_DIRS = SKIP_DIRS | {".claude", "logs"}


def git(*args, **kw):
    return subprocess.run(["git", *args], capture_output=True, **kw)


def is_env_file(path):
    name = os.path.basename(path)
    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


def env_files(folder):
    """Env files at the top of a folder and nested ones, skipping build and harness folders."""
    for dirpath, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_ENV_DIRS]
        for name in sorted(files):
            if is_env_file(name):
                yield pathlib.Path(dirpath, name)


def usable(value):
    """Short values are kept only if they don't look like an ordinary lowercase word."""
    if len(value) >= 8:
        return True
    return len(value) >= 4 and not SHORT_WORD.fullmatch(value)


def real_values(root):
    """Secret values from this worktree's env files and the main worktree's.

    Returns {value bytes: (env name, short)}. Short values are matched on word boundaries only."""
    roots = {root}
    common = git("rev-parse", "--git-common-dir", cwd=root, text=True)
    if common.returncode == 0:
        roots.add((root / common.stdout.strip()).resolve().parent)
    found = {}
    for folder in roots:
        for path in env_files(folder):
            if not path.is_file() or path.is_symlink():
                continue
            for raw in path.read_text(errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                name, eq, value = line.removeprefix("export ").partition("=")
                name = name.strip()
                value = value.strip().strip("\"'")
                if not eq or not value:
                    continue
                if SECRET_NAME.search(name):
                    if usable(value):
                        found.setdefault(value.encode(), (name, len(value) < 8))
                elif URL_NAME.search(name):
                    match = URL_PASSWORD.match(value)
                    if match and usable(match.group(1)):
                        found.setdefault(match.group(1).encode(), (f"{name} password", len(match.group(1)) < 8))
    return found


def flatten(data, strip):
    """Content with `strip` characters removed, plus (offset, line number) starts for mapping."""
    flat, starts = bytearray(), []
    for number, line in enumerate(data.split(b"\n"), 1):
        piece = strip.sub(b"", line)
        if piece:
            starts.append((len(flat), number))
            flat += piece
    offsets = [offset for offset, _ in starts]
    return bytes(flat), offsets, [line for _, line in starts]


def line_of(offsets, lines, index):
    position = bisect.bisect_right(offsets, index) - 1
    return lines[max(position, 0)]


def matches(flat, offsets, lines, pattern):
    """Line numbers of every match of a compiled bytes regex in flattened content."""
    return [line_of(offsets, lines, m.start()) for m in pattern.finditer(flat)]


def decodes(blob):
    """The bytes a base64-looking blob decodes to, or None if it is not base64."""
    try:
        return base64.b64decode(blob + b"=" * (-len(blob) % 4), validate=True)
    except (ValueError, TypeError):
        return None


def unknown_ids(root, ids):
    if not ids:
        return set()
    out = git("cat-file", "--batch-check", cwd=root, input=b"\n".join(ids) + b"\n").stdout
    return {line.split()[0] for line in out.splitlines() if line.endswith(b" missing")}


def scan(root, items):
    """items: (label, bytes). Returns problems as text, never including the value."""
    values, problems, hexes = real_values(root), [], []
    for label, data in items:
        locked = bool(LOCK_FILE.fullmatch(label))
        ws_flat, ws_off, ws_lines = flatten(data, STRIP_WS)
        cc_flat, cc_off, cc_lines = flatten(data, STRIP_CONCAT)
        for number, line in enumerate(data.split(b"\n"), 1):
            if locked:
                line = RECORDED_ID.sub(b"", line)
            for kind, shape in SHAPES.items():
                if re.search(shape, line):
                    problems.append(f"{label}:{number}: looks like a {kind}")
            for token in HEX40.findall(line):
                hexes.append((f"{label}:{number}", token))
        # A key-shaped string split over lines or quoted pieces is still a key-shaped string.
        for kind, shape in SHAPES.items():
            for number in matches(cc_flat, cc_off, cc_lines, re.compile(shape)):
                problems.append(f"{label}:{number}: looks like a {kind}")
        for value, (name, short) in values.items():
            if short:
                # Word boundaries need the original spacing: flattened text joins words.
                pattern = re.compile(rb"(?<![A-Za-z0-9])" + re.escape(value) + rb"(?![A-Za-z0-9])")
                for number, line in enumerate(data.split(b"\n"), 1):
                    if pattern.search(line):
                        problems.append(f"{label}:{number}: the value of {name}")
            else:
                start = cc_flat.find(value)
                if start != -1:
                    problems.append(f"{label}:{line_of(cc_off, cc_lines, start)}: the value of {name}")
                encoded = base64.b64encode(value)
                start = ws_flat.find(encoded)
                if start != -1:
                    problems.append(
                        f"{label}:{line_of(ws_off, ws_lines, start)}: the base64 of the value of {name}")
        # A key hidden inside a larger base64 blob (a JSON file, a header) is decoded and checked.
        if b"\0" not in data and len(data) <= 2_000_000:
            for blob in B64_BLOB.finditer(ws_flat):
                decoded = decodes(blob.group())
                if not decoded:
                    continue
                number = line_of(ws_off, ws_lines, blob.start())
                for value, (name, short) in values.items():
                    if not short and value in decoded:
                        problems.append(f"{label}:{number}: the base64 of the value of {name}")
                for kind, shape in SHAPES.items():
                    if re.search(shape, decoded):
                        problems.append(f"{label}:{number}: looks like a {kind} (base64)")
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
