"""scripts/board_tonight.py: context-driven done workstreams (hide_workstreams, done_workstreams).

Merged workstreams are shown as done cards written in companion/board/tonight-context.json.
When the two keys are absent the collector's output is unchanged. Offline: every test builds
its own throwaway root in tmp_path (no real sessions, no network).
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location("board_tonight_ctx", ROOT / "scripts" / "board_tonight.py")
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)

LANE_KEYS = {"id", "title", "color", "state", "where", "headline", "waiting_on", "details", "updated_at"}
DONE_COLOR = "#2e7d32"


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


DONE_CARDS = [
    {"id": "settings-slots", "title": "Settings and plug-in slots epic", "where": "local main",
     "headline": "Merged into local main (fb25f0c)",
     "details": ["voice/slots.py", "verify-voice green"]},
    {"id": "tag-translator", "title": "Tag translator + brain told about tags", "where": "local main",
     "headline": "Merged into local main (47c095a) — TTS_TAGS_ENABLED default off"},
    {"id": "board-tonight-tests", "title": "Board tests (collector)", "where": "local main",
     "headline": "Merged into local main (e330878) — 37 offline tests",
     "updated_at": "2026-12-21T05:00:00Z"},
    {"id": "board", "title": "Board: all open work on the kanban", "where": "local main",
     "headline": "Merged into local main (e330878, fixes 8022e56)"},
]


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "worktrees"
    make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    make_repo(r / "companion-fresh-main", {"docs/DECISIONS.md": "# Decisions\n"})
    make_repo(r / "companion", {
        "board/tonight-context.json": base_context(),
        "board/index.html": "page",
    }, message="0: board tonight context")
    # the old settings-slots worktree and a staged board change: both would show as open
    wt = make_repo(r / "companion-settings", {"voice/settings.py": "x = 1\n"}, branch="settings-slots")
    write(wt, {"voice/wip.py": "y = 2\n"})
    _git(wt, "add", "voice/wip.py")
    write(r / "companion", {"board/index.html": "changed"})
    _git(r / "companion", "add", "board/index.html")
    write(r, {"plan.md": "# Plan\n\n## Epics and dependencies\n\n"
                         "| Epic | Delivers | Size | Can start | Waits on | Unblocks |\n"
                         "| --- | --- | --- | --- | --- | --- |\n"
                         "| Beta slots | two | medium | now | nothing | y |\n\n## Next section\n",
              "side-session-notes/line9-candidates.md": "# Line 9\n"})
    return r


def set_context(root, ctx):
    write(root, {"companion/board/tonight-context.json": ctx})


def lanes_by_id(result):
    return {ln["id"]: ln for ln in result["lanes"]}


def ids(result):
    return [ln["id"] for ln in result["lanes"]]


# ---------------------------------------------------------------- without the new keys
def test_output_is_unchanged_when_the_new_keys_are_absent(root):
    before = bt.collect(str(root))
    lanes = lanes_by_id(before)
    # both stale lanes show as open when nothing hides them
    assert lanes["settings-slots"]["state"] == "in_progress"
    assert "Running in its own copy of the code" in lanes["settings-slots"]["headline"]
    assert lanes["board"]["state"] == "in_progress"
    assert not any(ln["state"] == "done" and ln["title"] in {c["title"] for c in DONE_CARDS}
                   for ln in before["lanes"])

    # empty lists behave exactly like absent keys
    ctx = base_context()
    ctx["hide_workstreams"] = []
    ctx["done_workstreams"] = []
    set_context(root, ctx)
    after = bt.collect(str(root))
    assert ids(after) == ids(before)
    for ln in after["lanes"]:
        a, b = dict(ln), dict(lanes[ln["id"]])
        assert a == b, ln["id"]
    assert {k: v for k, v in after.items() if k != "generated_at"} == \
           {k: v for k, v in before.items() if k != "generated_at"}


def test_absent_keys_keep_the_board_lane_done_for_committed_work(tmp_path):
    r = tmp_path / "worktrees"
    make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    make_repo(r / "companion", {"board/tonight-context.json": base_context(),
                                "board/index.html": "page"},
              message="0: board tonight context")
    assert lanes_by_id(bt.collect(str(r)))["board"]["state"] == "done"


# ---------------------------------------------------------------- hide_workstreams
def test_hide_workstreams_hides_the_settings_slots_and_board_lanes(root):
    ctx = base_context()
    ctx["hide_workstreams"] = ["settings-slots", "board"]
    set_context(root, ctx)
    result = bt.collect(str(root))
    lane_ids = ids(result)
    assert "settings-slots" not in lane_ids
    assert "board" not in lane_ids
    assert len(lane_ids) == len(set(lane_ids))
    # the other workstream cards stay
    assert {"line9", "tag-tables", "inworld-tagcheck", "cartesia-speed"} <= set(lane_ids)


def test_hide_workstreams_only_hides_the_ids_named(root):
    ctx = base_context()
    ctx["hide_workstreams"] = ["settings-slots"]
    set_context(root, ctx)
    lane_ids = ids(bt.collect(str(root)))
    assert "settings-slots" not in lane_ids
    assert "board" in lane_ids  # not named, so still shown


def test_hide_workstreams_tolerates_a_bad_value(root):
    ctx = base_context()
    ctx["hide_workstreams"] = "settings-slots"  # wrong type: no crash, nothing hidden
    set_context(root, ctx)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "settings-slots" in lanes and "board" in lanes


# ---------------------------------------------------------------- done_workstreams
def test_done_workstreams_render_done_cards_with_details(root):
    ctx = base_context()
    ctx["hide_workstreams"] = ["settings-slots", "board"]
    ctx["done_workstreams"] = DONE_CARDS
    set_context(root, ctx)
    result = bt.collect(str(root))
    json.dumps(result)  # serializable
    lanes = lanes_by_id(result)
    assert len(ids(result)) == len(set(ids(result))), "lane ids must be unique"
    for card in DONE_CARDS:
        ln = lanes[card["id"]]
        assert LANE_KEYS <= set(ln), card["id"]
        assert ln["state"] == "done"
        assert ln["color"] == DONE_COLOR
        assert ln["title"] == card["title"]
        assert ln["headline"] == card["headline"]
        assert ln["where"] == card.get("where", "local main")
        assert ln["waiting_on"] == ""
        assert ln["details"] == card.get("details", [])
        assert ln["updated_at"] == card.get("updated_at")
    # details and updated_at carried through where given
    assert lanes["settings-slots"]["details"] == ["voice/slots.py", "verify-voice green"]
    assert lanes["board-tonight-tests"]["updated_at"] == "2026-12-21T05:00:00Z"
    assert lanes["tag-translator"]["details"] == []


def test_done_workstreams_sit_in_the_workstreams_group(root):
    ctx = base_context()
    ctx["hide_workstreams"] = ["settings-slots", "board"]
    ctx["done_workstreams"] = DONE_CARDS
    set_context(root, ctx)
    lane_ids = ids(bt.collect(str(root)))
    assert len(lane_ids) == len(set(lane_ids))
    # after cartesia-speed (last computed workstream) and before the backlog cards
    start = lane_ids.index("cartesia-speed") + 1
    assert lane_ids[start:start + len(DONE_CARDS)] == [c["id"] for c in DONE_CARDS]
    assert any(i.startswith("plan-") for i in lane_ids[start + len(DONE_CARDS):])


def test_done_card_shows_even_when_its_old_lane_is_hidden(root):
    # the done card replaces the stale open card that shared its id
    ctx = base_context()
    ctx["hide_workstreams"] = ["settings-slots", "board"]
    ctx["done_workstreams"] = [c for c in DONE_CARDS if c["id"] in ("settings-slots", "board")]
    set_context(root, ctx)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert lanes["settings-slots"]["state"] == "done"
    assert lanes["settings-slots"]["headline"] == "Merged into local main (fb25f0c)"
    assert lanes["board"]["state"] == "done"


def test_done_workstreams_skip_incomplete_entries(root):
    ctx = base_context()
    ctx["done_workstreams"] = [
        {"title": "No id"},
        {"id": "no-title"},
        "not a dict",
        {"id": "good", "title": "Good card"},  # defaults for where/headline/details
    ]
    set_context(root, ctx)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "good" in lanes
    assert lanes["good"]["state"] == "done"
    assert lanes["good"]["where"] == "local main"
    assert lanes["good"]["headline"] == "Done"
    assert lanes["good"]["details"] == []
    assert "no-title" not in lanes and "" not in lanes


def test_done_workstreams_empty_does_not_hide_anything(root):
    ctx = base_context()
    ctx["done_workstreams"] = []
    set_context(root, ctx)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert lanes["settings-slots"]["state"] == "in_progress"
    assert lanes["board"]["state"] == "in_progress"
