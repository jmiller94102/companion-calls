"""Milestone C3: trend lines against each resident's baseline, and the alerts panel.

Every value on both pages is compared with its own database row, rounded by SQL. The lines are
checked from the drawn coordinates. Tests that change the database reseed it afterwards.

Added after C3's first review: rounding of inexact numbers, everything that carries meaning is
really painted, nothing extra is on a page (checked after every check_trends and check_alerts,
and on the refusal and error pages), and no page writes to any table."""
import base64
import datetime as dt
import re

import psycopg
import pytest

from dashboard import queries
from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_12_shell import colour, look
from tests.dash.test_c2_banner import REFUSED, fetch
from tests.dash.test_c2_pages import (NAMES, RESIDENTS, add, base, browser, change, fresh,  # noqa: F401
                                      in_process, inventory, lines, local, one, only, page, seen)

# column, the page's heading for it, decimals shown
METRICS = [("words_per_minute", "Speech rate (words per minute)", 0),
           ("long_pause_count", "Long pauses (over 2 s)", 0),
           ("fillers_per_100w", "Fillers per 100 words", 1),
           ("reply_delay_ms_median", "Reply delay (ms, median)", 0),
           ("repeats_across_days", "Repeats across days", 0)]
NOTICE = ("Changes in conversation, for a clinician to review. Research prototype, not a "
          "diagnosis. Each line is one measure across calls; the dashed line is that person's own "
          "baseline.")
NO_CONSENT = ("Speech measures are not shown: there is no consent to share speech analysis with "
              "a clinician.")
ALERTS_NOTICE = "Every alert that no person has closed, most urgent first."


def words(value):
    return value.replace("_", " ")


def left_out(n):
    return f"{n} call{'' if n == 1 else 's'} left out: poor line quality."


# ---------- what the database says ----------

def expected_points(who, metric, places, sources):
    return rows(
        f"select c.id, c.scheduled_at, c.data_source, round(m.{metric}::numeric, {places})::text "
        f"as shown, m.{metric}::float8 as raw from call_speech_metrics m "
        f"join calls c on c.id = m.call_id where c.resident_id = %s and m.quality_ok "
        f"and m.{metric} is not null and c.data_source = any(%s) order by c.scheduled_at",
        who, sources)


def expected_baseline(who, metric):
    found = rows("select round(median::numeric, 1)::text as median, median::float8 as raw, "
                 "round(spread::numeric, 1)::text as spread, n_calls, window_start_on, "
                 "window_end_on from speech_baselines where resident_id = %s and metric = %s",
                 who, metric)
    return found[0] if found and found[0]["median"] is not None else None


def baseline_line(b):
    if not b:
        return "No baseline yet."
    text = f"Baseline {b['median']}"
    text += f" (spread {b['spread']})" if b["spread"] is not None else ""
    text += f", from {b['n_calls']} call{'' if b['n_calls'] == 1 else 's'}" if b["n_calls"] is not None else ""
    if b["window_start_on"] and b["window_end_on"]:
        text += f", {b['window_start_on']} to {b['window_end_on']}"
    return text + "."


# ---------- the drawing ----------

DRAWN = """svg => {
  const list = [...Array(svg.querySelector('[data-testid=trend-line]').points.numberOfItems).keys()]
    .map(i => svg.querySelector('[data-testid=trend-line]').points.getItem(i));
  const style = e => getComputedStyle(e);
  const bases = [...svg.querySelectorAll('[data-testid=baseline-line]')];
  const dots = [...svg.querySelectorAll('[data-testid=dot]')];
  const size = svg.getBoundingClientRect();
  return {width: svg.viewBox.baseVal.width, height: svg.viewBox.baseVal.height,
    shownWidth: size.width, shownHeight: size.height,
    line: list.map(p => [p.x, p.y]),
    lineStroke: style(svg.querySelector('[data-testid=trend-line]')).stroke,
    lineFill: style(svg.querySelector('[data-testid=trend-line]')).fill,
    dots: dots.map(c => [c.cx.baseVal.value, c.cy.baseVal.value]),
    dotsSeen: dots.every(c => c.getBoundingClientRect().width >= 3),
    bases: bases.map(l => ({x1: l.x1.baseVal.value, x2: l.x2.baseVal.value,
      y1: l.y1.baseVal.value, y2: l.y2.baseVal.value, stroke: style(l).stroke,
      dash: style(l).strokeDasharray}))};
}"""


