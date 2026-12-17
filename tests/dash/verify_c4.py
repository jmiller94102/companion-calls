"""Walk /family on a freshly started app and keep the evidence (verify skill, milestone C4).

Fake database only. Run by hand, .venv/bin first on PATH, with no tests running:
    python tests/dash/verify_c4.py
It reseeds the fake database before and after. Evidence: logs/evidence/C4/<time>-<path>/."""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright  # noqa: E402

from db import contract  # noqa: E402

PORT = "8768"
BASE = f"http://127.0.0.1:{PORT}"
STAMP = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S")
results = []


def seed():
    subprocess.run([sys.executable, "scripts/seed.py", "--reset", "--shift-to-today"], cwd=ROOT,
                   check=True, capture_output=True)


def sql(statement):
    with contract.connect() as c:
        c.execute(statement)


def evidence(path, page, checks):
    folder = ROOT / "logs/evidence/C4" / f"{STAMP}-{path}"
    folder.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(folder / "family.png"), full_page=True)
    (folder / "evidence.json").write_text(json.dumps(
        {"path": path, "checks": [{"check": w, "ok": bool(ok)} for w, ok in checks]}, indent=1))
    for what, ok in checks:
        results.append(bool(ok))
        if not ok:
            print(f"FAIL {path}: {what}")
    print(folder)


def count(page, testid):
    return page.get_by_test_id(testid).count()


def banner(page):
    return (count(page, "mode-banner") == 1
            and page.get_by_test_id("mode-banner").inner_text() == "FAKE DATA")


def error_page(path, page, status, got, words):
    body = page.inner_text("body")
    evidence(path, page, [(f"status {status}", got == status), ("banner", banner(page)),
                          (f"says {words}", words in body), ("no traceback", "Traceback" not in body),
                          ("no email", count(page, "email") == 0)])


def walk(page):
    page.goto(BASE + "/")
    page.get_by_role("link", name="Family update preview").click()
    page.wait_for_url(BASE + "/family")
    text = page.inner_text("main")
    seen = (count(page, "resident"), count(page, "email"), count(page, "held"))
    evidence("success", page, [("4 residents, 3 emails, 1 held", seen == (4, 3, 1)),
                               ("banner", banner(page)),
                               ("says nothing is sent", "Nothing is sent" in text)])
    print(text)
    sql("update family_update_status set mode = 'hold'")
    page.reload()
    evidence("reload", page, [("hold shows after reload", count(page, "held") == 4),
                              ("no email", count(page, "email") == 0), ("banner", banner(page))])
    sql("truncate residents cascade")
    page.reload()
    evidence("empty", page, [("empty message", count(page, "empty") == 1),
                             ("banner", banner(page))])
    seed()
    got = page.goto(BASE + "/family/nothing").status
    error_page("error-not-found", page, 404, got, "There is no such page or record.")
    page.goto(BASE + "/family")
    page.set_content(f'<form method="post" action="{BASE}/family"><button>Go</button></form>')
    with page.expect_response(BASE + "/family") as posted:
        page.click("button")
    page.wait_for_load_state()
    error_page("error-not-allowed", page, 405, posted.value.status, "That request is not allowed.")
    sql("update family_updates set sections = '[1]'::jsonb")
    got = page.goto(BASE + "/family").status
    evidence("withheld", page, [("status 200", got == 200), ("banner", banner(page)),
                                ("3 withheld, 1 held",
                                 (count(page, "withheld"), count(page, "held")) == (3, 1)),
                                ("no email", count(page, "email") == 0)])
    seed()
    sql("alter table family_updates rename column sections to sections_away")
    try:
        got = page.goto(BASE + "/family").status
        error_page("error-crash", page, 500, got, "That did not work.")
    finally:
        sql("alter table family_updates rename column sections_away to sections")
    seed()
    sql("alter table family_updates rename to family_updates_away")
    try:
        got = page.goto(BASE + "/family").status
        error_page("error-database", page, 503, got, "Cannot read the database.")
    finally:
        sql("alter table family_updates_away rename to family_updates")


def main():
    contract.assert_data_mode()
    assert str(contract.data_mode()) == "fake"
    seed()
    env = dict(os.environ, PORT=PORT)
    app = subprocess.Popen([sys.executable, "-m", "dashboard.app"], cwd=ROOT, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            assert app.poll() is None, "the app stopped"
            try:
                urllib.request.urlopen(BASE + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.strip()
        doctor = subprocess.run([sys.executable, "scripts/doctor.py", "--expect-sha", sha],
                                cwd=ROOT, env=env, capture_output=True, text=True)
        print(doctor.stdout.strip())
        assert doctor.returncode == 0 and app.poll() is None
        with sync_playwright() as p:
            browser = p.chromium.launch()
            walk(browser.new_page())
            browser.close()
    finally:
        app.terminate()
        app.wait(timeout=10)
        seed()
    print(f"CHECK-RESULT: assertions={len(results)} failed={results.count(False)}")
    return 1 if results.count(False) else 0


if __name__ == "__main__":
    sys.exit(main())
