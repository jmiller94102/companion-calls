"""The board server never lists a directory or serves a dotfile, whatever is on disk."""
import contextlib
import http.client
import os
import pathlib
import socket
import subprocess
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SECRET = "SENTINEL-env-file-content"
DOT_NAME = ".hidden-board-secret"


@contextlib.contextmanager
def serving(root):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    server = subprocess.Popen(["bash", str(ROOT / "scripts/board.sh")],
                              env=dict(os.environ, BOARD_ROOT=str(root), BOARD_PORT=str(free)),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", free)) == 0:
                    break
            time.sleep(0.1)
        yield free
    finally:
        server.terminate()
        server.wait(timeout=10)


def get(port, path, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path)
    r = c.getresponse()
    return r.status, r.read().decode(errors="replace")


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def root(tmp_path):
    write(tmp_path, "companion/.env", SECRET)
    write(tmp_path, f"companion/board/{DOT_NAME}", SECRET)
    write(tmp_path, "companion/docs/DECISIONS.md", "# Decisions")
    write(tmp_path, "companion/docs/progress/0-integrator.json", "{}")
    return tmp_path


@pytest.mark.parametrize("path", [
    "/companion/board/", "/companion/board/?x=1", "/companion/board/index.html",
    "/companion/board", f"/companion/board/{DOT_NAME}", "/companion/board/.env"])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_a_missing_index_never_falls_back_to_a_listing(root, path, method):
    with serving(root) as port:
        status, body = get(port, path, method)
    assert status in (403, 404), f"{path} answered {status}"
    for leaked in (SECRET, DOT_NAME, "index.html"):
        assert leaked not in body


def test_a_symlinked_index_is_still_refused(root):
    (root / "companion/board/index.html").symlink_to(root / "companion/.env")
    with serving(root) as port:
        status, body = get(port, "/companion/board/")
    assert status == 403 and SECRET not in body


def test_the_board_still_gets_its_files_when_index_exists(root):
    write(root, "companion/board/index.html", "board page")
    with serving(root) as port:
        assert get(port, "/companion/board/") == (200, "board page")
        assert get(port, "/companion/board/index.html") == (200, "board page")
        assert get(port, "/companion/docs/DECISIONS.md") == (200, "# Decisions")
        assert get(port, "/companion/docs/progress/0-integrator.json") == (200, "{}")
