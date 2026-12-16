"""make prove-red runs independent mutants in parallel, alone-mutants alone, and fails on a survivor.

Uses a stand-in scripts/integrity.py that records each start and end, so no real test or
database runs. Every expectation is derived from docs/locks/*.json, the same files the
Makefile reads, so a new locked milestone (04, ...) needs no change here.
DECISIONS 2026-12-16: 'prove-red runs independent mutants in parallel'."""
import json
import os
import shutil
import subprocess

from tests.contract.docspec import ROOT

ALONE_PATTERNS = ("test_03_harness.py", "test_04_merge.py", "test_fake_dbs.py",
                  "test_schema.py", "test_02_entry_points.py", "make verify")
FAKE_DB = {"0-integrator": "companion_fake_0", "A-voice": "companion_fake_a",
           "B-sim": "companion_fake_b", "C-dash": "companion_fake_c"}

STUB = '''import json, os, sys, time
id_ = sys.argv[2]
with open(os.environ["DRY_LOG"], "a") as f:
    f.write(json.dumps({"ev": "start", "id": id_, "t": time.time(),
                        "session": os.environ.get("SESSION"),
                        "fake_db": os.environ.get("FAKE_DB")}) + "\\n")
time.sleep(0.05 if id_ in os.environ.get("DRY_ALONE", "").split(",") else 0.2)
with open(os.environ["DRY_LOG"], "a") as f:
    f.write(json.dumps({"ev": "end", "id": id_, "t": time.time()}) + "\\n")
if id_ in os.environ.get("DRY_SURVIVE", "").split(","):
    print(f"{id_} mutant: survived (check still passes with the code broken)", flush=True)
else:
    print(f"{id_} mutant: red (exit 1)", flush=True)
'''


def lock_milestones():
    """Every locked milestone, from the same lock files the Makefile reads."""
    return {p.stem: json.loads(p.read_text())["milestones"]
            for p in (ROOT / "docs/locks").glob("*.json")}


def alone_ids(locks):
    return {i for ms in locks.values() for i, m in ms.items()
            if any(pat in m["check"] for pat in ALONE_PATTERNS)}


def copy_repo(tmp_path):
    shutil.copyfile(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/integrity.py").write_text(STUB)
    (tmp_path / "docs/locks").mkdir(parents=True)
    for p in (ROOT / "docs/locks").glob("*.json"):
        shutil.copyfile(p, tmp_path / "docs/locks" / p.name)


def run(tmp_path, survive=""):
    locks = lock_milestones()
    alone = alone_ids(locks)
    log = tmp_path / "log.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith("MAKE")}
    env.update(DRY_LOG=str(log), DRY_SURVIVE=survive, DRY_ALONE=",".join(sorted(alone)))
    r = subprocess.run(["make", "prove-red"], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=120)
    events = [json.loads(line) for line in log.read_text().splitlines()]
    return r, locks, alone, events


def test_independent_mutants_run_in_parallel_and_alone_ones_run_alone(tmp_path):
    copy_repo(tmp_path)
    r, locks, alone, events = run(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    starts = {e["id"]: e for e in events if e["ev"] == "start"}
    ends = {e["id"]: e for e in events if e["ev"] == "end"}
    locked = {i for ms in locks.values() for i in ms}
    # every locked milestone ran exactly once as a mutant, whatever the lock files hold
    assert set(starts) == set(ends) == locked, sorted(locked ^ set(starts))
    assert len([e for e in events if e["ev"] == "start"]) == len(locked)
    for i, e in starts.items():
        assert e["fake_db"] == FAKE_DB[e["session"]], (i, e)
        assert f"{i} mutant: red " in r.stdout, i

    def overlap(a, b):
        return starts[a]["t"] < ends[b]["t"] and starts[b]["t"] < ends[a]["t"]

    # alone is exactly the ids whose check runs make verify or touches all four fake
    # databases (01, 02, 03 today; 04 on main): each of them ran with nothing else
    # running, and every other mutant started only after the last of them ended.
    for a in alone:
        assert not [b for b in starts if b != a and overlap(a, b)], f"{a} overlapped another mutant"
    if locked - alone:
        assert max(ends[a]["t"] for a in alone) <= min(starts[b]["t"] for b in locked - alone)
    for a in starts:
        for b in starts:
            if a < b and starts[a]["session"] == starts[b]["session"]:
                assert not overlap(a, b), f"same-session mutants {a} and {b} overlapped"
    peak = max(sum(1 for j in starts if starts[j]["t"] <= starts[i]["t"] < ends[j]["t"])
               for i in starts)
    assert peak >= min(2, len(set(starts[i]["session"] for i in starts))), peak


def test_a_survivor_fails_the_prove_red_target(tmp_path):
    copy_repo(tmp_path)
    locks = lock_milestones()
    others = sorted({i for ms in locks.values() for i in ms} - alone_ids(locks))
    assert others, "no parallel mutant to make a survivor of"
    survivor = others[0]
    r, _, _, _ = run(tmp_path, survive=survivor)
    assert r.returncode != 0, r.stdout + r.stderr
    assert f"{survivor} did not turn red" in r.stdout + r.stderr
    assert "prove-red: every mutant red" not in r.stdout
