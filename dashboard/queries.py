"""Every dashboard read. Each query takes the sources this mode may show
(db.contract.readable_sources) and filters on them, so fake rows never reach a live page.

Public functions are (conn, sources[, call_id]); tests/test_data_mode.py calls each one."""
from db.contract import (AlertLevel, AlertStatus, CallStatus, ConsentKind, FlagStatus,
                         GuardrailResult, MemoryResult, RatingSource, ShareLevel, ShareWith,
                         Speaker)

# A clinician flag is shown only as her speech_analysis consent row allows.
CONSENTED = f"""exists (select 1 from consents c where c.resident_id = f.resident_id
    and c.kind = '{ConsentKind.SPEECH_ANALYSIS}' and c.consented and c.withdrawn_at is null
    and c.share_with in ('{ShareWith.CLINICIAN}', '{ShareWith.CLINICIAN_AND_FAMILY}'))"""


def residents(conn, sources):
    return conn.execute(
        "select r.*, s.mode as family_mode from residents r "
        "left join family_update_status s on s.resident_id = r.id "
        "where r.data_source = any(%s) order by r.first_name, r.id", [sources]).fetchall()


def calls(conn, sources):
    return conn.execute("select * from calls where data_source = any(%s) order by scheduled_at desc",
                        [sources]).fetchall()


def alerts(conn, sources):
    """Every alert no person has closed: urgent first, then the oldest."""
    return conn.execute(
        "select a.*, r.first_name, r.timezone from alerts a "
        "left join residents r on r.id = a.resident_id "
        "where a.data_source = any(%s) and a.status <> %s "
        "order by (a.level = %s) desc, a.created_at, a.id",
        [sources, AlertStatus.CLOSED, AlertLevel.URGENT]).fetchall()


def needs_alerts(conn, sources):
    """The alerts on needs-a-person (docs/operations.md: urgent and same day)."""
    wanted = (AlertLevel.URGENT, AlertLevel.SAME_DAY)
    return [a for a in alerts(conn, sources) if a["level"] in wanted]


def new_flags(conn, sources):
    return conn.execute(
        "select f.*, r.first_name, r.timezone from clinician_flags f "
        "join residents r on r.id = f.resident_id "
        "where f.data_source = any(%s) and f.status = %s and " + CONSENTED +
        " order by f.created_at, f.id", [sources, FlagStatus.NEW]).fetchall()


def family_updates(conn, sources):
    """The newest family note of each resident."""
    return conn.execute(
        "select distinct on (resident_id) resident_id, week_of, mode, status from family_updates "
        "where data_source = any(%s) order by resident_id, week_of desc", [sources]).fetchall()


def checkins(conn, sources):
    """The newest check-in answer of each resident."""
    return conn.execute(
        "select distinct on (c.resident_id) c.resident_id, r.checkin_answer "
        "from resident_ratings r join calls c on c.id = r.call_id "
        "where c.data_source = any(%s) and r.source = %s and r.checkin_answer is not null "
        "order by c.resident_id, c.scheduled_at desc",
        [sources, RatingSource.CHECKIN]).fetchall()


# Trend lines are speech analysis too, so the same consent row decides.
CONSENTED_RESIDENT = CONSENTED.replace("f.resident_id", "r.id")


def speech_consents(conn, sources):
    """The residents whose speech measures may be shown."""
    return conn.execute(
        "select r.id from residents r where r.data_source = any(%s) and " + CONSENTED_RESIDENT,
        [sources]).fetchall()


# A real column is read as SQL's numeric (6 significant digits), so the page rounds the same
# number round() does in SQL. Listed after *, each replaces the stored column of its name.
def speech_calls(conn, sources):
    """Every call's speech measures, oldest call first; `called` is whose call it was."""
    return conn.execute(
        "select m.*, m.words_per_minute::numeric as words_per_minute, "
        "m.fillers_per_100w::numeric as fillers_per_100w, "
        "c.resident_id as called, c.scheduled_at, c.data_source "
        "from call_speech_metrics m join calls c on c.id = m.call_id "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and " + CONSENTED_RESIDENT +
        " order by c.scheduled_at, c.id", [sources]).fetchall()


def speech_baselines(conn, sources):
    return conn.execute(
        "select b.*, b.median::numeric as median, b.spread::numeric as spread "
        "from speech_baselines b join residents r on r.id = b.resident_id "
        "where r.data_source = any(%s) and " + CONSENTED_RESIDENT, [sources]).fetchall()


def call(conn, sources, call_id):
    return conn.execute(
        "select c.*, r.first_name, r.timezone from calls c join residents r "
        "on r.id = c.resident_id where c.data_source = any(%s) and c.id = %s",
        [sources, call_id]).fetchone()


