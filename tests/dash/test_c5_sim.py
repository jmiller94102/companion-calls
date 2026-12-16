"""Milestone C5: the sim run views. Every mission is listed, the ratings agreement figure equals SQL,
and in sim mode the banner is amber SIMULATED.

Both pages are compared whole, line by line, with their own database rows. A sim run cannot be
written to `companion` from a test, so the sim cases mark rows of the fake database as sim and
start the app in sim mode on it; one case starts the real app in sim mode and only reads.

"Ratings agreement" is the judge against the people who labeled the same calls (CONTRACT.md "Seed
dataset", docs/operations.md): weighted Cohen's kappa, quadratic weights."""
import psycopg
import pytest

from dashboard import queries
from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_banner import assert_page
from tests.dash.test_c2_pages import (add, base, browser, change, fresh, in_process,  # noqa: F401
                                      lines, only, page, seen)
from tests.dash.test_c3_trends import every_table
from tests.dash.test_12_shell import serve, stop

SCORES = [("empathy", "Empathy"), ("listening", "Listening"),
          ("question_quality", "Question quality"), ("move_fit", "Move fit"),
          ("mission_progress", "Mission progress")]
MISSIONS_NOTICE = "The checklist planned for each call, oldest call first."
AGREEMENT_NOTICE = ("How closely the judge's quality scores match the scores people gave the same "
                    "calls. Weighted Cohen's kappa (quadratic weights): 1 is full agreement, 0 is "
                    "what chance would give. The target is 0.6 or more.")
NO_LABELS = "No human labels on judged calls yet."
AMBER, RED = "rgb(178, 106, 0)", "rgb(198, 40, 40)"


def said(text):
    """A stored value as a person reads it on one line."""
    return " ".join(text.split())


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------- what the database says ----------

def expected_missions(sources):
    return rows(
        "select m.id::text as id, c.id::text as call_id, c.status, c.data_source, c.sim_day, "
        "r.first_name, r.last_name, s.label, s.missions_on, "
        "to_char(c.scheduled_at at time zone r.timezone, 'YYYY-MM-DD HH24:MI') as at "
        "from missions m join calls c on c.id = m.call_id join residents r on r.id = c.resident_id "
        "left join sim_runs s on s.id = c.sim_run_id where c.data_source = any(%s) "
        "order by c.scheduled_at, r.first_name, m.id", sources)


def expected_goals(mission):
    return rows("select id::text as id, kind, text, why, added_by, status, covered_turn_no "
                "from mission_goals where mission_id = %s order by id", mission)


def card_lines(m, goals):
    name = f"{m['first_name']} {m['last_name'] or ''}" + (" SIM" if m["data_source"] == "sim" else "")
    out = [said(name), f"Call {m['at']} · {m['status'].replace('_', ' ')} · open the call"]
    if m["label"]:
        day = "" if m["sim_day"] is None else f", day {m['sim_day']}"
        out.append(said(f"Sim run {m['label']}{day}, missions {'on' if m['missions_on'] else 'off'}."))
    if not goals:
        out.append("No goals.")
    for g in goals:
        turn = "" if g["covered_turn_no"] is None else f" at turn {g['covered_turn_no']}"
        why = f" · why: {g['why']}" if g["why"] else ""
        out.append(said(g["text"]))
        out.append(said(f"{g['kind']} · {g['status'].replace('_', ' ')}{turn} · added by "
                        f"{g['added_by'].replace('_', ' ')}{why}"))
    return out


SQL_FIGURE = """
with latest as (select distinct on (call_id) * from judge_reviews
                order by call_id, pass desc, created_at desc),
pairs as (select k.kind, h.call_id, h.labeler, k.h, k.j from human_labels h
          join latest l on l.call_id = h.call_id join calls c on c.id = h.call_id
          cross join lateral (values ('empathy', h.empathy, l.empathy),
              ('listening', h.listening, l.listening),
              ('question_quality', h.question_quality, l.question_quality),
              ('move_fit', h.move_fit, l.move_fit),
              ('mission_progress', h.mission_progress, l.mission_progress)) k(kind, h, j)
          where c.data_source = any(%s) and k.h is not null and k.j is not null),
picked as (select * from pairs where kind = any(%s))
select count(*) as n, count(*) filter (where h = j) as same,
       count(distinct call_id) as calls, count(distinct labeler) as labelers,
       round(1 - (count(*) * sum((h - j) * (h - j)))::numeric  -- one division, so ties stay exact
             / nullif((select sum((a.h - b.j) * (a.h - b.j))
                       from picked a cross join picked b), 0), 2)::text as kappa
from picked"""


