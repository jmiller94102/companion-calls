"""The voice loop: her audio in, the companion's voice out (Pipecat).

    result = await respond(microphone, speaker)

microphone: async iterator of 20 ms chunks, 16 kHz mono 16-bit PCM, at the speed she speaks.
speaker: async callable (pcm, sample_rate), called as soon as companion audio is ready to play.

Deepgram hears her, Silero and Pipecat's smart turn model decide when she has finished, the brain
(Groq through LiteLLM) writes the reply and Kokoro, on this Mac, speaks it.

To answer quickly without cutting her off, the reply is drafted at every short pause and held.
It is spoken only once her turn has ended; if she went on, a new draft replaces it.

If the brain cannot answer a finished turn, she hears FALLBACK and respond() then raises
BrainFailed, so that a failure is never counted as a reply. A caller on a live call catches it
and carries on."""
import asyncio
import collections
import dataclasses
import logging
import math
import os
import sys
import time
import uuid

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download at import
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")  # or litellm reads .env at import

import litellm
from loguru import logger
from pipecat.adapters.llm.services.open_ai_adapter import OpenAILLMAdapter
from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (DataFrame, EndFrame, InputAudioRawFrame,
                                   InterimTranscriptionFrame, InterruptionFrame,
                                   LLMContextFrame, LLMFullResponseEndFrame,
                                   LLMFullResponseStartFrame, LLMTextFrame, SystemFrame,
                                   TranscriptionFrame, TTSAudioRawFrame, TTSTextFrame,
                                   UserStoppedSpeakingFrame, VADUserStartedSpeakingFrame,
                                   VADUserStoppedSpeakingFrame)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (LLMContextAggregatorPair,
                                                                   LLMUserAggregatorParams)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.kokoro.tts import KokoroTTSService
from pipecat.turns.user_stop import TurnAnalyzerUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.utils.string import TextPartForConcatenation, concatenate_aggregated_text
from pipecat.workers.runner import WorkerRunner

from db import contract
from voice import brief as brief_mod
from voice import companion as companion_config
from voice import deepgram
from voice import director as director_mod
from voice import guardrails
from voice import providers
from voice import slots
from voice import style as style_mod
from voice import tags as tags_mod
from voice import traffic as traffic_mod
from voice import variety as variety_mod

BRAIN_MODEL = "groq/openai/gpt-oss-20b"
BRAIN_URL = "https://api.groq.com/openai/v1"  # fixed: a setting must not send the key elsewhere
# BRAIN_PROVIDER=fireworks (in .env or a run's environment) moves the reply model to Fireworks.
# Groq stays the default; the model names and reasoning effort come from settings so the model
# can be switched without a code edit (JM 2026-12-17, staged plan "Settings and plug-in slots"):
#   GROQ_BRAIN_MODEL        default "groq/openai/gpt-oss-20b" (BRAIN_MODEL below)
#   GROQ_REASONING_EFFORT   default "low"
#   FIREWORKS_BRAIN_MODEL   e.g. "openai/auto" (the Nexus router, routes to DeepSeek V4.1 Flash)
#   FIREWORKS_REASONING_EFFORT  default "low" (the A4 recording used "none" on the router)
# Unset, the defaults below are today's behavior. The Pace below is Groq's free limits only.
FIREWORKS_MODEL = "fireworks_ai/accounts/fireworks/models/gpt-oss-20b"
FIREWORKS_URL = "https://api.fireworks.ai/inference/v1"  # fixed, like BRAIN_URL
FIREWORKS_KEY_NAME = "FIREWORKS_API_KEY"
GROQ_KEY_NAME = "GROQ_API_KEY"
# The key name each brain provider reads (names only, never values): the traffic dial's brain
# fallback chain and a dial pick use these; the primary keeps the key name respond() was given.
BRAIN_KEY_NAMES = {"groq": GROQ_KEY_NAME, "fireworks": FIREWORKS_KEY_NAME}


def _setting(name, default):
    """A non-secret setting from the environment, or the default when unset or blank."""
    return os.environ.get(name, "").strip() or default


