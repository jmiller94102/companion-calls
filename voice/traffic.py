"""Traffic dial and per-call switches (staged plan, "Traffic dial and per-call switches").

Plain code decides everything here: no model, no network. Every number and every routing
decision comes from the settings below, read once per call into a CallPlan, and the plan is
carried by the call itself (never a module global), so two calls at once each get their own.

The dial, per piece (weighted routing, sticky per resident)
    TRAFFIC_LISTENING   who listens, weighted: "deepgram=50, elevenlabs=50"
    TRAFFIC_BRAIN       who thinks:          "fireworks=50, groq=50"
    TRAFFIC_VOICE       who speaks:          "cartesia=50, inworld=50"
  Unset: 100% of the piece goes to today's provider (STT_PROVIDER, BRAIN_PROVIDER,
  TTS_PROVIDER), exactly as before this module existed. A resident's assignment is a hash of
  (TRAFFIC_SEED, dial name, period, resident id): the same resident gets the same provider for
  the whole period, and TRAFFIC_ASSIGNMENT_DAYS (default 14; 0 = never changes) says how long
  a period lasts. A call without a resident id is hashed under the empty id.

The switches (default, then dial assignment, then test override)
    TRAFFIC_SWITCH_BREATHS        "on=50, off=50"   default: TTS_BREATHS_ENABLED (off)
    TRAFFIC_SWITCH_TAGS           "on=50, off=50"   default: TTS_TAGS_ENABLED (off)
    TRAFFIC_SWITCH_FILLER_WORDS   "on=50, off=50"   default: DEEPGRAM_FILLER_WORDS (on)
  Each call's switch value is the default in settings, then the dial's sticky assignment for
  that resident when the dial is set, then a per-call test override (the `traffic=` argument
  of pipeline.respond, a dict such as {"voice": "inworld", "breaths": True}). Voice switches
  take effect from the next sentence (the speech step reads the call's plan); filler words
  are fixed at the start of the call on the Deepgram connection.

The kill switch
    TRAFFIC_KILL_SWITCH   on | off (default off). On: every call goes to the default provider
  of each piece and the default switch values; dial assignments and test overrides are
  ignored. Fallback chains stay as configured (they only act when a provider fails).

The fallback chain
    TRAFFIC_VOICE_FALLBACK      "inworld"          voice pick: Cartesia Rory -> Inworld Kelsey
    TRAFFIC_BRAIN_FALLBACK      "groq"
    TRAFFIC_LISTENING_FALLBACK  "elevenlabs"
  Unset: no fallback (today's call-start failover only, voice/providers.py). With a chain:
  - listening and voice try the chain in order at call start;
  - the brain tries each provider in order for a reply (a failed or timed-out brain call
    moves to the next provider within the same reply deadline);
  - the voice keeps every provider in the chain connected and warm (FailoverVoice), and when
    the serving provider stops mid-call (an error frame, or no sound for
    TRAFFIC_FALLBACK_WAIT_MS, default 800 ms) the text it has not sounded yet is sent to the
    next provider in the chain: per-sentence fallback, within 1 second.

The provider log
    Every call's CallPlan.log records who served each piece, every fallback (from, to, why,
    at_ms) and the switch values the call ran with. CallPlan.log.entry(call_id) is the
    provider log line; record_live() appends it to logs/traffic/providers.jsonl on live calls
    only (TRAFFIC_LOG_DIR overrides the folder). score_fields() is the dict the call
    scorecard's task 4 can merge into a score line (providers, switches, switch_source).
"""
from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import time

from db import contract

VERSION = 1
KIND = "provider_log"

PIECES = ("listening", "brain", "voice")
SWITCHES = ("breaths", "tags", "filler_words")

# Settings (names only; no key value or key name lives in this module).
LISTENING_SETTING = "TRAFFIC_LISTENING"
BRAIN_SETTING = "TRAFFIC_BRAIN"
VOICE_SETTING = "TRAFFIC_VOICE"
SWITCH_SETTINGS = {"breaths": "TRAFFIC_SWITCH_BREATHS", "tags": "TRAFFIC_SWITCH_TAGS",
                   "filler_words": "TRAFFIC_SWITCH_FILLER_WORDS"}
