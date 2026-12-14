"""Milestone 01 promises the audit found unguarded (docs/promises/01.md)."""
import json
import re

import pytest

from db import contract
from tests.contract import docspec as d
from tests.contract.test_events import ENUM_NAMES, SAMPLES, envelope


def test_every_enum_lists_the_values_in_the_contract_table():
    table = {row[0]: row[1] for row in d.table_rows("Enums")}
    assert set(ENUM_NAMES) <= set(table)
    for name, enum in ENUM_NAMES.items():
        listed = table[name].split(" (close reason:")
        assert [v.strip() for v in listed[0].split(",")] == [m.value for m in getattr(contract, enum)]
        if len(listed) > 1:
            assert [v.strip(" )") for v in listed[1].split(",")] \
                == [m.value for m in contract.CloseReason]


def test_backchannel_kinds_are_the_three_the_contract_names():
    row = next(r for r in d.table_rows("Events between components") if "backchannel" in r[0])
    assert re.findall(r"mm_hm|breath|laugh", row[2]) == [m.value for m in contract.Backchannel]
    assert len(contract.Backchannel) == 3


def test_an_event_is_version_1_unless_it_says_otherwise():
    bare = envelope("backchannel", SAMPLES["backchannel"])
    bare.pop("v")
    assert contract.parse_event(bare).v == 1


def test_an_event_is_sent_on_the_call_events_channel():
    url = contract.db_url("companion_fake_0")
    with contract.connect(url, autocommit=True) as listener, contract.connect(url) as sender:
        listener.execute("listen call_events")
        sent = envelope("turn.partial", SAMPLES["turn.partial"])
        contract.emit_event(sender, sent)
        sender.commit()
        got = list(listener.notifies(timeout=5, stop_after=1))
    assert [n.channel for n in got] == ["call_events"]
    assert json.loads(got[0].payload)["payload"] == SAMPLES["turn.partial"]


@pytest.mark.parametrize("source", ["live", "sim"])
def test_a_partial_from_another_mode_is_refused(source):
    """A partial is never stored, so insert() cannot be what refuses it."""
    with contract.connect(contract.db_url("companion_fake_0")) as c:
        with pytest.raises(contract.DataModeError):
            contract.emit_event(c, dict(envelope("turn.partial", SAMPLES["turn.partial"]),
                                        data_source=source))