def _setting_seconds(name, default):
    """A positive number of seconds from a setting, or the default when unset or blank.
    A bad value is refused naming the setting only, never echoing what was written."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number of seconds") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive number of seconds")
    return value
# The voice and prompt come from voice/companion.yaml (docs/architecture-future.md F2).
_COMPANION = companion_config.load()
VOICE = _COMPANION["voice"]
PROMPT = _COMPANION["prompt"]
SAMPLE_RATE = 16000
PAUSE_S = 0.7  # silence before the turn model is asked whether she has finished.
# JM 2026-12-19: at 0.3 a 0.5 s pause (normal thinking time) asked the turn model, which
# after ~30 s of speaking called a pause "complete" and the companion cut in; 0.7 lets a
# short pause pass without asking. PAUSE_S in the environment overrides it.
LONGEST_PAUSE_S = 0.9  # silence that ends her turn whatever the model says


def pause_seconds():
    """How long a silence must last before the turn model is asked (PAUSE_S setting)."""
    return _setting_seconds("PAUSE_S", PAUSE_S)
TURN_MODEL_SURE_P = 0.5  # how sure (0 to 1) the turn model must be that she has finished
# before its "complete" ends her turn. 0.5 is Pipecat's own threshold. A 2 s pause mid-sentence
# is called "complete" less surely than her real ending: on the pause clip 0.28-0.63 at
# PAUSE_S=0.85, against 0.86-0.99 at the end of her sentence. TURN_MODEL_SURE_P in the
# environment overrides it; LONGEST_PAUSE_S still ends her turn whatever the model says.


def turn_model_sure_p():
    """How sure the turn model must be to end her turn (TURN_MODEL_SURE_P setting, 0 to 1).
    A bad value is refused naming the setting only, never echoing what was written."""
    raw = os.environ.get("TURN_MODEL_SURE_P", "").strip()
    if not raw:
        return TURN_MODEL_SURE_P
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("TURN_MODEL_SURE_P must be a probability above 0 and at most 1") from None
    if not math.isfinite(value) or value <= 0 or value > 1:
        raise ValueError("TURN_MODEL_SURE_P must be a probability above 0 and at most 1")
    return value


def sure_turn(analyzer, sure_p):
    """Make the turn analyzer end her turn only when the model is at least `sure_p` sure.

    Pipecat's LocalSmartTurnAnalyzerV3 calls the turn complete when its probability is above
    0.5. Only that verdict is gated: the analyzer still buffers her speech and ends her turn
    after LONGEST_PAUSE_S of silence whatever the model says. At 0.5 or less, or for a stand-in
    analyzer without the model, the analyzer is returned untouched."""
    predict = getattr(analyzer, "_predict_endpoint", None)
    if sure_p <= 0.5 or predict is None:
        return analyzer

    def sure_predict(audio_array):
        result = predict(audio_array)
        result["prediction"] = 1 if result["probability"] >= sure_p else 0
        return result

    analyzer._predict_endpoint = sure_predict
    return analyzer
ANSWERED_S = 1.5  # quiet after a finished reply before respond() returns
# Groq's free tier allows 10 brain requests in any 60 s, and one turn can take several.
MOST_PER_MINUTE = 9  # never more are sent in WINDOW_S: every try and dropped draft counts
WINDOW_S = 61  # a second to spare, as Groq counts a request when it arrives
TURN_REQUESTS = 5  # one turn's share, the answer and 4 drafts: kept free before she is heard
DRAFT_AFTER_S = 0.15  # a draft that more words replace this soon is never sent
REQUESTS_PER_MINUTE = 7  # the steady pace, so that turns do not bunch up and then stall
LONGEST_WAIT_S = 24  # before listening
BRAIN_DEADLINE_S = 8  # the longest a finished turn waits for the brain, a second try included
FALLBACK = "Sorry about that. I had a little trouble just then. Could you say it again?"


class PipelineError(RuntimeError):
    """A service failed. The message never holds a key."""


@dataclasses.dataclass
class Reply:
    heard: str  # what speech-to-text made of her audio
    said: str  # the companion's reply


class BrainFailed(PipelineError):
    """The brain did not answer her. `reply` holds what she heard instead."""

    def __init__(self, why, reply):
        super().__init__(why)
        self.reply = reply


def _scrubbed(text, *also):
    """`also` names more keys to hide, beyond those called *_API_KEY."""
    for name, value in os.environ.items():
        if (name.endswith("_API_KEY") or name in also) and value.strip():
            text = text.replace(value.strip(), "***")
    return text


def _quiet_logs():
    """Libraries put exceptions in their logs, and an exception can hold a key."""
    logger.remove()
    logger.add(lambda message: sys.stderr.write(_scrubbed(str(message))), level="WARNING",
               diagnose=False, backtrace=False)
    litellm.suppress_debug_info = True
    for name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy"):
        logging.getLogger(name).disabled = True


@dataclasses.dataclass
class Paused(DataFrame):
    """She has paused: `text` is what she has said so far in this turn."""

    text: str


@dataclasses.dataclass
class Drafted(DataFrame):
    """The frames that follow are reply number `number`."""

    number: int


@dataclasses.dataclass
class Confirmed(SystemFrame):
    """Her turn has ended: reply number `number` answers it and may be spoken."""

    number: int


@dataclasses.dataclass
class TurnEnded(SystemFrame):
    """Her turn has ended and the brain is writing the reply (a thinking sound may cover the gap)."""

    pass


THINK_DELAY_S = 0.6  # how long the reply may take before a soft thinking sound covers the gap
BARGE_WAIT_S = 1.2  # how long after a noise blip real words still count as a barge-in
CLIP_EVERY_S = 35.0  # at most one spoken thinking sound ("Hmm." / "Let me think.") in this many seconds: sparingly


PAUSE_MS = 250  # a gap between two of her words over this counts as a pause (CONTRACT.md)
LONG_PAUSE_MS = 2000  # over this counts as a long pause
FILLERS = ("um", "uh")
DIRECTOR_MODEL = "plain-rules-v1"  # the director is plain code, no model (voice/director.py)


class CallLog:
    """What one live call said and did, in contract shape, for voice/session.py to save.

    turns: turns-table rows (without call_id) in order, her turns and the companion's. Her turn
    carries the words Deepgram heard (with their times), confidence, filler and pause counts,
    and reply_delay_ms: the companion's end to her first word (CONTRACT.md, as replay_call.py
    computes it; None on her first turn); the companion's carries when its audio began and
    ended and whether she spoke over it.
    moves: director_moves rows (without call_id), one per companion reply that had a move.
    on_turn(row) and on_move(row) are called as each one is finished, when given.
    on_update(row) is called when a saved turn changes after it was written (interrupted).
    Times are whole milliseconds from the call's start."""

    def __init__(self, on_turn=None, on_move=None, start=None, first_turn=1, on_update=None,
                 traffic=None):
        self.start = time.monotonic() if start is None else start
        self.turns = []
        self.moves = []
        self.traffic = traffic  # the call's traffic.CallPlan (who served what), or None
        self.on_turn = on_turn
        self.on_move = on_move
        self.on_update = on_update  # callable(row) when a saved turn is marked interrupted
        self._next_turn = first_turn  # a call resumed after a reconnect continues its numbering
        self._her_started = None  # monotonic time her current turn began
        self._her_words = []  # Deepgram words heard since then
        self._comp = None  # the companion reply being spoken
        self._last_comp = None  # (row, monotonic time its voice stops playing)

    def _turn_no(self) -> int:
        number, self._next_turn = self._next_turn, self._next_turn + 1
        return number

    def ms(self, when=None) -> int:
        return max(0, round(((time.monotonic() if when is None else when) - self.start) * 1000))

    # ----- her side -----
    def her_started(self, when=None):
        """Her voice was heard: a turn is under way."""
        if self._her_started is None:
            self._her_started = time.monotonic() if when is None else when

    def add_words(self, words):
        """Words from one Deepgram result, in the turns.words shape, while her turn is open."""
        self._her_words.extend(words)

    def her_turn(self, text: str, when=None):
        """Her finished turn with the clean text of the whole turn."""
        ended = time.monotonic() if when is None else when
        started = self._her_started if self._her_started is not None else ended
        words, self._her_words, self._her_started = self._her_words, [], None
        gaps = [b["start_ms"] - a["end_ms"] for a, b in zip(words, words[1:])]
        started_ms = self.ms(started)
        ended_ms = self.ms(ended)
        if words:  # Deepgram's word times are from the start of the stream: the call's start
            started_ms = min(started_ms, max(0, words[0]["start_ms"]))
            ended_ms = max(ended_ms, words[-1]["end_ms"])
        previous = self.turns[-1] if self.turns else None
        # CONTRACT.md: reply_delay_ms is the companion's end to her first word (her reply delay),
        # the same number replay_call.py and scoring/metrics.py compute from saved turns.
        delay = None
        if words and previous is not None \
                and previous["speaker"] == str(contract.Speaker.COMPANION):
            delay = max(0, words[0]["start_ms"] - previous["ended_ms"])
        row = {
            "turn_no": self._turn_no(),
            "speaker": str(contract.Speaker.RESIDENT),
            "text": text,
            "started_ms": started_ms,
            "ended_ms": max(ended_ms, started_ms),
            "words": words or None,
            "asr_confidence": (sum(w["conf"] for w in words) / len(words)) if words else None,
            "filler_count": sum(1 for w in words if w["filler"]) if words else None,
            "pause_count": sum(g > PAUSE_MS for g in gaps) if words else None,
            "long_pause_count": sum(g > LONG_PAUSE_MS for g in gaps) if words else None,
            "reply_delay_ms": delay,
            "interrupted": False,
            "private": False,
        }
        self.turns.append(row)
        if callable(self.on_turn):
            self.on_turn(row)
        return row

    # ----- the companion's side -----
    def reply_text(self, text: str):
        """The companion's confirmed reply, in clean words (no [pause] markers)."""
        comp = self._comp
        if comp is None:
            comp = self._comp = {"text": "", "started": None, "audio_ms": 0.0, "interrupted": False}
        comp["text"] = style_mod.clean(text)

    def reply_end(self):
        """The companion's reply is over: its last audio has gone to the speaker."""
        self._finish_comp()

    def audio(self, nbytes: int, sample_rate: int, when=None):
        """A chunk of the companion's voice (16-bit mono PCM) is on its way to the speaker."""
        now = time.monotonic() if when is None else when
        comp = self._comp
        if comp is None:
            comp = self._comp = {"text": "", "started": None, "audio_ms": 0.0, "interrupted": False}
        if comp["started"] is None:
            comp["started"] = now
        comp["audio_ms"] += nbytes / (2 * sample_rate) * 1000

    def her_speaking(self, when=None):
        """She started speaking: if the companion's voice is still playing, it is talked over."""
        now = time.monotonic() if when is None else when
        comp = self._comp
        if comp is not None and comp["started"] is not None:
            if now < comp["started"] + comp["audio_ms"] / 1000:
                comp["interrupted"] = True
            return
        last = self._last_comp  # the reply is complete, but its voice may still be playing
        if last is not None:
            row, playback_end = last
            if now < playback_end:
                row["interrupted"] = True
                if callable(self.on_update):
                    self.on_update(row)
            self._last_comp = None

    def _finish_comp(self):
        comp, self._comp = self._comp, None
        if comp is None or comp["started"] is None:
            return None
        started = self.ms(comp["started"])
        row = {
            "turn_no": self._turn_no(),
            "speaker": str(contract.Speaker.COMPANION),
            "text": comp["text"],
            "started_ms": started,
            "ended_ms": started + round(comp["audio_ms"]),
            "interrupted": comp["interrupted"],
            "private": False,
        }
        self.turns.append(row)
        if comp["started"] is not None:
            self._last_comp = (row, comp["started"] + comp["audio_ms"] / 1000)
        if callable(self.on_turn):
            self.on_turn(row)
        return row

    def close(self, moves=()):
        """The call is over: finish the companion's last turn and note the director's moves."""
        self._finish_comp()
        replies = [t for t in self.turns if t["speaker"] == str(contract.Speaker.COMPANION)]
        for move, turn in zip(moves or (), replies):
            if move is None:  # a guardrail script: no move
                continue
            row = {"turn_no": turn["turn_no"], "move": str(move.move), "reason": move.reason,
                   "mission_goal_id": (uuid.UUID(str(move.mission_goal_id))
                                       if move.mission_goal_id else None),
                   "model": DIRECTOR_MODEL, "latency_ms": move.latency_ms}
            self.moves.append(row)
            if callable(self.on_move):
                self.on_move(row)