def sql_figure(sources, kinds):
    return rows(SQL_FIGURE, sources, kinds)[0]


def figure_line(label, f):
    if not f["n"]:
        return f"{label}: no scores to compare."
    kappa = f["kappa"] or "not defined (every score is the same)"
    return f"{label}: kappa {kappa}, same score on {f['same']} of {plural(f['n'], 'pair')}."


def expected_agreement(sources):
    """The whole page's words, each figure from SQL."""
    total = sql_figure(sources, [k for k, _ in SCORES])
    head = ["Ratings agreement", AGREEMENT_NOTICE]
    if not total["n"]:
        return head + [NO_LABELS]
    return head + [f"Compared: {plural(total['calls'], 'call')}, "
                   f"{plural(total['labelers'], 'labeler')}.",
                   figure_line("All quality scores", total)] + [
        figure_line(label, sql_figure(sources, [kind])) for kind, label in SCORES]


# ---------- the pages, whole ----------

PAINTED = """() => [...document.querySelectorAll('main h1, main h2, main p, main div, main a, main span')]
  .filter(e => e.innerText.trim()).filter(e => {
    let opacity = 1;
    for (let n = e; n; n = n.parentElement) opacity *= parseFloat(getComputedStyle(n).opacity);
    const s = getComputedStyle(e), box = e.getBoundingClientRect();
    const tag = e.classList.contains('sim-tag');
    return opacity < 1 || s.visibility !== 'visible' || parseFloat(s.fontSize) < 12 || box.width < 3
      || box.right < 0 || box.bottom + window.scrollY < 0 || s.color === 'rgba(0, 0, 0, 0)'
      || (s.color === 'rgb(255, 255, 255)' && !tag);
  }).map(e => e.outerHTML.slice(0, 80))"""


def assert_banner(page, text, shade):
    banner = page.get_by_test_id("mode-banner")
    assert banner.is_visible() and banner.inner_text() == text
    assert banner.evaluate("e => getComputedStyle(e).backgroundColor") == shade


def check_missions(page, sources):
    """The page on screen lists exactly these sources' missions, each saying its own rows."""
    missions = expected_missions(sources)
    cards = seen(page, "mission")
    assert [c.get_attribute("data-id") for c in cards] == [m["id"] for m in missions]
    whole = ["Missions", MISSIONS_NOTICE,
             f"{plural(len(missions), 'mission')}." if missions else "No missions yet."]
    for element, m in zip(cards, missions):
        goals = expected_goals(m["id"])
        assert [g.get_attribute("data-id") for g in seen(element, "goal")] == [g["id"] for g in goals]
        assert lines(element) == card_lines(m, goals), m["id"]
        assert element.locator("a").get_attribute("href") == f"/calls/{m['call_id']}"
        whole += card_lines(m, goals)
    assert lines(page.locator("main")) == whole
    assert len(seen(page, "sim-tag")) == len([m for m in missions if m["data_source"] == "sim"])
    assert page.evaluate(PAINTED) == []
    return missions


def check_agreement(page, sources):
    assert lines(page.locator("main")) == expected_agreement(sources)
    keys = [e.get_attribute("data-id") for e in seen(page, "agreement")]
    labeled = bool(sql_figure(sources, [k for k, _ in SCORES])["n"])
    assert keys == (["all"] + [k for k, _ in SCORES] if labeled else [])
    assert page.evaluate(PAINTED) == []


def open_page(page, base, path):
    assert page.goto(base + path).status == 200
    assert_banner(page, "FAKE DATA", RED)


