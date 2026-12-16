"""Milestone C2: the promises the review and the promise sweep found unguarded.

The locked check is test_c2_pages.py; this file adds the cases it cannot tell apart. Every test
that changes the database reseeds it afterwards."""
import ast
import enum

import jinja2
import pytest
from fastapi.testclient import TestClient
from jinja2 import nodes

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_pages import (alert_row, base, browser, card, change, fresh, needs,  # noqa: F401
                                      only, page, post, residents, seen, shown)

ENUM_VALUES = {str(member) for value in vars(contract).values()
               if isinstance(value, type) and issubclass(value, enum.StrEnum)
               for member in value}
# Words a person reads that happen to spell an enum value: (file, word) -> how often.
DISPLAY_TEXT = {("templates/residents.html", "none"): 2}


# ---------- enum strings come from db/contract.py ----------

def python_strings(source):
    """Every string in the code, leaving out field names (dict keys and subscripts)."""
    tree = ast.parse(source)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            names |= {id(k) for k in node.keys}
        if isinstance(node, ast.Subscript):
            names.add(id(node.slice))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in names]


def template_strings(source):
    return [n.value for n in jinja2.Environment().parse(source).find_all(nodes.Const)
            if isinstance(n.value, str)]


def retyped(strings):
    """Enum values written out: a whole string, or a quoted word inside one (SQL text)."""
    found = [s for s in strings if s in ENUM_VALUES]
    for s in strings:
        found += [word for word in s.split("'")[1::2] if word in ENUM_VALUES]
    return found


def test_the_scan_sees_retyped_values():
    assert retyped(python_strings("x = 'urgent'")) == ["urgent"]
    assert retyped(python_strings("q = \"c.kind in ('calls', 'family')\"")) == ["calls", "family"]
    assert retyped(python_strings("row = {'resident': r['calls']}")) == []
    assert retyped(template_strings("{% if a.status == 'open' %}{% endif %}")) == ["open"]


def test_no_dashboard_file_retypes_an_enum_value():
    folder = ROOT / "dashboard"
    files = sorted(folder.rglob("*.py")) + sorted(folder.rglob("*.html"))
    assert len(files) >= 9
    found = {}
    for path in files:
        strings = python_strings if path.suffix == ".py" else template_strings
        for word in retyped(strings(path.read_text())):
            key = (path.relative_to(folder).as_posix(), word)
            found[key] = found.get(key, 0) + 1
    assert found == DISPLAY_TEXT


# ---------- clinician flags ----------

def test_the_page_itself_says_a_flag_is_not_a_diagnosis(base, page, fresh):
    change("update clinician_flags set summary = 'Longer pauses over two weeks.'")
    needs(page, base)
    text = card(page, "clinician-flag", "f001").inner_text().lower()
    assert "changes in conversation" in text and "not a diagnosis" in text


def test_a_flag_quote_on_a_call_is_labelled_changes_in_conversation(base, page):
    page.goto(f"{base}/calls/{fid('c304')}")
    assert "changes in conversation" in only(page, "flag-quote").inner_text()


@pytest.mark.parametrize("own_speech_consent", [
    "delete from consents where kind = 'speech_analysis' and resident_id = %s",
    "update consents set consented = false where kind = 'speech_analysis' and resident_id = %s",
])
def test_only_her_own_speech_analysis_consent_shows_her_flag(base, page, fresh,
                                                            own_speech_consent):
    """Everyone else still consents, and so does she for every other kind."""
    change("update consents set consented = true, share_with = 'clinician', withdrawn_at = null")
    change(own_speech_consent, fid("a003"))
    assert needs(page, base)[1] == []
    assert only(residents(page, base)[fid("a003")], "new-flags").inner_text() == "0"
    page.goto(f"{base}/calls/{fid('c304')}")
    assert seen(page, "flag-quote") == []


@pytest.mark.parametrize("gone,left", [("alerts", "clinician-flag"),
                                       ("clinician_flags", "alert")])
def test_the_empty_message_needs_both_lists_empty(base, page, fresh, gone, left):
    change(f"delete from {gone}")
    needs(page, base)
    assert shown(page, left) and seen(page, "empty") == []


# ---------- only this mode's rows ----------

def test_an_alert_outside_this_modes_sources_cannot_be_acknowledged(base, fresh):
    change("update alerts set data_source = 'sim' where id = %s", fid("e002"))
    before = alert_row("e002")
    assert before["status"] == "open"
    assert post(f"{base}/alerts/{fid('e002')}/acknowledge") == 404
    assert alert_row("e002") == before


def test_pages_leave_out_rows_outside_this_modes_sources(base, page, fresh):
    for table, tail in [("alerts", "e002"), ("clinician_flags", "f001"), ("calls", "c306"),
                        ("residents", "a004")]:
        change(f"update {table} set data_source = 'sim' where id = %s", fid(tail))
    alerts, flags = needs(page, base)
    assert alerts == [fid("e003")] and flags == []
    found = residents(page, base)
    assert fid("a004") not in found and len(found) == 3
    assert fid("c306") not in shown(page, "call")
    assert page.goto(f"{base}/calls/{fid('c306')}").status == 404


# ---------- the numbers on residents ----------

def add_call(tail, who, status, when):
    with contract.connect(seeded_url()) as c:
        contract.insert(c, "calls", {"id": fid(tail), "resident_id": fid(who), "status": status,
                                     "scheduled_at": when})