def assert_drawn(chart, points, baseline, where):
    """Time runs left to right, a higher number is drawn higher, the baseline on the same scale."""
    d = chart.evaluate(DRAWN)
    assert d["shownWidth"] >= 300 and d["shownHeight"] >= 60 and d["dotsSeen"], (where, d)
    assert d["lineStroke"] != "none" and d["lineFill"] == "none", (where, d)
    assert len(d["dots"]) == len(points), where
    assert d["line"] == [pytest.approx(p, abs=0.6) for p in d["dots"]], where
    assert len(d["bases"]) == int(bool(baseline)), where
    xs, ys = [p[0] for p in d["dots"]], [p[1] for p in d["dots"]]
    assert all(0 <= x <= d["width"] for x in xs) and all(0 <= y <= d["height"] for y in ys), where
    if len(points) > 1:
        assert xs == sorted(set(xs)) and xs[-1] - xs[0] >= 0.9 * d["width"], where
        first, span = points[0]["scheduled_at"], points[-1]["scheduled_at"] - points[0]["scheduled_at"]
        for x, p in zip(xs, points):
            share = (p["scheduled_at"] - first) / span
            assert x == pytest.approx(xs[0] + share * (xs[-1] - xs[0]), abs=0.6), where
    values, heights = [p["raw"] for p in points], list(ys)
    if baseline:
        line = d["bases"][0]
        assert line["stroke"] != "none" and line["dash"] != "none", where
        assert line["y1"] == line["y2"] and line["x2"] - line["x1"] >= 0.9 * d["width"], where
        assert 0 <= line["y1"] <= d["height"], where
        values, heights = values + [baseline["raw"]], heights + [line["y1"]]
    low, high = min(values), max(values)
    if low == high:
        assert max(heights) - min(heights) <= 0.6, where
        return
    bottom, top = heights[values.index(low)], heights[values.index(high)]
    assert bottom - top >= 0.7 * d["height"], (where, bottom, top)
    for value, height in zip(values, heights):
        want = bottom + (value - low) / (high - low) * (top - bottom)
        assert height == pytest.approx(want, abs=0.6), (where, value)


# ---------- the trends page, whole ----------

def trends(page, base):
    assert page.goto(base + "/trends").status == 200
    return {e.get_attribute("data-id"): e for e in seen(page, "resident")}


def check_metric(block, who, metric, label, places, sources):
    """One measure of one resident, against its rows. Returns what the block holds."""
    r = one("select * from residents where id = %s", who)
    points = expected_points(who, metric, places, sources)
    baseline = expected_baseline(who, metric)
    zone = r["timezone"]
    listed = [f"{local(p['scheduled_at'], zone)}: {p['shown']}"
              + (" SIM" if p["data_source"] == "sim" else "") for p in points]
    where = (who, metric)
    assert lines(block) == [label, baseline_line(baseline), *(listed or ["No values yet."])], where
    items = seen(block, "point")
    assert [i.get_attribute("data-call") for i in items] == [str(p["id"]) for p in points], where
    assert [i.locator("a").get_attribute("href") for i in items] == [
        f"/calls/{p['id']}" for p in points], where
    if points:
        assert_drawn(only(block, "chart"), points, baseline, where)
    else:
        assert seen(block, "chart") == [], where
    return {"metric": 1, "baseline": 1, "point": len(points), "dot": len(points),
            "chart": int(bool(points)), "trend-line": int(bool(points)),
            "baseline-line": int(bool(points and baseline)), "no-values": int(not points)}


def check_trends(page, base, sources=("fake",)):
    """Every resident, every measure, every test id on the page."""
    sources = list(sources)
    who_all = [str(r["id"]) for r in rows(
        "select id from residents where data_source = any(%s) order by first_name, id", sources)]
    found = trends(page, base)
    assert list(found) == who_all
    total = {"trends-notice": 1, "resident": len(who_all)}
    for who, section in found.items():
        r = one("select * from residents where id = %s", who)
        name = " ".join(filter(None, [r["first_name"], r["last_name"]]))
        name += " SIM" if r["data_source"] == "sim" else ""
        assert " ".join(section.locator("h2").inner_text().split()) == name
        bad = one("select count(*) as n from call_speech_metrics m join calls c "
                  "on c.id = m.call_id where c.resident_id = %s and not m.quality_ok "
                  "and c.data_source = any(%s)", who, sources)["n"]
        blocks = seen(section, "metric")
        assert [b.get_attribute("data-metric") for b in blocks] == [m[0] for m in METRICS], who
        for block, (metric, label, places) in zip(blocks, METRICS):
            for key, n in check_metric(block, who, metric, label, places, sources).items():
                total[key] = total.get(key, 0) + n
        if bad:
            assert only(section, "left-out").inner_text() == left_out(bad), who
            total["left-out"] = total.get("left-out", 0) + 1
        assert lines(section) == [name, *([left_out(bad)] if bad else []),
                                  *[x for b in blocks for x in lines(b)]], who
    assert inventory(page) == {k: v for k, v in total.items() if v}
    assert whole_trends(page) == total.get("chart", 0)
    return total


def test_every_resident_has_five_trend_lines_equal_to_her_rows(base, page):
    total = check_trends(page, base)
    assert (total["resident"], total["metric"], total["chart"], total["baseline-line"]) == (
        4, 20, 20, 20)
    assert total["point"] == 25 * 5
    series = [[p["raw"] for p in expected_points(fid("a001"), m, d, ["fake"])]
              for m, _, d in METRICS]
    assert len({tuple(s) for s in series}) == 5, "two measures alike would hide a swapped column"
    assert only(page, "trends-notice").inner_text() == NOTICE