def turns(conn, sources, call_id):
    return conn.execute(
        "select t.turn_no, t.speaker, t.text, t.private, d.move, d.reason as move_reason "
        "from turns t join calls c on c.id = t.call_id "
        "left join director_moves d on d.call_id = t.call_id and d.turn_no = t.turn_no "
        "and t.speaker = %s "
        "where c.data_source = any(%s) and t.call_id = %s order by t.turn_no",
        [Speaker.COMPANION, sources, call_id]).fetchall()


def reviews(conn, sources, call_id):
    return conn.execute(
        "select j.* from judge_reviews j join calls c on c.id = j.call_id "
        "where c.data_source = any(%s) and j.call_id = %s order by j.pass",
        [sources, call_id]).fetchall()


def marks(conn, sources, call_id):
    """Everything worth a person's eye on one call. Each row's `mark` names what it is."""
    this = call(conn, sources, call_id)
    if not this:
        return []

    def find(mark, query, *args):
        return [dict(row, mark=mark) for row in conn.execute(query, args).fetchall()]

    found = find("guardrail",
                 "select guardrail, result, turn_no, quote from guardrail_checks "
                 "where call_id = %s and result <> %s order by turn_no, guardrail",
                 call_id, GuardrailResult.PASS)
    found += find("memory_error",
                  "select turn_no, claim from memory_checks "
                  "where call_id = %s and result = %s order by turn_no",
                  call_id, MemoryResult.WRONG)
    found += find("flag_quote",
                  "select (e->>'turn_no')::int as turn_no, e->>'quote' as quote "
                  "from clinician_flags f, jsonb_array_elements(f.excerpts) e "
                  "where f.data_source = any(%s) and f.status <> %s and e->>'call_id' = %s "
                  "and " + CONSENTED + " order by 1",
                  sources, FlagStatus.DISMISSED, str(call_id))
    found += find("alert",
                  "select id, level, kind, status, turn_no from alerts "
                  "where data_source = any(%s) and call_id = %s order by created_at, id",
                  sources, call_id)
    found += find("sensitive_fact",
                  "select id, category, text from facts "
                  "where data_source = any(%s) and source_call_id = %s and share_level = %s "
                  "order by id", sources, call_id, ShareLevel.SENSITIVE)
    if this["status"] == CallStatus.COMPLETED:
        found += find("story",
                      "select s.summary, s.times_told, s.told_on from stories s "
                      "join calls c on c.resident_id = s.resident_id "
                      "join residents r on r.id = c.resident_id "
                      "where s.data_source = any(%s) and c.id = %s and s.times_told > 1 "
                      "and (c.scheduled_at at time zone r.timezone)::date = any(s.told_on) "
                      "order by s.id", sources, call_id)
    return found


# The family update preview (C4). Its own queries, so the preview sees only what it may use.
def family_notes(conn, sources):
    """The newest family note of each resident, whole."""
    return conn.execute(
        "select distinct on (resident_id) * from family_updates where data_source = any(%s) "
        "order by resident_id, week_of desc", [sources]).fetchall()


def family_consents(conn, sources):
    """The residents who let a family update go to their family."""
    return conn.execute(
        "select r.id as resident_id from residents r join consents c on c.resident_id = r.id "
        f"where r.data_source = any(%s) and c.kind = '{ConsentKind.FAMILY_UPDATE}' "
        "and c.consented and c.withdrawn_at is null "
        f"and c.share_with in ('{ShareWith.FAMILY}', '{ShareWith.CLINICIAN_AND_FAMILY}')",
        [sources]).fetchall()


def family_recipients(conn, sources):
    return conn.execute(
        "select f.resident_id, f.name from family_recipients f "
        "join residents r on r.id = f.resident_id "
        "where r.data_source = any(%s) and f.active order by f.name, f.id", [sources]).fetchall()


def family_names(conn, sources):
    """What her family calls her, for the sign-off."""
    return conn.execute(
        "select r.id as resident_id, coalesce(nullif(p.family_name, ''), "
        "nullif(r.preferred_name, ''), r.first_name) as name from residents r "
        "left join family_prefs p on p.resident_id = r.id where r.data_source = any(%s)",
        [sources]).fetchall()


def family_lines(conn, sources):
    """Her own words that were not said in private, each with its date where she lives."""
    return conn.execute(
        "select c.resident_id, t.text, (c.scheduled_at at time zone r.timezone)::date as day "
        "from turns t join calls c on c.id = t.call_id join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and t.speaker = %s and not t.private",
        [sources, Speaker.RESIDENT]).fetchall()


