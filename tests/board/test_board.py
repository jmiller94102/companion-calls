"""Board smoke test: fake status files for four sessions, served like ~/hackathon.
Run: pytest tests/board -q   (needs: pip install pytest-playwright && playwright install chromium)"""
import datetime, functools, http.server, json, pathlib, shutil, threading
import pytest

import playwright.sync_api as pw  # no importorskip: a missing browser must fail, not skip
BOARD = pathlib.Path(__file__).resolve().parents[2] / "board" / "index.html"


def iso(minutes_ago):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes_ago)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def status(name, mode, beat_min, milestones, current):
    return {"session": name, "data_mode": mode, "heartbeat_at": iso(beat_min),
            "updated_at": iso(beat_min), "current": current, "activity": f"{name} test activity",
            "milestones": milestones, "pending_decisions": []}


def ms(mid, column, attempts=0):
    return {"id": mid, "title": f"title {mid}", "check": "true", "column": column,
            "attempts": attempts, "last_check": None, "blocker": None}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "companion/board").mkdir(parents=True)
    shutil.copy(BOARD, tmp_path / "companion/board/index.html")
    files = {
        ("companion", "0-integrator"): status("0-integrator", "fake", 1, [ms("01", "done")], "01"),
        ("companion-voice", "A-voice"): status("A-voice", "fake", 2, [ms("A1", "done"), ms("A2", "in_progress"), ms("A3", "reviewing")], "A2"),
        ("companion-sim", "B-sim"): status("B-sim", "fake", 40, [ms("B1", "in_progress")], "B1"),  # stale
        ("companion-dash", "C-dash"): status("C-dash", "fake", 1, [ms("C2", "blocked", 3)], "C2"),
    }
    for (folder, name), st in files.items():
        d = tmp_path / folder / "docs/progress"
        d.mkdir(parents=True)
        (d / f"{name}.json").write_text(json.dumps(st))
    (tmp_path / "companion/docs/DECISIONS.md").write_text("# Decisions\n\n## 2026-12-14 A-voice: test decision\n")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/companion/board/"
    srv.shutdown()


def test_board(root):
    with pw.sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.goto(root)
        page.wait_for_selector("[data-testid=card-A2]")
        assert "FAKE DATA" in page.inner_text("[data-testid=mode-banner]")
        assert "A2" in page.inner_text("[data-testid=col-in_progress]")
        assert "A1" in page.inner_text("[data-testid=col-done]")
        assert "A3" in page.inner_text("[data-testid=col-reviewing]")
        assert "STUCK" in page.inner_text("[data-testid=card-B1]")      # stale heartbeat
        assert "STUCK" in page.inner_text("[data-testid=card-C2]")      # blocked
        assert "STUCK" not in page.inner_text("[data-testid=card-A2]")  # fresh heartbeat
        assert "test decision" in page.inner_text("#decisions")