def agreement_lines(page, base):
    open_page(page, base, "/agreement")
    check_agreement(page, ["fake"])
    return lines(page.locator("main"))


# ---------- missions ----------

def test_every_mission_is_listed_with_its_own_goals(base, page):
    open_page(page, base, "/missions")
    missions = check_missions(page, ["fake"])
    assert len(missions) == rows("select count(*) as n from missions")[0]["n"] == 25


MARKUP = "<b>bold</b><script>document.body.innerHTML='ran'</script>"


def test_each_value_on_a_mission_is_its_own_row(base, page, fresh):
    """Plain, missing and awkward values: each must read as stored."""
    change("update residents set timezone = 'Pacific/Auckland' where id = %s", fid("a002"))
    change("update residents set last_name = null, first_name = %s where id = %s",
           "Test Resident <i>Delta</i>", fid("a004"))
    change("update mission_goals set status = 'rolled_over', added_by = 'live_updater', why = null, "
           "covered_turn_no = null, kind = 'safety', text = %s where id = "
           "(select id from mission_goals order by id limit 1)", MARKUP)
    change("update mission_goals set status = 'dropped', added_by = 'rollover', why = %s, "
           "covered_turn_no = 0 where id = (select id from mission_goals order by id offset 1 limit 1)",
           MARKUP)
    unlink_goals()
    change("delete from mission_goals where mission_id = "
           "(select id from missions where call_id = %s)", fid("c102"))
    run = rows("select id::text as id from sim_runs")[0]["id"]
    change("update calls set sim_run_id = %s, sim_day = 3, status = 'dropped' where id = %s",
           run, fid("c101"))
    add("sim_runs", id=fid("9901"), resident_id=fid("a001"), label="rose-60d <missions-off>",
        missions_on=False, days=60, starts_on="2026-12-01", model="ollama/llama3.1:8b", seed=1,
        status="running")
    change("update calls set sim_run_id = %s, sim_day = null where id = %s", fid("9901"), fid("c103"))
    change("update calls set sim_day = 9 where id = %s", fid("c104"))  # a day but no run
    open_page(page, base, "/missions")
    assert len(check_missions(page, ["fake"])) == 25
    text = page.locator("main").inner_text()
    for part in [MARKUP, "day 3, missions on.", "rose-60d <missions-off>, missions off.",
                 "rolled over", "added by live updater", "at turn 0", "No goals."]:
        assert part in text, part
    assert "day 9" not in text and "None" not in text


def unlink_goals():
    """Moves and rolled-over goals point at goals, which would block deleting a mission."""
    change("update director_moves set mission_goal_id = null")
    change("update mission_goals set rolled_from_goal_id = null")


def test_one_mission_and_no_mission_say_so(base, page, fresh):
    unlink_goals()
    change("delete from missions where call_id <> %s", fid("c101"))
    open_page(page, base, "/missions")
    assert len(check_missions(page, ["fake"])) == 1 and "1 mission." in lines(page.locator("main"))
    change("delete from missions")
    open_page(page, base, "/missions")
    assert check_missions(page, ["fake"]) == []
    assert only(page, "empty").inner_text() == "No missions yet."


def test_a_call_from_another_source_is_left_out(base, page, fresh):
    change("update calls set data_source = 'sim' where id in (%s, %s)", fid("c101"), fid("c201"))
    open_page(page, base, "/missions")
    assert len(check_missions(page, ["fake"])) == 23
    agreement_lines(page, base)
    with contract.connect(seeded_url()) as c:
        for query in (queries.missions, queries.mission_goals, queries.rating_pairs):
            assert query(c, ["fake"]) and query(c, ["sim"])
            assert {str(r.get("call_id") or r.get("mission_id")) for r in query(c, ["sim"])}.isdisjoint(
                str(r.get("call_id") or r.get("mission_id")) for r in query(c, ["fake"]))
            assert not query(c, ["live"])


# ---------- ratings agreement ----------

