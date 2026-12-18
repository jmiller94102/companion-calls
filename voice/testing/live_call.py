"""Talk to the companion from this Mac's browser (real-time, one call, no new packages).

    python -m voice.testing.live_call [--resident ID --call ID] [--name NAME] [--port 8765]

Serves a small page on 127.0.0.1: the browser captures the microphone, downsamples it to
16 kHz mono 16-bit PCM and streams it over a WebSocket; voice/pipeline.py respond() listens
with Deepgram, thinks with the brain (Groq by default, Fireworks when BRAIN_PROVIDER=fireworks)
and answers with Kokoro; the audio comes back over the same socket and plays in the browser.
The call keeps listening for many turns until you press Stop or close the tab.

The companion context (voice/precall.py load_context: her memory, mission, events) is read
from the database when --resident and --call are given, so the brain sends the prompt plus her
memory brief and at most one gentle intention; without them a small empty context is used.
Keys are read from the environment by the pipeline; this file names none and prints none.
The server listens on 127.0.0.1 only. The startup data-mode guard runs first."""
import argparse
import asyncio
import json
import struct
import sys

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from db import contract
from voice import companion as companion_config
from voice import pipeline

RATE = pipeline.SAMPLE_RATE  # 16000 Hz mono int16 in
MAX_CHUNK = RATE // 50  # 20 ms, the pipeline's chunk

PAGE = """<!doctype html>
<meta charset="utf-8"><title>Companion live call</title>
<style>body{font-family:system-ui;margin:2rem;max-width:40rem}button{font-size:1.1rem;padding:.5rem 1rem}</style>
<h2>Companion live call</h2>
<p><button id="go">Start call</button> <button id="stop" disabled>Stop</button></p>
<p id="status">idle</p>
<script>
let ws, ctx, mic, proc, playAt = 0, running = false;
const status = document.getElementById('status');
function say(t){ status.textContent = t; }
function downsample(buf, from, to){
  const ratio = from / to, n = Math.floor(buf.length / ratio), out = new Int16Array(n);
  for (let i = 0; i < n; i++){
    const s = Math.round(i * ratio); let v = 0, c = 0;
    for (let j = s; j < Math.min(buf.length, s + ratio); j++){ v += buf[j]; c++; }
    v = c ? v / c : 0;
    out[i] = Math.max(-1, Math.min(1, v)) * 32767;
  }
  return out;
}
function play(dv){
  const rate = dv.getUint32(0, true);
  const n = (dv.byteLength - 4) / 2;
  const f = new Float32Array(n);
  for (let i = 0; i < n; i++) f[i] = dv.getInt16(4 + i * 2, true) / 32768;
  const b = ctx.createBuffer(1, n, rate);
  b.copyToChannel(f, 0);
  const src = ctx.createBufferSource(); src.buffer = b; src.connect(ctx.destination);
  playAt = Math.max(playAt, ctx.currentTime);
  src.start(playAt); playAt += b.duration;
}
async function start(){
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.binaryType = 'arraybuffer';
  ws.onopen = async () => {
    ctx = new AudioContext();
    const stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}});
    const src = ctx.createMediaStreamSource(stream);
    proc = ctx.createScriptProcessor(4096, 1, 1);
    const from = ctx.sampleRate;
    proc.onaudioprocess = (e) => {
      if (ws.readyState !== 1) return;
      const data = e.inputBuffer.getChannelData(0);
      const pcm = downsample(data, from, 16000);
      ws.send(pcm.buffer);
    };
    src.connect(proc); proc.connect(ctx.destination);
    running = true; document.getElementById('go').disabled = true;
    document.getElementById('stop').disabled = false;
    say('connected: speak normally, then pause when you finish');
  };
  ws.onmessage = (e) => { if (e.data instanceof ArrayBuffer) play(new DataView(e.data)); };
  ws.onclose = () => { say('call ended'); };
  ws.onerror = () => { say('connection error (is the server running?)'); };
}
function stop(){
  if (proc) proc.disconnect();
  if (ws && ws.readyState === 1) ws.send('end');
  running = false;
  document.getElementById('go').disabled = false;
  document.getElementById('stop').disabled = true;
  say('ending call...');
}
document.getElementById('go').onclick = start;
document.getElementById('stop').onclick = stop;
</script>"""


def empty_context(name="there"):
    """A load_context-shaped dict with no memory, for a call without a database row."""
    return {
        "resident_id": None, "call_id": None, "call": {},
        "resident": {"preferred_name": name, "first_name": name},
        "companion": companion_config.load(),
        "memory": {"facts": [], "people": [], "episodes": [], "stories": []},
        "mission": None, "events": [], "consents": [],
    }


class _Mic:
    """The browser's audio as the microphone pipeline.respond expects: an async iterator of
    chunks, and also callable (microphone() returns itself) so a caller can ask for the stream."""

    def __init__(self, chunks):
        self._chunks = chunks

    def __call__(self):
        return self

    def __aiter__(self):
        return self

    async def __anext__(self):
        chunk = await self._chunks.get()
        if chunk is None:
            raise StopAsyncIteration
        return chunk


def make_app(context=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    ctx = context if context is not None else empty_context()

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE

    @app.websocket("/ws")
    async def talk(ws: WebSocket):
        await ws.accept()
        chunks = asyncio.Queue()
        stop = asyncio.Event()

        async def reader():
            try:
                while True:
                    message = await ws.receive()
                    if message.get("type") == "websocket.disconnect":
                        break
                    if message.get("bytes") is not None:
                        await chunks.put(message["bytes"])
                    elif message.get("text") == "end":
                        break
            except WebSocketDisconnect:
                pass
            finally:
                stop.set()
                await chunks.put(None)

        microphone = _Mic(chunks)

        async def speaker(pcm, sample_rate):
            try:
                await ws.send_bytes(struct.pack("<I", sample_rate) + bytes(pcm))
            except Exception:
                stop.set()

        task = asyncio.create_task(reader())
        reply = None
        try:
            reply = await pipeline.respond(microphone, speaker, companion_context=ctx,
                                           stop=stop)
        except pipeline.BrainFailed as failed:
            reply = failed.reply
        except Exception as error:  # never send a key to the page: scrubbed message only
            print(f"live_call: {pipeline._scrubbed(f'{type(error).__name__}: {error}')}",
                  file=sys.stderr, flush=True)
        finally:
            stop.set()
            task.cancel()
            try:
                await ws.close()
            except Exception:
                pass
        if reply is not None:
            print("heard:", reply.heard, flush=True)
            print("said:", reply.said, flush=True)

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resident", default=None, help="resident id for load_context")
    parser.add_argument("--call", default=None, help="call id for load_context")
    parser.add_argument("--name", default="there", help="name to use when there is no resident row")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    # Keys and DATA_MODE come from the repo's .env here, without overriding anything the
    # parent process set: a launcher can spawn this with its own env inherited and never
    # handles a key itself.
    load_dotenv(contract.ROOT / ".env")
    contract.assert_data_mode()  # every entry point calls the guard first and logs its line
    context = None
    if args.resident and args.call:
        from voice import precall
        context = precall.load_context(args.resident, args.call)
    else:
        context = empty_context(args.name)
    import uvicorn
    print(f"live_call: open http://127.0.0.1:{args.port}/ in this Mac's browser", flush=True)
    uvicorn.run(make_app(context), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