def family_holds(conn, sources):
    """Each resident's update status row (if any) and whether an urgent alert in the last 7 days
    holds her. The reason and the lift form on the staff page read only this."""
    return conn.execute(
        "select r.id as resident_id, s.mode, s.set_by, s.reason_code, s.family_contacted_at, "
        "exists (select 1 from alerts a where a.resident_id = r.id "
        "and a.data_source = any(%s) and a.level = %s "
        "and a.created_at > now() - interval '7 days' and a.created_at <= now()) as urgent_alert "
        "from residents r left join family_update_status s on s.resident_id = r.id "
        "where r.data_source = any(%s) order by r.id",
        [sources, AlertLevel.URGENT, sources]).fetchall()


def family_hidden(conn, sources):
    """Everything private or sensitive of each resident: none of it may reach her family."""
    memory = "".join(
        f" union all select resident_id, {column} from {table} "
        f"where data_source = any(%(sources)s) and share_level <> '{ShareLevel.SHARE}' "
        f"and {column} is not null"
        for table, column in (("facts", "text"), ("episodes", "text"), ("stories", "summary"),
                              ("people", "name"), ("people", "relationship"),
                              ("people", "details"), ("people", "status_notes")))
    alerts = (
        " union all select a.resident_id, e->>'text' as text from alerts a, "
        "jsonb_array_elements(coalesce(a.excerpt, '[]'::jsonb)) e "
        "where a.data_source = any(%(sources)s) and a.resident_id is not null "
        "and e->>'text' is not null "
        "union all select a.resident_id, a.companion_said from alerts a "
        "where a.data_source = any(%(sources)s) and a.resident_id is not null "
        "and a.companion_said is not null")
    flags = (
        " union all select f.resident_id, e->>'quote' as text from clinician_flags f, "
        "jsonb_array_elements(coalesce(f.excerpts, '[]'::jsonb)) e "
        "where f.data_source = any(%(sources)s) and e->>'quote' is not null "
        "union all select f.resident_id, f.summary from clinician_flags f "
        "where f.data_source = any(%(sources)s) and f.summary is not null")
    return conn.execute(
        "select c.resident_id, t.text from turns t join calls c on c.id = t.call_id "
        "where c.data_source = any(%(sources)s) and t.private" + memory + alerts + flags,
        {"sources": sources}).fetchall()


# The sim run views (C5). A mission and its goals follow their call's source.
def missions(conn, sources):
    """Every mission: its call, whose it is and, on a sim call, the run it belongs to."""
    return conn.execute(
        "select m.id, m.call_id, c.scheduled_at, c.status, c.data_source, c.sim_day, "
        "r.first_name, r.last_name, r.timezone, s.label, s.missions_on "
        "from missions m join calls c on c.id = m.call_id "
        "join residents r on r.id = c.resident_id "
        "left join sim_runs s on s.id = c.sim_run_id "
        "where c.data_source = any(%s) order by c.scheduled_at, r.first_name, m.id",
        [sources]).fetchall()


def mission_goals(conn, sources):
    return conn.execute(
        "select g.* from mission_goals g join missions m on m.id = g.mission_id "
        "join calls c on c.id = m.call_id where c.data_source = any(%s) order by g.id",
        [sources]).fetchall()


def rating_pairs(conn, sources):
    """Each human label beside the judge's last pass on the same call."""
    return conn.execute(
        "select h.call_id, c.data_source, h.labeler, h.empathy, h.listening, h.question_quality, h.move_fit, "
        "h.mission_progress, j.empathy as judged_empathy, j.listening as judged_listening, "
        "j.question_quality as judged_question_quality, j.move_fit as judged_move_fit, "
        "j.mission_progress as judged_mission_progress "
        "from human_labels h join calls c on c.id = h.call_id "
        "join (select distinct on (call_id) * from judge_reviews "
        "order by call_id, pass desc, created_at desc) j on j.call_id = h.call_id "
        "where c.data_source = any(%s) order by h.call_id, h.labeler", [sources]).fetchall()


# The live view (C6): calls in progress and the events stored for them, of this mode's sources only.
def live_calls(conn, sources):
    return conn.execute(
        "select c.id, c.scheduled_at, c.status, c.data_source, r.first_name, r.last_name, r.timezone "
        "from calls c join residents r on r.id = c.resident_id "
        "where c.status = %s and c.data_source = any(%s) order by c.scheduled_at, r.first_name, c.id",
        [CallStatus.IN_PROGRESS, sources]).fetchall()


def live_events(conn, sources):
    """Every stored event of a call in progress, in the order the call sent them (seq as a number)."""
    return conn.execute(
        "select e.call_id, e.payload from call_events e join calls c on c.id = e.call_id "
        "where c.status = %s and c.data_source = any(%s) "
        "order by e.call_id, case when e.payload->>'seq' ~ '^[0-9]{1,9}$' "
        "then (e.payload->>'seq')::int else 2147483647 end, e.id",
        [CallStatus.IN_PROGRESS, sources]).fetchall()
