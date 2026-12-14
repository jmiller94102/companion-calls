"""scripts/board.sh serves the board and nothing else; a request for .env is refused."""
import http.client
import os
import pathlib
import socket
import subprocess
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SECRET = "SENTINEL-env-file-content"


@pytest.fixture(scope="module")
def port(tmp_path_factory):
    root = tmp_path_factory.mktemp("worktrees")
    for name, text in [("companion/.env", SECRET), ("companion/board/index.html", "board page"),
                       ("companion/docs/DECISIONS.md", "# Decisions"),
                       ("companion/docs/progress/0-integrator.json", "{}"),
                       ("companion/db/contract.py", "code"), ("companion/notes.txt", SECRET)]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (root / "companion-voice/docs/progress").mkdir(parents=True)
    (root / "companion-voice/docs/progress/A-voice.json").symlink_to(root / "companion/.env")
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
    c.request(method, path)  # sent exactly as written, dots and all
    r = c.getresponse()
    return r.status, r.read().decode(errors="replace")


@pytest.mark.parametrize("path", [
    "/companion/.env", "/companion/%2eenv", "/companion/board/../.env",
    "/companion/board/%2e%2e/.env", "//companion/.env", "/companion/.env?x=1",
    "/companion-voice/docs/progress/A-voice.json", "/companion/notes.txt",
    "/companion/db/contract.py", "/companion/", "/", "/companion/.git/config"])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_everything_else_is_refused(port, path, method):
    status, body = get(port, path, method)
    assert status in (403, 404) and SECRET not in body


def test_a_dotfile_is_refused_outright(port):
    assert get(port, "/companion/.env")[0] == 403


@pytest.mark.parametrize("path,text", [
    ("/companion/board/", "board page"), ("/companion/board/index.html", "board page"),
    ("/companion/docs/DECISIONS.md", "# Decisions"),
    ("/companion/docs/progress/0-integrator.json?t=1", "{}")])
def test_the_board_still_gets_its_files(port, path, text):
    assert get(port, path) == (200, text)
