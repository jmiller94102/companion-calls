"""A milestone JM accepted without a review says so: in progress.py's record and on its card."""
import functools
import http.server
import json
import shutil
import threading

from playwright.sync_api import sync_playwright

from tests.board.test_progress import GOOD, ROOT, make_repo, p, state, write_check


def test_accept_needs_a_passing_check_and_is_never_a_pass(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    assert "must pass" in p(repo, "accept", "A1", "JM said so", ok=False).stderr
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)
    assert "say why" in p(repo, "accept", "A1", ok=False).stderr
    assert "not reviewed" in p(repo, "accept", "A1", "JM: accepted", ok=True).stdout
    m = state(repo)
    assert m["column"] == "done" and m["review"]["result"] == "accepted"
    assert m["review"]["notes"] == "JM: accepted"
    p(repo, "init", ok=True)  # a new milestone list must not forget how it was accepted
    again = state(repo)
    assert (again["column"], again["review"]["result"]) == ("done", "accepted")
    assert again["mutant"]["result"] == "red"


def test_accept_refuses_a_changed_test(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)
    test = repo / "tests/voice/test_a1.py"
    test.write_text(test.read_text().replace("== 4", "== 3"))
    assert "locked file changed" in p(repo, "accept", "A1", "JM", ok=False).stderr


def card(mid, result):
    return {"id": mid, "title": "t", "check": "true", "column": "done", "attempts": 1,
            "last_check": None, "blocker": None, "review": {"result": result, "notes": ""}}


def test_the_card_says_who_passed_it(tmp_path):
    (tmp_path / "companion/board").mkdir(parents=True)
    shutil.copy(ROOT / "board/index.html", tmp_path / "companion/board/index.html")
    progress = tmp_path / "companion/docs/progress"
    progress.mkdir(parents=True)
    (progress / "0-integrator.json").write_text(json.dumps(
        {"current": "01", "data_mode": "fake", "milestones": [card("01", "pass"),
                                                              card("02", "accepted")]}))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/companion/board/")
            page.wait_for_selector("[data-testid=card-02]")
            reviewed = page.inner_text("[data-testid=card-01]")
            accepted = page.inner_text("[data-testid=card-02]")
            browser.close()
    finally:
        server.shutdown()
    assert "review pass" in reviewed and "accepted by JM" not in reviewed
    assert "accepted by JM, not reviewed" in accepted and "review pass" not in accepted
