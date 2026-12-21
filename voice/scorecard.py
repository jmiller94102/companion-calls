"""Per-call score line, in plain code: one line for every call, from the call's saved turns.

Staged development plan, "Call scorecard and evaluation kit", task 1: time to first sound,
talk-overs, cut-off turns, call length. Every number comes from plain code over the contract
rows (calls, turns); no model, no network, no clock except the timestamp written on the line.

What the numbers mean (all from the turns table / voice/pipeline.py CallLog rows):

  call_length_s       the call's length in seconds: calls.duration_s when the call row is
                      given, else the latest turn end rounded up to the second.
  first_sound_ms      time to first sound: from the call's start (0 ms) to the companion's
                      voice first reaching the speaker (the first companion turn's
                      started_ms: the greeting on a live call).
  reply_latency_ms    response latency: from the end of her turn (ended_ms, her last word) to
                      the companion's first audio of the reply that follows (the next
                      companion turn's started_ms). Reported as median, p95 (nearest rank)
                      and max over the replies. docs/operations.md targets: median under
                      800 ms, p95 under 1,500 ms.
  talk_overs          companion replies that started while her turn was still open: the
                      companion spoke while she was still talking (a companion turn's
                      started_ms before the previous resident turn's ended_ms).
                      docs/operations.md: under 1 per 10 turns.
  cut_off_turns       companion replies she talked over and that were cut off: the saved
                      interrupted flag (she started speaking while the companion's voice was
                      still playing, and the page dropped the rest of the reply). A turn cut
                      off by the listening timer shows up here too: she keeps talking over
                      the companion's reply.

Task 4 (provider and switch values on each score line): every new line also carries the
provider that served each piece (listening, brain, voice) and the switches the call ran with
(breaths, tags, filler_words), read from the call's traffic plan (pipeline.CallLog.traffic) or,
for a saved call, from the provider log (logs/traffic/providers.jsonl, via traffic.for_call).
Fields: providers {piece: name}, switches {name: true|false}, switch_source {name: default |
dial | override}. Old score lines without these fields still parse, format and report (they
group under "(unknown)"). report() adds one summary table per provider piece and per switch.

Where a line goes: voice/session.py CallSession.end() prints the line at the end of every
saved call and, on a live call (DATA_MODE=live), appends it to logs/scorecard/calls.jsonl
(one JSON object per line; SCORECARD_DIR overrides the folder). The CLI scores calls already
saved in the database:

    python -m voice.scorecard --call CALL_ID [--record]
    python -m voice.scorecard --all [--data-source live] [--record]
    python -m voice.scorecard --report
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import statistics
import sys
from pathlib import Path

from db import contract

VERSION = 1
KIND = "call_score"
REPLY_TARGET_MS = 800  # docs/operations.md: response latency median under 800 ms
REPLY_P95_TARGET_MS = 1500  # docs/operations.md: p95 under 1,500 ms

HER = str(contract.Speaker.RESIDENT)
THEM = str(contract.Speaker.COMPANION)

# The conditions a score line carries (voice/traffic.py): who served each piece, and the
# switches the call ran with. Kept as plain names so old lines without them still report.
PIECES = ("listening", "brain", "voice")
SWITCHES = ("breaths", "tags", "filler_words")
SWITCH_LABELS = {"breaths": "breaths", "tags": "tags", "filler_words": "filler words"}
UNKNOWN = "(unknown)"


def out_dir() -> Path:
    """Where the score log lives: SCORECARD_DIR, else logs/scorecard under the repo root."""
    configured = os.environ.get("SCORECARD_DIR", "").strip()
    return Path(configured) if configured else contract.ROOT / "logs" / "scorecard"


def log_path() -> Path:
    return out_dir() / "calls.jsonl"


def _ms(value):
    """A whole non-negative millisecond number, or None when the value is missing."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _percentile(values, percent):
    """Nearest-rank percentile: the smallest value at or above `percent` of the samples."""
    ordered = sorted(values)
    rank = max(1, math.ceil(percent / 100 * len(ordered)))
    return ordered[rank - 1]


def _ordered(turns):
    """The turns in turn order: by turn_no when every turn has one, else as given."""
    rows = [dict(t) for t in (turns or [])]
    if rows and all(t.get("turn_no") is not None for t in rows):
        rows.sort(key=lambda t: t["turn_no"])
    return rows


def _traffic_fields(source) -> dict:
    """providers / switches / switch_source from a traffic CallPlan, ProviderLog, provider
    log entry or score line, or {} when there is none (task 4)."""
    if source is None:
        return {}
    from voice import traffic as traffic_mod
    return traffic_mod.score_fields(source)


