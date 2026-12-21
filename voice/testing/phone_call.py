"""Put the companion's voice on a real phone call through Twilio (one call per run, nothing recorded).

    python -m voice.testing.phone_call [--port 8768] [--call]

A small local bridge between Twilio's phone network and the companion's existing voice loop
(voice/pipeline.py respond: Deepgram listening, the brain, the voice, turn-taking, guardrails):

  POST /call    asks Twilio's REST API to place ONE call to TWILIO_TO_NUMBER from
                TWILIO_FROM_NUMBER, with its webhook at {TWILIO_PUBLIC_URL}/twiml. Only sent
                when asked (the runner's --call flag or a POST to this local address).
  GET/POST /twiml  returns TwiML telling Twilio to stream the call's sound to
                {wss://TWILIO_PUBLIC_URL}/ws.
  WS /ws        Twilio Media Streams: receives base64 8 kHz mu-law frames and sends the
                companion's voice back the same way. Pipecat's own TwilioFrameSerializer
                converts mu-law 8 kHz <-> the pipeline's 16 kHz PCM and back.

The companion speaks the approved opening line first (live_call.OPENING), then listens for as
many turns as the caller wants. When Twilio says "stop" or the socket closes (caller hung up),
the stop event ends pipeline.respond and the server shuts down after the one call.

Settings are read from the environment by name only (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
TWILIO_FROM_NUMBER, TWILIO_TO_NUMBER, TWILIO_PUBLIC_URL): values live in .env, are never logged,
printed or put in an error message, and a missing name fails closed with a clear message.
Nothing is recorded or saved: no CallLog, no CallSession, no voice-consistency tap, no audio
written to disk, no database rows. The server listens on 127.0.0.1 only; Twilio reaches it
through a temporary public tunnel (TWILIO_PUBLIC_URL) that the person starts for the demo and
stops afterwards. Deepgram and the voice provider still receive the audio in the moment, as
they do on the browser call page. The pipeline's own settings are reused unchanged
(DEEPGRAM_API_KEY, GROQ_API_KEY or FIREWORKS_API_KEY, INWORLD_API_KEY or CARTESIA_API_KEY,
TTS_PROVIDER, DATA_MODE); this file names none of them and reads only the Twilio settings."""
import argparse
import asyncio
import json
import os
import sys
import types
from xml.sax.saxutils import quoteattr

import httpx
from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pipecat.frames.frames import AudioRawFrame, InputAudioRawFrame
from pipecat.serializers.twilio import TwilioFrameSerializer

from db import contract
from voice import pipeline
from voice.testing.live_call import OPENING, _Mic, empty_context

RATE = pipeline.SAMPLE_RATE  # 16000 Hz mono int16, what pipeline.respond expects
TWILIO_API = "https://api.twilio.com/2010-04-01"
SETTING_NAMES = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER",
                 "TWILIO_TO_NUMBER", "TWILIO_PUBLIC_URL")
# Values hidden if a library error ever echoes them back (never printed otherwise).
HIDDEN = ("TWILIO_AUTH_TOKEN",)


class MissingSettings(RuntimeError):
    """A required Twilio setting name is not in the environment. Names only, never values."""


class CallFailed(RuntimeError):
    """Twilio refused the call or could not be reached. The message is scrubbed."""


def _env(environ):
    return os.environ if environ is None else environ


def _scrubbed(text, environ=None):
    """`text` with any hidden setting's value (the Twilio auth token) replaced by ***."""
    env = _env(environ)
    for name in HIDDEN:
        value = (env.get(name) or "").strip()
        if value:
            text = text.replace(value, "***")
    return text


def missing_settings(environ=None, names=SETTING_NAMES):
    """The setting names that are unset or blank, in order. Never looks at anything else."""
    env = _env(environ)
    return [name for name in names if not (env.get(name) or "").strip()]


