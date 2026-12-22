"""The Groq brain's reply when Groq refuses a tool call the model made on its own.

Groq's gpt-oss models may reach for a built-in tool even when the request offers none; Groq
then answers HTTP 400 "Tool choice is none, but model called a tool" (JM's 2026-12-21 phone
call). The first request is unchanged (A3 pins its exact body); after that refusal only the
Groq brain tries again at once with an empty tools list and one no-tools line in the system
message. Fireworks and every other error keep today's behaviour. Offline: a fake Groq server
on 127.0.0.1, a made-up key name, no network, no key value printed."""
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from voice import pipeline, slots

TOKEN_NAME = "FAKE_BRAIN_TOKEN"  # a made-up key name, so the secrets sentinel ignores this file
TOKEN = "fake-token-only-for-this-test"
TOOL_ERROR = (400, "Tool choice is none, but model called a tool", "tool_use_failed")
OTHER_ERROR = (400, "Invalid model: something else went wrong", "invalid_request_error")
REPLY = (200, "That sounds like a lovely morning. How did the garden look?", None)


class FakeGroq:
    """Answers like Groq's chat endpoint. `script` holds the next answers; the last repeats."""

    def __init__(self):
        self.requests, self.script = [], [REPLY]
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                fake.requests.append(json.loads(body))
                status, text, code = fake.script.pop(0) if len(fake.script) > 1 else fake.script[0]
                if status != 200:
                    answer = {"error": {"message": text, "type": "invalid_request_error",
                                        "code": code}}
                else:
                    answer = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
                              "choices": [{"index": 0, "finish_reason": "stop",
                                           "message": {"role": "assistant", "content": text}}]}
                raw = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def groq(monkeypatch):
    fake = FakeGroq()
    monkeypatch.setattr(pipeline, "BRAIN_URL", fake.url)
    monkeypatch.setattr(pipeline, "FIREWORKS_URL", fake.url)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "GROQ_BRAIN_MODEL",
                 "GROQ_REASONING_EFFORT", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "BRAIN_VARIETY", "TTS_TAGS_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(TOKEN_NAME, TOKEN)
    monkeypatch.setenv(pipeline.FIREWORKS_KEY_NAME, TOKEN)
    yield fake
    fake.server.shutdown()


def messages():
    return [{"role": "system", "content": "You are a warm companion."},
            {"role": "assistant", "content": "Hello there."},
            {"role": "user", "content": "My daughter is coming by on Sunday."}]


def complete(key_name=TOKEN_NAME):
    return asyncio.run(slots.brain("groq" if key_name == TOKEN_NAME else "fireworks")
                       .complete(messages(), key_name=key_name))


def test_the_first_groq_request_is_exactly_as_before(groq):
    assert complete() == REPLY[1]
    [body] = groq.requests
    assert body == {"model": "openai/gpt-oss-20b", "temperature": 0.6, "max_tokens": 400,
                    "reasoning_effort": "low", "messages": messages()}
    assert "tools" not in body and "tool_choice" not in body


def test_a_refused_tool_call_is_tried_again_at_once(groq):
    groq.script = [TOOL_ERROR, REPLY]
    began = time.monotonic()
    assert complete() == REPLY[1]
    assert time.monotonic() - began < pipeline.BRAIN_DEADLINE_S
    first, second = groq.requests
    assert "tools" not in first
    assert second["tools"] == []
    assert second["model"] == first["model"] and second["reasoning_effort"] == "low"
    assert second["temperature"] == 0.6 and second["max_tokens"] == 400
    assert second["messages"][0]["role"] == "system"
    assert second["messages"][0]["content"] == (
        messages()[0]["content"] + "\n\n" + slots.NO_TOOLS_LINE)
    assert second["messages"][1:] == messages()[1:]


def test_the_retry_does_not_change_the_callers_messages(groq):
    groq.script = [TOOL_ERROR, REPLY]
    original = messages()
    asyncio.run(slots.brain("groq").complete(original, key_name=TOKEN_NAME))
    assert original == messages()


def test_a_refusal_that_keeps_coming_back_is_given_up_after_three_tries(groq):
    groq.script = [TOOL_ERROR]
    with pytest.raises(Exception) as caught:
        complete()
    assert len(groq.requests) == 1 + slots.GROQ_TOOL_RETRIES
    assert "Tool choice is none, but model called a tool" in str(caught.value)
    assert TOKEN not in str(caught.value)
    assert all(r.get("tools") == [] for r in groq.requests[1:])


def test_another_error_is_not_tried_again_in_the_slot(groq):
    groq.script = [OTHER_ERROR]
    with pytest.raises(Exception):
        complete()
    assert len(groq.requests) == 1


def test_the_fireworks_brain_keeps_its_own_request(groq):
    groq.script = [TOOL_ERROR, REPLY]
    with pytest.raises(Exception):
        complete(key_name=pipeline.FIREWORKS_KEY_NAME)
    assert len(groq.requests) == 1 and "tools" not in groq.requests[0]


def test_a_finished_turn_answered_on_the_retry_is_not_the_fallback(groq):
    groq.script = [TOOL_ERROR, REPLY]
    made, pushed = pipeline.Brain(None, TOKEN_NAME), []

    async def push(frame, *args):
        pushed.append(frame)

    made.push_frame, made._ended = push, 1
    asyncio.run(made._reply(1, messages()))
    said = [f.text for f in pushed if isinstance(f, pipeline.LLMTextFrame)]
    assert said == [REPLY[1]] and made.failure is None
    assert len(groq.requests) == 2
