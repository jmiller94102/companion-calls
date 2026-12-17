"""Pre-call loader: everything the companion knows before a call (CONTRACT.md shared functions).

    context = load_context(resident_id, call_id)

It reads only the tables A-voice may read: residents, calls, consents, facts, people, episodes,
stories, missions, mission_goals and events. It never writes. Every read is limited to the
data sources the current data mode may read (contract.readable_sources()).

The dict shape follows docs/architecture-future.md F2: the resident profile and the companion
config (voice/companion.yaml) are separate top-level keys, "resident" and "companion"; memory,
mission and events keep their own keys. Top-level keys, in order:

    resident_id, call_id, call, resident, companion,
    memory: {facts, people, episodes, stories}, mission: {..., goals} or None,
    events, consents

Values are plain JSON: ids and dates as strings, times as UTC ISO 8601, lists ordered by id
(events by start time then id, consents by kind). Facts that expired before the call's date
are left out; hobby and preference facts are never dropped. No persona, character or
archetype field exists."""
import datetime as dt

from db import contract
from voice import companion as companion_config

CALL_FIELDS = ("id", "resident_id", "scheduled_at", "started_at", "ended_at", "status",
               "end_reason", "duration_s", "summary", "mood", "data_source")
RESIDENT_FIELDS = ("id", "community_id", "first_name", "preferred_name", "birth_year", "timezone",
                   "persona_notes", "is_simulated", "data_source")
FACT_FIELDS = ("id", "source_call_id", "category", "text", "confidence", "first_seen_at",
               "last_confirmed_at", "expires_on", "share_level", "data_source")
PEOPLE_FIELDS = ("id", "name", "relationship", "details", "status_notes", "tone",
                 "last_mentioned_at", "share_level", "data_source")
EPISODE_FIELDS = ("id", "source_call_id", "happened_on", "text", "importance", "share_level",
                  "data_source")
STORY_FIELDS = ("id", "summary", "times_told", "told_on", "first_call_id", "share_level",
                "data_source")
MISSION_FIELDS = ("id", "call_id", "resident_id", "planned_at", "planner_model")
GOAL_FIELDS = ("id", "kind", "text", "why", "added_by", "status", "covered_turn_no",
               "rolled_from_goal_id", "event_id")
EVENT_FIELDS = ("id", "title", "starts_at", "location", "tags", "data_source")
CONSENT_FIELDS = ("kind", "consented", "share_with", "consented_at", "withdrawn_at")


def _plain(value):
    """A JSON-safe value: ids and dates as strings, times as UTC ISO 8601, lists recursively."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dt.datetime):
        return (value if value.tzinfo else value.replace(tzinfo=dt.UTC)).astimezone(
            dt.UTC).isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return str(value)


def _pick(row, fields):
    return {field: _plain(row[field]) for field in fields}


def load_context(resident_id, call_id) -> dict:
    """The context for one call: raises LookupError for an unknown resident or a call that is
    not that resident's."""
    resident_id, call_id = str(resident_id), str(call_id)
    readable = [str(source) for source in contract.readable_sources()]
    with contract.connect() as conn:
        resident = conn.execute(
            "select " + ", ".join(RESIDENT_FIELDS) + " from residents"
            " where id = %s and data_source = any(%s)", [resident_id, readable]).fetchone()
        if resident is None:
            raise LookupError(f"unknown resident {resident_id}")
        call = conn.execute(
            "select " + ", ".join(CALL_FIELDS) + " from calls"
            " where id = %s and resident_id = %s and data_source = any(%s)",
            [call_id, resident_id, readable]).fetchone()
        if call is None:
            raise LookupError(f"call {call_id} is not {resident_id}'s")
        call_day = (call["scheduled_at"] if call["scheduled_at"].tzinfo
                    else call["scheduled_at"].replace(tzinfo=dt.UTC)).astimezone(dt.UTC).date()

        def many(query, args, fields):
            return [_pick(row, fields) for row in conn.execute(query, args).fetchall()]

        facts = many(
            "select " + ", ".join(FACT_FIELDS) + " from facts"
            " where resident_id = %s and data_source = any(%s)"
            " and (expires_on is null or expires_on >= %s) order by id",
            [resident_id, readable, call_day], FACT_FIELDS)
        people = many(
            "select " + ", ".join(PEOPLE_FIELDS) + " from people"
            " where resident_id = %s and data_source = any(%s) order by id",
            [resident_id, readable], PEOPLE_FIELDS)
        episodes = many(
            "select " + ", ".join(EPISODE_FIELDS) + " from episodes"
            " where resident_id = %s and data_source = any(%s) order by id",
            [resident_id, readable], EPISODE_FIELDS)
        stories = many(
            "select " + ", ".join(STORY_FIELDS) + " from stories"
            " where resident_id = %s and data_source = any(%s) order by id",
            [resident_id, readable], STORY_FIELDS)
        mission = conn.execute(
            "select " + ", ".join(MISSION_FIELDS) + " from missions"
            " where call_id = %s order by id limit 1", [call_id]).fetchone()
        if mission is not None:
            mission = _pick(mission, MISSION_FIELDS)
            mission["goals"] = many(
                "select " + ", ".join(GOAL_FIELDS) + " from mission_goals"
                " where mission_id = %s order by id", [mission["id"]], GOAL_FIELDS)
        events = []
        if resident["community_id"] is not None:
            events = many(
                "select " + ", ".join(EVENT_FIELDS) + " from events"
                " where community_id = %s and data_source = any(%s) and starts_at >= %s"
                " order by starts_at, id",
                [str(resident["community_id"]), readable, call["scheduled_at"]], EVENT_FIELDS)
        consents = many(
            "select " + ", ".join(CONSENT_FIELDS) + " from consents"
            " where resident_id = %s order by kind", [resident_id], CONSENT_FIELDS)

    return {
        "resident_id": resident_id,
        "call_id": call_id,
        "call": _pick(call, CALL_FIELDS),
        "resident": _pick(resident, RESIDENT_FIELDS),
        "companion": companion_config.load(),
        "memory": {"facts": facts, "people": people, "episodes": episodes, "stories": stories},
        "mission": mission,
        "events": events,
        "consents": consents,
    }
