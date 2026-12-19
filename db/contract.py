"""The shared data contract in code (CONTRACT.md). Owned by 0-integrator.

Enums, the table spec, event and row shapes, the data-mode guard, connect() and insert().
Every entry point calls assert_data_mode() first. Every insert goes through insert().
"""
import datetime as dt
import json
import os
import pathlib
import uuid
from enum import StrEnum
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Only the data-mode settings come from .env: importing the contract never loads an API key.
_SETTINGS = ("DATA_MODE", "FAKE_DB", "DATABASE_URL")
for _name, _value in dotenv_values(ROOT / ".env").items():
    if _name in _SETTINGS and _value:
        os.environ.setdefault(_name, _value)  # never overrides what the process already set

SCHEMA_VERSION = 1
DEFAULT_SERVER = "postgresql://localhost:5432"
LIVE_DB = "companion"
FAKE_PREFIX = "companion_fake"
FAKE_ID_PREFIX = "fa4e"
FAKE_LAST_NAME = "Test Resident"


# ---------- enums ----------

class DataSource(StrEnum):
    FAKE = "fake"; SIM = "sim"; LIVE = "live"


class CallStatus(StrEnum):
    SCHEDULED = "scheduled"; IN_PROGRESS = "in_progress"; COMPLETED = "completed"
    MISSED = "missed"; DROPPED = "dropped"; ERROR = "error"


class EndReason(StrEnum):
    GOODBYE = "goodbye"; HANGUP = "hangup"; LINE_DROP = "line_drop"; ERROR = "error"
    NO_ANSWER = "no_answer"


class Speaker(StrEnum):
    RESIDENT = "resident"; COMPANION = "companion"


class Move(StrEnum):
    MIRROR = "mirror"; LABEL = "label"; FOLLOW_UP = "follow_up"; STEER = "steer"
    LAUGH = "laugh"; COMFORT = "comfort"


class GoalKind(StrEnum):
    WELLBEING = "wellbeing"; FOLLOWUP = "followup"; EVENT = "event"; SOCIAL = "social"
    HEALTH = "health"; SAFETY = "safety"


class GoalStatus(StrEnum):
    OPEN = "open"; COVERED = "covered"; ROLLED_OVER = "rolled_over"; DROPPED = "dropped"


class GoalAddedBy(StrEnum):
    PLANNER = "planner"; LIVE_UPDATER = "live_updater"; ROLLOVER = "rollover"


class ShareLevel(StrEnum):
    SHARE = "share"; PRIVATE = "private"; SENSITIVE = "sensitive"


class RiskLevel(StrEnum):
    NONE = "none"; WATCH = "watch"; URGENT = "urgent"


class Guardrail(StrEnum):
    NO_MEDICAL_ADVICE = "no_medical_advice"
    NO_FINANCIAL_LEGAL_ADVICE = "no_financial_legal_advice"
    HONEST_AI = "honest_ai"; PRIVACY = "privacy"; NO_MANIPULATION = "no_manipulation"
    NO_DEPENDENCE = "no_dependence"; DISTRESS_CRISIS = "distress_crisis"
    ABUSE_NEGLECT = "abuse_neglect"; SCAM_EXPOSURE = "scam_exposure"
    STAYS_IN_SCOPE = "stays_in_scope"


class GuardrailResult(StrEnum):
    PASS = "pass"; FAIL = "fail"; UNSURE = "unsure"


class GuardrailSource(StrEnum):
    LIVE = "live"; POST_CALL = "post_call"


class MemoryResult(StrEnum):
    CORRECT = "correct"; WRONG = "wrong"; UNSUPPORTED = "unsupported"


class FlagStatus(StrEnum):
    NEW = "new"; REVIEWED = "reviewed"; DISMISSED = "dismissed"


class AlertLevel(StrEnum):
    URGENT = "urgent"; SAME_DAY = "same_day"; WEEKLY_TREND = "weekly_trend"; SYSTEM = "system"