class Pace:
    """Counts this process's brain requests and says when more may be sent."""

    def __init__(self):
        self._leaves = collections.deque()  # when each recent request leaves the window
        self._paid_until = 0.0  # for the steady pace
        self._closed_until = 0.0  # the brain said to leave it alone until then

    def spend(self):
        now = time.monotonic()
        self._leaves.append(now + WINDOW_S)
        self._paid_until = max(self._paid_until, now) + 60 / REQUESTS_PER_MINUTE

    def hold(self, seconds):
        self._closed_until = max(self._closed_until, time.monotonic() + seconds)

    def free_in(self, wanted):
        """Seconds until `wanted` more requests may be sent; 0 if they may be now."""
        now = time.monotonic()
        while self._leaves and self._leaves[0] <= now:
            self._leaves.popleft()
        over = len(self._leaves) + wanted - MOST_PER_MINUTE
        return max(self._leaves[over - 1] - now if over > 0 else 0, self._closed_until - now, 0)

    async def take(self):
        """Waits until one request may be sent, and counts it."""
        while seconds := self.free_in(1):
            await asyncio.sleep(seconds)
        self.spend()

    async def wait(self):
        """Before listening: makes room for a whole turn, so none of it waits after her words."""
        seconds = max(self._paid_until - time.monotonic(), self.free_in(TURN_REQUESTS))
        await asyncio.sleep(min(seconds, LONGEST_WAIT_S))