def score_call(turns, call=None, traffic=None) -> dict:
    """The score line for one call: contract-shaped turn rows (in order), optionally the call
    row (id, status, end_reason, duration_s), and optionally the call's traffic plan or
    provider log entry (who served listening, brain and voice, and the switches it ran with).
    Never raises on missing fields."""
    rows = _ordered(turns)
    fields = _traffic_fields(traffic)
    call = dict(call or {})
    her = [t for t in rows if str(t.get("speaker", "")) == HER]
    theirs = [t for t in rows if str(t.get("speaker", "")) == THEM]

    # first sound: the first companion turn's audio start (the call's zero is 0 ms)
    first_sound = next((_ms(t.get("started_ms")) for t in theirs
                        if _ms(t.get("started_ms")) is not None), None)

    # reply latencies, talk-overs, cut-off turns: walk the turns in order
    latencies, talk_overs, cut_offs = [], 0, 0
    previous = None
    for turn in rows:
        speaker = str(turn.get("speaker", ""))
        if speaker == HER:
            previous = turn
            continue
        if speaker != THEM:
            continue
        if turn.get("interrupted"):
            cut_offs += 1
        started = _ms(turn.get("started_ms"))
        if previous is not None and started is not None:
            her_end = _ms(previous.get("ended_ms"))
            if her_end is not None:
                latencies.append(max(0, started - her_end))
                if started < her_end:
                    talk_overs += 1
        previous = turn  # a companion turn followed by another is not a reply to her

    length = call.get("duration_s")
    if length is None and rows:
        ends = [_ms(t.get("ended_ms")) for t in rows if _ms(t.get("ended_ms")) is not None]
        length = math.ceil(max(ends) / 1000) if ends else None
    return {
        "v": VERSION,
        "kind": KIND,
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "call_id": str(call["id"]) if call.get("id") is not None else None,
        "status": str(call["status"]) if call.get("status") is not None else None,
        "end_reason": str(call["end_reason"]) if call.get("end_reason") is not None else None,
        "call_length_s": int(length) if length is not None else None,
        "turns": len(rows),
        "her_turns": len(her),
        "companion_turns": len(theirs),
        "first_sound_ms": first_sound,
        "replies": len(latencies),
        "reply_latency_ms_median": int(round(statistics.median(latencies))) if latencies else None,
        "reply_latency_ms_p95": _percentile(latencies, 95) if latencies else None,
        "reply_latency_ms_max": max(latencies) if latencies else None,
        "talk_overs": talk_overs,
        "cut_off_turns": cut_offs,
        "providers": dict(fields.get("providers") or {}),
        "switches": dict(fields.get("switches") or {}),
        "switch_source": dict(fields.get("switch_source") or {}),
    }


def _seconds(ms):
    return "n/a" if ms is None else f"{ms / 1000:.2f} s"


def _clock(seconds):
    if seconds is None:
        return "n/a"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes}m {secs:02d}s" if minutes else f"{secs} s"


def format_line(score: dict) -> str:
    """The one-line human form of a score line."""
    call_id = (score.get("call_id") or "no-id")[:8]
    ending = "/".join(x for x in (score.get("status"), score.get("end_reason")) if x)
    parts = [
        f"score call {call_id}: {_clock(score.get('call_length_s'))}",
        f"first sound {_seconds(score.get('first_sound_ms'))}",
        f"reply median {_seconds(score.get('reply_latency_ms_median'))},"
        f" p95 {_seconds(score.get('reply_latency_ms_p95'))}",
        f"talk-overs {score.get('talk_overs', 0)}",
        f"cut-off turns {score.get('cut_off_turns', 0)}",
        f"{score.get('turns', 0)} turns ({score.get('her_turns', 0)} hers,"
        f" {score.get('companion_turns', 0)} companion)",
    ]
    if ending:
        parts.append(ending)
    providers = score.get("providers") or {}
    named = [f"{piece} {providers[piece]}" for piece in PIECES if providers.get(piece)]
    if named:
        parts.append("providers " + ", ".join(named))
    switches = score.get("switches") or {}
    onoff = [f"{SWITCH_LABELS[name]} {'on' if switches[name] else 'off'}"
             for name in SWITCHES if name in switches]
    if onoff:
        parts.append("switches " + ", ".join(onoff))
    return " | ".join(parts)


def record(score: dict, path=None) -> Path:
    """Append one score line (JSON, one line) to the score log."""
    target = Path(path) if path is not None else log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(score, sort_keys=True) + "\n")
    return target


def record_live(score: dict, path=None):
    """Append the score line only on a live call (DATA_MODE=live): fake-mode test runs never
    write to the real score log. Returns the log path, or None when nothing was written."""
    if contract.data_mode() != contract.DataSource.LIVE:
        return None
    return record(score, path)


def read_log(path=None) -> list[dict]:
    """Every score line in the log, in order (an empty list when there is no log yet)."""
    target = Path(path) if path is not None else log_path()
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def score_saved_call(conn, call_id, provider_log_path=None) -> dict:
    """Score one saved call from the database: its calls row, its turns, and the provider log
    entry for the call (voice/traffic.py for_call: logs/traffic/providers.jsonl, or
    TRAFFIC_LOG_DIR) when there is one."""
    call = conn.execute(
        "select id, status, end_reason, duration_s from calls where id = %s",
        [str(call_id)]).fetchone()
    if call is None:
        raise LookupError(f"no call {call_id}")
    turns = conn.execute(
        "select turn_no, speaker, started_ms, ended_ms, reply_delay_ms, interrupted"
        " from turns where call_id = %s order by turn_no", [str(call_id)]).fetchall()
    from voice import traffic as traffic_mod
    return score_call(turns, call, traffic=traffic_mod.for_call(call_id, provider_log_path))