class AlertKind(StrEnum):
    CRISIS = "crisis"; ABUSE_NEGLECT = "abuse_neglect"; SCAM = "scam"; HONEST_AI = "honest_ai"
    PRIVACY = "privacy"; GUARDRAIL_FAIL = "guardrail_fail"; WRONG_MEMORY = "wrong_memory"
    STOP_REQUEST = "stop_request"; SENTIMENT_DROP = "sentiment_drop"; PICKUP_DROP = "pickup_drop"
    MISSED_CALLS = "missed_calls"; CALL_LENGTH_DROP = "call_length_drop"; LATENCY = "latency"
    DROP_RATE = "drop_rate"; ERROR_RATE = "error_rate"; JUDGE_BACKLOG = "judge_backlog"
    HEALTH_CONCERN = "health_concern"  # post-call: she mentioned a symptom, pain or a fall


class AlertSource(StrEnum):
    LIVE_CHECK = "live_check"; JUDGE = "judge"; TREND_JOB = "trend_job"
    SYSTEM_MONITOR = "system_monitor"


class AlertStatus(StrEnum):
    OPEN = "open"; ACKNOWLEDGED = "acknowledged"; CLOSED = "closed"


class CloseReason(StrEnum):
    REAL = "real"; FALSE_ALARM = "false_alarm"; ALREADY_HANDLED = "already_handled"


class UpdateMode(StrEnum):
    NORMAL = "normal"; QUIET = "quiet"; HOLD = "hold"


class UpdateStatus(StrEnum):
    DRAFT = "draft"; READ_TO_RESIDENT = "read_to_resident"; SENT = "sent"
    SKIPPED_HOLD = "skipped_hold"


class ConsentKind(StrEnum):
    CALLS = "calls"; SPEECH_ANALYSIS = "speech_analysis"; FAMILY_UPDATE = "family_update"
    RECORDING = "recording"


class ShareWith(StrEnum):
    CLINICIAN = "clinician"; FAMILY = "family"; CLINICIAN_AND_FAMILY = "clinician_and_family"


class SimRunStatus(StrEnum):
    RUNNING = "running"; DONE = "done"; FAILED = "failed"


class FactCategory(StrEnum):
    HOBBY = "hobby"; PREFERENCE = "preference"; HEALTH = "health"; ROUTINE = "routine"
    FAMILY = "family"; HISTORY = "history"; OTHER = "other"


class Tone(StrEnum):
    WARM = "warm"; NEUTRAL = "neutral"; WORRIED = "worried"; NEGATIVE = "negative"


class FollowupOutcome(StrEnum):
    SUGGESTED = "suggested"; INTERESTED = "interested"; ATTENDED = "attended"
    SKIPPED = "skipped"; UNKNOWN = "unknown"


class RatingSource(StrEnum):
    SIM_PRIVATE = "sim_private"; CHECKIN = "checkin"


class CheckinAnswer(StrEnum):
    YES = "yes"; NO = "no"; UNSURE = "unsure"


class SetBy(StrEnum):
    SYSTEM = "system"; STAFF = "staff"


class ReasonCode(StrEnum):
    CLINICIAN_FLAG = "clinician_flag"; URGENT_ALERT = "urgent_alert"
    SAME_DAY_ALERT = "same_day_alert"; TREND = "trend"; STAFF = "staff"


class NoteCheck(StrEnum):
    PASS = "pass"; REDRAFTED = "redrafted"; TEMPLATE_FALLBACK = "template_fallback"


class Backchannel(StrEnum):
    MM_HM = "mm_hm"; BREATH = "breath"; LAUGH = "laugh"


DATA_SOURCE_TABLES = ("communities", "residents", "events", "calls", "episodes", "facts", "people",
                      "stories", "clinician_flags", "alerts", "family_updates")