KILL_SETTING = "TRAFFIC_KILL_SWITCH"
FALLBACK_SETTINGS = {"listening": "TRAFFIC_LISTENING_FALLBACK",
                     "brain": "TRAFFIC_BRAIN_FALLBACK", "voice": "TRAFFIC_VOICE_FALLBACK"}
WAIT_SETTING = "TRAFFIC_FALLBACK_WAIT_MS"
DAYS_SETTING = "TRAFFIC_ASSIGNMENT_DAYS"
SEED_SETTING = "TRAFFIC_SEED"
LOG_DIR_SETTING = "TRAFFIC_LOG_DIR"

PIECE_SETTINGS = {"listening": LISTENING_SETTING, "brain": BRAIN_SETTING, "voice": VOICE_SETTING}
DEFAULT_WAIT_MS = 800  # a sentence with no sound this long: the next provider takes over
MIN_WAIT_MS = 100
MAX_WAIT_MS = 5000
DEFAULT_ASSIGNMENT_DAYS = 14
DEFAULT_SEED = "1234"

_TRUE = ("on", "1", "true")
_FALSE = ("off", "0", "false")


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


def _flag(name, default=False):
    """A true/false setting (on/off, 1/0, true/false); a bad value names the setting."""
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ValueError(f"{name} must be on or off")


def fallback_wait_ms():
    """TRAFFIC_FALLBACK_WAIT_MS: how long a sentence may go without sound before the next
    provider in the voice chain takes over (default 800 ms, 100 to 5000)."""
    raw = os.environ.get(WAIT_SETTING, "").strip()
    if not raw:
        return DEFAULT_WAIT_MS
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{WAIT_SETTING} must be a whole number from {MIN_WAIT_MS}"
                         f" to {MAX_WAIT_MS}") from None
    if not MIN_WAIT_MS <= value <= MAX_WAIT_MS:
        raise ValueError(f"{WAIT_SETTING} must be a whole number from {MIN_WAIT_MS}"
                         f" to {MAX_WAIT_MS}")
    return value


def assignment_days():
    """TRAFFIC_ASSIGNMENT_DAYS: how many days a resident keeps one assignment (default 14;
    0 = the assignment never changes)."""
    raw = os.environ.get(DAYS_SETTING, "").strip()
    if not raw:
        return DEFAULT_ASSIGNMENT_DAYS
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{DAYS_SETTING} must be a whole number of days (0 or more)") from None
    if value < 0:
        raise ValueError(f"{DAYS_SETTING} must be a whole number of days (0 or more)")
    return value


# ---------- The dial ----------

def _weights(setting, raw, allowed):
    """A weighted dial "name=weight, name=weight" -> [(name, weight)]. A bad value names the
    setting only, never echoing what was written."""
    items, seen = [], set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"{setting} must look like name=weight, name=weight")
        name, _, weight = part.partition("=")
        name = name.strip().lower()
        if name not in allowed:
            raise ValueError(f"{setting}: {name!r} is not one of "
                             f"{', '.join(sorted(allowed))}")
        if name in seen:
            raise ValueError(f"{setting}: {name!r} is listed twice")
        try:
            value = float(weight.strip())
        except ValueError:
            raise ValueError(f"{setting}: the weight after {name!r} must be a number") from None
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{setting}: the weight after {name!r} must be zero or more")
        seen.add(name)
        items.append((name, value))
    if not items:
        raise ValueError(f"{setting} has no entries: write name=weight, name=weight")
    if sum(weight for _, weight in items) <= 0:
        raise ValueError(f"{setting}: the weights add up to zero")
    return items


def _pick(options, key, seed):
    """The weighted pick for `key`: a SHA-256 of (seed, key) gives a point in [0, total weight)
    and the option whose stretch of the number line holds it wins. Plain code, deterministic:
    the same key and seed always give the same option."""
    total = sum(weight for _, weight in options)
    digest = hashlib.sha256(f"{seed}|{key}".encode("utf-8")).digest()
    point = int.from_bytes(digest[:8], "big") / 2 ** 64 * total
    upto = 0.0
    for name, weight in options:
        upto += weight
        if point < upto:
            return name
    return options[-1][0]


def _period(now, days):
    """The assignment period number: the UTC day divided by the period length in days
    (0 when the assignment never changes)."""
    if not days:
        return 0
    when = now or dt.datetime.now(dt.UTC)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return when.astimezone(dt.UTC).date().toordinal() // days


