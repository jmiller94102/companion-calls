"""Trend lines against each resident's own baseline, and the alerts panel (milestone C3).

Every number and coordinate is worked out here, in plain code."""
import decimal

from fastapi import Request

from dashboard import queries
from db import contract

# column of call_speech_metrics, heading, decimals shown
TRENDS = (("words_per_minute", "Speech rate (words per minute)", 0),
          ("long_pause_count", "Long pauses (over 2 s)", 0),
          ("fillers_per_100w", "Fillers per 100 words", 1),
          ("reply_delay_ms_median", "Reply delay (ms, median)", 0),
          ("repeats_across_days", "Repeats across days", 0))
WIDTH, HEIGHT, PAD = 600, 100, 8


def rounded(value, places):
    """Halves go up, as SQL's round() does."""
    if value is None:
        return None
    step = decimal.Decimal(1).scaleb(-places)
    return str(decimal.Decimal(str(value)).quantize(step, decimal.ROUND_HALF_UP))


def chart(points, median):
    """Dot positions, time left to right and higher numbers higher; the baseline on one scale."""
    values = [value for _, value in points] + ([] if median is None else [median])
    low, high = min(values), max(values)
    first, last = points[0][0], points[-1][0]

    def x(at):
        if first == last:
            return WIDTH / 2
        return PAD + (at - first) / (last - first) * (WIDTH - 2 * PAD)

    def y(value):
        if low == high:
            return HEIGHT / 2
        return HEIGHT - PAD - (value - low) / (high - low) * (HEIGHT - 2 * PAD)

    return {"width": WIDTH, "height": HEIGHT, "left": PAD, "right": WIDTH - PAD,
            "dots": [(round(x(at), 2), round(y(value), 2)) for at, value in points],
            "base": None if median is None else round(y(median), 2)}


def trend(column, label, places, calls, baseline):
    """One measure of one resident. A call with no value is left off, never drawn as zero."""
    have = [c for c in calls if c[column] is not None]
    median = baseline["median"] if baseline else None
    return {
        "column": column, "label": label,
        "baseline": None if median is None else {
            "median": rounded(median, 1), "spread": rounded(baseline["spread"], 1),
            "n_calls": baseline["n_calls"], "start": baseline["window_start_on"],
            "end": baseline["window_end_on"]},
        "points": [{"id": c["call_id"], "at": c["scheduled_at"], "data_source": c["data_source"],
                    "value": rounded(c[column], places)} for c in have],
        "chart": chart([(c["scheduled_at"], c[column]) for c in have], median) if have else None,
        # a dot outside the baseline median +/- spread is the one worth colouring
        "out": [bool(median is not None and baseline.get("spread") is not None
                     and abs(c[column] - median) > baseline["spread"]) for c in have]}


def resident_trends(conn, sources):
    consented = {r["id"] for r in queries.speech_consents(conn, sources)}
    calls = queries.speech_calls(conn, sources)
    baselines = {(b["resident_id"], b["metric"]): b
                 for b in queries.speech_baselines(conn, sources)}
    rows = []
    for r in queries.residents(conn, sources):
        mine = [c for c in calls if c["called"] == r["id"]]
        good = [c for c in mine if c["quality_ok"]]
        rows.append({
            "resident": r, "consented": r["id"] in consented, "left_out": len(mine) - len(good),
            "metrics": [trend(column, label, places, good, baselines.get((r["id"], column)))
                        for column, label, places in TRENDS] if mine else []})
    return rows


def panel_alerts(conn, sources):
    """Every alert not closed, all levels: most urgent level first, then the oldest."""
    order = list(contract.AlertLevel)
    return sorted(queries.alerts(conn, sources), key=lambda a: order.index(a["level"]))


def add_routes(app, page, url, sources):
    @app.get("/trends")
    def trends(request: Request):
        with contract.connect(url) as conn:
            rows = resident_trends(conn, sources())
        return page(request, "Trends", "trends.html", rows=rows)

    @app.get("/alerts")
    def alerts(request: Request):
        with contract.connect(url) as conn:
            found = panel_alerts(conn, sources())
        return page(request, "Alerts", "alerts.html", alerts=found)