def plant():
    """Make every resident's baselines and many values differ, with halves to round."""
    for i, who in enumerate(RESIDENTS, 1):
        for j, (metric, _, _) in enumerate(METRICS):
            change("update speech_baselines set median = %s, spread = %s, n_calls = %s, "
                   "window_start_on = %s, window_end_on = %s "
                   "where resident_id = %s and metric = %s",
                   i * 10 + j * 100 + 0.25, i + j + 0.25, i * 10 + j,
                   dt.date(2026, 10, i), dt.date(2026, 10, 20 + j), who, metric)
    change("update call_speech_metrics set fillers_per_100w = floor(fillers_per_100w) + 0.25, "
           "words_per_minute = words_per_minute + 0.5")
    change("update call_speech_metrics set words_per_minute = 110.5 where call_id = %s", fid("c101"))
    change("update residents set timezone = 'Asia/Tokyo' where id = %s", fid("a003"))
    # an earlier call written last, ten days before the week: order and spacing come from its date
    add("calls", id=fid("c900"), resident_id=fid("a001"), status="completed",
        scheduled_at="2026-11-20T17:00:00+00:00")
    add("call_speech_metrics", call_id=fid("c900"), resident_id=fid("a001"),
        call_started_at="2026-11-20T17:00:05+00:00", features_version="test", quality_ok=True,
        words_per_minute=90, long_pause_count=1, fillers_per_100w=2.25,
        reply_delay_ms_median=700, repeats_across_days=2)


def test_rounding_order_and_each_persons_own_baseline(base, page, fresh):
    plant()
    check_trends(page, base)
    alpha = trends(page, base)[fid("a001")]
    speech = seen(alpha, "metric")[0]
    assert lines(speech)[1] == ("Baseline 10.3 (spread 1.3), from 10 calls, 2026-10-01 to "
                                "2026-10-20.")
    assert lines(speech)[2:4] == ["2026-11-20 09:00: 90", "2026-11-30 09:00: 111"]
    fillers = seen(alpha, "metric")[2]
    assert lines(fillers)[2] == "2026-11-20 09:00: 2.3"


def test_a_call_with_poor_line_quality_is_left_out_and_counted(base, page, fresh):
    change("update call_speech_metrics set quality_ok = false where call_id = %s", fid("c301"))
    assert check_trends(page, base)["left-out"] == 1
    charlie = trends(page, base)[fid("a003")]
    assert only(charlie, "left-out").inner_text() == "1 call left out: poor line quality."
    change("update call_speech_metrics set quality_ok = false where resident_id = %s", fid("a003"))
    total = check_trends(page, base)
    assert (total["left-out"], total["no-values"], total["chart"]) == (1, 5, 15)
    charlie = trends(page, base)[fid("a003")]
    assert only(charlie, "left-out").inner_text() == "7 calls left out: poor line quality."


def test_a_missing_value_is_never_drawn_as_zero(base, page, fresh):
    change("update call_speech_metrics set long_pause_count = null where call_id = %s", fid("c102"))
    change("update call_speech_metrics set fillers_per_100w = null where resident_id = %s",
           fid("a002"))
    total = check_trends(page, base)
    assert (total["no-values"], total["chart"], total["point"]) == (1, 19, 125 - 1 - 5)


def test_one_call_and_an_unchanging_measure_still_draw(base, page, fresh):
    change("delete from call_speech_metrics where resident_id = %s and call_id <> %s",
           fid("a001"), fid("c103"))
    change("update call_speech_metrics set repeats_across_days = 0 where resident_id = %s",
           fid("a004"))
    change("update speech_baselines set median = 0 where resident_id = %s "
           "and metric = 'repeats_across_days'", fid("a004"))
    check_trends(page, base)


def test_a_missing_or_partial_baseline_is_said_not_invented(base, page, fresh):
    change("delete from speech_baselines where resident_id = %s and metric = 'long_pause_count'",
           fid("a001"))
    change("update speech_baselines set median = null where resident_id = %s "
           "and metric = 'fillers_per_100w'", fid("a002"))
    change("update speech_baselines set spread = null, n_calls = null, window_start_on = null "
           "where resident_id = %s and metric = 'words_per_minute'", fid("a003"))
    total = check_trends(page, base)
    assert total["baseline-line"] == 18
    charlie = trends(page, base)[fid("a003")]
    assert lines(seen(charlie, "metric")[0])[1] == "Baseline 110.0."


@pytest.mark.parametrize("change_sql,shows", [
    ("delete from consents where {}", False),
    ("update consents set consented = false where {}", False),
    ("update consents set withdrawn_at = now() where {}", False),
    ("update consents set share_with = 'family' where {}", False),
    ("update consents set share_with = null where {}", False),
    ("update consents set share_with = 'clinician_and_family' where {}", True),
])
def test_speech_measures_show_only_with_her_own_consent(base, page, fresh, change_sql, shows):
    """Everyone else still consents, and so does she for every other kind."""
    change("update consents set consented = true, share_with = 'clinician', withdrawn_at = null")
    change(change_sql.format("kind = 'speech_analysis' and resident_id = %s"), fid("a003"))
    if shows:
        assert check_trends(page, base)["chart"] == 20
        return
    found = trends(page, base)
    charlie = found[fid("a003")]
    assert lines(charlie) == ["Charlie Test Resident", NO_CONSENT]
    assert only(charlie, "no-consent").inner_text() == NO_CONSENT
    assert charlie.locator("a, svg").count() == 0
    assert inventory(page) == {"trends-notice": 1, "resident": 4, "no-consent": 1, "metric": 15,
                               "baseline": 15, "chart": 15, "trend-line": 15, "baseline-line": 15,
                               "dot": 90, "point": 90}
    for who in [fid("a001"), fid("a002"), fid("a004")]:
        for block, (metric, label, places) in zip(seen(found[who], "metric"), METRICS):
            check_metric(block, who, metric, label, places, ["fake"])


