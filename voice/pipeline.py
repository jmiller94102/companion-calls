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

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download at import
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")  # or litellm reads .env at import

import litellm
from loguru import logger
from pipecat.adapters.llm.services.open_ai_adapter import OpenAILLMAdapter
from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (DataFrame, EndFrame, InputAudioRawFrame, InterruptionFrame,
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
from voice import director as director_mod
from voice import guardrails
from voice import providers
from voice import style as style_mod

BRAIN_MODEL = "groq/openai/gpt-oss-20b"
BRAIN_URL = "https://api.groq.com/openai/v1"  # fixed: a setting must not send the key elsewhere
# BRAIN_PROVIDER=fireworks (in .env or a run's environment) moves the reply model to Fireworks.
# Groq stays the default; the Fireworks model name and reasoning effort come from settings so
# the model can be switched back without a code edit (JM 2026-12-17):
#   FIREWORKS_BRAIN_MODEL   e.g. "openai/auto" (the Nexus router, routes to DeepSeek V4.1 Flash)
#   FIREWORKS_REASONING_EFFORT  default "low" (the A4 recording used "none" on the router)
# Unset, the defaults below are today's behavior. The Pace below is Groq's free limits only.
FIREWORKS_MODEL = "fireworks_ai/accounts/fireworks/models/gpt-oss-20b"
FIREWORKS_URL = "https://api.fireworks.ai/inference/v1"  # fixed, like BRAIN_URL
FIREWORKS_KEY_NAME = "FIREWORKS_API_KEY"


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
PAUSE_S = 0.3  # silence before the turn model is asked whether she has finished
LONGEST_PAUSE_S = 0.9  # silence that ends her turn whatever the model says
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

    def __init__(self, context, key_name="GROQ_API_KEY", on_flag=None, companion_context=None):
        super().__init__()
        self._context = context
        self._key_name = key_name
        self._on_flag = on_flag
        self._companion_context = companion_context  # load_context dict, or None (no brief)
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
        else:
            # She is speaking again, so what is being written answers only part of her turn.
            if isinstance(frame, (InterruptionFrame, VADUserStartedSpeakingFrame)):
                self._turn = ""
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
        text, why = await self._ask(messages, tries=2 if her_turn_is_over else 1)
        if text is None and not her_turn_is_over and number == self._ended:
            text, why = await self._ask(messages, tries=2)  # her turn ended during the draft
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
        if self._companion_context is not None:
            # The good-sample brain: her memory and at most one gentle intention, chosen by
            # plain code (voice/director.py, voice/missions.py, voice/brief.py). Without a
            # companion_context (unit tests, A3's request check) the request is PROMPT alone.
            turns = self._as_turns(messages)
            move = director_mod.pick_move(self._companion_context, turns)
            self._pending_move = move
            system = system + "\n\n" + brief_mod.brief(self._companion_context, turns, move.move)
        asked = await OpenAILLMAdapter().get_llm_invocation_params(
            LLMContext(messages), system_instruction=system, convert_developer_to_user=False)
        if self._key_name != FIREWORKS_KEY_NAME:
            await _pace.take()  # Groq's free limits only
        if self._key_name == FIREWORKS_KEY_NAME:
            model, url = _setting("FIREWORKS_BRAIN_MODEL", FIREWORKS_MODEL), FIREWORKS_URL
            effort = _setting("FIREWORKS_REASONING_EFFORT", "low")
        else:
            model, url, effort = BRAIN_MODEL, BRAIN_URL, "low"
        response = await litellm.acompletion(
            model=model, api_base=url, api_key=os.environ[self._key_name].strip(),
            messages=asked["messages"], reasoning_effort=effort,
            temperature=0.6, max_tokens=400,
            timeout=BRAIN_DEADLINE_S, max_retries=0)  # _ask decides what is tried again
        return response.choices[0].message.content or ""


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
    """Asks for filler words, which Deepgram drops unless told: the SDK has no argument for it."""

    def _build_connect_kwargs(self):
        return {**super()._build_connect_kwargs(),
                "request_options": {"additional_query_parameters": {"filler_words": "true"}}}


class Ears(FrameProcessor):
    """Keeps what speech-to-text heard and reports each pause in her turn."""

    def __init__(self):
        super().__init__()
        self.heard = []
        self._turn = []  # transcripts since her turn began
        self._paused = False

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame):
            self.heard.append(frame.text)
            self._turn.append(frame.text)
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

    def __init__(self, speaker):
        super().__init__()
        self._speaker = speaker
        self._words = []
        self.said = ""
        self.answered = False
        self.she_speaks = False
        self.quiet_since = 0.0

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        now = asyncio.get_running_loop().time
        if isinstance(frame, TTSAudioRawFrame):
            await self._speaker(frame.audio, frame.sample_rate)
            self.quiet_since = now()
        elif isinstance(frame, VADUserStartedSpeakingFrame):
            self.she_speaks, self.answered = True, False
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self.she_speaks, self.quiet_since = False, now()
        elif isinstance(frame, Drafted):
            self._words, self.answered = [], False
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


