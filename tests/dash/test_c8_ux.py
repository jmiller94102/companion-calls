"""C-dash: the CRM-style UX (unlocked check; not a locked milestone check).

Home is the caseload: stat tiles, warning cards and a table of residents with a call-rhythm
strip. Each resident has an account page (/residents/{id}) with warnings, calls, changes in
conversation, family mode and trends. The call review gains a speaker timeline and judge stars.
The left rail is on workspace pages only; the whole-page-locked routes (/trends, /alerts,
/family, error pages) keep the bar + main DOM their locked checks compare.

Every number on the new pages is compared with its own database rows. Nothing loads from outside
the app. Tests that change the database reseed it afterwards."""
import re

from dashboard import crm
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_pages import (base, browser, change, fresh,  # noqa: F401
                                      in_process, only, page, seen)

HOME_VIEWS = ["Missions", "Ratings agreement", "Family update preview", "Live view"]
WORKSPACE = ["/", "/residents", f"/residents/{fid('a001')}", f"/calls/{fid('c304')}",
             "/needs-a-person", "/missions", "/agreement", "/live"]
WHOLE_PAGE = ["/trends", "/alerts", "/family"]
PENDING = (contract.CallStatus.SCHEDULED, contract.CallStatus.IN_PROGRESS)
FAILED = (contract.CallStatus.MISSED, contract.CallStatus.DROPPED, contract.CallStatus.ERROR)


def app():
    seeded_url()
    return in_process()


def get(page, client, path):
    response = client.get(path)
    assert response.status_code == 200, path
    page.set_content(response.text)
    return response


def sql_one(query, *args):
    return rows(query, *args)[0]


def expected_warnings(who):
    """The warning count for one resident, from the rows themselves (crm's plain rule)."""
    alerts = sql_one("select count(*) as n from alerts where data_source = 'fake' "
                     "and status <> %s and resident_id = %s", contract.AlertStatus.CLOSED, who)["n"]
    flags = sql_one(
        "select count(*) as n from clinician_flags f where f.data_source = 'fake' "
        "and f.status = %s and f.resident_id = %s and exists (select 1 from consents c "
        "where c.resident_id = f.resident_id and c.kind = %s and c.consented "
        "and c.withdrawn_at is null and c.share_with in (%s, %s))",
        contract.FlagStatus.NEW, who, contract.ConsentKind.SPEECH_ANALYSIS,
        contract.ShareWith.CLINICIAN, contract.ShareWith.CLINICIAN_AND_FAMILY)["n"]
    hold = sql_one("select count(*) as n from family_update_status where resident_id = %s "
                   "and mode = %s", who, contract.UpdateMode.HOLD)["n"]
    window_end = sql_one("select max(scheduled_at) as at from calls where data_source = 'fake'")
    missed = sql_one(
        "select count(*) as n from calls where data_source = 'fake' and resident_id = %s "
        "and status = any(%s) and scheduled_at > %s - interval '7 days' "
        "and scheduled_at <= %s", who, list(FAILED), window_end["at"], window_end["at"])["n"]
    due = rows("select status from calls where data_source = 'fake' and resident_id = %s "
               "and status <> all(%s) order by scheduled_at desc, id limit 3",
               who, list(PENDING))
    quiet = int(len(due) == 3 and all(r["status"] != contract.CallStatus.COMPLETED for r in due))
    return alerts + flags + hold + missed + quiet


ROLES = ["Planner", "Director", "Judge", "Sim run", "Speech features version"]


def expected_models(call):
    """call -> role -> sorted models, from the rows themselves."""
    queries = {
        "Planner": "select distinct m.planner_model as model from missions m where m.call_id = %s",
        "Director": "select distinct d.model as model from director_moves d where d.call_id = %s",
        "Judge": "select distinct j.model as model from judge_reviews j where j.call_id = %s",
        "Sim run": "select distinct s.model as model from calls c join sim_runs s "
                   "on s.id = c.sim_run_id where c.id = %s",
        "Speech features version": "select distinct m.features_version as model "
                                   "from call_speech_metrics m where m.call_id = %s",
    }
    out = {}
    for role in ROLES:
        names = sorted({r["model"] for r in rows(queries[role], call) if r["model"]})
        if names:
            out[role] = names
    return out