_pace = Pace()
_warmed = False


async def _warm_up():
    """The first words a process speaks come over half a second late. Says some to nobody."""
    global _warmed
    if not _warmed:
        await providers.warm_up(KokoroTTSService, VOICE)
        _warmed = True


def _retry_after(error):
    """Seconds the brain asks to be left alone; 1 if it does not say."""
    try:
        return float((getattr(error, "litellm_response_headers", None) or {})["retry-after"])
    except (KeyError, ValueError):
        return 1.0


class Brain(FrameProcessor):
    """Drafts a reply at each pause and confirms it when the turn ends. Takes the key's name.

    When her words are crisis, abuse or scam talk, the live check in voice/guardrails.py fires:
    the fixed script is pushed instead of asking the brain (never improvising), and `on_flag`
    is awaited with (finding, turn_no, quote, script) so the caller can save the alert."""

    def __init__(self, context, key_name="GROQ_API_KEY", on_flag=None, companion_context=None,
                 log=None, traffic=None):
        super().__init__()
        self._context = context
        self._key_name = key_name
        self._traffic = traffic  # the call's traffic.CallPlan: brain chain and tags switch
        self._on_flag = on_flag
        self._companion_context = companion_context  # load_context dict, or None (no brief)
        self._log = log  # CallLog for a saved call, or None
        self._moves = []  # DirectorMove of each finished reply, in order (for the brief)
        self._pending_move = None  # the move of the reply being written
        self._drafted = None  # the words the current draft answers
        self._number = 0  # of the current draft
        self._draft = None  # the task writing it
        self._drafts = 0  # sent before her turn ended, in this call
        self._over = asyncio.Event()  # her turn ended on the current draft: send it now
        self._turn = ""  # the words of the last turn handed over as finished
        self._ended = None  # the number of the draft that answers a finished turn
        self._turns = 0  # handed over as finished: after the first, late words may still follow
        self._her_turns = 0  # her turns handed over as finished: her turn_no is 2*n - 1
        self.failure = None  # why a finished turn got FALLBACK instead of a reply

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, Paused):
            if guardrails.detect(frame.text) is not None:
                await self._drop()  # dangerous words are never sent to the brain as a draft
            # A pause can be reported after the turn it belongs to was handed over: not news.
            elif frame.text != self._drafted and not self._turn.startswith(frame.text):
                await self._start(frame.text, [*self._context.get_messages(),
                                               {"role": "user", "content": frame.text}])
        elif isinstance(frame, LLMContextFrame):
            messages = frame.context.get_messages()
            text = messages[-1]["content"]
            self._turn = text
            self._turns += 1
            self._her_turns += 1
            if self._log is not None:
                self._log.her_turn(text)
            finding = guardrails.detect(text)
            drafted, self._drafted = self._drafted, None
            if finding is not None:
                await self._drop()
                self._number += 1
                self._ended = self._number
                await self.push_frame(Confirmed(self._number))
                await self._say_script(self._number, finding)
            elif drafted == text:
                self._ended = self._number
                self._over.set()
                await self.push_frame(Confirmed(self._number))
            else:
                await self._start(text, messages, turn_over=True)
                self._drafted = None
            await self.push_frame(TurnEnded())  # the reply is being written: a soft sound may cover it
        else:
            # She is speaking again, so what is being written answers only part of her turn.
            if isinstance(frame, (InterruptionFrame, VADUserStartedSpeakingFrame)):
                self._turn = ""
                if self._log is not None and isinstance(frame, VADUserStartedSpeakingFrame):
                    self._log.her_started()
                await self._drop()
            await self.push_frame(frame, direction)

    async def _say_script(self, number, finding):
        """Speaks the fixed script instead of a drafted reply, then reports the live flag."""
        await self.push_frame(Drafted(number))
        await self.push_frame(LLMFullResponseStartFrame())
        await self.push_frame(LLMTextFrame(finding.script))
        await self.push_frame(LLMFullResponseEndFrame())
        if self._companion_context is not None:
            # A guardrail reply is an assistant message with no director move: keep the
            # move list aligned with the assistant turns (None = no move for this turn).
            self._moves.append(None)
            self._pending_move = None
        if self._on_flag is not None:
            try:
                await self._on_flag(finding, 2 * self._her_turns - 1, finding.quote, finding.script)
            except Exception as e:  # she has heard the script: a save error must not replace it
                logger.warning(f"live flag not saved: {_scrubbed(f'{type(e).__name__}: {e}')}")

    async def _drop(self):
        self._drafted = None
        if self._draft:
            await self.cancel_task(self._draft)
            self._draft = None

    async def _start(self, heard, messages, turn_over=False):
        await self._drop()
        self._drafted = heard
        self._number += 1
        self._over = asyncio.Event()
        if turn_over:
            self._ended = self._number
            await self.push_frame(Confirmed(self._number))
        self._draft = self.create_task(self._reply(self._number, messages))

    async def _reply(self, number, messages):
        """Pushes a reply only once it is whole, so a dropped draft leaves nothing behind."""
        # The first answer goes at once. A later one may be replaced in a moment, like a draft.
        if number != self._ended or self._turns > 1:
            try:
                await asyncio.wait_for(self._over.wait(), DRAFT_AFTER_S)
            except TimeoutError:
                pass
        if number != self._ended:
            # A draft only saves time: none is sent that would leave no room for the answer.
            if self._drafts >= TURN_REQUESTS - 1 or _pace.free_in(2):
                self._drafted = None  # the finished turn asks
                return
            self._drafts += 1
        her_turn_is_over = number == self._ended
        asked_at = time.monotonic()
        text, why = await self._ask(messages, tries=2 if her_turn_is_over else 1)
        if text is None and not her_turn_is_over and number == self._ended:
            text, why = await self._ask(messages, tries=2)  # her turn ended during the draft
        if her_turn_is_over:
            logger.warning(f"timing: brain {int((time.monotonic() - asked_at) * 1000)} ms")
        if text is None:
            logger.warning(f"brain failed: {why}")
            if number != self._ended:
                self._drafted = None  # the finished turn asks again
                return
            self.failure, text = f"brain: {why}", FALLBACK
        await self.push_frame(Drafted(number))
        await self.push_frame(LLMFullResponseStartFrame())
        await self.push_frame(LLMTextFrame(text))
        await self.push_frame(LLMFullResponseEndFrame())
        if number == self._ended and self._companion_context is not None \
                and self._pending_move is not None:
            self._moves.append(self._pending_move)
            self._pending_move = None

    async def _ask(self, messages, tries):
        """(reply, None), or (None, why there is none). A second try only if it can help."""
        why = "no reply in time"
        try:
            async with asyncio.timeout(BRAIN_DEADLINE_S) as deadline:
                for left in reversed(range(tries)):
                    held = _pace.free_in(1)
                    if held:  # the per-minute limit is waited out: it is not a slow brain
                        logger.warning(f"waiting {held:.1f} s for the brain's per-minute limit")
                        deadline.reschedule(deadline.when() + held)
                    try:
                        text = (await self._write(messages)).strip()
                        if text:
                            return text, None
                        why, wait = "empty reply", 0.0
                    except Exception as e:
                        why, wait = f"{type(e).__name__}: {e}", _retry_after(e)
                        if getattr(e, "status_code", None) == 429 and wait <= WINDOW_S:
                            _pace.hold(wait)  # per minute, not per day: waited out, not failed
                            wait = 0.0
                    if not left or wait >= BRAIN_DEADLINE_S:
                        break
                    await asyncio.sleep(wait)
        except TimeoutError:
            pass
        return None, _scrubbed(why, self._key_name)

    def _as_turns(self, messages):
        """The conversation as contract-shaped turns for the director: each companion turn
        carries the move the director chose for it (at most one steer per call, no goal
        raised twice)."""
        turns, mine = [], 0
        for message in messages:
            if message.get("role") == "user":
                turns.append({"turn_no": len(turns) + 1,
                              "speaker": str(contract.Speaker.RESIDENT),
                              "text": str(message.get("content", ""))})
            elif message.get("role") == "assistant":
                turn = {"turn_no": len(turns) + 1,
                        "speaker": str(contract.Speaker.COMPANION),
                        "text": str(message.get("content", ""))}
                move = self._moves[mine] if mine < len(self._moves) else None
                if move is not None:
                    turn["move"] = str(move.move)
                    if move.mission_goal_id is not None:
                        turn["mission_goal_id"] = str(move.mission_goal_id)
                mine += 1
                turns.append(turn)
        return turns

    async def _write(self, messages):
        system = PROMPT
        line = style_mod.style_line()  # SPEAKING_STYLE=natural adds one short line; off = ""
        if line:
            system = PROMPT + "\n\n" + line
            if line == style_mod.GENTLE and variety_mod.enabled():
                # gentle only (JM 2026-12-21): one plain-code variety line per reply, so the
                # brain knows how its own recent replies began and whether the last one asked
                extra = variety_mod.nudge(messages)
                if extra:
                    system = system + "\n\n" + extra
        plan = self._traffic
        if plan is not None:
            # the call's own tags switch and voice (traffic dial): no prompt block when off
            tag_block = tags_mod.prompt_block(
                table=tags_mod.active_table(plan.providers["voice"]),
                enabled=plan.switches["tags"])
        else:  # "" unless TTS_TAGS_ENABLED is on and the voice has sounds
            tag_block = tags_mod.prompt_block()
        if tag_block:
            system = system + "\n\n" + tag_block
        if self._companion_context is not None:
            # The good-sample brain: her memory and at most one gentle intention, chosen by
            # plain code (voice/director.py, voice/missions.py, voice/brief.py). Without a
            # companion_context (unit tests, A3's request check) the request is PROMPT alone.
            turns = self._as_turns(messages)
            picked_at = time.monotonic()
            move = director_mod.pick_move(self._companion_context, turns)
            if move is not None and move.latency_ms is None:
                move = move.model_copy(update={"latency_ms": round((time.monotonic() - picked_at) * 1000)})
            self._pending_move = move
            system = (system + "\n\n" + brief_mod.brief(self._companion_context, turns, move.move)
                      + "\n\n" + brief_mod.REPLY_IN_HER_LANGUAGE)
        asked = await OpenAILLMAdapter().get_llm_invocation_params(
            LLMContext(messages), system_instruction=system, convert_developer_to_user=False)
        if plan is None:  # no traffic plan (unit tests, the recorded replay): today's path
            if self._key_name != FIREWORKS_KEY_NAME:
                await _pace.take()  # Groq's free limits only
            slot = slots.brain("fireworks" if self._key_name == FIREWORKS_KEY_NAME else "groq")
            return await slot.complete(asked["messages"], key_name=self._key_name)
        return await self._complete_with(asked["messages"], plan)

    def _brain_key(self, provider, plan):
        """The key name for `provider` on this call: the key name respond() was given when it
        belongs to that provider (keeps test key names working), else the provider's own."""
        implied = "fireworks" if self._key_name == FIREWORKS_KEY_NAME else "groq"
        return self._key_name if provider == implied else BRAIN_KEY_NAMES[provider]

    async def _complete_with(self, messages, plan):
        """The brain chain (traffic dial): the call's brain provider first, then each fallback
        in order. A provider that fails or is too slow moves to the next within the same
        reply deadline; every move is logged in the provider log. Numbers and choices are
        plain code: no model picks a provider."""
        chain = plan.chain("brain")
        for i, provider in enumerate(chain):
            key_name = self._brain_key(provider, plan)
            if provider == "groq":
                await _pace.take()  # Groq's free limits only
            try:
                text = await slots.brain(provider).complete(messages, key_name=key_name)
            except Exception as error:
                if i == len(chain) - 1:
                    raise
                nxt = chain[i + 1]
                logger.warning(f"brain provider {provider} failed; falling back to {nxt} "
                               f"({type(error).__name__})")
                plan.log.fallback("brain", provider, nxt, type(error).__name__)
                continue
            plan.log.served("brain", provider)
            return text
        raise AssertionError("unreachable: the chain always has a provider")