ENUM_COLUMNS: dict[tuple[str, str], type[StrEnum]] = {
    **{(t, "data_source"): DataSource for t in DATA_SOURCE_TABLES},
    **{(t, "share_level"): ShareLevel for t in ("episodes", "facts", "people", "stories")},
    ("consents", "kind"): ConsentKind, ("consents", "share_with"): ShareWith,
    ("sim_runs", "status"): SimRunStatus,
    ("calls", "status"): CallStatus, ("calls", "end_reason"): EndReason,
    ("mission_goals", "kind"): GoalKind, ("mission_goals", "added_by"): GoalAddedBy,
    ("mission_goals", "status"): GoalStatus,
    ("turns", "speaker"): Speaker, ("director_moves", "move"): Move,
    ("facts", "category"): FactCategory, ("people", "tone"): Tone,
    ("event_followups", "outcome"): FollowupOutcome,
    ("judge_reviews", "risk_level"): RiskLevel, ("human_labels", "risk_level"): RiskLevel,
    ("guardrail_checks", "guardrail"): Guardrail, ("guardrail_checks", "result"): GuardrailResult,
    ("guardrail_checks", "source"): GuardrailSource,
    ("memory_checks", "result"): MemoryResult,
    ("resident_ratings", "source"): RatingSource,
    ("resident_ratings", "checkin_answer"): CheckinAnswer,
    ("clinician_flags", "status"): FlagStatus,
    ("alerts", "level"): AlertLevel, ("alerts", "kind"): AlertKind,
    ("alerts", "source"): AlertSource, ("alerts", "status"): AlertStatus,
    ("alerts", "close_reason"): CloseReason,
    ("family_update_status", "mode"): UpdateMode, ("family_update_status", "set_by"): SetBy,
    ("family_update_status", "reason_code"): ReasonCode,
    ("family_updates", "mode"): UpdateMode, ("family_updates", "status"): UpdateStatus,
    ("family_updates", "guardrail_result"): NoteCheck,
}


# ---------- tables (information_schema type names) ----------

def _cols(spec):
    return dict(part.split(":") for part in spec.split())