def expected_models_line(call):
    return " · ".join(f"{role}: {', '.join(models)}"
                      for role, models in expected_models(call).items())


def test_home_tiles_and_caseload_match_the_rows(page):
    client = app()
    get(page, client, "/")
    assert page.inner_text("h1") == "Companion calls"
    residents = rows("select id, first_name, last_name from residents where data_source = 'fake' "
                     "order by first_name, id")
    calls = rows("select resident_id, status, duration_s from calls where data_source = 'fake'")
    tiles = {e.get_attribute("data-tile"): e for e in seen(page, "tile")}
    assert tiles["residents"].get_attribute("data-value") == str(len(residents))
    due = [c for c in calls if c["status"] not in PENDING]
    done = [c for c in calls if c["status"] == contract.CallStatus.COMPLETED]
    assert tiles["answered"].get_attribute("data-value") == str(len(done))
    assert tiles["answered"].get_attribute("data-of") == str(len(due))
    alerts = sql_one("select count(*) as n from alerts where data_source = 'fake' and status <> %s",
                     contract.AlertStatus.CLOSED)["n"]
    assert tiles["alerts"].get_attribute("data-value") == str(alerts)
    flags = sql_one(
        "select count(*) as n from clinician_flags f where f.data_source = 'fake' "
        "and f.status = %s and exists (select 1 from consents c where c.resident_id = f.resident_id "
        "and c.kind = %s and c.consented and c.withdrawn_at is null and c.share_with in (%s, %s))",
        contract.FlagStatus.NEW, contract.ConsentKind.SPEECH_ANALYSIS,
        contract.ShareWith.CLINICIAN, contract.ShareWith.CLINICIAN_AND_FAMILY)["n"]
    assert tiles["flags"].get_attribute("data-value") == str(flags)

    found = seen(page, "caseload-row")
    assert [e.get_attribute("data-resident") for e in found] == [str(r["id"]) for r in residents]
    for row, r in zip(found, residents):
        who = r["id"]
        mine = [c for c in calls if c["resident_id"] == who]
        mine_due = [c for c in mine if c["status"] not in PENDING]
        mine_done = [c for c in mine if c["status"] == contract.CallStatus.COMPLETED]
        assert only(row, "answered").inner_text() == f"{len(mine_done)} of {len(mine_due)}"
        assert row.get_by_test_id("bubble").count() == len(mine)
        want = expected_warnings(who)
        shown = [w for w in seen(page, "warning") if w.get_attribute("data-resident") == str(who)]
        assert len(shown) == want, (who, want)
        badge = row.get_by_test_id("row-warnings")
        assert badge.count() == int(want > 0)
        if want:
            assert badge.inner_text() == str(want)
    assert only(page, "warning-count").inner_text() == str(sum(expected_warnings(r["id"])
                                                              for r in residents))
    assert len(seen(page, "bubble")) == len(calls)


def test_home_links_to_each_account_and_the_four_views_once(page):
    client = app()
    get(page, client, "/")
    residents = rows("select id from residents where data_source = 'fake' order by first_name, id")
    hrefs = {a.get_attribute("href") for a in page.locator("main a").all()}
    assert {f"/residents/{r['id']}" for r in residents} <= hrefs
    for name in HOME_VIEWS:
        assert page.get_by_role("link", name=name, exact=True).count() == 1, name