def test_nothing_yet_is_said_plainly(base, page, fresh):
    change("insert into residents (id, first_name, data_source) values (%s, 'Echo', 'fake')",
           fid("a005"))
    echo = trends(page, base)[fid("a005")]
    assert lines(echo) == ["Echo", NO_CONSENT]
    add("consents", resident_id=fid("a005"), kind="speech_analysis", consented=True,
        share_with="clinician")
    echo = trends(page, base)[fid("a005")]
    assert lines(echo) == ["Echo", "No speech measures yet."]
    assert only(echo, "empty").inner_text() == "No speech measures yet."
    change("truncate residents cascade")
    assert trends(page, base) == {}
    assert only(page, "empty").inner_text() == "No residents yet."


def test_no_page_shows_a_speech_row_from_another_source(base, page, fresh):
    add("calls", id=fid("c901"), resident_id=fid("a001"), status="completed",
        scheduled_at="2026-12-07T18:00:00+00:00")
    add("call_speech_metrics", call_id=fid("c901"), resident_id=fid("a001"),
        call_started_at="2026-12-07T18:00:05+00:00", features_version="test", quality_ok=True,
        words_per_minute=1, long_pause_count=99, fillers_per_100w=99,
        reply_delay_ms_median=9999, repeats_across_days=99)
    change("update calls set data_source = 'sim' where id in (%s, %s)", fid("c901"), fid("c102"))
    change("update call_speech_metrics set quality_ok = false where call_id = %s", fid("c102"))
    change("update residents set data_source = 'sim' where id = %s", fid("a004"))
    total = check_trends(page, base)
    assert (total["resident"], total["point"], total.get("left-out", 0)) == (3, 6 * 5 + 5 * 5 + 7 * 5, 0)


def test_sim_rows_are_tagged_on_both_pages(page, fresh, monkeypatch):
    """Live mode reads sim rows too (CONTRACT.md "Data mode"); each one says SIM."""
    change("update calls set data_source = 'sim' where id = %s", fid("c102"))
    change("update residents set data_source = 'sim' where id = %s", fid("a003"))
    change("update alerts set data_source = 'sim' where id = %s", fid("e002"))
    monkeypatch.setattr(contract, "readable_sources", lambda mode=None: ["fake", "sim"])
    app = in_process()
    page.set_content(app.get("/trends").text)
    alpha, _, charlie, _ = seen(page, "resident")
    assert only(charlie.locator("h2"), "sim-tag").inner_text() == "SIM"
    for block in seen(alpha, "metric"):
        tagged = [p.get_attribute("data-call") for p in seen(block, "point") if seen(p, "sim-tag")]
        assert tagged == [fid("c102")]
    assert len(seen(page, "sim-tag")) == 1 + 5
    page.set_content(app.get("/alerts").text)
    assert only(page.locator(f'[data-id="{fid("e002")}"]'), "sim-tag").inner_text() == "SIM"
    assert len(seen(page, "sim-tag")) == 1


# ---------- the alerts panel, whole ----------

LEVELS = ["urgent", "same_day", "weekly_trend", "system"]


def expected_alerts(sources=("fake",)):
    found = rows("select a.*, r.first_name, r.timezone from alerts a left join residents r "
                 "on r.id = a.resident_id where a.data_source = any(%s) and a.status <> 'closed'",
                 list(sources))
    return sorted(found, key=lambda a: (LEVELS.index(a["level"]), a["created_at"]))


def check_alerts(page, base):
    """Each card against its own row, in order, and nothing else on the page."""
    assert page.goto(base + "/alerts").status == 200
    want = expected_alerts()
    cards = seen(page, "alert")
    assert [c.get_attribute("data-id") for c in cards] == [str(a["id"]) for a in want]
    assert only(page, "alerts-notice").inner_text() == ALERTS_NOTICE
    for card, a in zip(cards, want):
        assert (card.get_attribute("data-level"), card.get_attribute("data-status")) == (
            a["level"], a["status"])
        tag = f"{words(a['level'])} {a['status']} · {local(a['created_at'], a['timezone'] or 'UTC')}"
        said = a["companion_said"]
        assert lines(card) == [
            f"{a['first_name'] or 'System'}: {words(a['kind'])}",
            tag + (" · open the call" if a["call_id"] else ""),
            *[f"Turn {q['turn_no']}, {q['speaker']}: {q['text']}" for q in a["excerpt"] or []],
            *([f"The companion said: {said}"] if said else [])], a["id"]
        assert [x.get_attribute("href") for x in card.locator("a").all()] == (
            [f"/calls/{a['call_id']}"] if a["call_id"] else []), a["id"]
        assert card.locator(".tag.warn").count() == int(a["level"] == "urgent"), a["id"]
    expected = {"alerts-notice": 1}
    expected.update({"alert": len(want)} if want else {"empty": 1})
    assert inventory(page) == expected
    if not want:
        assert only(page, "empty").inner_text() == "No alerts are waiting."
    whole_alerts(page)
    return [str(a["id"]) for a in want]


