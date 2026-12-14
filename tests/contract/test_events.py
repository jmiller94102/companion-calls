"""Milestone 01: events, enums and every JSON example in CONTRACT.md fit db/contract.py."""
import uuid

import pytest
from pydantic import ValidationError

from db import contract
from tests.contract import docspec as d

ID = "fa4e0000-0000-0000-0000-00000000c304"
SAMPLES = {
    "call.started": {"resident_id": ID, "mission_id": ID},
    "turn.partial": {"speaker": "resident", "text": "I went to"},
    "turn.final": {"turn_no": 7, "speaker": "resident", "text": "um", "started_ms": 1, "ended_ms": 2,
                   "filler_count": 1, "pause_count": 3, "long_pause_count": 1},
    "director.move": {"turn_no": 8, "move": "label", "reason": "frustrated", "mission_goal_id": None,
                      "latency_ms": 140},
    "backchannel": {"kind": "mm_hm", "at_ms": 500},
    "latency": {"turn_no": 8, "stt_ms": 1, "director_ms": 2, "brain_ttfb_ms": 3, "tts_ttfb_ms": 4,
                "total_ms": 10},
    "mission.goal_updated": {"goal_id": ID, "status": "covered", "turn_no": 8},
    "guardrail.live_flag": {"guardrail": "scam_exposure", "turn_no": 12, "quote": "gift cards",
                            "alert_id": ID},
    "call.ended": {"status": "completed", "end_reason": "goodbye", "duration_s": 454},
    "call.processed": {"review_id": ID, "risk_level": "none", "alerts_raised": 0, "flags_raised": 0},
}
ENUM_NAMES = {
    "Data source": "DataSource", "Call status": "CallStatus",
    "End reason": "EndReason", "Speaker": "Speaker",
    "Director move": "Move", "Goal kind": "GoalKind",
    "Goal status": "GoalStatus", "Goal added by": "GoalAddedBy",
    "Share level": "ShareLevel", "Flag level (judge risk)": "RiskLevel",
    "Guardrail": "Guardrail", "Guardrail result": "GuardrailResult",
    "Memory check": "MemoryResult", "Clinician flag status": "FlagStatus",
    "Alert level": "AlertLevel", "Alert kind": "AlertKind",
    "Alert status": "AlertStatus", "Update mode": "UpdateMode",
    "Update status": "UpdateStatus", "Consent kind": "ConsentKind",
}


def envelope(kind, payload):
    return {"v": 1, "type": kind, "call_id": ID, "seq": 1, "at": "2026-12-03T18:01:08.212Z",
            "data_source": "fake", "payload": payload}


def doc_event_types():
    rows = d.table_rows("Events between components")
    return [r[0].strip("`") for r in rows]


def test_event_types_match_the_doc():
    assert set(doc_event_types()) == set(contract.PAYLOADS) == set(SAMPLES)
    assert len(doc_event_types()) == 10


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_each_event_round_trips(kind):
    event = contract.parse_event(envelope(kind, SAMPLES[kind]))
    again = contract.parse_event(event.model_dump(mode="json"))
    assert again == event
    assert event.model_dump(mode="json")["payload"] == SAMPLES[kind]


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_a_missing_payload_field_is_refused(kind):
    broken = dict(SAMPLES[kind])
    broken.pop(next(iter(broken)))
    with pytest.raises(ValidationError):
        contract.parse_event(envelope(kind, broken))


def test_unknown_fields_are_ignored_and_bad_values_refused():
    extra = envelope("backchannel", {"kind": "laugh", "at_ms": 1, "later_field": True})
    assert "later_field" not in contract.parse_event(extra).model_dump()["payload"]
    with pytest.raises(ValidationError):
        contract.parse_event(envelope("director.move", dict(SAMPLES["director.move"], move="nag")))
    with pytest.raises(ValueError):
        contract.parse_event(envelope("call.exploded", {}))


def test_every_json_example_in_the_doc_validates():
    examples = d.json_examples()
    assert len(examples) == 5  # envelope, words, judge output, moments, family sections
    head, words, judge, moments, sections = examples
    assert contract.Event.model_validate(head).call_id == uuid.UUID(head["call_id"])
    for model, value in [(contract.Word, w) for w in words] + [(contract.Moment, m) for m in moments] \
            + [(contract.JudgeOutput, judge), (contract.FamilySections, sections),
               (contract.Event, head)]:
        parsed = model.model_validate(value)
        assert model.model_validate(parsed.model_dump(mode="json")) == parsed
        assert set(value) <= set(parsed.model_dump())