def test_account_page_warnings_calls_and_bubbles_match_rows(page):
    client = app()
    residents = rows("select id, first_name, last_name from residents where data_source = 'fake' "
                     "order by first_name, id")
    for r in residents:
        who = r["id"]
        get(page, client, f"/residents/{who}")
        name = " ".join(filter(None, [r["first_name"], r["last_name"]]))
        assert page.inner_text("h1") == name
        assert name in only(page, "account-name").inner_text()
        mine = rows("select id, status from calls where data_source = 'fake' and resident_id = %s "
                    "order by scheduled_at desc, id", who)
        assert [e.get_attribute("data-id") for e in seen(page, "account-call")] == [
            str(c["id"]) for c in mine]
        assert {e.get_attribute("data-call") for e in seen(page, "bubble")} == {
            str(c["id"]) for c in mine}
        assert len(seen(page, "account-warning")) == expected_warnings(who), who
        for w in seen(page, "account-warning"):
            assert w.inner_text().strip()
        status = rows("select mode from family_update_status where resident_id = %s", who)
        want_mode = status[0]["mode"] if status else "not set"
        assert only(page, "account-family-mode").inner_text() == want_mode


def test_account_flags_need_her_consent_and_say_not_a_diagnosis(page, fresh):
    client = app()
    flag = sql_one("select resident_id from clinician_flags where id = %s", fid("f001"))
    who = flag["resident_id"]
    get(page, client, f"/residents/{who}")
    changes = page.locator('[data-testid="account-changes"]')
    assert changes.get_by_test_id("account-flag").count() == 1
    text = changes.inner_text().lower()
    assert "changes in conversation" in text and "not a diagnosis" in text
    change("update consents set consented = false where resident_id = %s and kind = %s",
           who, contract.ConsentKind.SPEECH_ANALYSIS)
    get(page, client, f"/residents/{who}")
    changes = page.locator('[data-testid="account-changes"]')
    assert changes.get_by_test_id("account-flag").count() == 0
    assert "no consent to share speech analysis" in changes.inner_text()
    assert len(seen(page, "account-warning")) == expected_warnings(who)


def test_account_unknown_or_other_source_is_not_found(page, fresh):
    client = app()
    response = client.get(f"/residents/{fid('a999')}")
    assert response.status_code == 404
    page.set_content(response.text)
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"
    assert page.inner_text("h1") == "Not found"
    change("update residents set data_source = 'sim' where id = %s", fid("a004"))
    assert client.get(f"/residents/{fid('a004')}").status_code == 404
    assert client.get(f"/residents/not-an-id").status_code == 422


def test_call_review_shows_speaker_tracks_and_judge_stars(page):
    client = app()
    get(page, client, f"/calls/{fid('c304')}")
    turns = sql_one("select count(*) as n from turns where call_id = %s", fid("c304"))["n"]
    assert page.locator("main svg rect").count() == turns
    reviews = rows("select * from judge_reviews where call_id = %s", fid("c304"))
    assert len(seen(page, "review")) == len(reviews)
    scores = sum((r[c] or 0) for r in reviews for c in
                 ("empathy", "listening", "question_quality", "move_fit", "mission_progress"))
    assert page.locator("main .star-on").count() == scores
    assert page.locator("main .star-off").count() == 5 * len(reviews) * 5 - scores


def test_every_page_keeps_the_banner_and_loads_nothing_from_outside(page):
    client = app()
    for path in WORKSPACE + WHOLE_PAGE:
        response = get(page, client, path)
        banner = only(page, "mode-banner")
        assert banner.is_visible() and banner.inner_text() == "FAKE DATA", path
        assert banner.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(198, 40, 40)"
        assert not re.search(r"https?://|@import|<link[^>]+stylesheet|<script[^>]+src",
                             response.text), path


def test_rail_is_on_workspace_pages_only_and_outside_main(page):
    client = app()
    for path in WORKSPACE:
        get(page, client, path)
        assert page.locator('[data-testid="rail"]').count() == 1, path
        assert page.locator('main [data-testid="rail"]').count() == 0, path
        assert page.locator("nav").count() == 1, path
    for path in WHOLE_PAGE:
        get(page, client, path)
        assert page.locator('[data-testid="rail"]').count() == 0, path
        kids = page.evaluate("[...document.body.querySelectorAll(':scope > :not(style)')]"
                             ".map(e => e.tagName + ':' + (e.dataset.testid || ''))")
        assert kids == ["DIV:mode-bar", "MAIN:"], (path, kids)
    missing = client.get("/no-such-page")
    assert missing.status_code == 404
    page.set_content(missing.text)
    assert page.locator('[data-testid="rail"]').count() == 0