def _saved_calls(conn, data_source=None) -> list[str]:
    """Every saved call with its turns (calls with at least one turn), oldest first."""
    sql = ("select c.id from calls c where exists (select 1 from turns t where t.call_id = c.id)")
    params = []
    if data_source:
        sql += " and c.data_source = %s"
        params.append(str(data_source))
    sql += " order by c.scheduled_at, c.id"
    return [str(r["id"]) for r in conn.execute(sql, params).fetchall()]


def _median_of(scores, key):
    values = [s[key] for s in scores if s.get(key) is not None]
    return statistics.median(values) if values else None


def _group_row(label, scores):
    """One report row: the group's label and its numbers over the score lines in it."""
    return (label, len(scores), _median_of(scores, "reply_latency_ms_median"),
            _median_of(scores, "first_sound_ms"),
            sum(s.get("talk_overs", 0) for s in scores),
            sum(s.get("cut_off_turns", 0) for s in scores))


def _table(title, rows) -> list[str]:
    """A plain aligned table: title line, header, then one row per group."""
    headers = ("", "calls", "reply median", "first sound median", "talk-overs", "cut-off turns")
    width = max([len(title_label) for title_label in [headers[0]] + [r[0] for r in rows]])
    cells = []
    for label, calls, reply, first_sound, talk_overs, cut_offs in rows:
        cells.append((label.ljust(width), str(calls).rjust(5), _seconds(reply).rjust(12),
                      _seconds(first_sound).rjust(19), str(talk_overs).rjust(10),
                      str(cut_offs).rjust(13)))
    header = (headers[0].ljust(width), headers[1].rjust(5), headers[2].rjust(12),
              headers[3].rjust(19), headers[4].rjust(10), headers[5].rjust(13))
    out = [f"{title}:", "  ".join(header).rstrip()]
    out += ["  ".join(row).rstrip() for row in cells]
    return out


def _provider_tables(scores) -> list[str]:
    """One table per provider piece: score lines grouped by who served that piece."""
    out = []
    for piece in PIECES:
        groups = {}
        for score in scores:
            providers = score.get("providers") or {}
            name = providers.get(piece) or UNKNOWN
            groups.setdefault(str(name), []).append(score)
        rows = [_group_row(label, items) for label, items in groups.items()]
        rows.sort(key=lambda r: (-r[1], r[0]))
        out.append("")
        out += _table(f"by {piece} provider", rows)
    return out


def _switch_tables(scores) -> list[str]:
    """One table per switch: score lines grouped by the value the call ran with."""
    out = []
    for name in SWITCHES:
        groups = {}
        for score in scores:
            switches = score.get("switches") or {}
            if name not in switches or switches[name] is None:
                label = UNKNOWN
            else:
                label = "on" if switches[name] else "off"
            groups.setdefault(label, []).append(score)
        rows = [_group_row(label, items) for label, items in groups.items()]
        rows.sort(key=lambda r: (-r[1], r[0]))
        out.append("")
        out += _table(f"by {SWITCH_LABELS[name]} switch", rows)
    return out


def report(scores) -> str:
    """A short plain-text summary over score lines: counts and medians overall, then one
    table per provider piece (listening, brain, voice) and per switch (breaths, tags, filler
    words) so each condition reads separately. Old lines without the fields group as unknown."""
    scores = list(scores)
    if not scores:
        return "no score lines yet"
    lines = [
        f"calls scored: {len(scores)}",
        f"call length median: {_clock(_median_of(scores, 'call_length_s'))}",
        f"first sound median: {_seconds(_median_of(scores, 'first_sound_ms'))}",
        f"reply latency median: {_seconds(_median_of(scores, 'reply_latency_ms_median'))}",
        f"talk-overs total: {sum(s.get('talk_overs', 0) for s in scores)}",
        f"cut-off turns total: {sum(s.get('cut_off_turns', 0) for s in scores)}",
    ]
    lines += _provider_tables(scores)
    lines += _switch_tables(scores)
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--call", help="score one saved call by id")
    group.add_argument("--all", action="store_true", help="score every saved call with turns")
    group.add_argument("--report", action="store_true", help="summarise the score log")
    parser.add_argument("--data-source", choices=[str(s) for s in contract.DataSource],
                        default=None, help="with --all: only calls of this data source")
    parser.add_argument("--record", action="store_true",
                        help="append the score lines to the score log (calls.jsonl)")
    parser.add_argument("--no-record", action="store_true",
                        help="with --report: report the printed lines only (same as default)")
    args = parser.parse_args(argv)

    if args.report:
        print(report(read_log()))
        return 0
    contract.assert_data_mode()  # every entry point calls the guard first and logs its one line
    with contract.connect() as conn:
        call_ids = [args.call] if args.call else _saved_calls(conn, args.data_source)
        if not call_ids:
            print("no saved calls with turns", file=sys.stderr)
            return 1
        for call_id in call_ids:
            score = score_saved_call(conn, call_id)
            print(format_line(score))
            if args.record:
                record(score)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
