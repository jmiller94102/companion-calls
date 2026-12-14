"""The "Working on now" line: progress.py now records it and the board shows it."""
import functools
import http.server
import json
import re
import shutil
import threading

from playwright.sync_api import sync_playwright

from tests.board.test_progress import ROOT, make_repo, p


def saved(repo):
    return json.loads((repo / "docs/progress/A-voice.json").read_text())


def test_now_and_jobs_are_recorded_with_their_start(tmp_path):
    repo = make_repo(tmp_path)
    p(repo, "now", "writing the check", ok=True)
    p(repo, "now", "--job", "audit", "audit of 02", ok=True)
    p(repo, "now", "--job", "sim", "sim run", "--since", "2026-12-01T10:00:00Z", ok=True)
    state = saved(repo)
    assert state["now"]["text"] == "writing the check"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", state["now"]["since"])
    assert state["jobs"]["audit"]["text"] == "audit of 02" and state["jobs"]["audit"]["since"]
    assert state["jobs"]["sim"]["since"] == "2026-12-01T10:00:00Z"
    p(repo, "init", ok=True)  # reloading milestones keeps the line
    assert set(saved(repo)["jobs"]) == {"audit", "sim"}
    p(repo, "now", "--done", "audit", ok=True)
    p(repo, "now", "--clear", ok=True)
    assert saved(repo)["now"] is None and list(saved(repo)["jobs"]) == ["sim"]
    assert "no background job" in p(repo, "now", "--done", "audit", ok=False).stderr
    p(repo, "now", ok=False)
    p(repo, "now", "--jbo", ok=False)


def shown(tmp_path, state):
    """The line as the board renders it for one session's progress file."""
    (tmp_path / "companion/board").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "board/index.html", tmp_path / "companion/board/index.html")
    progress = tmp_path / "companion/docs/progress"
    progress.mkdir(parents=True, exist_ok=True)
    (progress / "0-integrator.json").write_text(json.dumps(dict(state, milestones=[])))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/companion/board/")
            page.wait_for_selector("[data-testid=now] div")
            text = page.inner_text("[data-testid=now]")
            top = page.evaluate("() => document.querySelector('[data-testid=now]')"
                                ".getBoundingClientRect().bottom <= "
                                "document.querySelector('#board').getBoundingClientRect().top")
            browser.close()
    finally:
        server.shutdown()
    assert top, "the line belongs above the columns"
    return text


def test_the_board_shows_the_step_the_jobs_and_their_start_times(tmp_path):
    text = shown(tmp_path, {
        "now": {"text": "auditing 00", "since": "2026-12-01T10:00:00Z"},
        "jobs": {"audit": {"text": "audit of 02", "since": "2026-12-01T09:00:00Z"}}})
    assert "Working on now: auditing 00" in text
    assert "Running in the background: audit of 02" in text
    assert text.count("since ") == 2 and "nothing is running" not in text


def test_the_board_says_when_nothing_is_running(tmp_path):
    assert shown(tmp_path, {"now": None, "jobs": {}}) == "Working on now: nothing is running"
