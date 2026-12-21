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
A call with no planned mission (no rows, or a call whose mission was never planned) gets one
gentle default goal, so the brief always has one thing to talk about; it is still offered only
when it fits and dropped the moment she does not pick it up (voice/brief.py, voice/missions.py).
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
from voice.testing import tts_tap

RATE = pipeline.SAMPLE_RATE  # 16000 Hz mono int16 in
MAX_CHUNK = RATE // 50  # 20 ms, the pipeline's chunk
# A phone call starts with the caller saying hello: the companion's opening line, said before
# she has spoken. The brain writes every reply after it.
OPENING = "Hi, this is Elise, your AI companion. Is this still a good time for a short chat?"

# The one gentle thing a test call without a planned mission has to talk about. Same mission
# shape voice/precall.py returns (missions + mission_goals rows); the brief offers the first
# open goal only when it fits and the director steers to it at most once per call.
DEFAULT_MISSION_GOAL = "Ask what she did today, or about a memory from her week"
DEFAULT_MISSION_WHY = "A gentle thing to talk about on a test call"


def default_mission():
    """A one-goal mission for a call that has none planned (the shape load_context returns)."""
    return {
        "id": "0b000000-0000-0000-0000-000000000001",
        "call_id": None, "resident_id": None,
        "planned_at": None, "planner_model": "default-test-call-v1",
        "goals": [{
            "id": "0b000000-0000-0000-0000-000000000002",
            "kind": str(contract.GoalKind.FOLLOWUP),
            "text": DEFAULT_MISSION_GOAL, "why": DEFAULT_MISSION_WHY,
            "added_by": str(contract.GoalAddedBy.PLANNER),
            "status": str(contract.GoalStatus.OPEN),
            "covered_turn_no": None, "rolled_from_goal_id": None, "event_id": None,
        }],
    }

