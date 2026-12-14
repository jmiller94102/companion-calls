"""Milestone 12 (plan 11.0.1): the dashboard shell, its banner and /health, from a real start."""
import base64
import json
import os
import pathlib
import shutil
import socket
import subprocess
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url

BANNERS = {"fake": "FAKE DATA", "sim": "SIMULATED", "live": "LIVE"}
ROUTES = {"/": "Companion calls", "/needs-a-person": "Needs a person", "/residents": "Residents",
          f"/calls/{fid('c304')}": "Call detail"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(mode):
    """make serve-restart on a free port, so a dashboard you have open is left alone."""
    port = str(free_port())
    env = dict(os.environ, PORT=port, DATA_MODE=mode)
    r = subprocess.run(["make", "serve-restart"], cwd=ROOT, env=env, capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return f"http://127.0.0.1:{port}", env


def stop(env):
    subprocess.run(["bash", "scripts/serve.sh", "--stop"], cwd=ROOT, env=env, check=True)


@pytest.fixture(scope="module")
def app():
    seeded_url()
    base, env = serve("fake")
    yield base, env
    stop(env)


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.read().decode()


def head_sha():
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


SEEN = """e => {
  let opacity = 1;
  for (let n = e; n; n = n.parentElement) opacity *= parseFloat(getComputedStyle(n).opacity);
  const s = getComputedStyle(e);
  return {opacity, text: s.color, readable: parseFloat(s.fontSize) >= 12};
}"""


PAINTED = """async ([png, want]) => {
  const image = new Image();
  image.src = 'data:image/png;base64,' + png;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.width; canvas.height = image.height;
  const context = canvas.getContext('2d');
  context.drawImage(image, 0, 0);
  const data = context.getImageData(0, 0, image.width, image.height).data;
  let own = 0, white = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (want.every((v, k) => Math.abs(data[i + k] - v) <= 12)) own++;
    if (data[i] > 235 && data[i + 1] > 235 && data[i + 2] > 235) white++;
  }
  return {own: 4 * own / data.length, white: 4 * white / data.length};
}"""


def assert_painted(page, box, rgb, path):
    """The pixels on screen: mostly the banner's colour, with white lettering on it."""
    png = base64.b64encode(page.screenshot(clip=box)).decode()
    seen = page.evaluate(PAINTED, [png, rgb])
    assert seen["own"] > 0.5 and seen["white"] > 0.02, (path, rgb, seen)


def look(page, base, path):
    """The banner as a person sees it, before and after scrolling to the bottom."""
    response = page.goto(base + path)
    banner = page.get_by_test_id("mode-banner")
    page.evaluate("document.body.insertAdjacentHTML('beforeend', "
                  "'<div style=\"height:4000px\"></div>')")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") > 2000
    box = banner.bounding_box()
    assert banner.is_visible() and box and 0 <= box["y"] < 100, (path, box)
    top = page.evaluate("([x, y]) => document.elementFromPoint(x, y)"
                        ".closest('[data-testid=mode-banner]') !== null",
                        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    assert top, f"something covers the banner on {path}"
    seen = banner.evaluate(SEEN)
    assert seen == {"opacity": 1, "text": "rgb(255, 255, 255)", "readable": True}, (path, seen)
    background = banner.evaluate("e => getComputedStyle(e).backgroundColor")
    assert background.startswith("rgb("), f"see-through banner on {path}: {background}"
    rgb = [int(v) for v in background[4:-1].split(",")]
    assert_painted(page, box, rgb, path)
    return response.status, page.inner_text("h1"), banner.inner_text(), rgb


def colour(rgb):
    r, g, b = rgb
    if r > 150 and g < 80 and b < 80:
        return "red"
    if r > 150 and 80 <= g < 190 and b < 80:
        return "amber"
    if g > 90 and r < 100 and b < 100:
        return "green"
    return str(rgb)


@pytest.mark.parametrize("path", list(ROUTES))
def test_each_page_has_its_heading_and_a_red_fake_banner(app, path):
    base, _ = app
    with sync_playwright() as p:
        browser = p.chromium.launch()
        status, heading, text, rgb = look(browser.new_page(), base, path)
        shown_db = browser.new_page()
        shown_db.goto(base + path)
        db = shown_db.get_by_test_id("db-name").inner_text()
        browser.close()
    assert (status, heading, text, colour(rgb)) == (200, ROUTES[path], "FAKE DATA", "red")
    assert db == os.environ["FAKE_DB"]


@pytest.mark.parametrize("mode,shade", [("sim", "amber"), ("live", "green")])
def test_the_banner_health_and_doctor_follow_the_mode(mode, shade):
    base, env = serve(mode)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            seen = {}
            for path in ["/", "/needs-a-person", "/residents"]:  # the seed call is fake, so not here
                page = browser.new_page()
                status, heading, text, rgb = look(page, base, path)
                seen[path] = (status, heading, text, colour(rgb),
                              page.get_by_test_id("db-name").inner_text())
            browser.close()
        health = json.loads(get(base + "/health")[1])
        doctor = subprocess.run(["python3", "scripts/doctor.py", "--expect-sha", head_sha()],
                                cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    finally:
        stop(env)
    assert seen == {path: (200, ROUTES[path], BANNERS[mode], shade, "companion") for path in seen}
    assert len(seen) == 3 and health["data_mode"] == mode
    assert doctor.returncode == 0 and "failed=0" in doctor.stdout, doctor.stdout + doctor.stderr


def test_health_reports_this_build(app):
    base, _ = app
    status, body = get(base + "/health")
    assert status == 200
    assert json.loads(body) == {"git_sha": head_sha(), "data_mode": "fake",
                                "schema_version": contract.SCHEMA_VERSION}


def test_an_unknown_call_is_not_found(app):
    base, _ = app
    with pytest.raises(urllib.error.HTTPError) as err:
        get(f"{base}/calls/{fid('c999')}")
    assert err.value.code == 404


def test_doctor_passes_a_fresh_app_and_fails_a_stale_one(app):
    base, env = app

    def doctor(sha):
        return subprocess.run(["python3", "scripts/doctor.py", "--expect-sha", sha], cwd=ROOT,
                              env=env, capture_output=True, text=True, timeout=60)

    fresh = doctor(head_sha())
    assert fresh.returncode == 0 and "failed=0" in fresh.stdout, fresh.stdout + fresh.stderr
    stale = doctor("0" * 40)
    assert stale.returncode != 0 and "failed=1" in stale.stdout, stale.stdout + stale.stderr


def test_a_commit_makes_the_running_app_stale_and_restart_replaces_it(tmp_path):
    """In a throwaway copy of the repo, so this one is never committed to."""
    seeded_url()
    repo = tmp_path / "copy"
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in [f for f in listed.split("\0") if f]:  # never .env: its settings are in env
        if (ROOT / name).is_file():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, repo / name)
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env = dict(clean, PORT=str(free_port()), DATA_MODE="fake")

    def run(*cmd):
        r = subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout.strip()

    def commit(message):
        run("git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q",
            "--allow-empty", "-m", message)
        return run("git", "rev-parse", "HEAD")

    def health():
        return json.loads(get(f"http://127.0.0.1:{env['PORT']}/health")[1])

    pidfile = pathlib.Path(repo / f"logs/serve-{env['PORT']}.pid")
    run("git", "init", "-q", "-b", "main")
    run("git", "add", "-A")
    first = commit("one")
    run("bash", "scripts/serve.sh", "--restart")
    try:
        old_pid = int(pidfile.read_text())
        second = commit("two")
        assert health()["git_sha"] == first != second  # the sha is read at start-up
        run("bash", "scripts/serve.sh", "--restart")
        assert int(pidfile.read_text()) != old_pid and health()["git_sha"] == second
        with pytest.raises(ProcessLookupError):
            os.kill(old_pid, 0)
    finally:
        run("bash", "scripts/serve.sh", "--stop")


@pytest.mark.parametrize("mode,database", [("fake", "companion"), ("live", "companion_fake_0")])
def test_the_app_refuses_to_start_on_the_wrong_database(mode, database):
    env = dict(os.environ, PORT=str(free_port()), DATA_MODE=mode,
               DATABASE_URL=contract.db_url(database))
    try:
        r = subprocess.run(["python3", "-m", "dashboard.app"], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the app started with DATA_MODE={mode} on {database}")
    assert r.returncode != 0 and "DataModeError" in r.stderr, r.stdout + r.stderr
