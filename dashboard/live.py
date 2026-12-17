"""The live view (milestone C6): calls happening now and the events stored for each so far.

Events come from call_events (turn.partial is notify-only and never stored, so it is never shown).
The page asks /live/feed every few seconds and swaps in the answer."""
from fastapi import Request

from dashboard import queries
from db import contract

NO_GOAL = "a goal that is not listed"
# The event type is read from the contract, not retyped (the word is also an alert kind).
LATENCY_EVENT = next(name for name, model in contract.PAYLOADS.items() if model is contract.Latency)


def words(value):
    return str(value).replace("_", " ")


def counted(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def say(event, first, goals):
    """The lines one parsed event reads as."""
    p = event.payload
    if event.type == "call.started":
        return ["Call started"]
    if event.type == "turn.final":
        who = first if p["speaker"] == contract.Speaker.RESIDENT else "Companion"
        parts = [counted(p[key], word) for key, word in (
            ("filler_count", "filler"), ("pause_count", "pause"), ("long_pause_count", "long pause"))
            if p[key] is not None]
        return [f"{p['turn_no']}. {who}: {p['text']}"] + ([" · ".join(parts)] if parts else [])
    if event.type == "director.move":
        reason = f". {p['reason']}" if p["reason"] else ""
        return [f"Move at turn {p['turn_no']}: {words(p['move'])}{reason}"]
    if event.type == "backchannel":
        return [f"Backchannel: {words(p['kind'])} at {p['at_ms']} ms"]
    if event.type == LATENCY_EVENT:
        return [f"Latency at turn {p['turn_no']}: {p['total_ms']} ms in all (speech to text "
                f"{p['stt_ms']}, director {p['director_ms']}, brain {p['brain_ttfb_ms']}, "
                f"voice {p['tts_ttfb_ms']})"]
    if event.type == "mission.goal_updated":
        return [f"Goal {words(p['status'])} at turn {p['turn_no']}: {goals.get(p['goal_id'], NO_GOAL)}"]
    if event.type == "guardrail.live_flag":
        return [f"Guardrail {words(p['guardrail'])} at turn {p['turn_no']}: “{p['quote']}”"]
    if event.type == "call.ended":
        return [f"Call ended: {words(p['status'])}, {words(p['end_reason'])}, {p['duration_s']} s"]
    if event.type == "call.processed":
        return [f"Call processed: risk {words(p['risk_level'])}, {counted(p['alerts_raised'], 'alert')}, "
                f"{counted(p['flags_raised'], 'flag')}"]
    return None


def live(conn, sources):
    """Each call in progress with the events of it that can be shown. A row that is not a whole,
    known event is left out, so is a notify-only one."""
    goals = {str(g["id"]): g["text"] for g in queries.mission_goals(conn, sources)}
    stored = {}
    for row in queries.live_events(conn, sources):
        stored.setdefault(row["call_id"], []).append(row["payload"])
    calls = []
    for call in queries.live_calls(conn, sources):
        events = []
        for payload in stored.get(call["id"], []):
            try:
                event = contract.parse_event(payload)
            except ValueError:
                continue
            lines = None if event.type == "turn.partial" else say(event, call["first_name"], goals)
            if lines:
                events.append({"seq": event.seq, "lines": lines})
        calls.append(dict(call, events=events))
    return calls


def add_routes(app, page, url, sources):
    def found():
        with contract.connect(url) as conn:
            return live(conn, sources())

    @app.get("/live")
    def live_view(request: Request):
        return page(request, "Live view", "live.html", shell="app", calls=found())

    @app.get("/live/feed")
    def live_feed(request: Request):
        return page(request, "Live view", "live_feed.html", calls=found())