def test_rail_labels_never_collide_with_the_four_home_views(page):
    client = app()
    get(page, client, "/")
    labels = [e.inner_text().strip() for e in seen(page, "rail-link")]
    assert labels and not (set(labels) & set(HOME_VIEWS)), labels
    assert len(labels) == len(set(labels))


def test_no_dashboard_template_loads_anything_from_outside():
    folder = ROOT / "dashboard" / "templates"
    files = sorted(folder.glob("*.html"))
    assert len(files) >= 10
    for path in files:
        text = path.read_text()
        assert not re.search(r"https?://|@import|<link|<script[^>]+src|<img", text), path.name


def test_warning_cards_read_as_plain_reasons(page):
    client = app()
    get(page, client, "/")
    kinds = {e.get_attribute("data-kind") for e in seen(page, "warning")}
    assert kinds <= {"alert", "flag", "family-hold", "missed-call", "no-activity"}
    for w in seen(page, "warning"):
        assert w.get_attribute("href").startswith("/")
        if w.get_attribute("data-kind") == "flag":
            assert "not a diagnosis" in w.inner_text().lower()

def test_call_review_lists_the_models_stored_for_the_call(page):
    client = app()
    for tail in ("c304", "c101"):
        call = fid(tail)
        get(page, client, f"/calls/{call}")
        want = expected_models(call)
        found = {}
        for row in page.locator(".models-card .model-row").all():
            role = row.locator("dt").inner_text().strip()
            found[role] = [c.inner_text().strip() for c in row.locator("code").all()]
        assert list(found) == ROLES
        for role in ROLES:
            assert found[role] == want.get(role, []), (tail, role)
        assert page.locator(".models-card").count() == 1


def test_account_call_rows_name_the_models_of_each_call(page):
    client = app()
    residents = rows("select id from residents where data_source = 'fake' order by first_name, id")
    for r in residents:
        get(page, client, f"/residents/{r['id']}")
        for row in seen(page, "account-call"):
            call = row.get_attribute("data-id")
            line = row.get_by_test_id("call-models")
            want = expected_models_line(call)
            if want:
                assert line.count() == 1 and line.inner_text().strip() == want, call
            else:
                assert line.count() == 0, call


def clock_s(seconds):
    seconds = int(round(seconds))
    return f"{seconds} s" if seconds < 60 else f"{seconds // 60} min {seconds % 60} s"


