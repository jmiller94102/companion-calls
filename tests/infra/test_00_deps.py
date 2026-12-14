"""Milestone 00 (plan 11.0.1): every dependency pinned, installed as locked, local tools present."""
import importlib.metadata
import pathlib
import re
import subprocess
import sys

import psycopg

ROOT = pathlib.Path(__file__).resolve().parents[2]
PG_MAJOR = 17  # DECISIONS 2026-12-13: Postgres 17, agreed by JM


def canon(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def locked():
    """{name: version} from requirements.lock; fails on any line not pinned with == and a hash."""
    text = (ROOT / "requirements.lock").read_text().replace("\\\n", " ")
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        spec = line.split("--hash=")[0].split(";")[0].strip()
        m = re.fullmatch(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?==([^\s=<>!~*]+)", spec)
        assert m, f"not pinned with ==: {line[:80]}"
        assert re.search(r"--hash=sha256:[0-9a-f]{64}", line), f"no sha256 hash: {spec}"
        marker = line.split("--hash=")[0].partition(";")[2].strip()
        out[canon(m.group(1))] = (m.group(3), marker)
    return out


def test_python_is_3_11():
    assert sys.version_info[:2] == (3, 11)


def test_every_requirement_is_pinned_and_hashed():
    pins = locked()
    wanted = [canon(re.split(r"[\[<>=!~ ;]", l)[0])
              for l in (ROOT / "requirements.in").read_text().splitlines()
              if l.strip() and not l.startswith("#")]
    assert len(wanted) >= 10
    assert set(wanted) <= set(pins), sorted(set(wanted) - set(pins))


def test_pip_check_is_clean():
    r = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_installed_versions_equal_the_lock():
    from packaging.markers import Marker
    want = {n: v for n, (v, marker) in locked().items() if not marker or Marker(marker).evaluate()}
    have = {canon(d.metadata["Name"]): d.version for d in importlib.metadata.distributions()}
    assert have == want, {n: (want.get(n), have.get(n))
                          for n in set(want) | set(have) if want.get(n) != have.get(n)}


def test_postgres_major_and_vector():
    with psycopg.connect("postgresql://localhost:5432/postgres", connect_timeout=30) as c:
        assert c.info.server_version // 10000 == PG_MAJOR
        row = c.execute("select count(*) from pg_available_extensions where name = 'vector'").fetchone()
        assert row[0] == 1


def test_ollama_has_both_models():
    r = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=30)
    names = {l.split()[0] for l in r.stdout.splitlines()[1:] if l.strip()}
    assert "llama3.1:8b" in names, sorted(names)
    assert "nomic-embed-text:latest" in names, sorted(names)


def test_chromium_opens_a_page():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content("<h1>ready</h1>")
        assert page.inner_text("h1") == "ready"
        browser.close()


def test_kokoro_speaks():
    from kokoro_onnx import Kokoro
    d = pathlib.Path.home() / ".cache/pipecat/kokoro-onnx"
    model, voices = d / "kokoro-v1.0.onnx", d / "voices-v1.0.bin"
    assert model.exists() and voices.exists(), "Kokoro model files are not downloaded"
    audio, rate = Kokoro(str(model), str(voices)).create("hello there", voice="af_heart")
    assert len(audio) / rate >= 0.3