def test_the_agreement_figures_equal_sql(base, page):
    open_page(page, base, "/agreement")
    check_agreement(page, ["fake"])
    total = sql_figure(["fake"], [k for k, _ in SCORES])
    assert (total["n"], total["calls"], total["labelers"]) == (100, 10, 2) and total["kappa"]


def plant_pairs(pairs, kind="empathy"):
    """Replace every label with one labeler's (person, judge) pairs for one score."""
    change("delete from human_labels")
    for n, (person, judged) in enumerate(pairs):
        call = fid(f"c10{n + 1}")
        change(f"update judge_reviews set {kind} = %s where call_id = %s", judged, call)
        add("human_labels", id=fid(f"9a0{n}"), call_id=call, labeler="one@example.com",
            **{kind: person})


@pytest.mark.parametrize("pairs,kappa,same", [
    ([(1, 1), (2, 3), (3, 3), (4, 5)], "0.86", 2),    # linear weights would say 0.67
    ([(1, 2), (1, 3), (4, 5)], "0.63", 0),            # 0.625: halves go up, as SQL's do
    ([(1, 5), (5, 1)], "-1.00", 0),
    ([(1, 1), (5, 5)], "1.00", 2),
    ([(2, 3), (2, 3)], "0.00", 0),
    ([(3, 3), (3, 3)], "not defined (every score is the same)", 2),
    ([(4, 2)], "0.00", 0),
])
def test_known_pairs_give_known_figures(base, page, fresh, pairs, kappa, same):
    plant_pairs(pairs)
    text = agreement_lines(page, base)
    tail = f"kappa {kappa}, same score on {same} of {plural(len(pairs), 'pair')}."
    assert f"Compared: {plural(len(pairs), 'call')}, 1 labeler." in text
    assert f"All quality scores: {tail}" in text and f"Empathy: {tail}" in text
    assert "Listening: no scores to compare." in text


def test_each_score_is_compared_with_its_own(base, page, fresh):
    change("delete from human_labels")
    change("update judge_reviews set empathy = 1, listening = 2, question_quality = 3, "
           "move_fit = 4, mission_progress = 5")
    for n, call in enumerate(["c101", "c102"]):
        add("human_labels", id=fid(f"9a1{n}"), call_id=fid(call), labeler="one@example.com",
            empathy=1 + n, listening=2, question_quality=3 - n, move_fit=4, mission_progress=5 - n)
    text = agreement_lines(page, base)
    for label in ["Empathy", "Question quality", "Mission progress"]:
        assert f"{label}: kappa 0.00, same score on 1 of 2 pairs." in text
    for label in ["Listening", "Move fit"]:
        assert f"{label}: kappa not defined (every score is the same), same score on 2 of 2 pairs." in text


def test_the_judges_last_pass_is_the_one_compared(base, page, fresh):
    plant_pairs([(1, 5), (5, 1)])
    for n, judged in enumerate([1, 5]):
        add("judge_reviews", id=fid(f"9b0{n}"), call_id=fid(f"c10{n + 1}"), model="groq/test",
            rubric_version="v", **{"pass": 2}, empathy=judged, risk_level="none", evidence="{}")
    assert "Empathy: kappa 1.00, same score on 2 of 2 pairs." in agreement_lines(page, base)


def test_a_score_either_side_left_empty_is_not_compared(base, page, fresh):
    plant_pairs([(1, 1), (5, 5), (2, None), (None, 4)])
    text = agreement_lines(page, base)
    assert "Compared: 2 calls, 1 labeler." in text
    assert "Empathy: kappa 1.00, same score on 2 of 2 pairs." in text


def test_no_labels_on_judged_calls_says_so(base, page, fresh):
    change("delete from memory_checks")  # these two point at judge reviews
    change("delete from guardrail_checks")
    change("delete from judge_reviews where call_id in (select call_id from human_labels) "
           "and call_id <> %s", fid("c101"))
    assert "Compared: 1 call, 2 labelers." in agreement_lines(page, base)
    change("delete from judge_reviews")
    text = agreement_lines(page, base)
    assert text == ["Ratings agreement", AGREEMENT_NOTICE, NO_LABELS]
    assert only(page, "empty").inner_text() == NO_LABELS