def require_settings(environ=None, names=SETTING_NAMES):
    """Read the named settings from the environment, or fail closed naming what is missing."""
    missing = missing_settings(environ, names)
    if missing:
        raise MissingSettings(
            "missing Twilio setting(s): " + ", ".join(missing)
            + ". Put those names in .env (values stay in .env, never in code, logs or chat).")
    env = _env(environ)
    return {name: env[name].strip() for name in names}


def webhook_url(public_url):
    """Where Twilio fetches the TwiML for a call: {TWILIO_PUBLIC_URL}/twiml."""
    return public_url.strip().rstrip("/") + "/twiml"


def stream_url(public_url):
    """The WebSocket Twilio streams the call's audio to: wss://{host}/ws."""
    base = public_url.strip().rstrip("/")
    if base.startswith("https://"):
        base = "wss://" + base[len("https://"):]
    elif base.startswith("http://"):
        base = "ws://" + base[len("http://"):]
    elif not base.startswith(("wss://", "ws://")):
        raise ValueError("TWILIO_PUBLIC_URL must start with https:// (or wss://)")
    return base + "/ws"


def twiml(public_url):
    """The TwiML that connects the call's sound to our media-stream socket."""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<Response><Connect><Stream url={quoteattr(stream_url(public_url))}/></Connect></Response>')


def calls_url(account_sid):
    return f"{TWILIO_API}/Accounts/{account_sid}/Calls.json"


def call_form(public_url, from_number, to_number):
    """The form Twilio's Calls API takes to place one outbound call to our webhook."""
    return {"To": to_number, "From": from_number, "Url": webhook_url(public_url), "Method": "POST"}


async def place_call(client=None, environ=None):
    """Ask Twilio to place one call to TWILIO_TO_NUMBER; returns Twilio's call id (sid).

    `client` is an httpx.AsyncClient (tests pass one with a fake transport). The account id
    and auth token are read from the environment here, never taken as arguments."""
    settings = require_settings(environ)
    url = calls_url(settings["TWILIO_ACCOUNT_SID"])
    form = call_form(settings["TWILIO_PUBLIC_URL"], settings["TWILIO_FROM_NUMBER"],
                     settings["TWILIO_TO_NUMBER"])
    auth = (settings["TWILIO_ACCOUNT_SID"], settings["TWILIO_AUTH_TOKEN"])
    own = client is None
    if own:
        client = httpx.AsyncClient(timeout=20.0)
    try:
        try:
            response = await client.post(url, data=form, auth=auth)
        except httpx.HTTPError as error:
            raise CallFailed("could not reach Twilio: " + _scrubbed(
                f"{type(error).__name__}: {error}", environ)) from None
    finally:
        if own:
            await client.aclose()
    if response.status_code >= 400:
        body = _scrubbed(response.text or "", environ)[:300]
        raise CallFailed(f"Twilio refused the call (HTTP {response.status_code}): {body}")
    try:
        sid = response.json().get("sid")
    except ValueError:
        sid = None
    if not sid:
        raise CallFailed("Twilio accepted the request but returned no call id")
    return sid


def make_serializer(stream_sid):
    """Pipecat's Twilio serializer: 8 kHz mu-law <-> 16 kHz PCM. No auto hang-up, so it holds
    no credentials and never calls Twilio by itself; hang-up is Twilio's own 'stop' event."""
    return TwilioFrameSerializer(
        stream_sid, params=TwilioFrameSerializer.InputParams(auto_hang_up=False))


async def prepare_serializer(serializer, rate=RATE):
    """Tell the serializer the pipeline's input rate (it resamples Twilio's 8 kHz up to it)."""
    await serializer.setup(types.SimpleNamespace(audio_in_sample_rate=rate))
    return serializer


def _event(text):
    """The parsed Twilio message, or None unless it is JSON with a string 'event' field."""
    try:
        message = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(message, dict):
        return None
    try:
        kind = message["event"]
    except KeyError:
        return None
    return message if isinstance(kind, str) else None