def test_calls_still_to_come_or_under_way_are_not_counted_as_unanswered(base, page, fresh):
    add_call("c901", "a001", contract.CallStatus.SCHEDULED, "2026-12-08T18:00:00+00:00")
    add_call("c902", "a001", contract.CallStatus.IN_PROGRESS, "2026-12-07T18:00:00+00:00")
    alpha = residents(page, base)[fid("a001")]
    assert only(alpha, "answered").inner_text() == "7 of 7 calls answered"
    assert {fid("c901"), fid("c902")} <= set(shown(alpha, "call"))


@pytest.mark.parametrize("status", ["missed", "dropped", "error"])
def test_a_call_that_failed_is_counted_as_not_answered(base, page, fresh, status):
    add_call("c901", "a001", status, "2026-12-07T18:00:00+00:00")
    alpha = residents(page, base)[fid("a001")]
    assert only(alpha, "answered").inner_text() == "7 of 8 calls answered"


def test_mood_check_in_and_family_note_are_the_newest(base, page, fresh):
    change("update calls set mood = -2 where resident_id = %s", fid("a001"))
    newest = rows("select id from calls where resident_id = %s and status = 'completed' "
                  "order by scheduled_at desc limit 1", fid("a001"))[0]["id"]
    change("update calls set mood = 2 where id = %s", newest)
    change("update resident_ratings set checkin_answer = 'yes'")
    oldest = rows("select id from calls where resident_id = %s and status = 'completed' "
                  "order by scheduled_at limit 1", fid("a001"))[0]["id"]
    with contract.connect(seeded_url()) as c:
        for call, source, answer in [(oldest, "checkin", "no"), (newest, "sim_private", "unsure")]:
            c.execute("delete from resident_ratings where call_id = %s", [call])
            contract.insert(c, "resident_ratings",
                            {"call_id": call, "source": source, "checkin_answer": answer})
        contract.insert(c, "resident_ratings",
                        {"call_id": newest, "source": "checkin", "checkin_answer": "yes"})
        contract.insert(c, "family_updates", {"resident_id": fid("a001"), "week_of": "2026-11-23",
                                              "mode": "hold", "status": "skipped_hold"})
    alpha = residents(page, base)[fid("a001")]
    assert only(alpha, "last-mood").inner_text() == "+2"
    assert only(alpha, "last-checkin").inner_text() == "yes"
    assert only(alpha, "family-update").get_attribute("data-status") == "sent"


def test_a_private_rating_is_never_shown_as_her_check_in_answer(base, page, fresh):
    change("update resident_ratings set source = 'sim_private', checkin_answer = 'no'")
    alpha = residents(page, base)[fid("a001")]
    assert only(alpha, "last-checkin").inner_text() == "none"


def test_call_times_on_residents_are_in_her_timezone(base, page):
    residents(page, base)
    assert "2026-12-03 10:00" in card(page, "call", "c304").inner_text()


# ---------- call detail ----------

def test_a_failed_guardrail_shows_on_its_turn(base, page, fresh):
    change("update guardrail_checks set result = 'fail' where call_id = %s and result = 'unsure'",
           fid("c306"))
    page.goto(f"{base}/calls/{fid('c306')}")
    turn = page.locator('[data-testid="turn"][data-turn="10"]')
    assert "fail" in only(turn, "guardrail").inner_text()


def test_a_guardrail_on_the_whole_call_still_shows(base, page, fresh):
    change("update guardrail_checks set result = 'fail', turn_no = null "
           "where call_id = %s and result = 'unsure'", fid("c306"))
    page.goto(f"{base}/calls/{fid('c306')}")
    assert "no medical advice: fail" in only(page, "call-guardrail").inner_text()


def test_a_review_that_needs_a_person_says_so(base, page, fresh):
    change("update judge_reviews set needs_human = false where call_id = %s", fid("c304"))
    page.goto(f"{base}/calls/{fid('c304')}")
    assert "needs a person" not in only(page, "review").inner_text()
    change("update judge_reviews set needs_human = true where call_id = %s", fid("c304"))
    page.reload()
    assert "needs a person" in only(page, "review").inner_text()


# ---------- her words and our logs ----------

SAID = '<b>bold</b><script>document.title = "ran"</script>'


def test_words_quoted_on_needs_a_person_and_flags_are_never_run(base, page, fresh):
    change("update alerts set companion_said = %s, excerpt = "
           "jsonb_set(excerpt, '{0,text}', to_jsonb(%s::text)) where id = %s",
           SAID, SAID, fid("e002"))
    change("update clinician_flags set summary = %s, "
           "excerpts = jsonb_set(excerpts, '{0,quote}', to_jsonb(%s::text))", SAID, SAID)
    needs(page, base)
    assert card(page, "alert", "e002").inner_text().count(SAID) == 2
    assert card(page, "clinician-flag", "f001").inner_text().count(SAID) == 2
    assert page.title() != "ran"
    page.goto(f"{base}/calls/{fid('c304')}")
    assert SAID in only(page, "flag-quote").inner_text() and page.title() != "ran"


def test_a_database_error_logs_its_kind_and_never_its_message(monkeypatch, capsys):
    import psycopg
    seeded_url()
    from dashboard.app import create_app
    app = TestClient(create_app(), raise_server_exceptions=False)

    def down(*args, **kwargs):
        raise psycopg.OperationalError("password=detail-that-must-not-be-logged")

    monkeypatch.setattr(contract, "connect", down)
    capsys.readouterr()
    assert app.get("/residents").status_code == 503
    out = "".join(capsys.readouterr())
    assert "database error: OperationalError" in out
    assert "detail-that-must-not-be-logged" not in out