def _choices(piece):
    """The provider names the registry has for one piece (voice/slots.py)."""
    from voice import slots  # lazy: slots imports providers, which imports this module lazily
    return {"listening": slots.LISTENING, "brain": slots.BRAINS, "voice": slots.VOICES}[piece]


def _today_provider(piece):
    """Today's provider for one piece: the existing setting, validated the same way slots.py
    validates it (an unknown name is refused naming the setting)."""
    from voice import slots
    return {"listening": slots.listening, "brain": slots.brain, "voice": slots.voice}[piece]().name


def _today_switch(name):
    """Today's value of a switch: the existing setting's default."""
    from voice import breaths, deepgram, tags
    if name == "breaths":
        return breaths.breaths_enabled()
    if name == "tags":
        return tags.tags_enabled()
    return deepgram.filler_words() == "true"


def _switch_value(name, value):
    """A switch override as a bool: True/False, or "on"/"off" (also 1/0, true/false)."""
    if isinstance(value, bool):
        return value
    raw = str(value).strip().lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ValueError(f"traffic override {name!r} must be on or off")


def _chain(setting, primary, allowed):
    """The fallback chain after the primary: the setting's comma list, minus the primary and
    repeats. An unknown provider name is refused naming the setting."""
    raw = _setting(setting, "")
    chain = [primary]
    if not raw:
        return chain
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in allowed:
            raise ValueError(f"{setting}: {name!r} is not one of {', '.join(sorted(allowed))}")
        if name not in chain:
            chain.append(name)
    return chain


# ---------- The provider log ----------

@dataclasses.dataclass
class ProviderLog:
    """Who served each piece on one call, every fallback, and the switches it ran with."""
    resident_id: str = ""
    started: float = dataclasses.field(default_factory=time.monotonic)
    _served: dict = dataclasses.field(default_factory=dict)  # piece -> provider that served
    _primary: dict = dataclasses.field(default_factory=dict)  # piece -> provider picked first
    fallbacks: list = dataclasses.field(default_factory=list)
    failures: list = dataclasses.field(default_factory=list)
    switches: dict = dataclasses.field(default_factory=dict)
    switch_source: dict = dataclasses.field(default_factory=dict)
    assignment: dict = dataclasses.field(default_factory=dict)
    kill_switch: bool = False
    period: int = 0

    def _at_ms(self):
        return max(0, round((time.monotonic() - self.started) * 1000))

    def primary(self, piece, provider):
        """The provider picked for this call when it started."""
        self._primary[piece] = provider
        self._served.setdefault(piece, provider)

    def served(self, piece, provider):
        """`provider` served this piece (built at call start, or answered a reply)."""
        self._served[piece] = provider

    def fallback(self, piece, frm, to, reason="", at_ms=None):
        """`frm` failed or stopped; `to` took over (mid-call, or at call start)."""
        at = self._at_ms() if at_ms is None else max(0, int(at_ms))
        self.fallbacks.append({"piece": piece, "from": str(frm), "to": str(to),
                               "reason": str(reason), "at_ms": at})
        self._served[piece] = str(to)

    def failed(self, piece, provider, reason=""):
        """`provider` failed and no provider after it in the chain was left to try."""
        self.failures.append({"piece": piece, "provider": str(provider),
                              "reason": str(reason), "at_ms": self._at_ms()})

    def served_by(self):
        """{piece: provider that served it} for the pieces that ran."""
        return dict(self._served)

    def entry(self, call_id=None):
        """The provider log line for this call (JSON-serialisable)."""
        providers = {piece: self._served.get(piece, self._primary.get(piece))
                     for piece in (*self._primary, *self._served)}
        return {
            "v": VERSION, "kind": KIND,
            "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "call_id": str(call_id) if call_id is not None else None,
            "resident_id": self.resident_id or None,
            "providers": providers,
            "providers_primary": dict(self._primary),
            "fallbacks": list(self.fallbacks),
            "failures": list(self.failures),
            "switches": dict(self.switches),
            "switch_source": dict(self.switch_source),
            "assignment": dict(self.assignment),
            "kill_switch": self.kill_switch,
            "period": self.period,
        }


# ---------- The call plan ----------