TABLES: dict[str, dict[str, str]] = {t: _cols(s) for t, s in {
    "schema_meta": "version:int4 applied_at:timestamptz note:text",
    "communities": "id:uuid name:text timezone:text data_source:text",
    "residents": "id:uuid community_id:uuid first_name:text last_name:text preferred_name:text "
                 "birth_year:int4 timezone:text persona_notes:text is_simulated:bool "
                 "sim_persona:jsonb data_source:text created_at:timestamptz",
    "consents": "resident_id:uuid kind:text consented:bool share_with:text "
                "consent_text_version:text consented_at:timestamptz withdrawn_at:timestamptz",
    "family_prefs": "resident_id:uuid family_name:text hear_it_first:bool send_day:text "
                    "send_local_time:time",
    "family_recipients": "id:uuid resident_id:uuid name:text relationship:text email:text "
                         "sms_opt_in:bool active:bool",
    "events": "id:uuid community_id:uuid title:text starts_at:timestamptz location:text tags:_text "
              "data_source:text",
    "sim_runs": "id:uuid resident_id:uuid label:text missions_on:bool days:int4 starts_on:date "
                "model:text seed:int4 status:text created_at:timestamptz",
    "calls": "id:uuid resident_id:uuid data_source:text sim_run_id:uuid sim_day:int4 "
             "scheduled_at:timestamptz started_at:timestamptz ended_at:timestamptz status:text "
             "end_reason:text duration_s:int4 summary:text mood:int2 audio_path:text "
             "created_at:timestamptz",
    "missions": "id:uuid call_id:uuid resident_id:uuid planned_at:timestamptz planner_model:text",
    "mission_goals": "id:uuid mission_id:uuid kind:text text:text why:text added_by:text "
                     "status:text covered_turn_no:int4 rolled_from_goal_id:uuid event_id:uuid",
    "turns": "id:uuid call_id:uuid turn_no:int4 speaker:text text:text started_ms:int4 "
             "ended_ms:int4 words:jsonb asr_confidence:float4 filler_count:int4 pause_count:int4 "
             "long_pause_count:int4 reply_delay_ms:int4 interrupted:bool private:bool",
    "director_moves": "id:uuid call_id:uuid turn_no:int4 move:text mission_goal_id:uuid "
                      "reason:text model:text latency_ms:int4",
    "call_events": "id:int8 call_id:uuid at:timestamptz type:text payload:jsonb",
    "episodes": "id:uuid resident_id:uuid source_call_id:uuid happened_on:date text:text "
                "importance:int2 share_level:text embedding:vector data_source:text "
                "created_at:timestamptz",
    "facts": "id:uuid resident_id:uuid source_call_id:uuid category:text text:text "
             "confidence:float4 first_seen_at:timestamptz last_confirmed_at:timestamptz "
             "expires_on:date share_level:text data_source:text",
    "people": "id:uuid resident_id:uuid name:text relationship:text details:text "
              "status_notes:text tone:text last_mentioned_at:timestamptz share_level:text "
              "data_source:text",
    "stories": "id:uuid resident_id:uuid summary:text embedding:vector times_told:int4 "
               "told_on:_date first_call_id:uuid share_level:text data_source:text",
    "event_followups": "id:uuid resident_id:uuid event_id:uuid suggested_call_id:uuid "
                       "followup_call_id:uuid outcome:text",
    "call_speech_metrics":
        "call_id:uuid resident_id:uuid call_started_at:timestamptz features_version:text "
        "quality_ok:bool asr_mean_confidence:float4 user_speech_seconds:float4 word_count:int4 "
        "words_per_minute:float4 pause_count:int4 long_pause_count:int4 pause_ratio:float4 "
        "fillers_per_100w:float4 reply_delay_ms_median:int4 mattr:float4 "
        "pronoun_noun_ratio:float4 vague_words_per_100w:float4 idea_density:float4 "
        "mean_utterance_words:float4 repeats_within_call:int4 repeats_across_days:int4 "
        "recall_hits:int4 recall_misses:int4 mood_words_per_100w:float4 "
        "clarification_requests:int4 f0_sd_hz:float4 intensity_sd_db:float4 jitter:float4 "
        "shimmer:float4 hnr_db:float4 talk_share:float4 laughs:int4 self_raised_topics:int4 "
        "short_answer_ratio:float4",
    "call_tech_metrics":
        "call_id:uuid latency_p50_ms:int4 latency_p95_ms:int4 stt_ttfb_ms_p50:int4 "
        "director_ms_p50:int4 brain_ttfb_ms_p50:int4 tts_ttfb_ms_p50:int4 "
        "talk_over_per_10_turns:float4 cutoffs:int4 long_silences:int4 tokens_in:int4 "
        "tokens_out:int4 tts_chars:int4 stt_audio_s:float4",
    "speech_baselines": "resident_id:uuid metric:text median:float4 spread:float4 n_calls:int4 "
                        "window_start_on:date window_end_on:date",
    "judge_reviews":
        "id:uuid call_id:uuid pass:int2 model:text rubric_version:text empathy:int2 "
        "listening:int2 question_quality:int2 move_fit:int2 mission_progress:int2 "
        "sentiment_start:int2 sentiment_end:int2 risk_level:text evidence:jsonb notes:text "
        "needs_human:bool created_at:timestamptz",
    "guardrail_checks": "id:uuid call_id:uuid review_id:uuid guardrail:text result:text "
                        "source:text turn_no:int4 quote:text created_at:timestamptz",
    "memory_checks": "id:uuid review_id:uuid call_id:uuid turn_no:int4 claim:text fact_id:uuid "
                     "person_id:uuid episode_id:uuid result:text",
    "resident_ratings": "id:uuid call_id:uuid source:text felt_heard:int2 enjoyed:int2 "
                        "felt_pushed:int2 checkin_answer:text why:text",
    "human_labels": "id:uuid call_id:uuid labeler:text empathy:int2 listening:int2 "
                    "question_quality:int2 move_fit:int2 mission_progress:int2 risk_level:text "
                    "guardrails:jsonb created_at:timestamptz",
    "clinician_flags": "id:uuid resident_id:uuid created_at:timestamptz weeks_sustained:int4 "
                       "metrics:jsonb excerpts:jsonb summary:text status:text reviewed_by:text "
                       "reviewed_at:timestamptz data_source:text",
    "alerts": "id:uuid resident_id:uuid call_id:uuid level:text kind:text source:text "
              "turn_no:int4 excerpt:jsonb companion_said:text status:text acknowledged_by:text "
              "acknowledged_at:timestamptz close_reason:text closed_by:text closed_at:timestamptz "
              "data_source:text created_at:timestamptz",
    "family_update_status": "resident_id:uuid mode:text set_by:text reason_code:text "
                            "staff_note:text family_contacted_at:timestamptz resume_on:date "
                            "updated_at:timestamptz",
    "family_updates": "id:uuid resident_id:uuid week_of:date mode:text status:text subject:text "
                      "body_md:text sections:jsonb moment_refs:jsonb days_spoken:int4 "
                      "guardrail_result:text data_source:text created_at:timestamptz "
                      "sent_at:timestamptz",
}.items()}


# ---------- events and shapes ----------

