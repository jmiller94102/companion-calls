"""Pytest plugin for the audit of 00: stand-ins for hosted services, and one broken thing at a
time, named in ./.fake_break. No real key and no call off this Mac."""
import json, os, pathlib, sys, types

BREAK = pathlib.Path(".fake_break").read_text().strip() if pathlib.Path(".fake_break").exists() else ""
os.environ.update(DEEPGRAM_API_KEY="audit-sentinel-dg", GROQ_API_KEY="audit-sentinel-gq")

import dotenv, httpx, litellm, psycopg
dotenv.load_dotenv = lambda *a, **k: False
_post = httpx.post


class Reply:
    def __init__(self, body, status=200):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def post(url, *args, **kwargs):
    if "deepgram" in url:
        word = "goodbye" if BREAK == "deepgram_words" else "hello there"
        return Reply({"results": {"channels": [{"alternatives": [{"transcript": word}]}]}},
                     401 if BREAK == "deepgram_status" else 200)
    if url.endswith("/api/embed"):
        return Reply({"embeddings": [[0.0] * (5 if BREAK == "embed_size" else 768)]})
    if url.endswith("/api/generate"):
        return Reply({"response": "" if BREAK == "ollama_reply" else "ready"})
    return _post(url, *args, **kwargs)


def completion(model, **kwargs):
    empty = (BREAK == "groq_reply" and "gpt-oss" in model) or (BREAK == "judge_reply" and "qwen" in model)
    message = types.SimpleNamespace(content="" if empty else "ready")
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])


httpx.post, litellm.completion = post, completion
shim = pathlib.Path(".shim").resolve()
if BREAK == "python":
    sys.version_info = (3, 12, 0, "final", 0)
if BREAK == "pg_major":
    psycopg.ConnectionInfo.server_version = property(lambda self: 160004)
if BREAK == "no_fake_db":
    _connect = psycopg.connect

    def connect(conninfo="", *a, **k):
        if conninfo.endswith("companion_fake_0"):
            raise psycopg.OperationalError("database does not exist")
        return _connect(conninfo, *a, **k)

    psycopg.connect = connect
if BREAK == "no_vector":
    _execute = psycopg.Connection.execute

    def execute(self, query, *a, **k):
        if "pg_available_extensions" in str(query):
            query = "select 0"
        return _execute(self, query, *a, **k)

    psycopg.Connection.execute = execute
if BREAK.startswith("no_model_"):
    shim.mkdir(exist_ok=True)
    keep = "nomic-embed-text:latest" if BREAK == "no_model_llama" else "llama3.1:8b"
    (shim / "ollama").write_text(f"#!/bin/sh\nprintf 'NAME ID\\n{keep} x\\n'\n")
    (shim / "ollama").chmod(0o755)
    os.environ["PATH"] = f"{shim}:{os.environ['PATH']}"
if BREAK == "no_chromium":
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/nonexistent"
if BREAK == "no_kokoro":
    os.environ["HOME"] = "/nonexistent"
if BREAK == "pip_conflict":
    d = shim / "auditfake-1.0.dist-info"
    d.mkdir(parents=True, exist_ok=True)
    (d / "METADATA").write_text("Metadata-Version: 2.1\nName: auditfake\nVersion: 1.0\nRequires-Dist: not-a-package-xyz\n")
    os.environ["PYTHONPATH"] = f"{shim}:{os.environ.get('PYTHONPATH', '')}"