def test_the_panel_lists_the_seeded_alerts_not_closed(base, page):
    assert check_alerts(page, base) == [fid("e003"), fid("e002")]


def test_every_level_most_urgent_first_then_oldest(base, page, fresh):
    for tail, level, day, who, status in [
            ("e101", "system", 1, None, "open"), ("e102", "weekly_trend", 1, "a002", "open"),
            ("e103", "urgent", 6, "a001", "acknowledged"), ("e104", "same_day", 1, "a002", "open"),
            ("e105", "weekly_trend", 6, "a001", "open"), ("e106", "urgent", 7, "a001", "closed")]:
        add("alerts", id=fid(tail), resident_id=who and fid(who), level=level, kind="missed_calls",
            source="trend_job", status=status, created_at=f"2026-12-0{day}T12:00:00+00:00")
    change("""update alerts set excerpt = '[{"turn_no": 3, "speaker": "resident", "text": "One."},
              {"turn_no": 5, "speaker": "companion", "text": "Two."}]' where id = %s""", fid("e102"))
    change("update residents set timezone = 'Asia/Tokyo' where id = %s", fid("a003"))  # e002's
    assert check_alerts(page, base) == [
        fid(x) for x in ["e003", "e103", "e104", "e002", "e102", "e105", "e101"]]


def test_the_panel_says_when_nothing_is_waiting(base, page, fresh):
    change("update alerts set status = 'closed'")
    assert check_alerts(page, base) == []


def test_the_panel_leaves_out_alerts_from_another_source(base, page, fresh):
    change("update alerts set data_source = 'sim' where id = %s", fid("e003"))
    assert check_alerts(page, base) == [fid("e002")]


# ---------- the queries on their own ----------

SPEECH_QUERIES = [("speech_consents", "id"), ("speech_calls", "called"),
                  ("speech_baselines", "resident_id")]


@pytest.mark.parametrize("name,whose", SPEECH_QUERIES)
def test_each_speech_query_holds_back_other_sources_and_no_consent(fresh, name, whose):
    """The pages also leave these out; the rows must not leave the database either."""
    def got(source):
        with contract.connect(seeded_url()) as c:
            return {str(r[whose]) for r in getattr(queries, name)(c, [source])}

    assert got("fake") == set(RESIDENTS) and got("sim") == set()
    change("delete from consents where kind = 'speech_analysis' and resident_id = %s", fid("a003"))
    assert got("fake") == set(RESIDENTS) - {fid("a003")}


# ---------- both pages ----------

def test_looking_at_a_page_changes_nothing(base, page):
    def everything():
        return [rows(f"select * from {t} order by 1, 2") for t in
                ["alerts", "call_speech_metrics", "speech_baselines", "consents"]]

    before = everything()
    for path in ["/trends", "/alerts"]:
        assert page.goto(base + path).status == 200
    assert everything() == before


def test_words_and_names_are_shown_as_text_never_run(base, page, fresh):
    bad = '<b>x</b><script>document.title = "ran"</script>'
    change("update residents set first_name = %s where id = %s", bad, fid("a004"))
    change("update alerts set companion_said = %s, excerpt = jsonb_set(excerpt, '{0,text}', "
           "to_jsonb(%s::text)) where id = %s", bad, bad, fid("e003"))
    check_alerts(page, base)
    assert page.title() != "ran"
    assert page.goto(base + "/trends").status == 200
    assert bad in [e.locator("h2").inner_text().replace(" Test Resident", "")
                   for e in seen(page, "resident")]
    assert page.title() != "ran"


@pytest.mark.parametrize("path,heading", [("/trends", "Trends"), ("/alerts", "Alerts")])
def test_each_page_is_linked_from_every_page_and_keeps_the_banner(base, page, path, heading):
    status, shown, banner, rgb = look(page, base, path)
    assert (status, shown, banner, colour(rgb)) == (200, heading, "FAKE DATA", "red")
    for start in ["/", "/residents", "/needs-a-person"]:
        page.goto(base + start)
        page.locator("nav").get_by_role("link", name=heading, exact=True).click()
        page.wait_for_url(base + path)
        assert page.inner_text("h1") == heading


@pytest.mark.parametrize("path", ["/trends", "/alerts"])
def test_with_the_database_down_an_error_banner_and_no_stack_trace(page, monkeypatch, path):
    seeded_url()
    app = in_process()

    def down(*args, **kwargs):
        raise psycopg.OperationalError("connection refused: detail-that-must-not-show")

    monkeypatch.setattr(contract, "connect", down)
    response = app.get(path)
    assert response.status_code == 503
    page.set_content(response.text)
    assert only(page, "error-banner").inner_text() == "Cannot read the database. Try again shortly."
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"
    for leak in ["Traceback", "OperationalError", "detail-that-must-not-show", "No alerts"]:
        assert leak not in response.text, leak


