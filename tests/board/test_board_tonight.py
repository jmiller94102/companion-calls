"""scripts/board_tonight.py: the board's data-gatherer, exercised against small synthetic worktrees.

collect(root) reads named files and read-only git state from sibling worktree folders under
root. Every test builds its own throwaway root in tmp_path (no real sessions, no network).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location("board_tonight", ROOT / "scripts" / "board_tonight.py")
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)

TOP_KEYS = {"generated_at", "sprint", "picks", "lanes", "recordings", "sessions", "notes", "old_worktrees"}
LANE_KEYS = {"id", "title", "color", "state", "where", "headline", "waiting_on", "details", "updated_at"}
STATES = {"done", "in_progress", "blocked", "backlog"}
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

# Not shaped like a real key name (no *_API_KEY) so the secrets sentinel does not treat this
# file as a check that uses a key: it only ever writes these fake values into throwaway .env files.
ENV_FRESH = "GROQ_KEY=SENTINEL-env-fresh-value\nDEEPGRAM_TOKEN=SENTINEL-env-fresh-second\n"
ENV_COMP = "LIVE_KEY=SENTINEL-env-companion-value\n"
ENV_MAIN = "MAIN_KEY=SENTINEL-env-main-value\n"
SENTINELS = ["SENTINEL-env-fresh-value", "SENTINEL-env-fresh-second",
             "SENTINEL-env-companion-value", "SENTINEL-env-main-value"]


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


def stamp(path):
    return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fresh_with_main_ahead(r, approved_test=True):
    """A companion-fresh repo whose branch voice-test-baseline is one commit behind local main."""
    files = fresh_files()
    if not approved_test:
        del files["tests/voice/test_x_hosted_tts_slots.py"]
    fresh = make_repo(r / "companion-fresh", files, branch="voice-test-baseline")
    _git(fresh, "branch", "main")
    _git(fresh, "symbolic-ref", "HEAD", "refs/heads/main")  # commit on main without a checkout
    write(fresh, {"bench/extra.txt": "main only\n"})
    _git(fresh, "add", "-A")
    _git(fresh, "commit", "-q", "-m", "0: main moves ahead")
    _git(fresh, "symbolic-ref", "HEAD", "refs/heads/voice-test-baseline")
    _git(fresh, "read-tree", "HEAD")  # index back to the branch tip; the extra file stays untracked
    return fresh


def lines_txt():
    # 9 lines; line 9 is still the placeholder, so the line-9 card waits on JM
    return "".join(f"Test line {i}\n" for i in range(1, 9)) + "A long story line about 60 words (placeholder)\n"


def fresh_files():
    inworld = [{"variant": "plain", "line": i, "ok": True, "request_sec": float(i), "audio_sec": i / 10}
               for i in range(1, 10)]
    inworld += [{"variant": "plain", "line": 9, "ok": False},
                {"variant": "tagcheck", "line": 1, "ok": True, "request_sec": 99.0, "audio_sec": 99.0}]
    return {
        "bench/lines.txt": lines_txt(),
        "bench/record_lines.py": '"""Record the test lines with Serena (Inworld) and Rory (Cartesia)."""\n',
        "bench/inworld/timings.json": inworld,
        "bench/inworld/audio/plain/01.wav": "RIFF",
        "bench/inworld/audio/plain/02.wav": "RIFF",
        "bench/inworld/audio/plain/notes.txt": "not a clip",
        "bench/inworld/audio/tagcheck/01.wav": "RIFF",
        "bench/cartesia/timings.json": [{"variant": "plain", "line": 1, "ok": True,
                                         "request_sec": 1.2, "audio_sec": 0.6}],
        "bench/cartesia/audio/plain/01.wav": "RIFF",
        "bench/fireworks/NOTES.md": "notes\n",
        "bench/fireworks/brain_check.json": [{"model": "model-a"}, {"model": "model-b"}],
        "bench/tag-tables/tag-tables.md": "a\nb\nc\nd\n",
        "bench/inworld/tagcheck/pack.json": [{"clip": 1}, {"clip": 2}],
        "bench/inworld/tagcheck/clips/01.wav": "RIFF",
        "voice/providers.py": "CARTESIA_SPEED = 0.9\n",
        "bench/cartesia/audio/slow/01.wav": "RIFF",
        "docs/progress/A-voice.json": {"session": "A-voice", "heartbeat_at": "2026-12-21T00:00:00Z",
                                       "now": "testing the board", "activity": "writing tests"},
        "tests/voice/test_x_hosted_tts_slots.py": "def test_x():\n    pass\n",
        ".env": ENV_FRESH,
    }


def context():
    return {
        "sprint": "test sprint",
        "line9_candidates": "side-session-notes/line9-candidates.md",
        "plan_file": "plan.md",
        "plan_on_board": ["Alpha polish"],
        "picks": [
            {"provider": "Inworld", "voice": "Serena", "script_name": "Serena", "confirmed": True},
            {"provider": "Cartesia", "voice": "Rory", "script_name": "Rory", "confirmed": True},
            {"provider": "Fireworks brain", "voice": "model-a", "script_name": "model-a", "confirmed": True},
        ],
        "lane_notes": {"inworld": "line 9 re-recorded"},
        "extra_backlog": [{"id": "tag-translator", "title": "Tag translator", "where": "plan",
                           "headline": "Not started", "waiting_on": "voice slot interface",
                           "details": ["detail"]}],
        "waiting_on_jm": [
            {"title": "Tag-check listening", "from": "Inworld tag check", "text": "Listen and score.",
             "note": "JM: remind me",
             "done_when_file": "companion-fresh/bench/inworld/tagcheck/scores.md",
             "done_text": "Scores received"},
            {"title": "Fireworks scoring", "from": "Fireworks lane", "closed": True,
             "closed_text": "Skipped by JM", "closed_at": "2026-12-21T04:31:00Z",
             "text": "JM chose skip."},
        ],
        "notes": ["note one"],
    }


PLAN_MD = (
    "# Plan\n\n## Epics and dependencies\n\n"
    "| Epic | Delivers | Size | Can start | Waits on | Unblocks |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
    "| Alpha polish | one | small | now | - | x |\n"
    "| Beta slots | two | medium | now | nothing | y |\n"
    "| Gamma long | three | large | later | voice slot interface | z |\n\n"
    "## Next section\n"
)

CANDIDATES_MD = (
    "# Line 9\n\n"
    "## Candidate A — the neighbour's tomatoes\n\nA story about tomatoes.\n\n"
    "## Candidate B — the porch\n\nA story about the porch.\n\n"
    "Recommended pick: A\n"
)


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "worktrees"
    make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    make_repo(r / "companion-fresh-main", {"docs/DECISIONS.md": "# Decisions\n", ".env": ENV_MAIN})
    make_repo(r / "companion", {
        "board/tonight-context.json": context(),
        "board/index.html": "page",
        "docs/progress/0-integrator.json": {"heartbeat_at": "2026-12-21T01:00:00Z", "activity": "merging"},
        ".env": ENV_COMP,
    })
    make_repo(r / "companion-voice", {"docs/progress/A-voice.json":
                                      {"heartbeat_at": "2026-12-20T23:00:00Z", "activity": "recording"}})
    (r / "companion-sim").mkdir()
    write(r, {"plan.md": PLAN_MD, "side-session-notes/line9-candidates.md": CANDIDATES_MD})
    return r


def lanes_by_id(result):
    return {ln["id"]: ln for ln in result["lanes"]}


# ---------------------------------------------------------------- shape
def test_collect_returns_the_full_json_shape(root):
    result = bt.collect(str(root))
    assert set(result) == TOP_KEYS
    assert ISO.match(result["generated_at"])
    assert result["sprint"] == "test sprint"
    assert result["notes"] == ["note one"]
    ids = [ln["id"] for ln in result["lanes"]]
    assert len(ids) == len(set(ids)), "lane ids must be unique"
    assert {"inworld", "cartesia", "0-integrator", "fireworks", "line9", "tag-tables",
            "inworld-tagcheck", "cartesia-speed", "settings-slots", "wait-1", "wait-2"} <= set(ids)
    for ln in result["lanes"]:
        assert LANE_KEYS <= set(ln), ln["id"]
        assert ln["state"] in STATES, ln["id"]
        assert isinstance(ln["details"], list) and all(ln["details"])
    json.dumps(result)  # serializable


def test_cli_prints_the_same_json(root):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "board_tonight.py"), str(root)],
                       capture_output=True, text=True, timeout=60, check=True)
    result = json.loads(r.stdout)
    assert set(result) == TOP_KEYS
    assert "inworld" in lanes_by_id(result)


# ---------------------------------------------------------------- voice lanes
def test_record_lanes_read_timings_and_clips(root):
    result = bt.collect(str(root))
    lanes = lanes_by_id(result)
    iw = lanes["inworld"]
    assert iw["state"] == "done"
    assert iw["lines_total"] == 9
    assert iw["headline"].startswith("9 of 9 test lines recorded · voice Serena confirmed")
    assert "saved on the voice-test-baseline branch" in iw["headline"]
    assert iw["waiting_on"] == ""
    assert iw["details"] == ["line 9 re-recorded"]
    assert iw["where"] == "companion-fresh · branch voice-test-baseline"
    assert iw["updated_at"] == stamp(root / "companion-fresh/bench/inworld/timings.json")
    # the tagcheck variant has its own card, so it is not listed among the voice variants
    assert iw["variants"] == [{"name": "plain", "lines": 9, "ok": 9, "failed": 1, "clips": 2,
                               "median_request_sec": 5.0, "median_audio_sec": 0.5}]

    ca = lanes["cartesia"]
    assert ca["state"] == "in_progress"
    assert ca["headline"] == "1 of 9 test lines recorded · voice Rory confirmed"
    assert ca["waiting_on"] == "Recording the test lines (check again shortly)"
    assert ca["variants"] == [{"name": "plain", "lines": 1, "ok": 1, "failed": 0, "clips": 1,
                               "median_request_sec": 1.2, "median_audio_sec": 0.6}]


def test_recordings_summary_matches_the_voice_lanes(root):
    result = bt.collect(str(root))
    recs = {r["id"]: r for r in result["recordings"]}
    assert list(recs) == ["inworld", "cartesia"]
    for rec in recs.values():
        assert set(rec) == {"id", "title", "color", "variants", "lines_total", "updated_at"}
        assert rec["lines_total"] == 9
    assert recs["inworld"]["title"] == "Inworld lane — Serena"
    assert recs["inworld"]["variants"][0]["clips"] == 2
    assert recs["cartesia"]["variants"][0]["lines"] == 1
    assert recs["inworld"]["updated_at"] == stamp(root / "companion-fresh/bench/inworld/timings.json")


def test_voice_commit_state_blocked_when_staged_and_main_not_ahead(tmp_path):
    # the approved hosted-TTS test is not in HEAD yet, and the voice work is staged
    r = tmp_path / "worktrees"
    files = fresh_files()
    del files["tests/voice/test_x_hosted_tts_slots.py"]
    fresh = make_repo(r / "companion-fresh", files, branch="voice-test-baseline")
    write(fresh, {"voice/new_voice.py": "x = 1\n"})
    _git(fresh, "add", "voice/new_voice.py")
    lanes = lanes_by_id(bt.collect(str(r)))
    for name in ("inworld", "cartesia"):
        c = lanes[name]["commit"]
        assert c == {"staged": ["voice/new_voice.py"], "main_ahead": 0, "state": "blocked",
                     "note": "The voice work is ready but not saved yet: it waits for the approved "
                             "test change to land on the main branch"}
        assert lanes[name]["waiting_on"] == c["note"]
    # cartesia is still in progress: no "saved on the branch" suffix is added
    assert "saved on" not in lanes["cartesia"]["headline"]


def test_voice_commit_state_ready_when_main_is_ahead(tmp_path):
    r = tmp_path / "worktrees"
    fresh = fresh_with_main_ahead(r, approved_test=False)
    write(fresh, {"voice/new_voice.py": "x = 1\n"})
    _git(fresh, "add", "voice/new_voice.py")
    lanes = lanes_by_id(bt.collect(str(r)))
    c = lanes["inworld"]["commit"]
    assert c["main_ahead"] == 1 and c["state"] == "ready"
    assert c["note"] == "The voice work is ready to save: the main branch has newer changes to bring in first"
    assert lanes["inworld"]["waiting_on"] == c["note"]


def test_record_lane_tolerates_bad_timings(tmp_path):
    r = tmp_path / "worktrees"
    files = fresh_files()
    files["bench/inworld/timings.json"] = '{"not": "a list"}'
    files["bench/cartesia/timings.json"] = "{not json"
    make_repo(r / "companion-fresh", files, branch="voice-test-baseline")
    lanes = lanes_by_id(bt.collect(str(r)))
    assert lanes["inworld"]["variants"] == [] and lanes["inworld"]["state"] == "in_progress"
    assert lanes["cartesia"]["variants"] == []
    assert lanes["inworld"]["headline"] == "0 of 9 test lines recorded"


# ---------------------------------------------------------------- picks
def test_picks_are_checked_against_files(root):
    picks = {p["provider"]: p for p in bt.collect(str(root))["picks"]}
    assert picks["Inworld"]["in_script"] is True and picks["Inworld"]["source"] == "bench/record_lines.py"
    assert picks["Cartesia"]["in_script"] is True and picks["Cartesia"]["source"] == "bench/record_lines.py"
    fw = picks["Fireworks brain"]
    assert fw["in_script"] is True and fw["source"] == "bench/fireworks/brain_check.json"
    assert fw["confirmed"] is True


def test_pick_missing_from_its_file_is_flagged(root):
    ctx = context()
    ctx["picks"] = [{"provider": "Inworld", "voice": "Nobody", "script_name": "Nobody"},
                    {"provider": "Fireworks brain", "voice": "model-z", "script_name": "model-z"}]
    write(root, {"companion/board/tonight-context.json": ctx})
    picks = bt.collect(str(root))["picks"]
    assert [(p["in_script"], p["source"]) for p in picks] == [(False, ""), (False, "")]


# ---------------------------------------------------------------- waiting on JM
def test_waiting_on_jm_card_is_blocked_until_its_done_when_file_exists(root):
    lanes = lanes_by_id(bt.collect(str(root)))
    w = lanes["wait-1"]
    assert w["state"] == "blocked" and w["kind"] == "waiting_on_jm"
    assert w["title"] == "Tag-check listening"
    assert w["where"] == "waiting on JM"
    assert w["headline"] == "Listen and score."
    assert w["waiting_on"] == "JM: remind me"
    assert w["meta"] == "scores file: companion-fresh/bench/inworld/tagcheck/scores.md"
    assert "closed" not in w

    done_file = root / "companion-fresh/bench/inworld/tagcheck/scores.md"
    done_file.write_text("Clip 01: 4, no, breathe\n")
    w = lanes_by_id(bt.collect(str(root)))["wait-1"]
    assert w["state"] == "done"
    assert w["where"] == "JM action done"
    assert w["headline"] == "Scores received"
    assert w["waiting_on"] == ""
    assert w["updated_at"] == stamp(done_file)
    assert "kind" not in w and "closed" not in w


def test_waiting_on_jm_done_text_falls_back_to_the_file_name(root):
    ctx = context()
    ctx["waiting_on_jm"] = [{"title": "Upload scores", "from": "x", "text": "do it",
                             "done_when_file": "companion-fresh/bench/inworld/tagcheck/scores.md"}]
    write(root, {"companion/board/tonight-context.json": ctx,
                 "companion-fresh/bench/inworld/tagcheck/scores.md": "scores\n"})
    w = lanes_by_id(bt.collect(str(root)))["wait-1"]
    assert w["state"] == "done"
    assert w["headline"] == "Scores received in companion-fresh/bench/inworld/tagcheck/scores.md"


def test_closed_entry_lands_in_done(root):
    w = lanes_by_id(bt.collect(str(root)))["wait-2"]
    assert w["state"] == "done" and w["closed"] is True
    assert w["title"] == "Fireworks scoring"
    assert w["where"] == "closed by JM"
    assert w["headline"] == "Skipped by JM"
    assert w["updated_at"] == "2026-12-21T04:31:00Z"
    assert w["details"] == ["JM chose skip."]
    assert w["waiting_on"] == ""
    assert "kind" not in w


def test_waiting_entry_without_title_or_closed_text_uses_defaults(root):
    ctx = context()
    ctx["waiting_on_jm"] = [{"from": "Voice lane", "text": "please listen"},
                            {"from": "x", "closed": True, "text": "t"}]
    write(root, {"companion/board/tonight-context.json": ctx})
    lanes = lanes_by_id(bt.collect(str(root)))
    assert lanes["wait-1"]["title"] == "Waiting on JM: Voice lane"
    assert lanes["wait-1"]["waiting_on"] == "JM"
    assert lanes["wait-2"]["headline"] == "Closed by JM"
    assert lanes["wait-2"]["updated_at"] is None


# ---------------------------------------------------------------- workstreams
def test_line9_candidates_block_on_jm_pick(root):
    ln = lanes_by_id(bt.collect(str(root)))["line9"]
    assert ln["state"] == "blocked" and ln["kind"] == "waiting_on_jm"
    assert ln["headline"] == "Draft ready: 2 candidates (A/B), recommended A · lines.txt not edited yet"
    assert ln["waiting_on"].startswith("JM: pick candidate A/B (recommended A)")
    assert ln["details"] == ["Candidate A — the neighbour's tomatoes: A story about tomatoes.",
                             "Candidate B — the porch: A story about the porch."]
    assert ln["updated_at"] == stamp(root / "side-session-notes/line9-candidates.md")


def test_line9_done_once_lines_txt_has_the_new_line(root):
    write(root, {"companion-fresh/bench/lines.txt": "".join(f"Test line {i}\n" for i in range(1, 10))})
    ln = lanes_by_id(bt.collect(str(root)))["line9"]
    assert ln["state"] == "done" and ln["kind"] == ""
    assert ln["where"] == "bench/lines.txt"


def test_line9_in_progress_without_candidates_file(root):
    (root / "side-session-notes/line9-candidates.md").unlink()
    ln = lanes_by_id(bt.collect(str(root)))["line9"]
    assert ln["state"] == "in_progress" and ln["kind"] == ""
    assert ln["waiting_on"] == "JM: approve the drafted ~60-word line 9"


def test_line9_is_not_done_when_lines_txt_is_missing_or_empty(tmp_path):
    # A missing or empty bench/lines.txt has no new line 9: it must never read as done.
    r = tmp_path / "worktrees"
    fresh = make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    write(r, {"side-session-notes/line9-candidates.md": CANDIDATES_MD})
    (fresh / "bench/lines.txt").unlink()
    ln = lanes_by_id(bt.collect(str(r)))["line9"]
    assert ln["state"] == "blocked" and ln["kind"] == "waiting_on_jm"
    assert "not edited yet" in ln["headline"]
    write(fresh, {"bench/lines.txt": "\n\n"})  # empty: still no line 9
    ln = lanes_by_id(bt.collect(str(r)))["line9"]
    assert ln["state"] == "blocked" and ln["kind"] == "waiting_on_jm"
    (r / "side-session-notes/line9-candidates.md").unlink()
    ln = lanes_by_id(bt.collect(str(r)))["line9"]
    assert ln["state"] == "in_progress" and ln["kind"] == ""


def test_workstream_cards_reflect_their_files(root):
    lanes = lanes_by_id(bt.collect(str(root)))
    tt = lanes["tag-tables"]
    assert tt["state"] == "done" and tt["headline"] == "Done — tag tables written (4 lines)"
    assert tt["updated_at"] == stamp(root / "companion-fresh/bench/tag-tables/tag-tables.md")
    tc = lanes["inworld-tagcheck"]
    assert tc["state"] == "done"
    assert tc["headline"] == "Done — listening pack ready: 2 tagged clips, each with its plain version"
    assert tc["updated_at"] == stamp(root / "companion-fresh/bench/inworld/tagcheck/pack.json")
    sp = lanes["cartesia-speed"]
    assert sp["state"] == "in_progress"
    assert sp["headline"] == "Speed setting added to the code · 1 of 9 slower re-recordings done"
    assert sp["waiting_on"] == "Re-recording the test lines at the slower speed"
    ss = lanes["settings-slots"]
    assert ss["state"] == "in_progress"
    assert ss["headline"] == "Session started — its own copy of the code has not been created yet"


def test_workstream_cards_when_their_files_are_missing(tmp_path):
    r = tmp_path / "empty"
    r.mkdir()
    lanes = lanes_by_id(bt.collect(str(r)))
    assert lanes["tag-tables"]["state"] == "in_progress"
    assert lanes["inworld-tagcheck"]["state"] == "in_progress"
    assert lanes["cartesia-speed"]["state"] == "in_progress"
    assert lanes["cartesia-speed"]["headline"] == "Speed setting not added yet · 0 of ? slower re-recordings done"
    assert lanes["line9"]["state"] in STATES  # no lines.txt: still returns a well-formed lane
    assert lanes["settings-slots"]["state"] == "in_progress"


def test_cartesia_speed_done_when_slow_clips_cover_every_line(root):
    write(root, {f"companion-fresh/bench/cartesia/audio/slow/{i:02d}.wav": "RIFF" for i in range(2, 10)})
    sp = lanes_by_id(bt.collect(str(root)))["cartesia-speed"]
    assert sp["state"] == "done"
    assert sp["headline"] == "Done — slower recordings finished (9 of 9)"
    assert sp["waiting_on"] == ""


def test_settings_slots_worktree_card(root):
    wt = make_repo(root / "companion-settings", {"voice/settings.py": "x = 1\n"}, branch="settings-slots")
    write(wt, {"voice/wip.py": "y = 2\n"})
    _git(wt, "add", "voice/wip.py")
    ss = lanes_by_id(bt.collect(str(root)))["settings-slots"]
    assert ss["where"] == "companion-settings · branch settings-slots"
    assert ss["headline"] == ("Running in its own copy of the code (branch settings-slots) — "
                              "0 saved change(s) so far, 1 file(s) being edited")
    assert ss["details"] == ["files being edited: voice/wip.py"]
    assert ss["updated_at"] == stamp(wt)


# ---------------------------------------------------------------- 0-integrator, fireworks, board
def test_integrator_lane_idle(root):
    ln = lanes_by_id(bt.collect(str(root)))["0-integrator"]
    assert ln["state"] == "backlog"
    assert ln["headline"] == "no TEST-CHANGE in progress on companion-fresh-main"
    assert ln["where"] == "companion-fresh-main · branch main"


def test_integrator_lane_blocked_on_staged_decision(root):
    fm = root / "companion-fresh-main"
    with open(fm / "docs/DECISIONS.md", "a") as f:
        f.write("\n## 2026-12-21 0-integrator TEST-CHANGE sentinel covers hosted TTS slots\n")
    _git(fm, "add", "docs/DECISIONS.md")
    ln = lanes_by_id(bt.collect(str(root)))["0-integrator"]
    assert ln["state"] == "blocked"
    assert ln["headline"] == "TEST-CHANGE entry staged, not committed"
    assert ln["details"] == ["## 2026-12-21 0-integrator TEST-CHANGE sentinel covers hosted TTS slots"]
    assert ln["heading"] == "## 2026-12-21 0-integrator TEST-CHANGE sentinel covers hosted TTS slots"
    assert "JM: decide the a3_latency fixture blocker" in ln["waiting_on"]


def test_integrator_lane_in_progress_when_editing_other_files(root):
    fm = root / "companion-fresh-main"
    write(fm, {"docs/notes.md": "wip\n"})
    _git(fm, "add", "docs/notes.md")
    ln = lanes_by_id(bt.collect(str(root)))["0-integrator"]
    assert ln["state"] == "in_progress"
    assert ln["staged"] == ["docs/notes.md"]
    assert "1 files ready to save" in ln["headline"]


def test_integrator_lane_done_when_main_is_ahead(tmp_path):
    r = tmp_path / "worktrees"
    fm = make_repo(r / "companion-fresh-main", {"docs/DECISIONS.md": "# Decisions\n"})
    fresh_with_main_ahead(r)
    write(r, {"companion/board/tonight-context.json": {}})
    ln = lanes_by_id(bt.collect(str(r)))["0-integrator"]
    assert ln["state"] == "done"
    assert ln["headline"].startswith("Saved on the main branch: ")
    assert fm.exists()


def test_integrator_lane_missing_worktree(root):
    import shutil
    shutil.rmtree(root / "companion-fresh-main")
    ln = lanes_by_id(bt.collect(str(root)))["0-integrator"]
    assert ln["state"] == "backlog"
    assert ln["headline"] == "worktree companion-fresh-main not found"


def test_fireworks_lane_done(root):
    fw = lanes_by_id(bt.collect(str(root)))["fireworks"]
    assert fw["state"] == "done"
    assert fw["headline"] == "Done — 2 replies tested from 2 models · JM picked model-a"
    assert fw["details"] == ["models tested: model-a, model-b",
                             "notes: companion-fresh/bench/fireworks/NOTES.md"]
    assert fw["updated_at"] == stamp(root / "companion-fresh/bench/fireworks/NOTES.md")


def test_fireworks_lane_in_progress_without_notes(tmp_path):
    r = tmp_path / "empty"
    r.mkdir()
    fw = lanes_by_id(bt.collect(str(r)))["fireworks"]
    assert fw["state"] == "in_progress" and fw["headline"] == "In progress"


def test_board_lane_absent_when_nothing_board_related_is_open(root):
    assert "board" not in lanes_by_id(bt.collect(str(root)))


def test_board_lane_done_for_committed_board_work(tmp_path):
    r = tmp_path / "worktrees"
    make_repo(r / "companion", {"board/tonight-context.json": context(),
                                "board/index.html": "page"},
              message="0: board tonight context")
    make_repo(r / "companion-fresh", fresh_files(), branch="voice-test-baseline")
    ln = lanes_by_id(bt.collect(str(r)))["board"]
    assert ln["state"] == "done"
    assert ln["headline"].startswith("Committed locally: ")


def test_board_lane_in_progress_when_board_files_are_staged(root):
    comp = root / "companion"
    write(comp, {"board/index.html": "changed"})
    _git(comp, "add", "board/index.html")
    ln = lanes_by_id(bt.collect(str(root)))["board"]
    assert ln["state"] == "in_progress"
    assert ln["details"] == ["board/index.html"]
    assert ln["waiting_on"] == "Ready to save on its own branch (board-tonight)"


# ---------------------------------------------------------------- backlog
def test_backlog_comes_from_the_plan_minus_what_is_on_the_board(root):
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "plan-alpha-polish" not in lanes  # listed in plan_on_board
    two = lanes["plan-beta-slots"]
    assert two["state"] == "backlog" and two["title"] == "Beta slots"
    assert two["headline"] == "Not started · 2–3 days of work · can start: now"
    assert two["details"] == ["Delivers: two", "Can start: now", "Waits on: nothing", "Unblocks: y"]
    three = lanes["plan-gamma-long"]
    assert three["headline"] == "Not started · about a week of work · can start: later"
    assert three["waiting_on"] == "voice slot interface"
    extra = lanes["tag-translator"]
    assert extra["state"] == "backlog" and extra["where"] == "plan"
    assert extra["waiting_on"] == "voice slot interface" and extra["details"] == ["detail"]


def test_backlog_empty_without_a_plan(root):
    (root / "plan.md").unlink()
    ids = [ln["id"] for ln in bt.collect(str(root))["lanes"]]
    assert "plan-beta-slots" not in ids and "plan-gamma-long" not in ids
    assert "tag-translator" in ids


def test_backlog_keeps_an_epic_whose_name_starts_with_epic(root):
    # Only the table header row is skipped: a real epic named "Epic ..." is a backlog card.
    plan = PLAN_MD.replace(
        "| Beta slots | two | medium | now | nothing | y |",
        "| Beta slots | two | medium | now | nothing | y |\n"
        "| Epic — caregiver voice notes | four | medium | later | voice slot interface | w |")
    (root / "plan.md").write_text(plan)
    lanes = lanes_by_id(bt.collect(str(root)))
    assert "plan-epic" not in lanes, "the table header row is not a card"
    epic = lanes["plan-epic-caregiver-voice-notes"]
    assert epic["state"] == "backlog" and epic["title"] == "Epic — caregiver voice notes"
    assert epic["headline"] == "Not started · 2–3 days of work · can start: later"
    assert epic["waiting_on"] == "voice slot interface"


# ---------------------------------------------------------------- sessions, old worktrees
def test_sessions_are_listed_from_progress_files(root):
    sessions = bt.collect(str(root))["sessions"]
    assert sessions == [{"name": "A-voice", "heartbeat_at": "2026-12-21T00:00:00Z",
                         "now": "testing the board", "activity": "writing tests",
                         "file": "companion-fresh/docs/progress/A-voice.json"}]


def test_old_worktrees_report_heartbeats_or_none(root):
    old = {w["name"]: w for w in bt.collect(str(root))["old_worktrees"]}
    assert list(old) == ["0-integrator", "A-voice", "B-sim", "C-dash"]
    assert old["0-integrator"] == {"name": "0-integrator", "folder": "companion",
                                   "heartbeat_at": "2026-12-21T01:00:00Z", "activity": "merging"}
    assert old["A-voice"]["heartbeat_at"] == "2026-12-20T23:00:00Z"
    assert old["B-sim"]["heartbeat_at"] is None and old["B-sim"]["activity"] is None
    assert old["C-dash"]["heartbeat_at"] is None


# ---------------------------------------------------------------- graceful degradation
def test_collect_on_an_empty_root_returns_a_valid_empty_board(tmp_path):
    r = tmp_path / "nothing-here"
    result = bt.collect(str(r))
    assert set(result) == TOP_KEYS
    assert result["recordings"][0]["variants"] == []
    assert result["picks"] == [] and result["sessions"] == [] and result["notes"] == []
    lanes = lanes_by_id(result)
    assert lanes["inworld"]["state"] == "in_progress" and lanes["inworld"]["lines_total"] == 0
    assert lanes["0-integrator"]["headline"] == "worktree companion-fresh-main not found"
    assert "board" not in lanes
    assert [w["heartbeat_at"] for w in result["old_worktrees"]] == [None] * 4
    json.dumps(result)


def test_collect_survives_corrupt_context_and_progress_files(root):
    write(root, {"companion/board/tonight-context.json": "{broken",
                 "companion-fresh/docs/progress/bad.json": "not json",
                 "companion-fresh/docs/progress/list.json": "[1, 2, 3]"})
    result = bt.collect(str(root))
    assert set(result) == TOP_KEYS
    assert [s["name"] for s in result["sessions"]] == ["A-voice"]


# ---------------------------------------------------------------- no secrets
def test_no_env_value_ever_appears_in_the_output(root):
    # a progress entry that is a symlink to .env must not leak either
    link = root / "companion-fresh/docs/progress/B-sim.json"
    os.symlink(root / "companion-fresh/.env", link)
    result = bt.collect(str(root))
    blob = json.dumps(result)
    for sentinel in SENTINELS:
        assert sentinel not in blob
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "board_tonight.py"), str(root)],
                       capture_output=True, text=True, timeout=60, check=True)
    for sentinel in SENTINELS:
        assert sentinel not in r.stdout + r.stderr