@dataclasses.dataclass
class CallPlan:
    """One call's routing and switches, decided before it starts and carried by the call."""
    resident_id: str
    period: int
    providers: dict           # piece -> primary provider
    provider_source: dict     # piece -> "default" | "dial" | "override"
    chains: dict              # piece -> [primary, fallback, ...]
    switches: dict            # switch -> bool
    switch_source: dict       # switch -> "default" | "dial" | "override"
    assignment: dict          # dial -> option picked (or the default)
    kill_switch: bool
    log: ProviderLog
    wait_ms: int = DEFAULT_WAIT_MS

    def chain(self, piece):
        return list(self.chains[piece])

    def switch(self, name):
        return bool(self.switches[name])

    def provider(self, piece):
        return self.providers[piece]

    def entry(self, call_id=None):
        return self.log.entry(call_id)

    def score_fields(self):
        return score_fields(self)


def plan_for(resident_id=None, *, overrides=None, now=None):
    """This call's plan, read from the settings. `overrides` is a test-call override dict:
    any of listening, brain, voice (a provider name) and breaths, tags, filler_words (on/off
    or True/False). Bad settings are refused naming the setting only."""
    resident = "" if resident_id is None else str(resident_id)
    overrides = dict(overrides or {})
    for key in overrides:
        if key not in PIECES and key not in SWITCHES:
            raise ValueError(f"unknown traffic override {key!r}: use one of "
                             f"{', '.join((*PIECES, *SWITCHES))}")
    kill = _flag(KILL_SETTING, False)
    days = assignment_days()
    period = _period(now, days)
    seed = _setting(SEED_SETTING, DEFAULT_SEED)
    wait_ms = fallback_wait_ms()

    providers, provider_source, chains, assignment = {}, {}, {}, {}
    for piece in PIECES:
        allowed = set(_choices(piece))
        default = _today_provider(piece)
        raw = _setting(PIECE_SETTINGS[piece], "")
        if raw:
            options = _weights(PIECE_SETTINGS[piece], raw, allowed)
            chosen = _pick(options, f"{piece}|{period}|{resident}", seed)
            source = "dial"
        else:
            chosen, source = default, "default"
        if not kill and piece in overrides:
            chosen = str(overrides[piece]).strip().lower()
            if chosen not in allowed:
                raise ValueError(f"traffic override {piece!r}: {chosen!r} is not one of "
                                 f"{', '.join(sorted(allowed))}")
            source = "override"
        if kill:
            chosen, source = default, "default"
        providers[piece] = chosen
        provider_source[piece] = source
        assignment[piece] = chosen
        chains[piece] = _chain(FALLBACK_SETTINGS[piece], chosen, allowed)

    switches, switch_source = {}, {}
    for name in SWITCHES:
        default = _today_switch(name)
        raw = _setting(SWITCH_SETTINGS[name], "")
        if raw:
            options = _weights(SWITCH_SETTINGS[name], raw, {"on", "off"})
            chosen = _pick(options, f"{name}|{period}|{resident}", seed) == "on"
            source = "dial"
        else:
            chosen, source = default, "default"
        if not kill and name in overrides:
            chosen, source = _switch_value(name, overrides[name]), "override"
        if kill:
            chosen, source = default, "default"
        switches[name] = bool(chosen)
        switch_source[name] = source

    log = ProviderLog(resident_id=resident, kill_switch=kill, period=period,
                      switches=dict(switches), switch_source=dict(switch_source),
                      assignment=dict(assignment))
    plan = CallPlan(resident_id=resident, period=period, providers=providers,
                    provider_source=provider_source, chains=chains, switches=switches,
                    switch_source=switch_source, assignment=assignment, kill_switch=kill,
                    log=log, wait_ms=wait_ms)
    for piece in PIECES:
        log.primary(piece, providers[piece])
    return plan


def score_fields(source):
    """The provider and switch values a score line can carry (scorecard task 4): accepts a
    CallPlan, a ProviderLog or a provider log entry dict. Returns providers (who served each
    piece), switches (the values the call ran with) and switch_source (default/dial/override)."""
    if isinstance(source, CallPlan):
        return {"providers": source.log.served_by() or dict(source.providers),
                "switches": dict(source.switches), "switch_source": dict(source.switch_source)}
    if isinstance(source, ProviderLog):
        return {"providers": source.served_by() or dict(source._primary),
                "switches": dict(source.switches), "switch_source": dict(source.switch_source)}
    source = dict(source or {})
    return {"providers": dict(source.get("providers") or {}),
            "switches": dict(source.get("switches") or {}),
            "switch_source": dict(source.get("switch_source") or {})}


