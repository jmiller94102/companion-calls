"""scripts/board_tonight.py: three collector fixes seen on the live board.

1) The plan table header ("| Epic | What it delivers | Size | ... |") is not a card.
2) hide_workstreams drops a named id from the final lane list, wherever it came from.
3) extra_backlog entries may carry a "state" (e.g. "in_progress"); it renders with its colour.

Offline: every test builds its own throwaway root in tmp_path.
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location("board_tonight_fixes", ROOT / "scripts" / "board_tonight.py")
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=test@example.com", "-c", "user.name=Test",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True).stdout


def write(base, files):
    for rel, content in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content if isinstance(content, str) else json.dumps(content))


def make_repo(path, files, branch="main", message="0: initial"):
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", branch)
    write(path, files)
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", message)
    return path


def fresh_files():
    return {
        "bench/lines.txt": "".join(f"Test line {i}\n" for i in range(1, 9))
                           + "A long story line about 60 words (placeholder)\n",
        "bench/record_lines.py": '"""Record the test lines with Serena (Inworld) and Rory (Cartesia)."""\n',
        "bench/inworld/timings.json": [{"variant": "plain", "line": 1, "ok": True,
                                        "request_sec": 1.0, "audio_sec": 0.5}],
        "bench/cartesia/timings.json": [],
        "bench/fireworks/NOTES.md": "notes\n",
        "bench/fireworks/brain_check.json": [{"model": "model-a"}],
        "bench/tag-tables/tag-tables.md": "a\nb\n",
        "bench/inworld/tagcheck/pack.json": [{"clip": 1}],
        "bench/inworld/tagcheck/clips/01.wav": "RIFF",
        "voice/providers.py": "CARTESIA_SPEED = 0.9\n",
        "tests/voice/test_x_hosted_tts_slots.py": "def test_x():\n    pass\n",
    }


def base_context():
    return {
        "sprint": "test sprint",
        "line9_candidates": "side-session-notes/line9-candidates.md",
        "plan_file": "plan.md",
        "plan_on_board": [],
        "picks": [],
        "lane_notes": {},
        "extra_backlog": [],
        "waiting_on_jm": [],
        "notes": ["note one"],
    }


NEW_HEADER_PLAN = (
    "# Plan\n\n## Epics and dependencies\n\n"
    "| Epic | What it delivers | Size | Can start | Waits on | Unblocks |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
    "| Beta slots | two | medium | now | nothing | y |\n\n"
    "## Next section\n"
)


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "worktrees"
    make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    make_repo(r / "companion-fresh-main", {"docs/DECISIONS.md": "# Decisions\n"})
    make_repo(r / "companion", {
        "board/tonight-context.json": base_context(),
        "board/index.html": "page",
    }, message="0: board tonight context")
    wt = make_repo(r / "companion-settings", {"voice/settings.py": "x = 1\n"}, branch="settings-slots")
    write(wt, {"voice/wip.py": "y = 2\n"})
    _git(wt, "add", "voice/wip.py")
    write(r, {"plan.md": NEW_HEADER_PLAN,
              "side-session-notes/line9-candidates.md": "# Line 9\n"})
    return r


def set_context(root, ctx):
    write(root, {"companion/board/tonight-context.json": ctx})


def lanes_by_id(result):
    return {ln["id"]: ln for ln in result["lanes"]}


# ---------------------------------------------------------------- 1) plan table header
def test_plan_header_with_what_it_delivers_is_not_a_card(root):
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "plan-epic" not in lanes
    assert lanes["plan-beta-slots"]["title"] == "Beta slots"
    assert not any(ln["headline"].startswith("Not started · size of work") for ln in lanes.values())


def test_real_epic_in_a_what_it_delivers_plan_stays_a_card(root):
    plan = NEW_HEADER_PLAN.replace(
        "| Beta slots | two | medium | now | nothing | y |",
        "| Beta slots | two | medium | now | nothing | y |\n"
        "| Epic — caregiver voice notes | four | medium | later | voice slot interface | w |")
    (root / "plan.md").write_text(plan)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "plan-epic" not in lanes
    epic = lanes["plan-epic-caregiver-voice-notes"]
    assert epic["state"] == "backlog" and epic["title"] == "Epic — caregiver voice notes"


def test_old_delivers_header_is_still_skipped(root):
    (root / "plan.md").write_text(
        "# Plan\n\n## Epics and dependencies\n\n"
        "| Epic | Delivers | Size | Can start | Waits on | Unblocks |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| Beta slots | two | medium | now | nothing | y |\n\n## Next section\n")
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "plan-epic" not in lanes and "plan-beta-slots" in lanes


# ---------------------------------------------------------------- 2) hide_workstreams in collect()
def test_hide_workstreams_drops_the_integrator_lane_from_the_final_list(root):
    before = lanes_by_id(bt.collect(str(root)))
    assert "0-integrator" in before  # its staged worktree files make it noisy
    ctx = base_context()
    ctx["hide_workstreams"] = ["0-integrator"]
    set_context(root, ctx)
    after = lanes_by_id(bt.collect(str(root)))
    assert "0-integrator" not in after
    # every other lane is untouched
    assert set(after) == set(before) - {"0-integrator"}
    for k in after:
        assert after[k] == before[k], k


def test_hide_workstreams_drops_a_done_card_id_too(root):
    ctx = base_context()
    ctx["hide_workstreams"] = ["tag-tables", "wait-1"]
    ctx["waiting_on_jm"] = [{"title": "Card", "text": "Do it", "note": "JM"}]
    ctx["extra_backlog"] = [{"id": "extra-one", "title": "Extra one"}]
    set_context(root, ctx)
    ids = [ln["id"] for ln in bt.collect(str(root))["lanes"]]
    assert "tag-tables" not in ids and "wait-1" not in ids
    assert "extra-one" in ids  # not named, still shown


def test_no_hide_workstreams_leaves_the_output_unchanged(root):
    before = bt.collect(str(root))
    ctx = base_context()
    ctx["hide_workstreams"] = []
    set_context(root, ctx)
    after = bt.collect(str(root))
    assert {k: v for k, v in after.items() if k != "generated_at"} == \
           {k: v for k, v in before.items() if k != "generated_at"}


# ---------------------------------------------------------------- 3) extra_backlog state
def test_extra_backlog_renders_its_state_and_colour(root):
    ctx = base_context()
    ctx["extra_backlog"] = [
        {"id": "traffic-dial", "title": "Traffic dial", "state": "in_progress",
         "headline": "Dialling in traffic", "where": "companion-fresh-main"},
        {"id": "finished-one", "title": "Finished one", "state": "done", "headline": "Done"},
        {"id": "waiting-one", "title": "Waiting one", "state": "blocked", "headline": "Blocked"},
        {"id": "plain-one", "title": "Plain one", "headline": "Not started"},
    ]
    set_context(root, ctx)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert lanes["traffic-dial"]["state"] == "in_progress"
    assert lanes["traffic-dial"]["color"] == bt.STATE_COLORS["in_progress"]
    assert lanes["traffic-dial"]["color"] != bt.STATE_COLORS["backlog"]
    assert lanes["finished-one"]["state"] == "done" and lanes["finished-one"]["color"] == bt.STATE_COLORS["done"]
    assert lanes["waiting-one"]["state"] == "blocked" and lanes["waiting-one"]["color"] == bt.STATE_COLORS["blocked"]
    # absent state defaults to backlog with the backlog colour
    assert lanes["plain-one"]["state"] == "backlog" and lanes["plain-one"]["color"] == bt.STATE_COLORS["backlog"]
    assert lanes["plain-one"]["color"] == "#78909c"