def test_conversation_metrics_match_the_call_and_its_turns(page):
    client = app()
    checked = 0
    for c in rows("select id, duration_s from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        turns = rows("select speaker, started_ms, ended_ms from turns where call_id = %s", c["id"])
        if not turns:
            assert page.locator(".chapters").count() == 0
            continue
        checked += 1
        spoke = {contract.Speaker.RESIDENT: 0, contract.Speaker.COMPANION: 0}
        for t in turns:
            spoke[t["speaker"]] += max(0, t["ended_ms"] - t["started_ms"])
        total = c["duration_s"] or round(max(t["ended_ms"] for t in turns) / 1000)
        want = [("Total call time", clock_s(total)),
                ("Resident speaking time", clock_s(spoke[contract.Speaker.RESIDENT] / 1000)),
                ("Companion speaking time", clock_s(spoke[contract.Speaker.COMPANION] / 1000))]
        got = [(m.locator(".conv-metric-label").inner_text().strip(),
                m.locator(".conv-metric-value").inner_text().strip())
               for m in page.locator(".viz").first.locator(".conv-metric").all()]
        assert got == want, c["id"]
    assert checked >= 20


def topic_label(text):
    low = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    for label, words in crm.TOPICS:
        if any(word + " " in low for word in words):
            return label
    return crm.SMALL_TALK


def test_topic_words_pick_a_short_topic():
    assert crm.topic_of("A man said my grandson is in jail and needs gift cards.") == "Phone call"
    assert crm.topic_of("Well, um, I was out by the tomatoes most of the morning.") == "Garden"
    assert crm.topic_of("Lunch was good today, they had the soup I like.") == "Food"
    assert crm.topic_of("I didn't sleep well again last night.") == "Sleep"
    assert crm.topic_of("It sounds a little lonely.") == "Feelings"
    assert crm.topic_of("Grace is coming Sunday with the little one.") == "Family"
    assert crm.topic_of("It was, um, one of those days.") == "Small talk"
    labels = [label for label, _ in crm.TOPICS] + [crm.SMALL_TALK]
    assert len(labels) == len(set(labels))
    for label in labels:
        assert 1 <= len(label.split()) <= 3, label
    for _, words in crm.TOPICS:
        assert words and all(w.startswith(" ") and w == w.lower() for w in words)


def test_chapters_cover_the_timeline_labelled_by_topic_and_speaker(page):
    client = app()
    checked = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        turns = rows("select turn_no, speaker, text, started_ms, ended_ms from turns "
                     "where call_id = %s order by turn_no", c["id"])
        if not turns:
            assert page.locator(".chapters").count() == 0
            continue
        checked += 1
        want = [topic_label(t["text"]) for t in turns]
        chapters = page.locator(".chapters .chapter").all()
        assert [ch.locator("span").inner_text().strip() for ch in chapters] == want, c["id"]
        for t, ch in zip(turns, chapters):
            tone = "tone-indigo" if t["speaker"] == contract.Speaker.RESIDENT else "tone-teal"
            assert tone in ch.get_attribute("class"), c["id"]
        pcts = [float(ch.evaluate("e => e.style.flexGrow")) for ch in chapters]
        assert abs(sum(pcts) - 100) < 0.5, (c["id"], sum(pcts))
        legend = [s.inner_text().strip() for s in page.locator(".chapters + .viz-legend > span").all()]
        assert len(legend) == len({t["speaker"] for t in turns}), c["id"]
        for line in legend:
            assert line.split(" ×")[0] in ("Resident", "Companion"), (c["id"], line)
    assert checked >= 20


def test_companion_move_stats_and_markers_match_the_rows(page):
    client = app()
    labels = {"mirror": "Mirror", "label": "Label", "follow_up": "Follow up", "steer": "Steer",
              "laugh": "Laugh", "comfort": "Comfort"}
    checked = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        turns = sql_one("select count(*) as n from turns where call_id = %s", c["id"])["n"]
        if not turns:
            continue
        checked += 1
        moves = rows("select d.move, count(*) as n, sum(t.ended_ms - t.started_ms) as ms, "
                     "min(d.turn_no) as first from director_moves d join turns t "
                     "on t.call_id = d.call_id and t.turn_no = d.turn_no "
                     "where d.call_id = %s and t.speaker = 'companion' "
                     "group by d.move order by first", c["id"])
        chips = [s.inner_text().strip() for s in page.locator(".moves-box .move-stat").all()]
        assert chips == [f"{labels[m['move']]} ×{m['n']} · {clock_s(m['ms'] / 1000)}"
                         for m in moves], c["id"]
        markers = page.locator("main svg circle").all()
        assert len(markers) == sum(m["n"] for m in moves), c["id"]
        titles = sorted(int(m.locator("title").text_content().split()[1].rstrip(":"))
                        for m in markers)
        want_turns = sorted(r["turn_no"] for r in rows(
            "select d.turn_no from director_moves d join turns t on t.call_id = d.call_id "
            "and t.turn_no = d.turn_no where d.call_id = %s and t.speaker = 'companion'",
            c["id"]))
        assert titles == want_turns, c["id"]
        if not moves:
            assert "No moves recorded" in page.locator(".moves-box").inner_text()
    assert checked >= 20


def test_judge_sentiment_bar_shows_the_stored_start_and_end(page):
    client = app()
    labels = {-2: "very negative", -1: "negative", 0: "neutral", 1: "positive", 2: "very positive"}
    checked = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        if not page.locator(".chapters").count():
            continue
        reviews = rows("select * from judge_reviews where call_id = %s order by pass", c["id"])
        first = reviews[0] if reviews else None
        start = first["sentiment_start"] if first else None
        end = first["sentiment_end"] if first else None
        row = page.locator(".sentiment-row")
        assert row.count() == 1, c["id"]
        if start is not None and end is not None:
            checked += 1
            assert row.locator(".sentiment-bar").count() == 1, c["id"]
            assert f"pass {first['pass']}" in row.inner_text()
            text = row.locator(".sentiment-labels").inner_text()
            assert f"Start: {labels[start]} ({start})" in text, c["id"]
            assert f"End: {labels[end]} ({end})" in text, c["id"]
        else:
            assert row.locator(".sentiment-bar").count() == 0, c["id"]
            assert "Not recorded" in row.inner_text(), c["id"]
    assert checked >= 20


def expected_feedback(call):
    """The simulated resident-feedback numbers, worked out from the call's own stored rows."""
    c = sql_one("select mood from calls where id = %s", call)
    checkin = rows("select * from resident_ratings where call_id = %s and source = 'checkin'", call)
    checkin = checkin[0] if checkin else None
    judge = None
    reviews = rows("select * from judge_reviews where call_id = %s order by pass", call)
    if reviews:
        vals = [reviews[0][k] for k in ("empathy", "listening", "question_quality", "move_fit",
                                        "mission_progress")]
        if all(v is not None for v in vals):
            judge = round(sum(vals) / 5, 1)
    if checkin and None not in (checkin["felt_heard"], checkin["enjoyed"], checkin["felt_pushed"]):
        score = round((checkin["felt_heard"] + checkin["enjoyed"]
                       + (6 - checkin["felt_pushed"])) / 3, 1)
    elif c["mood"] is not None:
        score = float(c["mood"] + 3)
    else:
        score = None
    if score is not None and judge is not None:
        gap = round(score - judge, 1)
        verdict = ("agree" if abs(gap) <= 0.5
                   else ("resident rates higher" if gap > 0 else "resident rates lower"))
    else:
        verdict = "not comparable"
    return score, judge, verdict, checkin


def test_feedback_survey_matches_the_stored_mood_checkin_and_judge(page):
    client = app()
    seen_checkin = seen_mood = seen_none = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        score, judge, verdict, checkin = expected_feedback(c["id"])
        card = page.locator(".feedback-card")
        assert card.count() == 1, c["id"]
        values = [v.inner_text().strip() for v in card.locator(".conv-metric-value").all()]
        assert values == [f"{score} of 5" if score is not None else "not simulated",
                          f"{judge} of 5" if judge is not None else "not judged", verdict], c["id"]
        lines = [l.inner_text().strip() for l in card.locator(".survey-line").all()]
        assert len(lines) == 5 and lines[0].startswith("Survey agent:"), c["id"]
        assert lines[1].startswith("Resident (simulated):"), c["id"]
        if checkin and checkin["why"]:
            assert checkin["why"] in lines[3], c["id"]
            seen_checkin += 1
        elif score is not None:
            assert "Nothing else to add." in lines[3], c["id"]
        if checkin is None and score is not None:
            seen_mood += 1
        if score is None:
            seen_none += 1
        assert "simulated" in card.inner_text().lower()
    assert seen_checkin >= 3 and seen_mood >= 10


def test_account_call_rows_show_the_simulated_feedback_line(page):
    client = app()
    for r in rows("select id from residents where data_source = 'fake' order by first_name, id"):
        get(page, client, f"/residents/{r['id']}")
        for row in seen(page, "account-call"):
            call = row.get_attribute("data-id")
            score, judge, verdict, _ = expected_feedback(call)
            line = row.get_by_test_id("call-feedback")
            if score is None:
                assert line.count() == 0, call
            else:
                assert line.count() == 1, call
                assert line.inner_text().strip() == (
                    f"Resident feedback (simulated) {score} of 5 · "
                    f"Judge {f'{judge} of 5' if judge is not None else 'not judged'} · {verdict}"), call
