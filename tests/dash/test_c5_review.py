"""Cases from C5's failed review, kept beside the locked test_c5_sim.py until a TEST-CHANGE."""
from db import contract
from tests.contract.seeded import fid
from tests.dash.test_c2_pages import (add, browser, change, fresh, in_process,  # noqa: F401
                                      lines, page, seen)
from tests.dash.test_c5_sim import (AGREEMENT_NOTICE, AMBER, assert_banner, check_missions,
                                    expected_agreement, expected_missions, plant_pairs, sim,  # noqa: F401
                                    sql_figure)


def agreement_page(page):
    page.set_content(in_process().get("/agreement").text)
    return lines(page.locator("main"))


def test_a_kappa_just_below_zero_has_no_minus_sign(page, fresh):
    change("delete from human_labels")
    for call, judged in [("c101", 1), ("c102", 5)]:
        change("update judge_reviews set empathy = %s where call_id = %s", judged, fid(call))
    # (person, judge): (1,1) x4, (2,1) x5, (1,5) x5, (2,5) x6, which is a kappa of -0.0029
    people = [("c101", 1)] * 4 + [("c101", 2)] * 5 + [("c102", 1)] * 5 + [("c102", 2)] * 6
    for n, (call, person) in enumerate(people):
        add("human_labels", id=fid(f"9c{n:02d}"), call_id=fid(call),
            labeler=f"l{n}@example.com", empathy=person)
    assert sql_figure(["fake"], ["empathy"])["kappa"] == "0.00"
    text = agreement_page(page)
    assert text == expected_agreement(["fake"])
    assert "Empathy: kappa 0.00, same score on 4 of 20 pairs." in text


def group(source, heading):
    """One source's own block, as the single-source page would say it."""
    return [heading] + expected_agreement([source])[2:]


def test_live_mode_keeps_sim_labels_apart_and_tagged(page, fresh, monkeypatch):
    monkeypatch.setattr(contract, "readable_sources", lambda mode=None: ["live", "sim"])
    change("update calls set data_source = 'live'")
    change("update calls set data_source = 'sim' where id = %s", fid("c101"))
    head = ["Ratings agreement", AGREEMENT_NOTICE]
    text = agreement_page(page)
    assert text == head + group("live", "Live calls") + group("sim", "Simulated calls SIM")
    assert [e.inner_text() for e in seen(page, "sim-tag")] == ["SIM"]
    change("update calls set data_source = 'sim'")  # sim labels only: still said and tagged
    assert agreement_page(page) == head + group("sim", "Simulated calls SIM")
    assert len(seen(page, "sim-tag")) == 1
    change("update calls set data_source = 'live'")
    assert agreement_page(page) == head + group("live", "Live calls")
    assert seen(page, "sim-tag") == []


def test_planted_sim_missions_are_listed(sim, page):
    """The locked real start reads `companion`, which may hold no sim run; this one must."""
    change("update calls set data_source = 'fake' where id not in (%s, %s)", fid("c101"), fid("c201"))
    assert len(expected_missions(["sim"])) == 2
    page.set_content(sim.get("/missions").text)
    assert_banner(page, "SIMULATED", AMBER)
    assert len(check_missions(page, ["sim"])) == 2 == len(seen(page, "sim-tag"))


def test_the_last_pass_wins_over_a_newer_row(page, fresh):
    plant_pairs([(1, 5), (5, 1)])  # pass 1, written now, disagrees completely
    for n, judged in enumerate([1, 5]):
        add("judge_reviews", id=fid(f"9d0{n}"), call_id=fid(f"c10{n + 1}"), model="groq/test",
            rubric_version="v", **{"pass": 2}, empathy=judged, risk_level="none", evidence="{}",
            created_at="2000-01-01T00:00:00+00:00")
    assert "Empathy: kappa 1.00, same score on 2 of 2 pairs." in agreement_page(page)