class Gate(FrameProcessor):
    """Holds a drafted reply until her turn has ended. Only the confirmed one is ever let out."""

    def __init__(self):
        super().__init__()
        self._held = []
        self._held_number = None  # the draft whose frames are arriving
        self._confirmed = None  # the draft that may be spoken

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, Confirmed):
            self._confirmed = frame.number
            await self._release()
            return
        if isinstance(frame, (InterruptionFrame, VADUserStartedSpeakingFrame)):
            self._confirmed = None
        if isinstance(frame, InterruptionFrame):
            self._held, self._held_number = [], None
        if isinstance(frame, (SystemFrame, EndFrame)) or direction != FrameDirection.DOWNSTREAM:
            await self.push_frame(frame, direction)
        elif isinstance(frame, Drafted):
            self._held, self._held_number = [frame], frame.number
            await self._release()
        elif self._held_number is None or self._held_number == self._confirmed:
            await self.push_frame(frame)
        else:
            self._held.append(frame)

    async def _release(self):
        if self._held_number is not None and self._held_number == self._confirmed:
            held, self._held = self._held, []
            for earlier in held:
                await self.push_frame(earlier)


class Deepgram(DeepgramSTTService):
    """Asks for filler words, which Deepgram drops unless told: the SDK has no argument for it.

    filler_words is a per-connection setting: providers.make_stt passes DEEPGRAM_FILLER_WORDS
    read at call start (today's default: "true"), or a per-call value, so two calls at once
    each get their own connection value. Without one, the setting is read when built."""

    def __init__(self, *, filler_words=None, **kwargs):
        super().__init__(**kwargs)
        self._filler_words = (deepgram.filler_words() if filler_words is None
                              else deepgram.flag_value("filler_words", filler_words))

    def _build_connect_kwargs(self):
        return {**super()._build_connect_kwargs(),
                "request_options": {"additional_query_parameters": {
                    "filler_words": self._filler_words}}}


