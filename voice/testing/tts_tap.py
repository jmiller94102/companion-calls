"""Opt-in tap on the companion's voice output, for measuring tone consistency across sentences.

Off by default: nothing is recorded and nothing is written. Set VOICE_CONSISTENCY_LOG=1 (in
the environment of a live call, e.g. `VOICE_CONSISTENCY_LOG=1 python -m
voice.testing.live_call ...`) to turn it on. It wraps the TTS service the pipeline builds
(voice/providers.py make_tts) on two methods:

  run_tts(text, context_id)  every piece of text sent to the voice: Pipecat sends one request
                             per sentence, so this is the list of sentences and when each was
                             sent (the websocket voice returns no audio from this call itself)
  push_frame(frame, ...)     every frame the service emits downstream; the TTSAudioRawFrame
                             ones carry the voice's audio (24 kHz 16-bit mono PCM) and the
                             context_id of the reply they belong to (one context per turn:
                             the opening line, then each reply)

On save() the audio is written as

    logs/voice_consistency/call-<call id or time>.wav   16-bit mono PCM, every turn in order
    logs/voice_consistency/call-<call id or time>.json  per-turn audio offsets and texts, the
                                                         sentence boundaries (pause-delimited
                                                         phrases, texts attached when their
                                                         count matches), first-audio latency,
                                                         and the voice settings in use (names
                                                         and numbers only, never a key)

scripts/voice_consistency.py reads both and reports pitch/pace spread per call (and
--context N / --context last restricts it to one turn, e.g. the reply without the opening).
The tap is only a wrapper installed by voice/testing/live_call.py; voice/pipeline.py and
voice/providers.py are not changed by it.
"""
import json
import os
import time as _time
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from db import contract

SILENCE_GAP_S = 0.18
SILENCE_GATE_DB = -38.0
FRAME_S = 0.02


def enabled():
    """Whether the tap is on: VOICE_CONSISTENCY_LOG set to something other than 0/false/off."""
    return os.environ.get("VOICE_CONSISTENCY_LOG", "").strip().lower() not in (
        "", "0", "false", "off")


def out_dir():
    """Where the WAV and JSON go: VOICE_CONSISTENCY_DIR, else logs/voice_consistency."""
    configured = os.environ.get("VOICE_CONSISTENCY_DIR", "").strip()
    return Path(configured) if configured else contract.ROOT / "logs" / "voice_consistency"


def settings_snapshot():
    """The voice settings in use, names and numbers only (never a key)."""
    return {
        "tts_provider": os.environ.get("TTS_PROVIDER", "kokoro").strip().lower(),
        "tts_model": os.environ.get("ELEVENLABS_TTS_MODEL", "").strip(),
        "stability": os.environ.get("ELEVENLABS_STABILITY", "").strip(),
        "style": os.environ.get("ELEVENLABS_STYLE", "").strip(),
        "similarity": os.environ.get("ELEVENLABS_SIMILARITY", "").strip(),
        "speed": os.environ.get("ELEVENLABS_SPEED", "").strip(),
        "kokoro_voice": os.environ.get("KOKORO_VOICE", "").strip(),
        "kokoro_speed": os.environ.get("KOKORO_SPEED", "").strip(),
    }