def flag_writer(conn, call_id, resident_id):
    """An on_flag for Brain that saves each live flag in the database (voice/guardrails.py)."""
    async def on_flag(finding, turn_no, quote, companion_said):
        return guardrails.record_flag(conn, call_id, resident_id, turn_no, finding, quote,
                                      companion_said)
    return on_flag


def _build(speaker, stt_key_name, brain_key_name, on_flag=None, companion_context=None):
    """The processors in order, and the three that remember what happened."""
    stt = providers.make_stt(default_cls=Deepgram, settings_cls=DeepgramSTTService.Settings,
                             key_name=stt_key_name, sample_rate=SAMPLE_RATE)
    longest = _setting_seconds("LONGEST_PAUSE_S", LONGEST_PAUSE_S)
    style_mod.style_line()  # refuse an unknown SPEAKING_STYLE at startup, not mid-call
    turn = LocalSmartTurnAnalyzerV3(params=SmartTurnParams(stop_secs=longest))
    context = LLMContext()
    heard_by, spoken_by = LLMContextAggregatorPair(context, user_params=LLMUserAggregatorParams(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=PAUSE_S)),
        user_turn_strategies=UserTurnStrategies(
            stop=[TurnAnalyzerUserTurnStopStrategy(turn_analyzer=turn)])))
    ears, mouth = Ears(), Mouth(speaker)
    voice = providers.make_tts(default_cls=KokoroTTSService, voice=VOICE)
    brain = Brain(context, brain_key_name, on_flag, companion_context=companion_context)
    pipeline = Pipeline([stt, ears, heard_by, brain, voice, Gate(), mouth, spoken_by])
    return pipeline, ears, brain, mouth


async def respond(microphone, speaker, stt_key_name="DEEPGRAM_API_KEY",
                  brain_key_name="GROQ_API_KEY", on_flag=None, companion_context=None,
                  stop=None):
    """Listens until she has had her answer. Takes the keys' names, never their values.
    `on_flag` is awaited when the live guardrails fire, to save the alert and event.
    `companion_context` is a load_context dict: with it the brain sends the prompt plus her
    memory brief and at most one gentle intention (voice/brief.py); without it, the prompt alone.
    `stop` is an asyncio.Event for a multi-turn call (voice/testing/live_call.py): when given,
    the loop keeps listening until it is set instead of returning after her first answer."""
    _quiet_logs()
    if os.environ.get("BRAIN_PROVIDER") == "fireworks":
        brain_key_name = FIREWORKS_KEY_NAME
    await _warm_up()  # both before listening, so neither is a silence after her words
    await _pace.wait()
    pipeline, ears, brain, mouth = _build(speaker, stt_key_name, brain_key_name, on_flag,
                                          companion_context)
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
    running, feeding = asyncio.create_task(runner.run()), asyncio.create_task(feed())
    try:
        while not (errors or (mouth.done() if stop is None else stop.is_set())):
            if running.done() or feeding.done():
                raise PipelineError("the pipeline stopped before she was answered")
            await asyncio.sleep(0.05)
    finally:
        feeding.cancel()
        await worker.cancel()
        await asyncio.gather(running, feeding, return_exceptions=True)
    if errors:
        raise PipelineError(errors[0])
    reply = Reply(heard=" ".join(ears.heard), said=mouth.said)
    if brain.failure:
        raise BrainFailed(brain.failure, reply)
    return reply
