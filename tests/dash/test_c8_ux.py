"""C-dash: the CRM-style UX (unlocked check; not a locked milestone check).

Home is the caseload: stat tiles, warning cards and a table of residents with a call-rhythm
strip. Each resident has an account page (/residents/{id}) with warnings, calls, changes in
conversation, family mode and trends. The call review gains a speaker timeline and judge stars.
The left rail is on workspace pages only; the whole-page-locked routes (/trends, /alerts,
/family, error pages) keep the bar + main DOM their locked checks compare.

Every number on the new pages is compared with its own database rows. Nothing loads from outside
the app. Tests that change the database reseed it afterwards."""
import re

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
            assert page.locator(".conv-metrics").count() == 0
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
               for m in page.locator(".conv-metric").all()]
        assert got == want, c["id"]
    assert checked >= 20


def test_chapters_cover_the_timeline_labelled_by_move_or_speaker(page):
    client = app()
    moves = {"mirror": "Mirror", "label": "Label", "follow_up": "Follow up", "steer": "Steer",
             "laugh": "Laugh", "comfort": "Comfort"}
    checked = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        turns = rows("select t.turn_no, t.speaker, t.started_ms, t.ended_ms, d.move from turns t "
                     "left join director_moves d on d.call_id = t.call_id and d.turn_no = t.turn_no "
                     "and t.speaker = 'companion' where t.call_id = %s order by t.turn_no", c["id"])
        if not turns:
            assert page.locator(".chapters").count() == 0
            continue
        checked += 1
        total = max(t["ended_ms"] for t in turns)
        want = []
        for i, t in enumerate(turns):
            if t["speaker"] == contract.Speaker.COMPANION and t["move"]:
                want.append(moves[t["move"]])
            else:
                want.append("Resident" if t["speaker"] == contract.Speaker.RESIDENT else "Companion")
        chapters = page.locator(".chapters .chapter").all()
        assert [ch.locator("span").inner_text().strip() for ch in chapters] == want, c["id"]
        pcts = [float(ch.evaluate("e => e.style.flexGrow")) for ch in chapters]
        assert abs(sum(pcts) - 100) < 0.5, (c["id"], sum(pcts))
        legend = [s.inner_text().strip() for s in page.locator(".chapters + .viz-legend > span").all()]
        assert len(legend) == len(set(want)), c["id"]
        for line in legend:
            assert any(line.startswith(w + " ") for w in set(want)), (c["id"], line)
    assert checked >= 20


def test_judge_sentiment_bar_shows_the_stored_start_and_end(page):
    client = app()
    labels = {-2: "very negative", -1: "negative", 0: "neutral", 1: "positive", 2: "very positive"}
    checked = 0
    for c in rows("select id from calls where data_source = 'fake' order by id"):
        get(page, client, f"/calls/{c['id']}")
        if not page.locator(".conv-metrics").count():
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