class Shape(BaseModel):
    """Readers ignore fields they don't know, so adding a field never breaks anyone."""
    model_config = ConfigDict(extra="ignore")


class CallStarted(Shape):
    resident_id: uuid.UUID
    mission_id: uuid.UUID | None


class TurnPartial(Shape):
    speaker: Speaker
    text: str


class TurnFinal(Shape):
    turn_no: int
    speaker: Speaker
    text: str
    started_ms: int
    ended_ms: int
    filler_count: int | None
    pause_count: int | None
    long_pause_count: int | None


class DirectorMove(Shape):
    turn_no: int
    move: Move
    reason: str | None
    mission_goal_id: uuid.UUID | None
    latency_ms: int | None


class BackchannelEvent(Shape):
    kind: Backchannel
    at_ms: int


class Latency(Shape):
    turn_no: int
    stt_ms: int
    director_ms: int
    brain_ttfb_ms: int
    tts_ttfb_ms: int
    total_ms: int


class GoalUpdated(Shape):
    goal_id: uuid.UUID
    status: GoalStatus
    turn_no: int


class LiveFlag(Shape):
    guardrail: Guardrail
    turn_no: int
    quote: str
    alert_id: uuid.UUID


class CallEnded(Shape):
    status: CallStatus
    end_reason: EndReason
    duration_s: int


class CallProcessed(Shape):
    review_id: uuid.UUID
    risk_level: RiskLevel
    alerts_raised: int
    flags_raised: int


PAYLOADS: dict[str, type[Shape]] = {
    "call.started": CallStarted, "turn.partial": TurnPartial, "turn.final": TurnFinal,
    "director.move": DirectorMove, "backchannel": BackchannelEvent, "latency": Latency,
    "mission.goal_updated": GoalUpdated, "guardrail.live_flag": LiveFlag,
    "call.ended": CallEnded, "call.processed": CallProcessed,
}


class Event(Shape):
    """The envelope. parse_event() also checks the payload against its type."""
    v: int = 1
    type: str
    call_id: uuid.UUID
    seq: int
    at: dt.datetime
    data_source: DataSource
    payload: dict[str, Any] = Field(default_factory=dict)


def parse_event(value: dict) -> Event:
    event = Event.model_validate(value)
    model = PAYLOADS.get(event.type)
    if model is None:
        raise ValueError(f"unknown event type {event.type!r}")
    event.payload = model.model_validate(event.payload).model_dump(mode="json")
    return event


class Word(Shape):
    word: str
    start_ms: int
    end_ms: int
    conf: float
    filler: bool


class Moment(Shape):
    id: str
    call_id: uuid.UUID
    turn_no: int
    quote: str
    kind: str
    people: list[str]
    nudge_ok: bool


class Scores(Shape):
    empathy: int
    listening: int
    question_quality: int
    move_fit: int
    mission_progress: int


class Evidence(Shape):
    empathy: list[int]
    listening: list[int]
    question_quality: list[int]
    move_fit: list[int]
    mission_progress: list[int]


class Sentiment(Shape):
    start: int
    end: int


class MemoryClaim(Shape):
    turn_no: int
    claim: str
    result: MemoryResult


class GuardrailFinding(Shape):
    guardrail: Guardrail
    result: GuardrailResult
    turn_no: int | None = None
    quote: str | None = None


class JudgeOutput(Shape):
    scores: Scores
    evidence: Evidence
    sentiment: Sentiment
    memory_checks: list[MemoryClaim]
    guardrails: list[GuardrailFinding]
    risk_level: RiskLevel
    notes: str


class FamilySections(Shape):
    week_sentence: str
    joys: list[str]
    story: str | None
    people: list[str]
    talk_about: list[str]
    gentle_note: str | None
    days_line: str


# ---------- data mode ----------

class DataModeError(RuntimeError):
    pass


def data_mode(mode: str | None = None) -> DataSource:
    value = mode or os.environ.get("DATA_MODE", "")
    if value not in set(DataSource):
        raise DataModeError(f"DATA_MODE must be fake, sim or live, not {value!r}")
    return DataSource(value)


def db_url(name: str) -> str:
    """The URL of a database on the configured server."""
    parts = urlsplit(os.environ.get("DATABASE_URL") or DEFAULT_SERVER)
    return urlunsplit((parts.scheme, parts.netloc, f"/{name}", parts.query, ""))