PAGE = """<!doctype html>
<meta charset="utf-8"><title>Companion live call</title>
<style>
body{font-family:system-ui;margin:2rem;max-width:40rem}
button{font-size:1.1rem;padding:.5rem 1rem}
.meter{display:flex;align-items:center;gap:.6rem;margin:.4rem 0}
.meter label{width:6.5rem;color:#555}
.bar{position:relative;flex:1;height:16px;background:#eee;border-radius:8px;overflow:hidden}
.bar i{position:absolute;left:0;top:0;bottom:0;width:0;background:#4a90d9;border-radius:8px}
.bar.speak i{background:#2e9e5b}
.meter span{width:10rem;font-size:.9rem;color:#333}
#status{margin-top:.9rem;font-weight:600}
#diag{color:#777;font-size:.85rem;white-space:pre-wrap}
</style>
<h2>Companion live call</h2>
<p><button id="go">Start call</button> <button id="stop" disabled>Stop</button> <button id="tone">Test speaker</button></p>
<div class="meter"><label>You</label><div class="bar" id="micbar"><i></i></div><span id="micstate">mic off</span></div>
<div class="meter"><label>Companion</label><div class="bar" id="spkbar"><i></i></div><span id="spkstate">quiet</span></div>
<p style="margin:.4rem 0;font-size:.9rem;color:#555">Noise gate <input id="gate" type="range" min="0" max="5" step="0.1" value="1.0" style="vertical-align:middle"> <span id="gateval">1.0%</span> &nbsp;<small>sounds quieter than this are not sent: raise it for a noisy room</small></p>
<p id="status">idle</p>
<p id="diag"></p>
<script>
let ws, ctx, mic, proc, playAt = 0, running = false;
let micLevel = 0, spkLevel = 0, chunks = 0, nbytes = 0, heardUntil = 0, speakingUntil = 0;
let gate = 0.010, gateOpenUntil = 0;  // noise gate: mic level below this is sent as silence
let sources = [];  // scheduled audio: {src, gain, f, rate, start, end}
const statusEl = document.getElementById('status');
const diagEl = document.getElementById('diag');
const micBar = document.querySelector('#micbar i'), spkBar = document.querySelector('#spkbar i');
const micState = document.getElementById('micstate'), spkState = document.getElementById('spkstate');
function say(t){ statusEl.textContent = t; }
function now(){ return ctx ? ctx.currentTime : 0; }
function newCtx(){
  if (!ctx) {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    ctx.onstatechange = () => {
      if (ctx.state === 'running' && sources.length){
        // audio was held while the context was suspended: drop the stale backlog
        for (const s of sources){ try { s.src.stop(); } catch (e) {} }
        sources = []; playAt = 0; speakingUntil = 0;
      }
    };
  }
  if (ctx.state === 'suspended') ctx.resume();
  return ctx;
}
document.addEventListener('click', () => { if (ctx && ctx.state === 'suspended') ctx.resume(); });
const gateEl = document.getElementById('gate'), gateVal = document.getElementById('gateval');
gateEl.oninput = () => { gate = parseFloat(gateEl.value) / 100; gateVal.textContent = parseFloat(gateEl.value).toFixed(1) + '%'; };
document.getElementById('tone').onclick = () => {
  try {
    const c = newCtx();
    const n = Math.round(c.sampleRate * 0.4);
    const b = c.createBuffer(1, n, c.sampleRate);
    const f = b.getChannelData(0);
    for (let i = 0; i < n; i++) f[i] = 0.2 * Math.sin(2 * Math.PI * 660 * i / c.sampleRate) * (1 - i / n);
    const src = c.createBufferSource(); src.buffer = b; src.connect(c.destination); src.start();
    say('test tone played: if you did not hear it, check the Mac output device and volume');
  } catch (err) { say('test tone failed: ' + err.message); }
};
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
  try {
    const rate = dv.getUint32(0, true);
    const n = (dv.byteLength - 4) / 2;
    if (!ctx || !n) return;
    const f = new Float32Array(n);
    let sum = 0;
    for (let i = 0; i < n; i++){ f[i] = dv.getInt16(4 + i * 2, true) / 32768; sum += f[i] * f[i]; }
    spkLevel = Math.sqrt(sum / n);
    const b = ctx.createBuffer(1, n, rate);
    b.copyToChannel(f, 0);
    const src = ctx.createBufferSource(); src.buffer = b;
    const g = ctx.createGain(); src.connect(g); g.connect(ctx.destination);
    playAt = Math.max(playAt, ctx.currentTime);
    src.start(playAt);
    const entry = {src, gain: g, f, rate, start: playAt, end: playAt + b.duration};
    sources.push(entry);
    src.onended = () => { sources = sources.filter(x => x !== entry); };
    playAt = entry.end;
    speakingUntil = playAt;
    chunks += 1; nbytes += dv.byteLength - 4;
  } catch (err) { say('audio playback error: ' + err.message); }
}
// The start of the next quiet stretch (two 10 ms windows well below speech level) in the
// audio already queued, searched from `from` up to `limit`: the gap after the word being said.
function nextGap(from, limit){
  const win = 0.01;
  let quiet = 0;
  for (let tt = from; tt + win <= limit; tt += win){
    let sum = 0, n = 0;
    for (const s of sources){
      if (tt + win <= s.start || tt >= s.end) continue;
      const i0 = Math.max(0, Math.floor((tt - s.start) * s.rate));
      const i1 = Math.min(s.f.length, Math.floor((tt + win - s.start) * s.rate));
      for (let i = i0; i < i1; i++){ sum += s.f[i] * s.f[i]; n++; }
    }
    if (!n) continue;
    if (Math.sqrt(sum / n) < 0.015) { quiet += 1; if (quiet >= 2) return tt - win; }
    else quiet = 0;
  }
  return limit;
}
function flushPlayback(){
  if (!ctx || !sources.length){ sources = []; playAt = 0; speakingUntil = 0; spkLevel = 0; return; }
  const t = ctx.currentTime;
  // Let the word being said finish: stop at the next quiet gap within 0.5 s (with a 20 ms
  // fade so it never clicks), or fade out at 0.5 s if there is no gap.
  const stopAt = Math.max(t + 0.02, nextGap(t, Math.min(playAt, t + 0.5)));
  for (const s of sources){
    try {
      s.gain.gain.setValueAtTime(1, Math.max(t, stopAt - 0.02));
      s.gain.gain.linearRampToValueAtTime(0, stopAt);
      s.src.stop(stopAt);
    } catch (e) {}
  }
  sources = [];
  playAt = stopAt; speakingUntil = stopAt; spkLevel = 0;
}
function frame(){
  const t = now();
  const m = running ? Math.min(1, micLevel * 12) : 0;
  const s = t < speakingUntil ? Math.min(1, spkLevel * 12) : 0;
  micBar.style.width = (m * 100).toFixed(0) + '%';
  spkBar.style.width = (s * 100).toFixed(0) + '%';
  micBar.parentElement.classList.toggle('speak', running && t < heardUntil);
  spkBar.parentElement.classList.toggle('speak', t < speakingUntil);
  micState.textContent = !running ? 'mic off' : (t < heardUntil ? 'hearing you' : 'listening...');
  spkState.textContent = t < speakingUntil ? 'companion speaking' : 'quiet';
  const backlog = ctx ? Math.max(0, playAt - ctx.currentTime) : 0;
  diagEl.textContent = 'mic level ' + (micLevel * 100).toFixed(1) + '%'
    + ' | gate ' + (gate * 100).toFixed(1) + '%: ' + (running ? (t < gateOpenUntil ? 'open' : 'closed') : '-')
    + ' | audio received: ' + chunks + ' chunks, ' + Math.round(nbytes / 1024) + ' KB'
    + ' | audio state: ' + (ctx ? ctx.state : 'no audio yet')
    + ' | queued: ' + backlog.toFixed(1) + ' s';
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
async function start(){
  document.getElementById('go').disabled = true;
  say('asking for the microphone...');
  const c = newCtx();  // inside the click, so the browser lets audio play
  let stream;
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('no mediaDevices here (needs http://127.0.0.1 or https)');
    stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}});
  } catch (err) {
    document.getElementById('go').disabled = false;
    say('microphone unavailable: ' + err.name + ' ' + err.message);
    return;
  }
  if (c.state === 'suspended') { try { await c.resume(); } catch (e) {} }
  const src = c.createMediaStreamSource(stream);
  proc = c.createScriptProcessor(4096, 1, 1);
  const from = c.sampleRate;
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.binaryType = 'arraybuffer';
  ws.onopen = () => {
    proc.onaudioprocess = (e) => {
      const data = e.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      micLevel = Math.sqrt(sum / data.length);
      if (micLevel >= gate) gateOpenUntil = now() + 0.35;
      const open = now() < gateOpenUntil;
      if (open) heardUntil = now() + 0.35;
      if (ws.readyState !== 1) return;
      const pcm = downsample(data, from, 16000);
      if (!open) pcm.fill(0);  // background noise below the gate: silence, not sound
      ws.send(pcm.buffer);
    };
    src.connect(proc); proc.connect(c.destination);
    running = true;
    document.getElementById('stop').disabled = false;
    say('connected: the companion speaks first, then answer when you hear it');
  };
  ws.onmessage = (e) => {
    if (e.data instanceof ArrayBuffer) play(new DataView(e.data));
    else if (e.data === 'flush') flushPlayback();  // she spoke over the companion
  };
  ws.onclose = () => { running = false; document.getElementById('go').disabled = false; document.getElementById('stop').disabled = true; say('call ended'); };
  ws.onerror = () => { running = false; document.getElementById('go').disabled = false; say('connection error (is the server running?)'); };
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


def with_default_mission(context):
    """The context with the default mission when it has none planned; a planned mission is
    never replaced. Returns a new dict; the input is not changed."""
    if context.get("mission") is None:
        return {**context, "mission": default_mission()}
    return context


def empty_context(name="there"):
    """A load_context-shaped dict with no memory, for a call without a database row."""
    return {
        "resident_id": None, "call_id": None, "call": {},
        "resident": {"preferred_name": name, "first_name": name},
        "companion": companion_config.load(),
        "memory": {"facts": [], "people": [], "episodes": [], "stories": []},
        "mission": default_mission(), "events": [], "consents": [],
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


def make_app(context=None, session_factory=None, postcall=True, tap=None, on_finished=None,
             resident_id=None, traffic=None):
    """The page and its socket. `session_factory` (a callable returning a voice.session
    CallSession) is given only for a live call with a resident and call row: with it, every
    finished turn and director move is saved as it happens, the call's row is closed when the
    call ends, and the post-call job (scoring/postcall.py) runs. Without it nothing is saved.
    `tap` (voice/testing/tts_tap.py Tap) is set only when VOICE_CONSISTENCY_LOG is on:
    it records each sentence's text and audio for scripts/voice_consistency.py.
    `on_finished` (a callable) is called once the call's socket has ended and the call is
    closed and saved (post-call job included): main uses it to shut this single-call server
    down, so a finished call never leaves a child process running and blocking the next one."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    ctx = context if context is not None else empty_context()

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE

    @app.websocket("/ws")
    async def talk(ws: WebSocket):
        await ws.accept()
        if tap is not None:
            tap.begin()
        chunks = asyncio.Queue()
        stop = asyncio.Event()
        ended_by_user = False

        async def reader():
            nonlocal ended_by_user
            try:
                while True:
                    message = await ws.receive()
                    if message.get("type") == "websocket.disconnect":
                        break
                    if message.get("bytes") is not None:
                        await chunks.put(message["bytes"])
                    elif message.get("text") == "end":
                        ended_by_user = True
                        break
            except WebSocketDisconnect:
                pass
            finally:
                stop.set()
                await chunks.put(None)

        session, log = None, None
        if session_factory is not None:
            try:
                session = session_factory()
                log = pipeline.CallLog(on_turn=session.on_turn, on_move=session.on_move,
                                       on_update=session.on_update,
                                       first_turn=session.next_turn_no)
            except Exception as error:
                print(f"live_call: this call will not be saved: "
                      f"{pipeline._scrubbed(f'{type(error).__name__}: {error}')}",
                      file=sys.stderr, flush=True)
                session, log = None, None

        microphone = _Mic(chunks)

        async def speaker(pcm, sample_rate):
            try:
                await ws.send_bytes(struct.pack("<I", sample_rate) + bytes(pcm))
            except Exception:
                stop.set()

        def interrupt():
            """She spoke over the companion: tell the page to drop the audio it has queued."""
            try:
                asyncio.get_running_loop().create_task(ws.send_text("flush"))
            except Exception:
                pass

        task = asyncio.create_task(reader())
        reply = None
        try:
            reply = await pipeline.respond(
                microphone, speaker, companion_context=ctx, stop=stop, log=log,
                on_flag=session.on_flag if session is not None else None, opening=OPENING,
                on_interrupt=interrupt, resident_id=resident_id, traffic=traffic)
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
        if tap is not None:
            saved = tap.save()
            if saved:
                print(f"live_call: voice consistency saved {saved[0]} "
                      f"({len(tap.sentences)} sentences)", flush=True)
        try:
            if session is not None:
                await _finish_call(session, log, ended_by_user, postcall)
        finally:
            if on_finished is not None:
                on_finished()

    return app