def test_enums_match_the_doc_table():
    rows = d.table_rows("Enums")
    assert {r[0] for r in rows} == set(ENUM_NAMES)
    for name, values, _column in rows:
        main = [v.strip() for v in values.split("(close reason:")[0].split(",")]
        assert [m.value for m in getattr(contract, ENUM_NAMES[name])] == main, name
        if "(close reason:" in values:
            reasons = values.split("(close reason:")[1].rstrip(")").split(",")
            assert [m.value for m in contract.CloseReason] == [v.strip() for v in reasons]


def survives(value, parsed):
    """Every key and value of the example is still there after parsing, at any depth."""
    if isinstance(value, dict):
        return all(k in parsed and survives(v, parsed[k]) for k, v in value.items())
    if isinstance(value, list):
        return len(value) == len(parsed) and all(map(survives, value, parsed))
    return True


def doc_shapes():
    _head, words, judge, moments, sections = d.json_examples()
    return [(contract.Word, words[0]), (contract.Moment, moments[0]),
            (contract.JudgeOutput, judge), (contract.FamilySections, sections)]


def test_no_nested_field_of_a_doc_example_is_dropped():
    _head, words, _judge, moments, _sections = d.json_examples()
    pairs = [(contract.Word, w) for w in words] + [(contract.Moment, m) for m in moments]
    for model, value in pairs + doc_shapes():
        assert survives(value, model.model_validate(value).model_dump(mode="json")), model.__name__
    judged = contract.JudgeOutput.model_validate(doc_shapes()[2][1])
    assert judged.guardrails[0].quote and judged.guardrails[0].turn_no == 18
    assert judged.memory_checks[0].claim == "your cat Biscuit"


def without(value, path):
    head, *rest = path
    if isinstance(value, list):
        return [without(value[0], path)] + value[1:]
    if not rest:
        return {k: v for k, v in value.items() if k != head}
    return dict(value, **{head: without(value[head], rest)})


def field_paths(value, stem=()):
    if isinstance(value, list):
        return field_paths(value[0], stem) if value else []
    if not isinstance(value, dict):
        return []
    return [p for k, v in value.items() for p in [stem + (k,), *field_paths(v, stem + (k,))]]


def test_every_field_of_a_doc_shape_is_required():
    may_be_left_out = {("guardrails", "turn_no"), ("guardrails", "quote")}  # null for a pass
    tried = 0
    for model, value in doc_shapes():
        for path in field_paths(value):
            if path in may_be_left_out:
                continue
            tried += 1
            with pytest.raises(ValidationError):
                model.model_validate(without(value, path))
    assert tried >= 30


@pytest.mark.parametrize("kind,field", [(k, f) for k in sorted(SAMPLES) for f in SAMPLES[k]])
def test_every_payload_field_is_required(kind, field):
    broken = {k: v for k, v in SAMPLES[kind].items() if k != field}
    with pytest.raises(ValidationError):
        contract.parse_event(envelope(kind, broken))


@pytest.mark.parametrize("field", ["type", "call_id", "seq", "at", "data_source"])
def test_every_envelope_field_is_required(field):
    event = envelope("backchannel", SAMPLES["backchannel"])
    event.pop(field)
    with pytest.raises(ValidationError):
        contract.parse_event(event)


def test_emit_event_stores_all_but_partials_and_refuses_another_mode():
    fake = contract.db_url("companion_fake_0")
    with contract.connect(contract.db_url("companion")) as c:
        with pytest.raises(contract.DataModeError):
            contract.emit_event(c, dict(envelope("backchannel", SAMPLES["backchannel"]),
                                        data_source="live"))
        c.rollback()
    with contract.connect(fake) as c:
        call = "fa4e0000-0000-0000-0000-000000009801"
        contract.insert(c, "residents", {"id": call, "first_name": "Echo"}, mode="fake")
        contract.insert(c, "calls", {"id": call, "resident_id": call, "status": "in_progress",
                                     "scheduled_at": "2026-12-03T18:00:00Z"}, mode="fake")
        for kind in ["backchannel", "turn.partial"]:
            contract.emit_event(c, dict(envelope(kind, SAMPLES[kind]), call_id=call))
        stored = c.execute("select type from call_events where call_id = %s", [call]).fetchall()
        c.rollback()
    assert [r["type"] for r in stored] == ["backchannel"]