def test_the_pages_never_name_an_illness_or_a_decline(base, page):
    for path in ["/trends", "/alerts"]:
        assert page.goto(base + path).status == 200
        text = page.inner_text("main").lower().replace("not a diagnosis", "")
        assert not re.search(r"diagnos|dementia|decline|impair|alzheimer|cogniti", text), path


# ---------- added after C3's first review ----------

LINKS = ["Home", "Needs a person", "Residents", "Trends", "Alerts"]

# ---------- every shown number is rounded as SQL rounds the stored real ----------

# Each is just under a half as the driver reads it, and on the half at the 6 digits SQL keeps.
WPM, FILLERS, MEDIAN, SPREAD = 128.49998, 2.2499998, 110.04999, 10.049999
# On the half as a short decimal, under it as a stored real: SQL keeps 100.249.
UNDER = 100.2495
# table.column: (planted value, decimals shown)
PLANTED = [("call_speech_metrics", "words_per_minute", WPM, 0),
           ("call_speech_metrics", "fillers_per_100w", FILLERS, 1),
           ("speech_baselines", "median", MEDIAN, 1),
           ("speech_baselines", "spread", SPREAD, 1)]


def plant_inexact():
    change("update call_speech_metrics set words_per_minute = %s, fillers_per_100w = %s",
           WPM, FILLERS)
    change("update speech_baselines set median = %s, spread = %s", MEDIAN, SPREAD)
    change("update speech_baselines set median = %s where metric = 'repeats_across_days'", UNDER)


def test_inexact_numbers_round_as_sql_rounds_them(base, page, fresh):
    plant_inexact()
    for table, column, value, places in PLANTED:
        r = rows(f"select round({column}::numeric, {places}) as sql, "
                 f"round({column}::text::numeric, {places}) as read from {table} "
                 f"where {column} = %s::real limit 1", value)[0]
        assert r["sql"] != r["read"], (column, "planted value tells nothing apart", r)
    check_trends(page, base)
    blocks = seen(trends(page, base)[fid("a001")], "metric")
    speech, fillers, repeats = blocks[0], blocks[2], blocks[4]
    assert only(speech, "baseline").inner_text().startswith("Baseline 110.1 (spread 10.1), ")
    assert lines(speech)[2].endswith(": 129")
    assert lines(fillers)[2].endswith(": 2.3")
    assert only(repeats, "baseline").inner_text().startswith("Baseline 100.2 (")


# ---------- everything that carries meaning can be seen ----------

UNSEEN_TEXT = """() => {
  const bad = [];
  const rgba = s => { const n = s.match(/[\\d.]+/g).map(Number); return [...n.slice(0, 3), n[3] ?? 1]; };
  const lum = c => c.slice(0, 3).map(v => v / 255)
    .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    .reduce((t, v, i) => t + v * [0.2126, 0.7152, 0.0722][i], 0);
  for (const e of document.querySelectorAll('body, body *'))
    for (const part of ['::before', '::after']) {
      const content = getComputedStyle(e, part).content;
      if (content !== 'none' && content !== 'normal') bad.push(['added by style', content]);
    }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node; (node = walker.nextNode());) {
    const el = node.parentElement, words = node.textContent.trim();
    if (!words || ['STYLE', 'SCRIPT'].includes(el.tagName)) continue;
    const say = why => bad.push([why, words]);
    el.scrollIntoView({block: 'center'});
    const range = document.createRange();
    range.selectNodeContents(node);
    const box = [...range.getClientRects()].find(r => r.width > 0);
    if (!box || box.height < 10) { say('takes no room'); continue; }
    let opacity = 1, back = null;
    for (let n = el; n; n = n.parentElement) {
      const s = getComputedStyle(n);
      opacity *= parseFloat(s.opacity);
      if (s.visibility !== 'visible') say('visibility');
      if (s.clipPath !== 'none' || s.filter !== 'none') say('clipped or filtered');
      if (!back && rgba(s.backgroundColor)[3] > 0) back = rgba(s.backgroundColor);
    }
    const s = getComputedStyle(el), ink = rgba(s.webkitTextFillColor);
    const [hi, lo] = [lum(ink), lum(back || [255, 255, 255])].sort((a, b) => b - a);
    if (opacity < 0.6 || ink[3] < 0.6) say('see-through');
    if ((hi + 0.05) / (lo + 0.05) < 3) say('too faint');
    if (parseFloat(s.fontSize) < 12) say('too small');
    if (box.left < 0 || box.right > document.documentElement.clientWidth) say('off the page');
    const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    if (!hit || !el.contains(hit)) say('covered');
  }
  window.scrollTo(0, 0);
  return bad;
}"""

