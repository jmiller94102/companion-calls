"""The one way the simulation talks to a model: LiteLLM to the local Ollama, temperature 0.

No hosted service and no key is ever used here.
"""
import json
import os
import sys
import time
import urllib.request
from urllib.parse import urlsplit

# Set before the import: litellm would otherwise load .env and fetch a price list online.
os.environ["LITELLM_MODE"] = "PRODUCTION"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import litellm  # noqa: E402

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.1:8b"
TIMEOUT_S = 600  # Ollama is shared with other sessions, so a request may queue
NUM_CTX = 4096
UNLOAD_WAIT_S = 60
EMPTY_ATTEMPTS = 3  # an empty reply is asked again, unchanged, this many times in all
# The OpenAI-format role for instructions; LiteLLM sends it to Ollama as that model's own role.
INSTRUCTIONS_ROLE = "developer"


def model_name() -> str:
    return os.environ.get("SIM_MODEL") or DEFAULT_MODEL


def _url() -> str:
    url = os.environ.get("OLLAMA_URL") or DEFAULT_URL
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("the simulation only uses a local Ollama")
    return url


def _ollama(path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(_url() + path, data=data,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.loads(response.read())


def reset(seed: int) -> None:
    """Unload the model, so a run starts with an empty prompt cache.

    Ollama keeps earlier prompts cached, and at temperature 0 with one seed a reply computed
    from that cache can differ from one computed from scratch. Unloading is how the API lets
    a caller drop it.
    """
    _ollama("/api/generate", {"model": model_name(), "keep_alive": 0, "stream": False,
                              "options": {"temperature": 0, "seed": seed, "num_ctx": NUM_CTX}})
    deadline = time.monotonic() + UNLOAD_WAIT_S
    while any(m["name"] == model_name() for m in _ollama("/api/ps")["models"]):
        if time.monotonic() > deadline:
            print("sim: the model stayed loaded (in use elsewhere); this run may not repeat",
                  file=sys.stderr)
            return
        time.sleep(0.2)


def chat(system: str, messages: list[dict], seed: int, schema: dict | None = None,
         max_tokens: int = 120) -> str:
    """One model reply. The same request at temperature 0 and one seed is not fixed across
    Ollama's cache states (LESSONS 2026-12-14), and now and then it comes back empty; an empty
    reply is asked again, unchanged, up to EMPTY_ATTEMPTS times. Nothing canned: if it is
    still empty the caller fails on it."""
    extra = {}
    if schema:
        extra["response_format"] = {"type": "json_schema",
                                    "json_schema": {"name": "answer", "schema": schema}}
    content = ""
    for attempt in range(1, EMPTY_ATTEMPTS + 1):
        response = litellm.completion(
            model=f"ollama_chat/{model_name()}", api_base=_url(),
            messages=[{"role": INSTRUCTIONS_ROLE, "content": system}, *messages],
            temperature=0, seed=seed, max_tokens=max_tokens, num_ctx=NUM_CTX,
            timeout=TIMEOUT_S, num_retries=0, **extra)
        content = response.choices[0].message.content or ""
        if content.strip():
            return content
        print(f"sim: the model gave an empty reply (attempt {attempt} of {EMPTY_ATTEMPTS})",
              file=sys.stderr, flush=True)
    return content