# ---------- the sim run ----------

@pytest.fixture
def sim(monkeypatch, fresh):
    """The app in sim mode, on the fake database with every resident and call marked sim."""
    url = seeded_url()
    change("update residents set data_source = 'sim'")
    change("update calls set data_source = 'sim'")
    monkeypatch.setattr(contract, "data_mode",
                        lambda mode=None: contract.DataSource(mode or "sim"))
    monkeypatch.setattr(contract, "database_url", lambda mode=None: url)
    monkeypatch.setattr(contract, "assert_data_mode", lambda *a, **k: "")
    return in_process()


def test_sim_mode_is_amber_and_tags_every_mission(sim, page):
    page.set_content(sim.get("/missions").text)
    assert_banner(page, "SIMULATED", AMBER)
    assert len(check_missions(page, ["sim"])) == 25 == len(seen(page, "sim-tag"))
    page.set_content(sim.get("/agreement").text)
    assert_banner(page, "SIMULATED", AMBER)
    check_agreement(page, ["sim"])
    assert len(seen(page, "agreement")) == 6


def test_sim_mode_shows_no_fake_row(sim, page):
    change("update calls set data_source = 'fake' where id <> %s", fid("c101"))
    page.set_content(sim.get("/missions").text)
    assert len(check_missions(page, ["sim"])) == 1
    page.set_content(sim.get("/agreement").text)
    check_agreement(page, ["sim"])
    assert "Compared: 1 call, 2 labelers." in lines(page.locator("main"))


@pytest.mark.parametrize("path,query", [("/missions", "missions"), ("/agreement", "rating_pairs")])
@pytest.mark.parametrize("error,status,words", [
    (psycopg.OperationalError, 503, "Cannot read the database. Try again shortly."),
    (RuntimeError, 500, "That did not work. Try again shortly."),
])
def test_a_failed_read_is_a_page_with_the_banner_and_no_detail(page, monkeypatch, path, query,
                                                              error, status, words):
    seeded_url()

    def broken(*args):
        raise error("detail-that-must-not-show")

    client = in_process()
    monkeypatch.setattr(queries, query, broken)
    response = client.get(path)
    assert response.status_code == status
    assert_page(page, response.text, "Something went wrong", words)
    assert "detail-that-must-not-show" not in response.text and "Traceback" not in response.text


def test_the_real_app_in_sim_mode_reads_companion(page, monkeypatch):
    """A real start: amber banner, the companion database, its sim missions. Reads only."""
    url = contract.db_url("companion")
    monkeypatch.setenv("DATABASE_URL", url)
    address, env = serve("sim")
    try:
        with contract.connect(url) as c:
            wanted = [str(r["id"]) for r in queries.missions(c, ["sim"])]
            counted = c.execute("select count(*) as n from missions m join calls k on k.id = m.call_id "
                                "where k.data_source = 'sim'").fetchone()["n"]
        for path in ["/missions", "/agreement"]:
            assert page.goto(address + path).status == 200
            assert_banner(page, "SIMULATED", AMBER)
            assert only(page, "db-name").inner_text() == "companion"
        assert page.goto(address + "/missions").status == 200
        assert [e.get_attribute("data-id") for e in seen(page, "mission")] == wanted
        assert len(wanted) == counted
    finally:
        stop(env)


# ---------- reaching the pages, and leaving the database alone ----------

def test_the_home_page_links_to_both(base, page):
    for name, heading in [("Missions", "Missions"), ("Ratings agreement", "Ratings agreement")]:
        assert page.goto(base + "/").status == 200
        page.get_by_role("link", name=name, exact=True).click()
        assert page.inner_text("h1") == heading
        assert page.title() == f"{heading} · Companion calls"


def test_opening_the_pages_writes_to_no_table(base, page, fresh):
    before = every_table()
    assert before["missions"] and before["mission_goals"] and before["human_labels"]
    for path in ["/missions", "/agreement"]:
        assert page.goto(base + path).status == 200
    after = every_table()
    assert [n for n in before if before[n] != after[n]] == []