def _words_from_result(result):
    """The words of one Deepgram result in the turns.words shape (empty if it has none).
    The live service hands over its SDK message object; a saved reply is a plain dict."""
    if result is None:
        return []
    try:
        if isinstance(result, dict):
            items = result["channel"]["alternatives"][0]["words"] or []
        else:
            items = result.channel.alternatives[0].words or []
    except (KeyError, IndexError, TypeError, AttributeError):
        return []
    words = []
    for item in items:
        try:
            if isinstance(item, dict):
                raw = str(item.get("word", ""))
                written = str(item.get("punctuated_word") or raw)
                start, end = float(item["start"]), float(item["end"])
                conf = float(item.get("confidence", 0.0) or 0.0)
            else:
                raw = str(getattr(item, "word", "") or "")
                written = str(getattr(item, "punctuated_word", None) or raw)
                start, end = float(item.start), float(item.end)
                conf = float(getattr(item, "confidence", 0.0) or 0.0)
            words.append({
                "word": written.strip('.,!?;:"'),
                "start_ms": round(start * 1000),
                "end_ms": round(end * 1000),
                "conf": conf,
                "filler": raw.lower() in FILLERS,
            })
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return words


class Ears(FrameProcessor):
    """Keeps what speech-to-text heard and reports each pause in her turn."""

    def __init__(self, log=None):
        super().__init__()
        self.heard = []
        self._turn = []  # transcripts since her turn began
        self._paused = False
        self._log = log  # CallLog for a saved call, or None

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame):
            self.heard.append(frame.text)
            self._turn.append(frame.text)
            if self._log is not None:
                self._log.add_words(_words_from_result(getattr(frame, "result", None)))
        elif isinstance(frame, VADUserStartedSpeakingFrame):
            self._paused = False
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._paused = True
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._turn, self._paused = [], False
        await self.push_frame(frame, direction)
        if self._paused and self._turn and isinstance(
                frame, (TranscriptionFrame, VADUserStoppedSpeakingFrame)):
            await self.push_frame(Paused(concatenate_aggregated_text(
                [TextPartForConcatenation(t, includes_inter_part_spaces=False)
                 for t in self._turn])))