# Pixels `shot` paints in a colour away from white, that are gone in `without`.
INK = """async ([shot, without]) => {
  const read = async png => {
    const image = new Image();
    image.src = 'data:image/png;base64,' + png;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = image.width; canvas.height = image.height;
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0);
    return context.getImageData(0, 0, image.width, image.height);
  };
  const a = await read(shot), b = await read(without), found = [];
  const far = (i, v) => Math.max(...[0, 1, 2].map(k => Math.abs(a.data[i + k] - v[k])));
  for (let i = 0; i < a.data.length; i += 4)
    if (far(i, [255, 255, 255]) >= 60 && far(i, [b.data[i], b.data[i + 1], b.data[i + 2]]) >= 60)
      found.push([(i / 4) % a.width, Math.floor(i / 4 / a.width)]);
  return found;
}"""


def show(chart, part, visible):
    chart.evaluate("(svg, [part, v]) => svg.querySelectorAll(`[data-testid=${part}]`)"
                   ".forEach(e => e.style.visibility = v)", [part, "" if visible else "hidden"])


def ink(page, chart, part, others):
    """Where this part of the chart puts its own colour, with the other parts out of the way."""
    for other in others:
        show(chart, other, False)
    shot = chart.screenshot()
    show(chart, part, False)
    without = chart.screenshot()
    for name in [part, *others]:
        show(chart, name, True)
    return page.evaluate(INK, [base64.b64encode(s).decode() for s in (shot, without)])


def assert_charts_painted(page):
    charts = seen(page, "chart")
    for n, chart in enumerate(charts):
        chart.scroll_into_view_if_needed()
        box = chart.bounding_box()
        scale = box["width"] / 600
        dots = [(float(d.get_attribute("cx")) * scale, float(d.get_attribute("cy")) * scale)
                for d in chart.get_by_test_id("dot").all()]
        found = ink(page, chart, "dot", ["trend-line", "baseline-line"])
        for x, y in dots:
            near = [p for p in found if abs(p[0] - x) <= 8 and abs(p[1] - y) <= 8]
            assert len(near) >= 12, (n, "a dot cannot be seen", x, y, len(near))
        if len(dots) > 1:
            across = max(x for x, _ in dots) - min(x for x, _ in dots)
            columns = {x for x, _ in ink(page, chart, "trend-line", ["dot", "baseline-line"])}
            assert len(columns) >= 0.9 * across, (n, "the trend line cannot be seen", len(columns))
        if chart.get_by_test_id("baseline-line").count():
            columns = {x for x, _ in ink(page, chart, "baseline-line", ["trend-line", "dot"])}
            share = len(columns) / box["width"]
            assert 0.25 <= share <= 0.8, (n, "the baseline is not a dashed line one can see", share)
    return len(charts)


# ---------- nothing on the page but what is expected ----------

def squashed(text):
    return "".join(text.split())


def assert_whole_page(page, main, labels=()):
    """The bar and exactly these lines, every one visible; no words hidden in attributes."""
    assert lines(page.locator("main")) == main
    bar = only(page, "mode-bar")
    assert bar.locator("nav a").all_inner_texts() == LINKS
    top = squashed("FAKE DATA" + only(page, "db-name").inner_text() + "".join(LINKS))
    assert squashed(bar.text_content()) == top
    body = page.evaluate("[...document.body.querySelectorAll(':scope > :not(style)')]"
                         ".map(e => e.textContent).join('')")
    assert squashed(body) == top + squashed(page.locator("main").text_content())
    assert page.evaluate("[...document.body.childNodes].filter(n => n.nodeType === 3)"
                         ".map(n => n.textContent).join('').trim()") == ""
    assert page.evaluate("[...document.querySelectorAll('svg')].map(s => s.textContent.trim())"
                         ".filter(Boolean)") == []
    assert page.evaluate("[...document.querySelectorAll('[title], [alt], [placeholder], "
                         "[aria-label], input, button, img, iframe, object, script')]"
                         ".map(e => e.getAttribute('aria-label') ?? e.outerHTML)") == list(labels)
    assert page.evaluate(UNSEEN_TEXT) == []


def whole_trends(page):
    """The page as last loaded: heading, notice and the residents' own sections, nothing else."""
    body = [x for section in seen(page, "resident") for x in lines(section)]
    if not body:
        body = ["No residents yet."]
    labels = [f"{label}, values listed below"
              for section in seen(page, "resident")
              for block, (_, label, _) in zip(seen(section, "metric"), METRICS)
              if seen(block, "chart")]
    assert page.title() == "Trends · Companion calls"
    assert_whole_page(page, ["Trends", NOTICE, *body], labels)
    return assert_charts_painted(page)


def whole_alerts(page):
    body = [x for c in seen(page, "alert") for x in lines(c)] or ["No alerts are waiting."]
    assert page.title() == "Alerts · Companion calls"
    assert_whole_page(page, ["Alerts", ALERTS_NOTICE, *body])
    reddish = """e => { const [r, g] = getComputedStyle(e).backgroundColor.match(/\\d+/g)
                        .map(Number); return r - g >= 8; }"""
    for card in seen(page, "alert"):
        urgent = card.get_attribute("data-level") == "urgent"
        assert card.locator(".tag").first.evaluate(reddish) == urgent, card.get_attribute("data-id")


