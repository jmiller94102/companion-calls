"""How sure the smart-turn model must be before its "complete" ends her turn.

A 2-second pause mid-sentence was ending her turn early: Silero VAD (PAUSE_S) reports her
stopped and Pipecat's LocalSmartTurnAnalyzerV3 asks the model, which calls the pause complete.
The pause is called complete less surely than her real ending, so TURN_MODEL_SURE_P raises the
probability the model must reach before its verdict ends her turn. LONGEST_PAUSE_S still ends
her turn after a long silence whatever the model says.

What is checked, offline and with no keys:
  - the default is 0.5, Pipecat's own threshold, so nothing changes unless the setting is set;
  - TURN_MODEL_SURE_P in the environment overrides it, and a bad value is refused naming the
    setting only and never echoing what was written;
  - sure_turn gates only the model's verdict: below the bar the model says incomplete, at or
    above it complete, and the probability is kept; at the default the analyzer is untouched;
  - pipeline._build applies the setting to the turn analyzer it builds."""
import pytest

from voice import pipeline


def _clean(monkeypatch):
    for name in ("TURN_MODEL_SURE_P", "PAUSE_S", "LONGEST_PAUSE_S", "SPEAKING_STYLE",
                 "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)


class FakeModel:
    """Stands in for LocalSmartTurnAnalyzerV3: predicts a fixed probability."""

    def __init__(self, params=None, probability=0.6):
        self.params = params
        self.probability = probability
        self.gated = False

    def _predict_endpoint(self, audio_array):
        return {"prediction": 1 if self.probability > 0.5 else 0,
                "probability": self.probability}


def test_default_is_pipecats_own_threshold(monkeypatch):
    _clean(monkeypatch)
    assert pipeline.TURN_MODEL_SURE_P == 0.5
    assert pipeline.turn_model_sure_p() == 0.5


def test_setting_overrides_and_bad_values_are_refused(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("TURN_MODEL_SURE_P", "0.75")
    assert pipeline.turn_model_sure_p() == 0.75
    for bad in ("zero", "-0.2", "1.5", "nan", "inf", "very sure"):
        monkeypatch.setenv("TURN_MODEL_SURE_P", bad)
        with pytest.raises(ValueError) as caught:
            pipeline.turn_model_sure_p()
        message = str(caught.value)
        assert "TURN_MODEL_SURE_P" in message and bad not in message


def test_the_default_leaves_the_analyzer_untouched():
    model = FakeModel(probability=0.6)
    original = model._predict_endpoint
    assert pipeline.sure_turn(model, 0.5) is model
    assert model._predict_endpoint == original
    assert model._predict_endpoint(None)["prediction"] == 1


def test_sure_turn_only_raises_the_bar_for_the_models_verdict():
    model = pipeline.sure_turn(FakeModel(probability=0.6), 0.75)
    result = model._predict_endpoint(None)
    assert result["prediction"] == 0  # 0.6 was "complete" at Pipecat's 0.5, not at 0.75
    assert result["probability"] == 0.6  # the probability itself is kept
    assert pipeline.sure_turn(FakeModel(probability=0.75), 0.75)._predict_endpoint(None)[
        "prediction"] == 1
    assert pipeline.sure_turn(FakeModel(probability=0.99), 0.75)._predict_endpoint(None)[
        "prediction"] == 1
    assert pipeline.sure_turn(FakeModel(probability=0.4), 0.75)._predict_endpoint(None)[
        "prediction"] == 0


def test_sure_turn_tolerates_a_stand_in_without_the_model():
    class StandIn:
        pass

    stand_in = StandIn()
    assert pipeline.sure_turn(stand_in, 0.75) is stand_in


def _build_with(monkeypatch, analyzer):
    from pipecat.processors.frame_processor import FrameProcessor
    seen = {}

    def make_analyzer(params=None):
        seen["stop_secs"] = params.stop_secs
        return analyzer

    class VadParams:
        def __init__(self, **kwargs):
            pass

    class Vad:
        def __init__(self, params=None):
            pass

    class Brain(FrameProcessor):
        def __init__(self, *args, **kwargs):
            super().__init__(name="brain")

    monkeypatch.setattr(pipeline.providers, "make_stt", lambda **k: FrameProcessor(name="stt"))
    monkeypatch.setattr(pipeline.providers, "make_tts", lambda **k: FrameProcessor(name="tts"))
    monkeypatch.setattr(pipeline, "LocalSmartTurnAnalyzerV3", make_analyzer)
    monkeypatch.setattr(pipeline, "VADParams", VadParams)
    monkeypatch.setattr(pipeline, "SileroVADAnalyzer", Vad)
    monkeypatch.setattr(pipeline, "Brain", Brain)
    pipeline._build(None, "stt_key_name", "brain_key_name")
    return seen


def test_build_wires_the_sure_p_setting_into_the_turn_analyzer(monkeypatch):
    _clean(monkeypatch)
    analyzer = FakeModel(probability=0.6)
    seen = _build_with(monkeypatch, analyzer)
    assert seen["stop_secs"] == pipeline.LONGEST_PAUSE_S  # the timer wiring is unchanged
    assert analyzer._predict_endpoint(None)["prediction"] == 1  # default 0.5: today's behaviour
    monkeypatch.setenv("TURN_MODEL_SURE_P", "0.75")
    analyzer = FakeModel(probability=0.6)
    _build_with(monkeypatch, analyzer)
    assert analyzer._predict_endpoint(None)["prediction"] == 0
    analyzer = FakeModel(probability=0.9)
    _build_with(monkeypatch, analyzer)
    assert analyzer._predict_endpoint(None)["prediction"] == 1