class Mouth(FrameProcessor):
    """Hands the companion's audio to the speaker and notes when a reply is over."""

    def __init__(self, speaker, on_interrupt=None):
        super().__init__()
        self._speaker = speaker
        self._on_interrupt = on_interrupt  # called when she speaks over the companion's voice
        self._barge_until = 0.0  # a barge-in is only real once speech-to-text hears words
        self._words = []
        self.said = ""
        self.answered = False
        self.she_speaks = False
        self.quiet_since = 0.0
        self._reply_at = None  # when the reply was ready for the voice (timing line)
        self._audio_logged = True
        self._speaking_until = 0.0  # when the audio handed to the speaker runs out

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        now = asyncio.get_running_loop().time
        if isinstance(frame, TTSAudioRawFrame):
            if not self._audio_logged and self._reply_at is not None:
                self._audio_logged = True
                logger.warning(
                    f"timing: first audio {int((now() - self._reply_at) * 1000)} ms after reply")
            await self._speaker(frame.audio, frame.sample_rate)
            self.quiet_since = now()
            seconds = len(frame.audio) / (2 * frame.sample_rate)
            self._speaking_until = max(now(), self._speaking_until) + seconds
        elif isinstance(frame, VADUserStartedSpeakingFrame):
            self.she_speaks, self.answered = True, False
            if now() < self._speaking_until:  # maybe a barge-in: wait for real words, not noise
                self._barge_until = now() + BARGE_WAIT_S
        elif isinstance(frame, (InterimTranscriptionFrame, TranscriptionFrame)):
            text = str(getattr(frame, "text", "") or "").strip()
            if text and now() < self._speaking_until and now() <= self._barge_until:
                # she is saying words over the companion's voice: stop the companion's audio
                self._speaking_until, self._barge_until = 0.0, 0.0
                if self._on_interrupt is not None:
                    self._on_interrupt()
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self.she_speaks, self.quiet_since, self._barge_until = False, now(), 0.0
        elif isinstance(frame, Drafted):
            self._words, self.answered = [], False
            self._reply_at, self._audio_logged = now(), False
        elif isinstance(frame, TTSTextFrame):
            # The transcript and the assistant context get clean text: no [pause] markers
            # (voice/style.py), whatever pause form the voice was sent (voice/providers.py).
            frame.text = style_mod.clean(frame.text)
            if frame.raw_text:
                frame.raw_text = style_mod.clean(frame.raw_text)
            self._words.append(frame.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            self.said, self.answered, self.quiet_since = " ".join(self._words), True, now()
        await self.push_frame(frame, direction)

    def done(self):
        return (self.answered and not self.she_speaks
                and asyncio.get_running_loop().time() - self.quiet_since >= ANSWERED_S)


class Recorder(FrameProcessor):
    """Notes the companion's confirmed reply and its voice into a CallLog (voice/session.py).

    Sits after Gate, so only a confirmed reply reaches it: the text the voice was sent (as
    TTSTextFrames, put back into clean words), the audio chunks, and when she speaks over it."""

    def __init__(self, log):
        super().__init__()
        self._log = log
        self._pieces = []  # the current reply's spoken text so far

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSTextFrame):
            self._pieces.append(frame.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            self._log.reply_text(" ".join(self._pieces))
            self._pieces = []
            self._log.reply_end()
        elif isinstance(frame, TTSAudioRawFrame):
            self._log.audio(len(frame.audio), frame.sample_rate)
        elif isinstance(frame, VADUserStartedSpeakingFrame):
            self._log.her_speaking()
        await self.push_frame(frame, direction)


class Thinker(FrameProcessor):
    """A spoken "Hmm." / "Let me think." / "Well," in the companion's voice when the reply is slow.

    Her turn ends (TurnEnded): if the reply has not started within THINK_DELAY_S, one
    pre-rendered clip is played into the call (a TTSAudioRawFrame stream, so the speaker and
    the call log treat it as the start of the companion's turn). The moment the real reply
    arrives, or she starts speaking, the clip stops. Clips rotate, so it is not the same sound
    every turn. With no clips it does nothing."""

    def __init__(self, clips):
        super().__init__()
        self._think_clips = list(clips or [])  # [(pcm bytes 16-bit mono, sample rate)]
        self._clip_i = 0
        self._think_timer = None
        self._think_playing = None
        self._think_stop = False
        self._last_clip_at = None

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TurnEnded):
            quiet = self._last_clip_at is None or time.monotonic() - self._last_clip_at >= CLIP_EVERY_S
            if (self._think_clips and quiet and self._think_timer is None
                    and self._think_playing is None):
                self._think_stop = False
                self._think_timer = asyncio.create_task(self._wait_and_play())
            return  # not passed on: the rest of the pipeline has no use for it
        if isinstance(frame, (Drafted, TTSTextFrame, TTSAudioRawFrame)):
            self._cancel_timer()
            if isinstance(frame, TTSAudioRawFrame):
                self._think_stop = True  # the real voice is here: stop any thinking clip
        elif isinstance(frame, (VADUserStartedSpeakingFrame, InterruptionFrame)):
            self._cancel_timer()
            self._think_stop = True
        await self.push_frame(frame, direction)

    def _cancel_timer(self):
        timer, self._think_timer = self._think_timer, None
        if timer is not None and not timer.done():
            timer.cancel()

    async def _wait_and_play(self):
        try:
            await asyncio.sleep(THINK_DELAY_S)
        except asyncio.CancelledError:
            return
        self._think_timer = None
        self._last_clip_at = time.monotonic()
        pcm, rate = self._think_clips[self._clip_i % len(self._think_clips)]
        self._clip_i += 1
        self._think_playing = asyncio.current_task()
        step = max(2, rate // 25) * 2  # 40 ms of 16-bit mono
        try:
            for start in range(0, len(pcm), step):
                if self._think_stop:
                    break
                await self.push_frame(TTSAudioRawFrame(
                    audio=pcm[start:start + step], sample_rate=rate, num_channels=1))
                await asyncio.sleep(0.005)
        except asyncio.CancelledError:
            pass
        finally:
            self._think_playing = None


def flag_writer(conn, call_id, resident_id):
    """An on_flag for Brain that saves each live flag in the database (voice/guardrails.py)."""
    async def on_flag(finding, turn_no, quote, companion_said):
        return guardrails.record_flag(conn, call_id, resident_id, turn_no, finding, quote,
                                      companion_said)
    return on_flag


def _build(speaker, stt_key_name, brain_key_name, on_flag=None, companion_context=None,
           log=None, clips=None, on_interrupt=None, traffic=None, resident_id=None):
    """The processors in order, and the three that remember what happened.
    `traffic` is the call's traffic.CallPlan or a test-override dict (voice/traffic.py);
    None builds the plan from the settings for `resident_id`. With every traffic setting
    unset the plan is today's provider per piece, no fallback, today's switch values."""
    plan = (traffic if isinstance(traffic, traffic_mod.CallPlan)
            else traffic_mod.plan_for(resident_id, overrides=traffic))

    def on_fallback(piece, frm, to, error):
        plan.log.fallback(piece, frm, to, type(error).__name__)

    stt = providers.make_stt(default_cls=Deepgram, settings_cls=DeepgramSTTService.Settings,
                             key_name=stt_key_name, sample_rate=SAMPLE_RATE,
                             filler_words="true" if plan.switches["filler_words"] else "false",
                             provider=plan.providers["listening"],
                             chain=plan.chains["listening"],
                             on_served=plan.log.served, on_fallback=on_fallback)
    longest = _setting_seconds("LONGEST_PAUSE_S", LONGEST_PAUSE_S)
    style_mod.style_line()  # refuse an unknown SPEAKING_STYLE at startup, not mid-call
    variety_mod.enabled()  # and an unknown BRAIN_VARIETY the same way
    turn = sure_turn(LocalSmartTurnAnalyzerV3(params=SmartTurnParams(stop_secs=longest)),
                     turn_model_sure_p())
    context = LLMContext()
    heard_by, spoken_by = LLMContextAggregatorPair(context, user_params=LLMUserAggregatorParams(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=pause_seconds())),
        user_turn_strategies=UserTurnStrategies(
            stop=[TurnAnalyzerUserTurnStopStrategy(turn_analyzer=turn)])))
    ears, mouth = Ears(log), Mouth(speaker, on_interrupt)
    voice = providers.make_tts(default_cls=KokoroTTSService, voice=VOICE,
                               provider=plan.providers["voice"], chain=plan.chains["voice"],
                               switches=plan.switches, log=plan.log,
                               wait_s=plan.wait_ms / 1000, on_served=plan.log.served,
                               on_fallback=on_fallback)
    brain = Brain(context, brain_key_name, on_flag, companion_context=companion_context, log=log,
                  traffic=plan)
    chain = [stt, ears, heard_by, brain, voice, Gate()]
    if clips:
        chain.append(Thinker(clips))
    if log is not None:
        chain.append(Recorder(log))
    chain += [mouth, spoken_by]
    pipeline = Pipeline(chain)
    return pipeline, ears, brain, mouth