def test_the_trends_page_is_only_what_it_should_be_and_all_of_it_shows(base, page):
    check_trends(page, base)
    assert whole_trends(page) == 20


def test_trends_with_parts_missing_left_out_or_refused(base, page, fresh):
    change("update call_speech_metrics set quality_ok = false where call_id = %s", fid("c301"))
    change("delete from speech_baselines where resident_id = %s", fid("a001"))
    change("update call_speech_metrics set fillers_per_100w = null where resident_id = %s",
           fid("a002"))
    change("delete from call_speech_metrics where resident_id = %s and call_id <> %s",
           fid("a002"), fid("c201"))
    change("delete from consents where kind = 'speech_analysis' and resident_id = %s", fid("a004"))
    add("residents", id=fid("a005"), first_name="Echo", data_source="fake")
    add("consents", resident_id=fid("a005"), kind="speech_analysis", consented=True,
        share_with="clinician")
    check_trends_status = page.goto(base + "/trends").status
    assert check_trends_status == 200
    assert whole_trends(page) == 5 + 4 + 5
    change("truncate residents cascade")
    assert page.goto(base + "/trends").status == 200
    assert whole_trends(page) == 0


def test_the_alerts_page_is_only_what_it_should_be_and_all_of_it_shows(base, page, fresh):
    check_alerts(page, base)
    whole_alerts(page)
    add("alerts", id=fid("e101"), level="system", kind="latency", source="trend_job",
        status="open", created_at="2026-12-01T12:00:00+00:00")
    add("alerts", id=fid("e102"), resident_id=fid("a002"), level="weekly_trend",
        kind="missed_calls", source="trend_job", status="open",
        created_at="2026-12-01T12:00:00+00:00")
    check_alerts(page, base)
    whole_alerts(page)
    change("update alerts set status = 'closed'")
    check_alerts(page, base)
    whole_alerts(page)


def test_the_sim_tag_can_be_seen_on_both_pages(page, fresh, monkeypatch):
    change("update calls set data_source = 'sim' where id = %s", fid("c102"))
    change("update residents set data_source = 'sim' where id = %s", fid("a003"))
    change("update alerts set data_source = 'sim' where id = %s", fid("e002"))
    monkeypatch.setattr(contract, "readable_sources", lambda mode=None: ["fake", "sim"])
    app = in_process()
    for path, tags in [("/trends", 6), ("/alerts", 1)]:
        page.set_content(app.get(path).text)
        assert len(seen(page, "sim-tag")) == tags
        assert page.evaluate(UNSEEN_TEXT) == [], path


def assert_error_page(page, heading, words):
    assert page.title() == f"{heading} · Companion calls"
    assert_whole_page(page, [heading, words])


@pytest.mark.parametrize("what,method,path,origin,status,heading,words", REFUSED,
                         ids=[r[0] for r in REFUSED])
def test_a_refusal_page_holds_only_its_words(base, page, what, method, path, origin, status,
                                             heading, words):
    got, html = fetch(base + path, method, origin)
    assert got == status
    page.set_content(html)
    assert_error_page(page, heading, words)


@pytest.mark.parametrize("where,error,status,words", [
    ("needs_alerts", RuntimeError, 500, "That did not work. Try again shortly."),
    ("needs_alerts", psycopg.OperationalError, 503,
     "Cannot read the database. Try again shortly."),
])
def test_an_error_page_holds_only_its_words(page, monkeypatch, where, error, status, words):
    seeded_url()

    def broken(*args):
        raise error("detail-that-must-not-show")

    monkeypatch.setattr(queries, where, broken)
    response = in_process_quiet().get("/needs-a-person")
    assert response.status_code == status
    page.set_content(response.text)
    assert_error_page(page, "Something went wrong", words)


def in_process_quiet():
    """As a real server answers: a crash is a response, not an exception in the test."""
    from fastapi.testclient import TestClient

    from dashboard.app import create_app

    seeded_url()
    return TestClient(create_app(), raise_server_exceptions=False)


# ---------- no page writes to any table ----------

def every_table():
    """Each row with the transaction that last wrote it, so rewriting the same values shows."""
    names = [r["tablename"] for r in rows(
        "select tablename from pg_tables where schemaname = 'public' order by tablename")]
    return {n: rows(f'select t.xmin::text as written, t::text as row from "{n}" t order by 2, 1')
            for n in names}


def test_no_page_writes_to_any_table(base, page, fresh):
    assert len(RESIDENTS) == 4
    before = every_table()
    assert len(before) > 4 and before["calls"] and before["alerts"]
    for path in ["/trends", "/alerts"]:
        assert page.goto(base + path).status == 200
    for _, method, path, origin, status, _, _ in REFUSED:
        assert fetch(base + path, method, origin)[0] == status
    after = every_table()
    assert [n for n in before if before[n] != after[n]] == []
    assert list(after) == list(before)


# ---------- one call is "1 call" ----------

def test_a_baseline_from_one_call_says_call(base, page, fresh):
    change("update speech_baselines set n_calls = 1")
    check_trends(page, base)
    for block in seen(trends(page, base)[fid("a001")], "metric"):
        assert ", from 1 call, " in only(block, "baseline").inner_text()