# ---------- Where the provider log goes ----------

def out_dir():
    """TRAFFIC_LOG_DIR, else logs/traffic under the repo root."""
    configured = os.environ.get(LOG_DIR_SETTING, "").strip()
    return pathlib.Path(configured) if configured else contract.ROOT / "logs" / "traffic"


def log_path():
    return out_dir() / "providers.jsonl"


def record(entry, path=None):
    """Append one provider log line (JSON, one line) to the provider log."""
    target = pathlib.Path(path) if path is not None else log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return target


def record_live(entry, path=None):
    """Append the provider log line only on a live call (DATA_MODE=live): fake-mode test runs
    never write to the real log. Returns the path, or None when nothing was written."""
    if contract.data_mode() != contract.DataSource.LIVE:
        return None
    return record(entry, path)


def read_log(path=None):
    """Every provider log line, in order (an empty list when there is no log yet)."""
    target = pathlib.Path(path) if path is not None else log_path()
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def for_call(call_id, path=None):
    """The latest provider log entry for one call id, or None."""
    found = None
    for entry in read_log(path):
        if entry.get("call_id") is not None and str(entry["call_id"]) == str(call_id):
            found = entry
    return found


def format_line(entry):
    """One readable line: who served each piece and the switch values the call ran with."""
    entry = dict(entry or {})
    providers = entry.get("providers") or {}
    switches = entry.get("switches") or {}
    parts = [f"{piece} {providers.get(piece) or 'n/a'}" for piece in PIECES]
    for fallback in entry.get("fallbacks") or []:
        parts.append(f"{fallback.get('piece')} fell back {fallback.get('from')}->"
                     f"{fallback.get('to')} at {fallback.get('at_ms')} ms")
    labels = {"breaths": "breaths", "tags": "tags", "filler_words": "filler words"}
    onoff = ", ".join(f"{labels[name]} {'on' if switches.get(name) else 'off'}"
                      for name in SWITCHES if name in switches)
    call_id = (str(entry.get("call_id")) if entry.get("call_id") is not None else "no-id")[:8]
    line = f"providers call {call_id}: " + " | ".join(parts)
    if onoff:
        line += f" | switches {onoff}"
    if entry.get("kill_switch"):
        line += " | kill switch on"
    return line


# ---------- Voice mid-call fallback ----------

class _Out:
    """Stands in for the next processor after one voice service: whatever that service pushes
    comes back to the router (which forwards it only if that service is the one serving)."""

    def __init__(self, router, name):
        self._router, self._name = router, name
        self._prev = None

    async def queue_frame(self, frame, direction=None, callback=None):
        from pipecat.processors.frame_processor import FrameDirection
        await self._router.from_service(self._name, frame,
                                        direction or FrameDirection.DOWNSTREAM, callback)


