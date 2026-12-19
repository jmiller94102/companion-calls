"""Milestone 00: every service answers within 30 s with the TEST keys. No key is ever printed."""
import os
import pathlib

import httpx
import psycopg
import pytest
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.live
TIMEOUT = 30
BRAIN_MODEL = "groq/openai/gpt-oss-20b"  # fixed here: .env must not swap the model being proved
JUDGE_MODEL = "groq/qwen/qwen3.8-27b"
OLLAMA = "http://localhost:11434"
GROQ = "https://api.groq.com/openai/v1"  # fixed: a setting must not send the key elsewhere


@pytest.fixture(scope="module", autouse=True)
def _real_env():
    """Load the developer's .env only while this file's live connection tests run.
    (It used to load at module import, which put every .env setting into os.environ for the
    whole pytest run, so offline checks saw the developer's voice settings; TEST-CHANGE
    2026-12-19.)"""
    load_dotenv(ROOT / ".env")


def key(name):
    present = bool(os.environ.get(name, "").strip())
    assert present, f"{name} is empty: paste the TEST key into .env"
    return os.environ[name].strip()


def scrubbed(err):
    """An error may carry any key, not only the one this call used."""
    text = str(err)
    for name, value in os.environ.items():
        if name.endswith("_API_KEY") and value.strip():
            text = text.replace(value.strip(), "***")
    return text[:300]


def ask(model, key_name):
    """Takes the key's name: pytest prints a failing function's arguments."""
    import litellm
    secret = key(key_name)
    failure = None
    try:
        r = litellm.completion(model=model, api_key=secret, api_base=GROQ, temperature=0, timeout=TIMEOUT,
                               messages=[{"role": "user", "content": "Reply with the word ready."}])
    except Exception as e:  # re-raised below without the key
        failure = scrubbed(e)
    assert failure is None, f"{model}: {failure}"
    return (r.choices[0].message.content or "").strip()


@pytest.mark.parametrize("db", ["companion", "companion_fake_0"])
def test_postgres_opens(db):
    with psycopg.connect(f"postgresql://localhost:5432/{db}", connect_timeout=TIMEOUT) as c:
        assert c.execute("select current_database()").fetchone()[0] == db


def test_deepgram_hears_hello():
    secret = key("DEEPGRAM_API_KEY")
    failure = None
    try:
        r = httpx.post("https://api.deepgram.com/v1/listen", params={"model": "nova-3"},
                       headers={"Authorization": f"Token {secret}", "Content-Type": "audio/wav"},
                       content=(ROOT / "fixtures/infra/hello.wav").read_bytes(), timeout=TIMEOUT)
    except Exception as e:  # re-raised below: httpx's own traceback would show the header
        failure = scrubbed(e)
    assert failure is None, f"Deepgram: {failure}"
    status = r.status_code
    assert status == 200, f"Deepgram answered {status}"
    words = r.json()["results"]["channels"][0]["alternatives"][0]["transcript"].lower()
    assert "hello" in words


def test_groq_replies():
    assert ask(BRAIN_MODEL, "GROQ_API_KEY")


def test_judge_model_replies():
    assert not any(f in JUDGE_MODEL.lower() for f in ("llama", "gpt-oss")), "the judge must not be the companion's model family"
    assert ask(JUDGE_MODEL, "GROQ_API_KEY")


def test_ollama_embeds_768():
    r = httpx.post(f"{OLLAMA}/api/embed", timeout=TIMEOUT,
                   json={"model": "nomic-embed-text", "input": "hello there"})
    assert len(r.json()["embeddings"][0]) == 768


def test_ollama_replies():
    r = httpx.post(f"{OLLAMA}/api/generate", timeout=TIMEOUT,
                   json={"model": "llama3.1:8b", "prompt": "Reply with the word ready.",
                         "stream": False, "options": {"temperature": 0, "seed": 1234}})
    assert r.json()["response"].strip()
