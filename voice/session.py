"""Saving a live call as it happens, and running the post-call job when it ends.

    session = CallSession(resident_id, call_id)   # marks the call in_progress, call.started
    log = pipeline.CallLog(on_turn=session.on_turn, on_move=session.on_move)
    ... pipeline.respond(..., log=log, on_flag=session.on_flag)
    session.end(log, status, end_reason)          # ended_at, duration_s, call.ended
    session.process()                             # scoring.postcall.process_call(call_id)

Only live rows are accepted: the resident and the call must both be data_source live. The
startup data-mode guard has already run in the caller. One connection is kept for the session
and closed by close(). Each turn and move is written (and its event emitted) the moment it is
finished, so the dashboard's live view and replay see the call as it happens."""
import datetime as dt

from db import contract
from voice import guardrails, pipeline


class CallSession:
    """One live call's database side: its row, its turns, its director moves, its events."""

    def __init__(self, resident_id, call_id):
        self.resident_id = str(resident_id)
        self.call_id = str(call_id)
        self.conn = contract.connect()
        call = self.conn.execute(
            "select c.id, c.status, c.started_at from calls c"
            " join residents r on r.id = c.resident_id"
            " where c.id = %s and c.resident_id = %s and c.data_source = %s"
            " and r.data_source = %s",
            [self.call_id, self.resident_id, contract.DataSource.LIVE,
             contract.DataSource.LIVE]).fetchone()
        if call is None:
            self.conn.close()
            raise LookupError(f"call {self.call_id} is not live resident {self.resident_id}'s")
        self.started_at = call["started_at"]
        if call["status"] != contract.CallStatus.IN_PROGRESS or self.started_at is None:
            now = dt.datetime.now(dt.UTC)
            self.started_at = self.started_at or now
            self.conn.execute(
                "update calls set status = %s, started_at = coalesce(started_at, %s)"
                " where id = %s",
                [contract.CallStatus.IN_PROGRESS, self.started_at, self.call_id])
            mission = self.conn.execute("select id from missions where call_id = %s",
                                        [self.call_id]).fetchone()
            self._event("call.started", {
                "resident_id": self.resident_id,
                "mission_id": str(mission["id"]) if mission is not None else None})
            self.conn.commit()
        self.on_flag = self._flag_writer()

    @property
    def next_turn_no(self):
        """The next turn number for this call: a reconnect continues after the saved turns."""
        row = self.conn.execute(
            "select coalesce(max(turn_no), 0) + 1 as n from turns where call_id = %s",
            [self.call_id]).fetchone()
        return row["n"]

    # ----- events -----
    def _event(self, kind, payload):
        seq = self.conn.execute("select count(*) as n from call_events where call_id = %s",
                                [self.call_id]).fetchone()["n"] + 1
        contract.emit_event(self.conn, {
            "v": 1, "type": kind, "call_id": self.call_id, "seq": seq,
            "at": dt.datetime.now(dt.UTC), "data_source": contract.data_mode(),
            "payload": payload})

    # ----- called by the pipeline as the call goes -----
    def on_turn(self, row):
        """One finished turn (a CallLog row): save it and announce turn.final."""
        try:
            contract.insert(self.conn, "turns", {"call_id": self.call_id, **row})
            self._event("turn.final", {
                key: row.get(key) for key in (
                    "turn_no", "speaker", "text", "started_ms", "ended_ms",
                    "filler_count", "pause_count", "long_pause_count")})
            self.conn.commit()
        except Exception as error:  # a save error must not end the call she is having
            self.conn.rollback()
            print(f"session: turn not saved: {type(error).__name__}", flush=True)

    def on_update(self, row):
        """A saved turn changed after it was written: its interrupted flag (she spoke over the
        companion), or a reply_delay_ms the caller learned later. Neither clears the other."""
        try:
            self.conn.execute(
                "update turns set reply_delay_ms = coalesce(%s, reply_delay_ms),"
                " interrupted = coalesce(%s, interrupted) where call_id = %s and turn_no = %s",
                [row.get("reply_delay_ms"), row.get("interrupted"), self.call_id, row["turn_no"]])
            self.conn.commit()
        except Exception as error:
            self.conn.rollback()
            print(f"session: turn update not saved: {type(error).__name__}", flush=True)

    def on_move(self, row):
        """One director move (a CallLog row): save it and announce director.move."""
        try:
            contract.insert(self.conn, "director_moves", {"call_id": self.call_id, **row})
            self._event("director.move", {
                key: row.get(key) for key in (
                    "turn_no", "move", "reason", "mission_goal_id", "latency_ms")})
            self.conn.commit()
        except Exception as error:
            self.conn.rollback()
            print(f"session: move not saved: {type(error).__name__}", flush=True)

    def _flag_writer(self):
        """An on_flag for the Brain: saves the live alert and event, then commits."""
        async def on_flag(finding, turn_no, quote, companion_said):
            try:
                alert_id = guardrails.record_flag(
                    self.conn, self.call_id, self.resident_id, turn_no, finding, quote,
                    companion_said)
                self.conn.commit()
                return alert_id
            except Exception:
                self.conn.rollback()
                raise
        return on_flag

    # ----- the call ends -----
    def end(self, log=None, status=contract.CallStatus.COMPLETED,
            end_reason=contract.EndReason.GOODBYE):
        """Close the call's row: ended_at, duration_s, status, end_reason, and call.ended."""
        ended = dt.datetime.now(dt.UTC)
        duration = max(0, round((ended - self.started_at).total_seconds()))
        if log is not None and log.turns:
            duration = max(duration, round(max(t["ended_ms"] for t in log.turns) / 1000))
        self.conn.execute(
            "update calls set ended_at = %s, duration_s = %s, status = %s, end_reason = %s"
            " where id = %s",
            [ended, duration, status, end_reason, self.call_id])
        self._event("call.ended", {"status": str(status), "end_reason": str(end_reason),
                                   "duration_s": duration})
        self.conn.commit()
        self.providers(log)
        self.score(log, status, end_reason, duration)
        return duration

    def providers(self, log):
        """Print who served what on this call and, on a live call, append the provider log
        line (voice/traffic.py) to logs/traffic/providers.jsonl. A provider log error never
        fails the call end."""
        try:
            from voice import traffic
            plan = getattr(log, "traffic", None) if log is not None else None
            if plan is None:
                return
            entry = plan.entry(self.call_id)
            print(traffic.format_line(entry), flush=True)
            traffic.record_live(entry)
        except Exception as error:
            print(f"session: provider log not written: {type(error).__name__}", flush=True)

    def score(self, log, status, end_reason, duration):
        """Print this call's score line (voice/scorecard.py) and, on a live call, append it to
        the score log (logs/scorecard/calls.jsonl). A score error never fails the call end."""
        try:
            from voice import scorecard
            turns = list(log.turns) if log is not None and getattr(log, "turns", None) else None
            if turns is None:  # no log in hand: score from the turns already saved
                turns = [dict(r) for r in self.conn.execute(
                    "select turn_no, speaker, started_ms, ended_ms, reply_delay_ms, interrupted"
                    " from turns where call_id = %s order by turn_no", [self.call_id]).fetchall()]
            plan = getattr(log, "traffic", None) if log is not None else None
            line = scorecard.score_call(turns, {
                "id": self.call_id, "status": status, "end_reason": end_reason,
                "duration_s": duration}, traffic=plan)
            print(scorecard.format_line(line), flush=True)
            scorecard.record_live(line)  # appends to the score log on a live call only
        except Exception as error:
            print(f"session: score line not written: {type(error).__name__}", flush=True)

    def process(self):
        """The post-call job (scoring/postcall.py process_call): memories, metrics, judge,
        alerts, mission update, summary. Returns the review id."""
        from scoring import postcall
        return postcall.process_call(self.call_id)

    def close(self):
        self.conn.close()