async def _finish_call(session, log, ended_by_user, postcall):
    """Close the call's row, print what was saved, then run the post-call job off the loop."""
    turns = log.turns if log is not None else []
    if turns:
        status = contract.CallStatus.COMPLETED
        end_reason = contract.EndReason.GOODBYE if ended_by_user else contract.EndReason.LINE_DROP
    else:
        status, end_reason = contract.CallStatus.DROPPED, contract.EndReason.LINE_DROP
    try:
        duration = session.end(log, status=status, end_reason=end_reason)
        print(f"live_call: saved call {session.call_id}: {len(turns)} turns,"
              f" {len(log.moves)} director moves, {duration} s, {status}/{end_reason}",
              flush=True)
    except Exception as error:
        print(f"live_call: call end not saved: "
              f"{pipeline._scrubbed(f'{type(error).__name__}: {error}')}",
              file=sys.stderr, flush=True)
        return
    finally:
        session.close()
    if not (postcall and turns):
        return
    try:
        review_id = await asyncio.to_thread(session.process)
        print(f"live_call: post-call done: judge review {review_id}", flush=True)
    except Exception as error:
        print(f"live_call: post-call job failed: "
              f"{pipeline._scrubbed(f'{type(error).__name__}: {error}')}",
              file=sys.stderr, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resident", default=None, help="resident id for load_context")
    parser.add_argument("--call", default=None, help="call id for load_context")
    parser.add_argument("--name", default="there", help="name to use when there is no resident row")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-postcall", action="store_true",
                        help="save the call but skip the post-call job (judge, memories)")
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    # Keys and DATA_MODE come from the repo's .env here, without overriding anything the
    # parent process set: a launcher can spawn this with its own env inherited and never
    # handles a key itself.
    load_dotenv(contract.ROOT / ".env")
    contract.assert_data_mode()  # every entry point calls the guard first and logs its line
    session_factory = None
    if args.resident and args.call:
        from voice import precall
        context = with_default_mission(precall.load_context(args.resident, args.call))
        if contract.data_mode() == contract.DataSource.LIVE:
            from voice.session import CallSession
            session_factory = lambda: CallSession(args.resident, args.call)  # noqa: E731
    else:
        context = empty_context(args.name)
    tap = None
    if tts_tap.enabled():
        tap = tts_tap.Tap(call_id=args.call, resident_id=args.resident)
        tts_tap.install(pipeline, tap)
        print(f"live_call: voice consistency tap on -> {tap.directory}", flush=True)
    import uvicorn
    print(f"live_call: open http://127.0.0.1:{args.port}/ in this Mac's browser", flush=True)
    # One call per child: once the call's socket has ended and the call is closed and saved,
    # shut the server down. A finished call must not leave this process running, or the
    # launcher keeps seeing "a live call is already running" and refuses the next call.
    server = None

    def on_finished():
        if server is not None:
            server.should_exit = True

    app = make_app(context, session_factory=session_factory, postcall=not args.no_postcall,
                   tap=tap, on_finished=on_finished, resident_id=args.resident)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port,
                                           log_level="warning"))
    server.run()


if __name__ == "__main__":
    main()
