"""Milestone 02 promises the audit found unguarded (docs/promises/02.md)."""
import ast
import json
import pathlib
import re
from enum import StrEnum

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows

PRODUCT = sorted([*(ROOT / "db").rglob("*.py"), *(ROOT / "dashboard").rglob("*.py"),
                  *(ROOT / "voice").rglob("*.py"), *(ROOT / "sim").rglob("*.py"),
                  *(ROOT / "scoring").rglob("*.py"), ROOT / "scripts/seed.py",
                  ROOT / "scripts/doctor.py"])


def test_every_email_address_in_the_seed_is_at_example_com():
    found = []
    for path in (ROOT / "db/seed/fixtures").glob("*.json"):
        found += re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", path.read_text())
    assert len(found) >= 6
    assert [a for a in found if not a.endswith("@example.com")] == []


def test_the_system_alert_is_latency_over_two_seconds():
    alert = rows("select excerpt, status, level, kind from alerts where id = %s", fid("e004"))[0]
    assert (alert["level"], alert["kind"], alert["status"]) == ("system", "latency", "closed")
    assert [e["text"] for e in alert["excerpt"]] == ["p95 latency over 2 s"]
    slow = rows("select latency_p95_ms as ms from call_tech_metrics")
    assert len(slow) == 25 and json.dumps(alert["excerpt"]).count("p95") == 1


def enum_values():
    return {m.value for c in vars(contract).values()
            if isinstance(c, type) and issubclass(c, StrEnum) and c is not StrEnum for m in c}


def typed_by_hand(path):
    """String constants that are enum values, leaving out keys, table and database names."""
    tree = ast.parse(path.read_text())
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and any(getattr(b, "id", "") == "StrEnum"
                                                  for b in node.bases):
            skip.update(id(n) for n in ast.walk(node))
        if isinstance(node, ast.Dict):
            skip.update(id(k) for k in node.keys if k is not None)
        if isinstance(node, ast.Subscript):
            skip.add(id(node.slice))
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "LIVE_DB"
                                                for t in node.targets):
            skip.add(id(node.value))
    words = enum_values() - set(contract.TABLES)
    return [f"{path.relative_to(ROOT)}:{n.lineno}: {n.value!r}" for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in words
            and id(n) not in skip]


def test_no_enum_value_is_typed_by_hand():
    assert len(PRODUCT) >= 6
    assert [hit for path in PRODUCT for hit in typed_by_hand(pathlib.Path(path))] == []


def test_no_code_deletes_turns_or_facts():
    """Archetypes are found from them later: they are never deleted."""
    bad = re.compile(r"\b(delete\s+from|truncate(\s+table)?|drop\s+table)\s+(turns|facts)\b", re.I)
    hits = [str(p.relative_to(ROOT)) for p in PRODUCT if bad.search(p.read_text())]
    assert hits == []
