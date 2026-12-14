"""Break promises one at a time in a clone of HEAD, against a throwaway Postgres on 5499.

usage: audit.py <cases.py> <out.json>   cases.py defines CASES = [(key, promise, tests, mutate)]
tests: pytest arguments (or "" for none written). mutate: list of (file, old, new) edits,
or a shell string. A case whose tests stay green after the break is a missing check."""
import hashlib, json, os, pathlib, subprocess, sys

R = pathlib.Path("/Users/joromini/python-projects/voice-companion/companion")
S = pathlib.Path(__file__).parent
C = pathlib.Path("/private/tmp/promise-audit-clone")  # outside the repo
subprocess.run(f"rm -rf {C} && git clone -q {R} {C}", shell=True, check=True)
(C / ".venv").symlink_to(R / ".venv")
# The clone's default server is the throwaway one, committed in the clone so restores keep it.
for name, old in [("db/contract.py", 'DEFAULT_SERVER = "postgresql://localhost:5432"'),
                  ("tests/contract/docspec.py", 'SERVER = "postgresql://localhost:5432"')]:
    f = C / name
    assert old in f.read_text()
    f.write_text(f.read_text().replace(old, old.replace("localhost:5432", "127.0.0.1:5499")))
# docspec.py is locked, so the throwaway clone's own lock gets its new hash; the real one is untouched.
for lock in (C / "docs/locks").glob("*.json"):
    data = json.loads(lock.read_text())
    for name, entry in data["files"].items():
        if name in ("db/contract.py", "tests/contract/docspec.py"):
            entry["sha256"] = hashlib.sha256((C / name).read_bytes()).hexdigest()
    lock.write_text(json.dumps(data, indent=1) + "\n")
subprocess.run("git -c user.email=a@example.com -c user.name=audit commit -qam throwaway-server", shell=True, cwd=C, check=True)
# The secrets tests require the git hooks, as the real folder has them.
subprocess.run("bash scripts/install-hooks.sh >/dev/null", shell=True, cwd=C, check=True)
# A clone holds no .env: the settings come from here, and there are no keys.
ENV = dict(os.environ, DATA_MODE="fake", FAKE_DB="companion_fake_0", SEED="1234",
           PYTHONHASHSEED="0", STRICT_CHECKS="1", PGPORT="5499",
           PATH=f"{R}/.venv/bin:" + os.environ["PATH"], PYTHONPATH=str(S))
for k in [k for k in ENV if k.endswith("_API_KEY")]:
    del ENV[k]


def sh(cmd, timeout=600):
    try:
        return subprocess.run(cmd, shell=True, cwd=C, env=ENV, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "timeout", "")


def pytest(tests):
    if tests.startswith("!"):
        r = sh(tests[1:])
        return r.returncode, (r.stdout + r.stderr).strip()[-160:]
    r = sh(f"python -m pytest {tests} -q -x")
    lines = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")]
    return r.returncode, (lines[0] if lines else (r.stdout.strip().splitlines() or ["?"])[-1])


def fresh_databases():
    """A break can leave rows behind: every case starts from empty databases on 5499."""
    bin_ = "/Applications/Postgres.app/Contents/Versions/latest/bin"
    for name in ["companion", "companion_fake_0", "companion_fake_a", "companion_fake_b",
                 "companion_fake_c"]:
        for cmd in [f"{bin_}/dropdb -h 127.0.0.1 -p 5499 --if-exists --force {name}",
                    f"{bin_}/createdb -h 127.0.0.1 -p 5499 {name}",
                    f"{bin_}/psql -h 127.0.0.1 -p 5499 -q -v ON_ERROR_STOP=1 -d {name} -f {R}/db/schema.sql"]:
            subprocess.run(cmd, shell=True, check=True, capture_output=True)


space = {}
exec(open(sys.argv[1]).read(), space)
results, baseline = [], {}
for key, promise, tests, mutate in space["CASES"]:
    sh("git checkout -q . && git clean -qfd -e .venv")
    fresh_databases()
    if not tests:
        results.append(dict(key=key, promise=promise, tests="", state="none", why=""))
        print("NONE  ", key, flush=True)
        continue
    if tests not in baseline:
        baseline[tests] = pytest(tests)
    if baseline[tests][0] != 0:
        results.append(dict(key=key, promise=promise, tests=tests, state="broken-before",
                            why=baseline[tests][1]))
        print("PRE   ", key, baseline[tests][1][:120], flush=True)
        continue
    applied = True
    if isinstance(mutate, str):
        applied = sh(mutate).returncode == 0
    else:
        for path, old, new in mutate:
            p = C / path
            text = p.read_text()
            if old not in text:
                applied = False
                break
            p.write_text(text.replace(old, new, 1))
    if applied and sh("git status --porcelain | grep -v '.venv'").stdout.strip() == "":
        applied = False  # a break that changes nothing proves nothing
    if not applied:
        results.append(dict(key=key, promise=promise, tests=tests, state="not-applied", why=""))
        print("NOAPPLY", key, flush=True)
        continue
    code, why = pytest(tests)
    state = "red" if code else "green"
    results.append(dict(key=key, promise=promise, tests=tests, state=state, why=why[:160]))
    print(f"{state:6}", key, why[:110] if code else "", flush=True)
json.dump(results, open(sys.argv[2], "w"), indent=1)
sh("git checkout -q . && git clean -qfd -e .venv")