def _silence_spans(pcm_bytes, rate, gap_s=SILENCE_GAP_S):
    """[(start_sample, end_sample)] split at silence runs of gap_s or more."""
    samples = np.frombuffer(pcm_bytes[: len(pcm_bytes) // 2 * 2], dtype="<i2").astype(float)
    win = int(rate * FRAME_S)
    gate = 10 ** (SILENCE_GATE_DB / 20.0) * 32768.0
    voiced = []
    for start in range(0, len(samples) - win + 1, win):
        frame = samples[start:start + win]
        voiced.append(float(np.sqrt(np.mean(frame * frame))) >= gate)
    out, seg_start, last_voiced = [], None, None
    for i, v in enumerate(voiced):
        if v:
            if seg_start is None:
                seg_start = i
            elif last_voiced is not None and (i - last_voiced - 1) * FRAME_S >= gap_s:
                out.append((seg_start * win, (last_voiced + 1) * win))
                seg_start = i
            last_voiced = i
    if seg_start is not None:
        out.append((seg_start * win, (last_voiced + 1) * win))
    return out


class Tap:
    """Collects the text sent to the voice and the audio it pushed, for one call."""

    def __init__(self, call_id=None, resident_id=None, directory=None, clock=_time.monotonic):
        self.call_id = str(call_id) if call_id else None
        self.resident_id = str(resident_id) if resident_id else None
        self.directory = Path(directory) if directory else out_dir()
        self._clock = clock
        self._t0 = clock()
        self.sentences = []   # [{"index","text","context_id","t_s"}]
        self.frames = []      # [{"t_s","context_id","pcm","sample_rate"}]

    def begin(self):
        """Start a fresh recording (called when a call's socket opens)."""
        self.sentences, self.frames = [], []
        self._t0 = self._clock()

    def note_send(self, text, context_id):
        """A piece of text went to the voice (one sentence per call)."""
        self.sentences.append({"index": len(self.sentences), "text": str(text),
                               "context_id": str(context_id) if context_id else None,
                               "t_s": round(self._clock() - self._t0, 3)})

    def note_frame(self, frame):
        """A frame the TTS service pushed downstream: keep the voice's audio frames only.

        The microphone's InputAudioRawFrames also pass down the pipeline through the TTS
        service (and carry `.audio` too); they are not the companion's voice and must not be
        recorded, or the user's own words end up in the WAV."""
        from pipecat.frames.frames import TTSAudioRawFrame
        if not isinstance(frame, TTSAudioRawFrame):
            return
        audio = getattr(frame, "audio", None)
        if not audio:
            return
        self.frames.append({"t_s": round(self._clock() - self._t0, 3),
                            "context_id": getattr(frame, "context_id", None),
                            "pcm": bytes(audio),
                            "sample_rate": getattr(frame, "sample_rate", None) or 24000})

    async def tap_run_tts(self, original, text, context_id):
        self.note_send(text, context_id)
        async for frame in original(text, context_id):
            yield frame

    async def tap_push_frame(self, original, frame, direction=None):
        self.note_frame(frame)
        if direction is None:
            return await original(frame)
        return await original(frame, direction)

    def save(self):
        """Write the WAV and the JSON sidecar; return (wav_path, json_path) or None when no
        audio was captured."""
        if not self.frames:
            return None
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stem = f"call-{self.call_id or stamp}"
        wav_path = self.directory / f"{stem}.wav"
        json_path = self.directory / f"{stem}.json"
        # group the frames by turn context, in arrival order; a frame without a context id
        # joins the current turn
        order, turns = [], {}
        for f in self.frames:
            key = f["context_id"] if f["context_id"] is not None else (order[-1] if order else None)
            if key not in turns:
                order.append(key)
                turns[key] = {"context_id": key, "pcm": bytearray(), "sample_rate": f["sample_rate"],
                              "first_t_s": f["t_s"], "texts": []}
            turns[key]["pcm"].extend(f["pcm"])
        for s in self.sentences:
            key = s["context_id"] if s["context_id"] is not None else (order[0] if order else None)
            if key in turns:
                turns[key]["texts"].append(s["text"])
        rate = self.frames[0]["sample_rate"] or 24000
        offset = 0
        contexts, entries = [], []
        with wave.open(str(wav_path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            for ci, key in enumerate(order):
                turn = turns[key]
                pcm = bytes(turn["pcm"])
                if len(pcm) % 2:
                    pcm = pcm[:-1]
                out.writeframes(pcm)
                spans = _silence_spans(pcm, rate)
                texts = turn["texts"]
                matched = len(spans) == len(texts)
                turn_first_send = next((s["t_s"] for s in self.sentences
                                        if (s["context_id"] if s["context_id"] is not None
                                            else (order[0] if order else None)) == key), None)
                contexts.append({
                    "index": ci, "context_id": key, "texts": texts,
                    "offset_bytes": offset, "audio_bytes": len(pcm),
                    "duration_s": round(len(pcm) / (2 * rate), 3),
                    "first_audio_ms": (int((turn["first_t_s"] - turn_first_send) * 1000)
                                       if turn_first_send is not None else None),
                    "boundaries_matched_texts": matched,
                })
                for si, (start, end) in enumerate(spans):
                    entries.append({
                        "index": len(entries), "context_index": ci,
                        "text": texts[si] if matched else None,
                        "offset_bytes": offset + start * 2,
                        "audio_bytes": (end - start) * 2, "sample_rate": rate,
                        "duration_s": round((end - start) / rate, 3),
                    })
                offset += len(pcm)
        sidecar = {
            "schema": 2,
            "call_id": self.call_id,
            "resident_id": self.resident_id,
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sample_rate": rate,
            "settings": settings_snapshot(),
            "total_audio_s": round(offset / (2 * rate), 3),
            "text_sends": self.sentences,
            "contexts": contexts,
            "sentences": entries,
        }
        json_path.write_text(json.dumps(sidecar, indent=2))
        return wav_path, json_path


def install(pipeline_module, tap):
    """Wrap pipeline.providers.make_tts so the TTS service it returns feeds `tap`."""
    providers = pipeline_module.providers
    original = providers.make_tts

    def make_tts(**kwargs):
        service = original(**kwargs)
        original_run = service.run_tts
        original_push = service.push_frame
        service.run_tts = lambda text, context_id: tap.tap_run_tts(original_run, text, context_id)
        service.push_frame = lambda frame, direction=None: tap.tap_push_frame(
            original_push, frame, direction)
        return service

    providers.make_tts = make_tts
    return original
