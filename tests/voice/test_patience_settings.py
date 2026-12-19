"""How long the companion waits through her pauses before asking the turn model.

JM 2026-12-19: on a live Kokoro call he spoke with pauses of about 0.5 s and the companion
cut in after ~30 s. The VAD silence window was 0.3 s, so every 0.5 s pause asked the smart
turn model, which at one of them called the turn complete. PAUSE_S is now 0.7 s and can be
set from the environment (PAUSE_S), like LONGEST_PAUSE_S.

What is checked, offline and with no keys:
  - the default VAD silence window is 0.7 s, not 0.3 s;
  - PAUSE_S in the environment overrides it, and a bad value is refused naming the setting;
  - pipeline._build wires that value into the Silero VAD parameters."""
import pytest

from voice import pipeline


def _clean(monkeypatch):
    for name in ("PAUSE_S", "LONGEST_PAUSE_S", "SPEAKING_STYLE", "STT_PROVIDER",
                 "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)


def test_default_vad_pause_is_seven_tenths_of_a_second(monkeypatch):
    _clean(monkeypatch)
    assert pipeline.PAUSE_S == 0.7
    assert pipeline.pause_seconds() == 0.7


def test_pause_setting_overrides_and_bad_value_is_refused(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("PAUSE_S", "1.5")
    assert pipeline.pause_seconds() == 1.5
    monkeypatch.setenv("PAUSE_S", "soon-ish")
    with pytest.raises(ValueError) as caught:
        pipeline.pause_seconds()
    message = str(caught.value)
    assert "PAUSE_S" in message and "soon-ish" not in message


def test_build_wires_the_pause_setting_into_the_vad(monkeypatch):
    from pipecat.processors.frame_processor import FrameProcessor
    _clean(monkeypatch)
    seen = {}
    stt, tts = FrameProcessor(name="stt"), FrameProcessor(name="tts")

    class Turn:
        def __init__(self, params=None):
            seen["turn"] = params

    class VadParams:
        def __init__(self, **kwargs):
            seen["vad_params"] = kwargs

    class Vad:
        def __init__(self, params=None):
            seen["vad"] = params

    class Brain(FrameProcessor):
        def __init__(self, *args, **kwargs):
            super().__init__(name="brain")

    monkeypatch.setattr(pipeline.providers, "make_stt", lambda **k: stt)
    monkeypatch.setattr(pipeline.providers, "make_tts", lambda **k: tts)
    monkeypatch.setattr(pipeline, "LocalSmartTurnAnalyzerV3", Turn)
    monkeypatch.setattr(pipeline, "VADParams", VadParams)
    monkeypatch.setattr(pipeline, "SileroVADAnalyzer", Vad)
    monkeypatch.setattr(pipeline, "Brain", Brain)

    pipeline._build(None, "stt_key_name", "brain_key_name")
    assert seen["vad_params"]["stop_secs"] == 0.7
    monkeypatch.setenv("PAUSE_S", "1.1")
    pipeline._build(None, "stt_key_name", "brain_key_name")
    assert seen["vad_params"]["stop_secs"] == 1.1
