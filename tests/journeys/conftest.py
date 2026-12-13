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