def FailoverVoice(services, names, log=None, wait_s=None):
    """A voice that keeps a chain of TTS services warm and moves to the next one when the
    serving provider stops mid-call.

    `services` are built Pipecat TTS services in chain order (services[0] is the primary);
    `names` are their provider names; `log` is the call's ProviderLog (a fallback is logged
    as piece "voice"); `wait_s` is how long a sentence may go without sound before the next
    provider takes over (default: TRAFFIC_FALLBACK_WAIT_MS, 0.8 s).

    How it works: it sits where the voice service sat in the pipeline and hands every frame
    from the brain to the service that is serving. At call start every service in the chain
    gets the StartFrame, so all of them are connected and warm. It remembers the content
    frames (the reply's text) sent to the serving service since that service last produced
    audio. When the serving service pushes an ErrorFrame, or produces no audio for
    `wait_s`, the frames it has not sounded yet are sent to the next service in the chain:
    per-sentence fallback. A provider that has been replaced is never sent another frame and
    its late frames are dropped."""
    from pipecat.frames.frames import (CancelFrame, EndFrame, ErrorFrame, InterruptionFrame,
                                       LLMFullResponseEndFrame, LLMFullResponseStartFrame,
                                       LLMTextFrame, StartFrame, TextFrame, TTSSpeakFrame,
                                       TTSAudioRawFrame)
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

    speech_types = (LLMFullResponseStartFrame, LLMTextFrame, TextFrame, TTSSpeakFrame)
    if wait_s is None:
        wait_s = fallback_wait_ms() / 1000

    class _FailoverVoice(FrameProcessor):
        def __init__(self):
            super().__init__()
            self._services = list(services)
            self._names = [str(name) for name in names]
            self._active = 0
            self._log = log
            self._wait_s = float(wait_s)
            self._pending = []  # content frames the serving provider has not sounded yet
            self._watch = None
            self._started = False
            for name, service in zip(self._names, self._services):
                service.link(_Out(self, name))
                service._prev = None  # nothing upstream of the router: its frames go via _Out

        @property
        def active_provider(self):
            return self._names[self._active]

        async def setup(self, setup):
            """Sets the router up, then every voice service in the chain alongside it (Pipecat
            holds each service's StartFrame until its own setup has finished)."""
            await super().setup(setup)
            self._setup_finished()

            async def setup_one(service):
                try:
                    await service.setup(setup)
                finally:
                    service._setup_finished()

            await asyncio.gather(*[self.create_task(setup_one(service))
                                   for service in self._services])

        async def cleanup(self):
            await super().cleanup()
            for service in self._services:
                try:
                    await service.cleanup()
                except Exception:  # a provider already gone must not block the teardown
                    pass

        def _serving(self):
            return self._services[self._active]

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            if isinstance(frame, StartFrame):
                self._started = True
                for service in self._services:  # every provider in the chain is warmed
                    await service.queue_frame(frame, direction)
                await self.push_frame(frame, direction)
                return
            if isinstance(frame, (EndFrame, CancelFrame)):
                self._stop_watch()
                for service in self._services:
                    await service.queue_frame(frame, direction)
                await self.push_frame(frame, direction)
                return
            if isinstance(frame, InterruptionFrame):
                self._pending.clear()
                self._stop_watch()
                await self._serving().queue_frame(frame, direction)
                return
            if direction == FrameDirection.DOWNSTREAM and isinstance(frame, speech_types):
                self._pending.append(frame)
                await self._serving().queue_frame(frame, direction)
                self._arm()
                return
            if (direction == FrameDirection.DOWNSTREAM
                    and isinstance(frame, LLMFullResponseEndFrame)):
                # the reply's end joins the text only while some of it is still unsounded
                # (after an interruption it is just passed on: nothing left to fall back to)
                if self._pending:
                    self._pending.append(frame)
                await self._serving().queue_frame(frame, direction)
                return
            await self._serving().queue_frame(frame, direction)

        async def from_service(self, name, frame, direction, callback=None):
            if not self._started or name != self._names[self._active]:
                return  # a provider no longer serving: its late frames are dropped
            if isinstance(frame, ErrorFrame):
                try:
                    reason = f"failed with {type(frame.error).__name__}"
                except AttributeError:
                    reason = "provider stopped"
                if await self._failover(reason):
                    return  # the error frame of a replaced provider is not passed on
            if isinstance(frame, TTSAudioRawFrame) and direction == FrameDirection.DOWNSTREAM:
                self._pending.clear()
                self._stop_watch()
            await self.push_frame(frame, direction)

        async def _failover(self, reason):
            nxt = self._active + 1
            if nxt >= len(self._services):
                if self._log is not None:
                    self._log.failed("voice", self._names[self._active], reason)
                return False
            self._stop_watch()
            frm, to = self._names[self._active], self._names[nxt]
            self._active = nxt
            if self._log is not None:
                self._log.fallback("voice", frm, to, reason)
            pending, self._pending = list(self._pending), []
            for frame in pending:  # what the old provider never sounded goes to the new one
                self._pending.append(frame)
                await self._serving().queue_frame(frame, FrameDirection.DOWNSTREAM)
            self._arm()
            return True

        def _arm(self):
            if not self._pending:
                return
            if self._watch is not None and not self._watch.done():
                return
            self._watch = self.create_task(self._wait_for_sound())

        def _stop_watch(self):
            watch, self._watch = self._watch, None
            if watch is not None and not watch.done():
                watch.cancel()

        async def _wait_for_sound(self):
            try:
                await asyncio.sleep(self._wait_s)
            except asyncio.CancelledError:
                return
            self._watch = None
            if self._pending:
                await self._failover(f"no sound in {int(self._wait_s * 1000)} ms")

    return _FailoverVoice()