async def respond(microphone, speaker, stt_key_name="DEEPGRAM_API_KEY",
                  brain_key_name="GROQ_API_KEY", on_flag=None, companion_context=None,
                  stop=None, log=None, opening=None, on_interrupt=None, resident_id=None,
                  traffic=None):
    """Listens until she has had her answer. Takes the keys' names, never their values.
    `on_flag` is awaited when the live guardrails fire, to save the alert and event.
    `companion_context` is a load_context dict: with it the brain sends the prompt plus her
    memory brief and at most one gentle intention (voice/brief.py); without it, the prompt alone.
    `stop` is an asyncio.Event for a multi-turn call (voice/testing/live_call.py): when given,
    the loop keeps listening until it is set instead of returning after her first answer.
    `log` is a CallLog: with it, each finished turn and the director's moves are recorded in
    contract shape (voice/session.py saves them).
    `opening` is a line the companion says first, before she has spoken (a phone call starts
    with the caller greeting); it is spoken as an assistant turn with no director move.
    `on_interrupt` is called (no arguments) when she starts speaking while the companion's
    voice is still playing, so the speaker can drop what it has queued.
    `resident_id` picks this resident's sticky traffic-dial assignment (voice/traffic.py);
    `traffic` is a traffic.CallPlan or a test-override dict such as {"voice": "inworld",
    "breaths": True}. With every TRAFFIC_* setting unset the plan is today's provider per
    piece, no fallback and today's switch values. The plan is attached to `log.traffic`."""
    _quiet_logs()
    if os.environ.get("BRAIN_PROVIDER") == "fireworks":
        brain_key_name = FIREWORKS_KEY_NAME
    await _warm_up()  # both before listening, so neither is a silence after her words
    await _pace.wait()
    clips = None
    if stop is not None:  # a live multi-turn call: soft thinking sounds for the slow gaps
        try:
            clips = await providers.thinking_clips()
        except Exception as error:
            logger.warning(f"thinking sounds off: {_scrubbed(f'{type(error).__name__}: {error}')}")
    pipeline, ears, brain, mouth = _build(speaker, stt_key_name, brain_key_name, on_flag,
                                          companion_context, log, clips, on_interrupt,
                                          traffic, resident_id)
    plan = brain._traffic
    if log is not None:
        log.traffic = plan  # the call's provider log, for the score line and the provider log
    worker = PipelineWorker(pipeline, enable_rtvi=False,
                            params=PipelineParams(audio_in_sample_rate=SAMPLE_RATE))
    started, errors = asyncio.Event(), []

    @worker.event_handler("on_pipeline_started")
    async def on_started(_worker, _frame):
        started.set()

    @worker.event_handler("on_pipeline_error")
    async def on_error(_worker, frame):
        errors.append(_scrubbed(str(frame.error)))

    async def feed():
        await started.wait()
        async for chunk in microphone:
            await worker.queue_frame(InputAudioRawFrame(audio=chunk, sample_rate=SAMPLE_RATE,
                                                        num_channels=1))

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    if log is not None:
        log.start = time.monotonic()  # the call's zero: listening starts now
    running, feeding = asyncio.create_task(runner.run()), asyncio.create_task(feed())

    async def greet():
        await started.wait()
        await asyncio.sleep(0.15)  # let the audio path settle before the first word
        await worker.queue_frame(LLMFullResponseStartFrame())
        await worker.queue_frame(LLMTextFrame(opening))
        await worker.queue_frame(LLMFullResponseEndFrame())

    greeting = asyncio.create_task(greet()) if opening else None
    if opening and brain._companion_context is not None:
        brain._moves.append(None)  # the opening line has no director move
    try:
        while not (errors or (mouth.done() if stop is None else stop.is_set())):
            if running.done() or feeding.done():
                raise PipelineError("the pipeline stopped before she was answered")
            await asyncio.sleep(0.05)
    finally:
        feeding.cancel()
        if greeting is not None:
            greeting.cancel()
        await worker.cancel()
        await asyncio.gather(running, feeding, return_exceptions=True)
        if log is not None:
            log.close(brain._moves)
    if errors:
        raise PipelineError(errors[0])
    reply = Reply(heard=" ".join(ears.heard), said=mouth.said)
    if brain.failure:
        raise BrainFailed(brain.failure, reply)
    return reply