def _stream_ids(event):
    """(stream_sid, call_sid) from a Twilio 'start' event, top-level or nested."""
    start = event.get("start") if isinstance(event.get("start"), dict) else {}
    return (event.get("streamSid") or start.get("streamSid"),
            start.get("callSid") or event.get("callSid"))


def make_app(context=None, responder=None, client_factory=None, on_finished=None, environ=None):
    """The bridge: /call, /twiml and /ws. `responder` defaults to pipeline.respond (tests pass
    a fake so no provider is billed). `client_factory` builds the httpx.AsyncClient for /call
    (tests pass a fake transport). `on_finished` is called once the call's socket has ended,
    so the runner can shut the single-call server down. Nothing is recorded or saved."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    ctx = context if context is not None else empty_context()
    respond = responder if responder is not None else pipeline.respond

    @app.post("/call")
    async def call(request: Request):
        # Placing a call is local-only: the public tunnel (cloudflared) adds these headers,
        # so a stranger who finds the tunnel address can hear Twilio's webhook but cannot
        # make this Mac ring a phone.
        if (request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for")
                or request.headers.get("x-real-ip")):
            return JSONResponse({"error": "placing a call is only allowed from this Mac"},
                                status_code=403)
        client = client_factory() if client_factory is not None else None
        try:
            sid = await place_call(client=client, environ=environ)
        except MissingSettings as error:
            return JSONResponse({"error": str(error)}, status_code=400)
        except CallFailed as error:
            return JSONResponse({"error": str(error)}, status_code=502)
        finally:
            if client is not None:
                await client.aclose()
        print(f"phone_call: asked Twilio to place one call (call {sid})", flush=True)
        return {"sid": sid, "status": "queued"}

    @app.api_route("/twiml", methods=["GET", "POST"])
    async def twiml_route():
        try:
            settings = require_settings(environ, ("TWILIO_PUBLIC_URL",))
            body = twiml(settings["TWILIO_PUBLIC_URL"])
        except (MissingSettings, ValueError) as error:
            return JSONResponse({"error": str(error)}, status_code=500)
        return Response(body, media_type="application/xml")

    @app.websocket("/ws")
    async def talk(ws: WebSocket):
        await ws.accept()
        stream_sid, call_sid = None, None
        # Twilio opens with "connected", then "start" (which carries the stream id we must put
        # on every message we send back), then "media" frames.
        try:
            while stream_sid is None:
                message = await ws.receive()
                if message.get("type") == "websocket.disconnect":
                    return
                event = _event(message.get("text"))
                if event is None:
                    continue
                if event["event"] == "start":
                    stream_sid, call_sid = _stream_ids(event)
                elif event["event"] == "stop":
                    return
        except WebSocketDisconnect:
            return
        if not stream_sid:
            return
        print(f"phone_call: call connected (stream {stream_sid}, call {call_sid or 'no call id'})",
              flush=True)

        serializer = await prepare_serializer(make_serializer(stream_sid))
        chunks = asyncio.Queue()
        stop = asyncio.Event()

        async def reader():
            try:
                while True:
                    message = await ws.receive()
                    if message.get("type") == "websocket.disconnect":
                        break
                    text = message.get("text")
                    if text is None:
                        continue
                    event = _event(text)
                    if event is None:
                        continue
                    kind = event["event"]
                    if kind == "media":
                        frame = await serializer.deserialize(text)
                        if isinstance(frame, InputAudioRawFrame) and frame.audio:
                            await chunks.put(frame.audio)
                    elif kind == "stop":
                        break
            except WebSocketDisconnect:
                pass
            except Exception as error:  # never print a key: scrubbed message only
                print("phone_call: stream reader stopped: "
                      + _scrubbed(f"{type(error).__name__}: {error}", environ),
                      file=sys.stderr, flush=True)
            finally:
                stop.set()  # the caller hung up: pipeline.respond ends cleanly
                await chunks.put(None)

        microphone = _Mic(chunks)

        async def speaker(pcm, sample_rate):
            out = await serializer.serialize(
                AudioRawFrame(audio=bytes(pcm), sample_rate=sample_rate, num_channels=1))
            if out:
                try:
                    await ws.send_text(out)
                except Exception:
                    stop.set()

        def interrupt():
            """She spoke over the companion: tell Twilio to drop the audio it has queued."""
            async def clear():
                try:
                    await ws.send_text(json.dumps({"event": "clear", "streamSid": stream_sid}))
                except Exception:
                    pass
            try:
                asyncio.get_running_loop().create_task(clear())
            except Exception:
                pass

        task = asyncio.create_task(reader())
        reply = None
        try:
            try:
                reply = await respond(
                    microphone, speaker, companion_context=ctx, stop=stop, opening=OPENING,
                    on_interrupt=interrupt)
            except pipeline.BrainFailed as failed:
                reply = failed.reply
            except Exception as error:  # never send a key to the caller: scrubbed message only
                print("phone_call: " + _scrubbed(f"{type(error).__name__}: {error}", environ),
                      file=sys.stderr, flush=True)
            finally:
                stop.set()
                task.cancel()
            if reply is not None:
                print("heard:", reply.heard, flush=True)
                print("said:", reply.said, flush=True)
            print("phone_call: call ended, nothing was recorded or saved", flush=True)
        finally:
            try:
                try:
                    await ws.close()
                except Exception:
                    pass
            finally:
                if on_finished is not None:
                    on_finished()

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8768,
                        help="local port the bridge listens on (127.0.0.1 only)")
    parser.add_argument("--call", action="store_true",
                        help="after the server is up, ask Twilio to place ONE call to "
                             "TWILIO_TO_NUMBER (a real phone will ring: only with your OK)")
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv(contract.ROOT / ".env")  # values stay in .env; this file names settings only
    contract.assert_data_mode()  # every entry point calls the guard first and logs its line
    missing = missing_settings()
    if missing:
        print("phone_call: not starting. " + str(MissingSettings(
            "missing Twilio setting(s): " + ", ".join(missing)
            + ". Put those names in .env (values stay in .env, never in code, logs or chat).")),
            file=sys.stderr, flush=True)
        return 2
    try:
        public = require_settings(names=("TWILIO_PUBLIC_URL",))["TWILIO_PUBLIC_URL"]
        stream_url(public)  # refuse a bad public address at startup, not mid-call
    except (MissingSettings, ValueError) as error:
        print(f"phone_call: not starting. {error}", file=sys.stderr, flush=True)
        return 2
    import uvicorn
    print(f"phone_call: bridge listening on http://127.0.0.1:{args.port}/ "
          f"(Twilio will use {public.rstrip('/')}/twiml and {stream_url(public)})", flush=True)
    server = None

    def on_finished():
        if server is not None:
            server.should_exit = True

    async def place_when_up():
        # Wait until the server answers its own health path, then place the one call.
        async with httpx.AsyncClient() as client:
            for _ in range(100):
                try:
                    await client.get(f"http://127.0.0.1:{args.port}/twiml", timeout=1.0)
                    break
                except httpx.HTTPError:
                    await asyncio.sleep(0.1)
            try:
                sid = await place_call(client=client)
                print(f"phone_call: asked Twilio to place one call (call {sid}); "
                      "answer your phone", flush=True)
            except (MissingSettings, CallFailed) as error:
                print(f"phone_call: call not placed: {error}", file=sys.stderr, flush=True)
                if server is not None:
                    server.should_exit = True

    app = make_app(on_finished=on_finished)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port,
                                           log_level="warning"))

    async def run():
        if args.call:
            asyncio.get_running_loop().create_task(place_when_up())
        await server.serve()

    asyncio.run(run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