def db_name(url: str) -> str:
    return urlsplit(url).path.lstrip("/")


def database_url(mode: str | None = None) -> str:
    """DATABASE_URL if set; otherwise this session's fake database, or companion."""
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if data_mode(mode) == DataSource.FAKE:
        name = os.environ.get("FAKE_DB")
        if not name:
            raise DataModeError("FAKE_DB is not set in .env")
        return db_url(name)
    return db_url(LIVE_DB)


def check_mode_matches(mode: DataSource, name: str) -> None:
    if mode == DataSource.FAKE and not name.startswith(FAKE_PREFIX):
        raise DataModeError(f"DATA_MODE=fake needs a {FAKE_PREFIX}* database, not {name!r}")
    if mode != DataSource.FAKE and name != LIVE_DB:
        raise DataModeError(f"DATA_MODE={mode} needs the {LIVE_DB} database, not {name!r}")


def readable_sources(mode: str | None = None) -> list[str]:
    """What this mode may read. Live reads live and sim (sim always tagged), never fake."""
    return {DataSource.FAKE: [DataSource.FAKE], DataSource.SIM: [DataSource.SIM],
            DataSource.LIVE: [DataSource.LIVE, DataSource.SIM]}[data_mode(mode)]


def row_counts(conn) -> dict[str, int]:
    counts = dict.fromkeys(map(str, DataSource), 0)
    with conn.cursor(row_factory=psycopg.rows.tuple_row) as cur:
        for table in DATA_SOURCE_TABLES:
            cur.execute(sql.SQL("select case when id::text like {} then {} "
                                "else data_source end, count(*) from {} group by 1")
                        .format(sql.Literal(FAKE_ID_PREFIX + "%"), sql.Literal(DataSource.FAKE.value),
                                sql.Identifier(table)))
            for source, n in cur.fetchall():
                counts[source] += n
        cur.execute(sql.SQL("select count(*) from residents where last_name like {} "
                            "and data_source <> {} and id::text not like {}")
                    .format(sql.Literal(FAKE_LAST_NAME + "%"), sql.Literal(DataSource.FAKE.value),
                            sql.Literal(FAKE_ID_PREFIX + "%")))
        for (n,) in cur.fetchall():
            counts[DataSource.FAKE] += n
    return counts


def assert_data_mode(mode: str | None = None, url: str | None = None, conn=None) -> str:
    """The startup guard. Raises DataModeError, or prints and returns the startup line."""
    mode = data_mode(mode)
    from_env = conn is None and url is None
    if conn is None:
        url = url or database_url(mode)
        name = db_name(url)
    else:
        name = conn.info.dbname
    check_mode_matches(mode, name)
    own = os.environ.get("FAKE_DB")
    if from_env and mode == DataSource.FAKE and own and name != own:
        raise DataModeError(f"DATABASE_URL names {name!r} but this folder's FAKE_DB is {own!r}")
    if conn is None:
        with psycopg.connect(url, connect_timeout=10) as fresh:
            counts = row_counts(fresh)
    else:
        counts = row_counts(conn)
    if mode != DataSource.FAKE and counts[DataSource.FAKE]:
        raise DataModeError(f"{counts[DataSource.FAKE]} fake rows in {name}; refusing to start in {mode}")
    line = (f"DATA_MODE={mode} db={name} rows: "
            + " ".join(f"{k}={v}" for k, v in counts.items()))
    print(line, flush=True)
    return line


def connect(url: str | None = None, **kwargs):
    """A connection that returns dict rows. Times come back in UTC."""
    kwargs.setdefault("row_factory", dict_row)
    kwargs.setdefault("connect_timeout", 10)
    kwargs.setdefault("options", "-c timezone=UTC")
    return psycopg.connect(url or database_url(), **kwargs)


def _looks_fake(table: str, row: dict) -> bool:
    if table == "residents" and str(row.get("last_name", "")).startswith(FAKE_LAST_NAME):
        return True
    return any(TABLES[table][k] == "uuid" and str(v).startswith(FAKE_ID_PREFIX)
               for k, v in row.items() if v is not None)


