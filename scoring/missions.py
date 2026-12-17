"""The planner: plan_mission(resident_id, call_id) -> mission_id (CONTRACT.md shared functions).

Before each call, plain code builds a short checklist from her records: no model, no network,
no clock (planned_at is the call's scheduled_at), so the same records always give the same
mission. The open goals of her previous mission roll over first (the old row becomes
rolled_over, the new row is added_by rollover with rolled_from_goal_id); then the planner adds
its own goals, up to MAX_GOALS in all, in this order:
  - wellbeing: ask how she slept and how she is feeling today;
  - health: ask whether her medicines are sorted for the week;
  - social: ask how the person she mentioned most recently is doing (within RECENT_DAYS);
  - event: the earliest community event within EVENT_HORIZON that is not already a goal;
  - followup: follow up on the latest episode she told her about (within RECENT_DAYS).
Calling it again for the same call returns the same mission id and writes nothing. An unknown
call, or a call that is another resident's, raises LookupError.
"""
import datetime as dt

from db import contract

PLANNER_MODEL = "plain-rules-v1"
MAX_GOALS = 6
EVENT_HORIZON = dt.timedelta(days=7)
RECENT_DAYS = 14


def _utc(value: dt.datetime) -> dt.datetime:
    return (value if value.tzinfo else value.replace(tzinfo=dt.UTC)).astimezone(dt.UTC)


def _planner_goals(conn, resident_id, call, event_ids: set) -> list[dict]:
    """The planner's own goals for this call, in order (not yet cut to MAX_GOALS)."""
    when = _utc(call["scheduled_at"])
    day = when.date()
    goals = [
        {"kind": contract.GoalKind.WELLBEING,
         "text": "Ask how she slept and how she is feeling today",
         "why": "A gentle check-in at the start of every call"},
        {"kind": contract.GoalKind.HEALTH,
         "text": "Ask whether her medicines are sorted for the week",
         "why": "A routine health check"},
    ]
    person = conn.execute(
        "select name from people where resident_id = %s and last_mentioned_at is not null"
        " and last_mentioned_at >= %s and last_mentioned_at <= %s"
        " order by last_mentioned_at desc, id limit 1",
        [resident_id, when - dt.timedelta(days=RECENT_DAYS), when]).fetchone()
    if person is not None:
        goals.append({"kind": contract.GoalKind.SOCIAL,
                      "text": f"Ask how {person['name']} is doing",
                      "why": f"She mentioned {person['name']} recently"})
    if call["community_id"] is not None:
        for event in conn.execute(
                "select id, title, starts_at from events where community_id = %s"
                " and starts_at >= %s and starts_at <= %s order by starts_at, id",
                [call["community_id"], when, when + EVENT_HORIZON]).fetchall():
            if event["id"] in event_ids:
                continue  # a goal (usually a rolled-over one) already carries this event
            goals.append({"kind": contract.GoalKind.EVENT, "text": event["title"],
                          "why": f"Coming up on {_utc(event['starts_at']):%A}",
                          "event_id": event["id"]})
            break
    episode = conn.execute(
        "select text, happened_on from episodes where resident_id = %s"
        " and happened_on is not null and happened_on >= %s and happened_on <= %s"
        " order by happened_on desc, id desc limit 1",
        [resident_id, day - dt.timedelta(days=RECENT_DAYS), day]).fetchone()
    if episode is not None:
        goals.append({"kind": contract.GoalKind.FOLLOWUP,
                      "text": f"Follow up on what she told you about: {episode['text']}",
                      "why": f"She shared it on {episode['happened_on']}"})
    return goals


def plan_mission(resident_id, call_id) -> str:
    """Plan the mission for one call (see the module docstring). Returns the mission id."""
    resident_id, call_id = str(resident_id), str(call_id)
    with contract.connect() as conn:
        call = conn.execute(
            "select c.id, c.resident_id, c.scheduled_at, r.community_id from calls c"
            " join residents r on r.id = c.resident_id"
            " where c.id = %s and c.resident_id = %s", [call_id, resident_id]).fetchone()
        if call is None:
            raise LookupError(f"call {call_id} is not {resident_id}'s")
        existing = conn.execute("select id from missions where call_id = %s",
                                [call_id]).fetchone()
        if existing is not None:
            return str(existing["id"])
        mission = contract.insert(conn, "missions", {
            "call_id": call_id, "resident_id": resident_id,
            "planned_at": call["scheduled_at"], "planner_model": PLANNER_MODEL})
        count, event_ids = 0, set()
        previous = conn.execute(
            "select m.id from missions m join calls c on c.id = m.call_id"
            " where m.resident_id = %s and c.scheduled_at < %s"
            " order by c.scheduled_at desc limit 1",
            [resident_id, call["scheduled_at"]]).fetchone()
        if previous is not None:
            for goal in conn.execute(
                    "select * from mission_goals where mission_id = %s and status = %s"
                    " order by id", [previous["id"], contract.GoalStatus.OPEN]).fetchall():
                if count >= MAX_GOALS:
                    break
                contract.insert(conn, "mission_goals", {
                    "mission_id": mission["id"], "kind": goal["kind"], "text": goal["text"],
                    "why": goal["why"], "added_by": contract.GoalAddedBy.ROLLOVER,
                    "status": contract.GoalStatus.OPEN,
                    "rolled_from_goal_id": goal["id"], "event_id": goal["event_id"]})
                conn.execute("update mission_goals set status = %s where id = %s",
                             [contract.GoalStatus.ROLLED_OVER, goal["id"]])
                if goal["event_id"] is not None:
                    event_ids.add(goal["event_id"])
                count += 1
        for goal in _planner_goals(conn, resident_id, call, event_ids):
            if count >= MAX_GOALS:
                break
            contract.insert(conn, "mission_goals", {
                "mission_id": mission["id"], "added_by": contract.GoalAddedBy.PLANNER,
                "status": contract.GoalStatus.OPEN, **goal})
            count += 1
        conn.commit()
        return str(mission["id"])
