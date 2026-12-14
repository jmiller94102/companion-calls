"""CLAUDE.md "Data mode": the dashboard always shows the mode banner, refusals included."""
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from dashboard import queries
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_12_shell import serve, stop

# (what, method, path, Origin, status, heading, words)
REFUSED = [
    ("unknown call", "GET", f"/calls/{fid('c999')}", None, 404, "Not found",
     "There is no such page or record."),
    ("unknown page", "GET", "/no-such-page", None, 404, "Not found",
     "There is no such page or record."),
    ("unknown alert", "POST", f"/alerts/{fid('e999')}/acknowledge", None, 404, "Not found",
     "There is no such page or record."),
    ("foreign page", "POST", f"/alerts/{fid('e002')}/acknowledge", "http://evil.example.com", 403,
     "Not allowed", "That request is not allowed."),
    ("not an id", "GET", "/calls/not-an-id", None, 422, "Not found",
     "There is no such page or record."),
    ("wrong method", "GET", f"/alerts/{fid('e002')}/acknowledge", None, 405, "Not allowed",
     "That request is not allowed."),
]


@pytest.fixture(scope="module")
def base():
    seeded_url()
    url, env = serve("fake")
    yield url
    stop(env)


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def fetch(url, method, origin):
    request = urllib.request.Request(url, data=b"" if method == "POST" else None, method=method,
                                     headers={"Origin": origin} if origin else {})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()


def assert_page(page, html, heading, words):
    page.set_content(html)
    banner = page.get_by_test_id("mode-banner")
    assert banner.is_visible() and banner.inner_text() == "FAKE DATA"
    assert banner.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(198, 40, 40)"
    assert page.inner_text("h1") == heading
    said = page.get_by_test_id("error-banner")
    assert said.is_visible() and said.inner_text() == words


@pytest.mark.parametrize("what,method,path,origin,status,heading,words", REFUSED,
                         ids=[r[0] for r in REFUSED])
def test_a_refused_request_is_a_page_with_the_banner(base, page, what, method, path, origin,
                                                     status, heading, words):
    before = rows("select * from alerts order by id")
    got, html = fetch(base + path, method, origin)
    assert got == status
    assert_page(page, html, heading, words)
    assert rows("select * from alerts order by id") == before


def test_a_crash_is_a_page_with_the_banner_and_no_detail(page, monkeypatch):
    seeded_url()
    from dashboard.app import create_app

    def broken(*args):
        raise RuntimeError("detail-that-must-not-show")

    monkeypatch.setattr(queries, "needs_alerts", broken)
    response = TestClient(create_app(), raise_server_exceptions=False).get("/needs-a-person")
    assert response.status_code == 500
    assert_page(page, response.text, "Something went wrong", "That did not work. Try again shortly.")
    for leak in ["Traceback", "RuntimeError", "detail-that-must-not-show"]:
        assert leak not in response.text, leak