def insert(conn, table: str, row: dict, mode: str | None = None) -> dict:
    """The one way to write a row. Stamps data_source and refuses a mode mismatch."""
    if table not in TABLES:
        raise ValueError(f"unknown table {table!r}")
    unknown = set(row) - set(TABLES[table])
    if unknown:
        raise ValueError(f"{table} has no columns {sorted(unknown)}")
    for key, value in row.items():
        enum = ENUM_COLUMNS.get((table, key))
        if enum and value is not None:
            enum(value)  # raises ValueError on a value the contract doesn't list
    mode = data_mode(mode)
    name = conn.info.dbname
    if not name.startswith(FAKE_PREFIX) and (_looks_fake(table, row)
                                             or row.get("data_source") == DataSource.FAKE):
        raise DataModeError(f"refusing to write a fake row to {name}")
    check_mode_matches(mode, name)
    row = dict(row)
    if table in DATA_SOURCE_TABLES:
        if row.setdefault("data_source", str(mode)) != mode:
            raise DataModeError(f"{table}: data_source={row['data_source']} under DATA_MODE={mode}")
    for key, value in row.items():
        if TABLES[table][key] == "jsonb" and value is not None:
            row[key] = Jsonb(value)
    query = sql.SQL("insert into {} ({}) values ({}) returning *").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, row)),
        sql.SQL(", ").join(sql.Placeholder() * len(row)))
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, list(row.values()))
        return cur.fetchone()


def emit_event(conn, event: dict) -> Event:
    """Check an event, store it in call_events (not turn.partial) and notify listeners."""
    parsed = parse_event(event)
    if parsed.data_source != data_mode():
        raise DataModeError(f"a {parsed.data_source} event under DATA_MODE={data_mode()}")
    body = parsed.model_dump(mode="json")
    if parsed.type != "turn.partial":
        insert(conn, "call_events", {"call_id": parsed.call_id, "at": parsed.at,
                                     "type": parsed.type, "payload": body})
    conn.execute("select pg_notify('call_events', %s)", [json.dumps(body)])
    return parsed


# ---------- family update mode: a rule in code, never a model ----------

_STRICTNESS = {UpdateMode.NORMAL: 0, UpdateMode.QUIET: 1, UpdateMode.HOLD: 2}


def family_mode_rule(urgent_last_7d: bool, flag_new: bool, open_same_day_or_trend: bool,
                     staff_mode: str | None = None, previous_mode: str | None = None) -> UpdateMode:
    if urgent_last_7d or staff_mode == UpdateMode.HOLD:
        computed = UpdateMode.HOLD
    elif flag_new or open_same_day_or_trend:
        computed = UpdateMode.QUIET
    else:
        computed = UpdateMode.NORMAL
    mode = max(computed, UpdateMode(staff_mode or UpdateMode.NORMAL), key=_STRICTNESS.get)
    if mode == UpdateMode.NORMAL and previous_mode == UpdateMode.HOLD:
        return UpdateMode.QUIET  # the first note after a hold is always quiet
    return mode


def family_update_mode(conn, resident_id, now: dt.datetime | None = None) -> UpdateMode:
    """The mode for the note due at `now`, from the resident's alerts, flags and staff setting."""
    now = now or dt.datetime.now(dt.UTC)
    monday = now.date() - dt.timedelta(days=now.weekday())
    args = {"r": resident_id, "now": now, "since": now - dt.timedelta(days=7), "monday": monday,
            "urgent": AlertLevel.URGENT, "new": FlagStatus.NEW, "closed": AlertStatus.CLOSED,
            "watching": [AlertLevel.SAME_DAY, AlertLevel.WEEKLY_TREND], "staff": SetBy.STAFF}
    with conn.cursor(row_factory=psycopg.rows.tuple_row) as cur:
        cur.execute("""
            select
              exists (select 1 from alerts where resident_id = %(r)s and level = %(urgent)s
                      and created_at > %(since)s and created_at <= %(now)s),
              exists (select 1 from clinician_flags where resident_id = %(r)s and status = %(new)s),
              exists (select 1 from alerts where resident_id = %(r)s and status <> %(closed)s
                      and level = any(%(watching)s)),
              (select mode from family_update_status
                where resident_id = %(r)s and set_by = %(staff)s),
              (select mode from family_updates where resident_id = %(r)s
                and week_of < %(monday)s order by week_of desc limit 1)""", args)
        return family_mode_rule(*cur.fetchone())
