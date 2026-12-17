"""Missions and event nudges in calls (milestone A7): nudges(context, turns) in plain code.

    nudges(context, turns) -> list of nudges the companion may still make on this call

A nudge is {"type": <NudgeType>, "id": <goal or event id>, "text": <words to bring up>}:
  - one "goal" nudge for each open goal of context["mission"] (covered, rolled over and
    dropped goals are done), in the order the context gives them;
  - one "event" nudge for each upcoming event of context["events"] whose start is at most
    EVENT_HORIZON after the call's scheduled_at, unless a mission goal already points at that
    event (then the goal carries it) or a turn already names the event's title (then she
    raised it herself).
Goals come before events. No model, no network, no clock: the same context and turns always
give the same list, and the inputs are never changed. The companion weaves a nudge in only
when the talk leaves room for it (docs/plan.md: the companion follows her lead).
"""
import datetime as dt
import re
from enum import StrEnum

from db import contract
from voice.director import DECLINE

EVENT_HORIZON = dt.timedelta(days=7)


class NudgeType(StrEnum):
    GOAL = "goal"
    EVENT = "event"


def _when(value):
    """An ISO 8601 string or datetime as an aware UTC datetime."""
    if isinstance(value, dt.datetime):
        moment = value
    else:
        moment = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (moment if moment.tzinfo else moment.replace(tzinfo=dt.UTC)).astimezone(dt.UTC)


def _nudge(nudge_type, row, text):
    return {"type": str(nudge_type), "id": str(row["id"]), "text": str(text)}


def _mentioned(turns, title):
    """True if any turn's text names the event's title as whole words, whatever the case."""
    pattern = re.compile(r"(?<!\w)" + r"\s+".join(re.escape(word) for word in title.split())
                         + r"(?!\w)", re.I)
    return any(pattern.search(str(turn.get("text", ""))) for turn in turns or [])


def _event_nudges(context, events, event_goal_ids, turns):
    """The event nudges: upcoming within the horizon, not carried by a goal, not raised yet."""
    call = context.get("call") or {}
    now = _when(call.get("scheduled_at")) if call.get("scheduled_at") else None
    if now is None:
        return []
    out = []
    for event in events:
        if str(event.get("id")) in event_goal_ids:
            continue
        starts_at = event.get("starts_at")
        if starts_at is None or not (now <= _when(starts_at) <= now + EVENT_HORIZON):
            continue
        title = str(event.get("title", "")).strip()
        if not title or _mentioned(turns, title):
            continue
        out.append(_nudge(NudgeType.EVENT, event, title))
    return out


def nudges(context, turns):
    """The nudges left on this call, goals first then events; the inputs are not changed."""
    context = context or {}
    turns = list(turns or [])
    mission = context.get("mission") or {}
    goals = mission.get("goals") or []
    events = context.get("events") or []
    event_goal_ids = {str(goal["event_id"]) for goal in goals if goal.get("event_id")}
    out = []
    for goal in goals:
        if goal.get("status") == contract.GoalStatus.OPEN:
            out.append(_nudge(NudgeType.GOAL, goal, goal.get("text", "")))
    out.extend(_event_nudges(context, events, event_goal_ids, turns))
    return out


def next_nudge(context, turns):
    """At most one gentle nudge for this call, or None (the good sample's one-at-a-time
    agenda). Plain code, deterministic, inputs not changed:
      - None if she declined anything in this call (voice.director.DECLINE): let it go;
      - else the first event nudge (upcoming within EVENT_HORIZON, not carried by a goal, not
        already named by her);
      - else the first open goal whose id is not already in a turn's mission_goal_id (a goal
        already raised is not raised again).
    nudges() above stays the full list; this picks one intention for the prompt's brief."""
    context = context or {}
    turns = list(turns or [])
    for turn in turns:
        if (str(turn.get("speaker")) == str(contract.Speaker.RESIDENT)
                and DECLINE.search(str(turn.get("text", "")))):
            return None
    mission = context.get("mission") or {}
    goals = mission.get("goals") or []
    events = context.get("events") or []
    event_goal_ids = {str(goal["event_id"]) for goal in goals if goal.get("event_id")}
    found = _event_nudges(context, events, event_goal_ids, turns)
    if found:
        return found[0]
    raised = {str(turn.get("mission_goal_id")) for turn in turns if turn.get("mission_goal_id")}
    for goal in goals:
        if goal.get("status") == contract.GoalStatus.OPEN and str(goal.get("id")) not in raised:
            return _nudge(NudgeType.GOAL, goal, goal.get("text", ""))
    return None
