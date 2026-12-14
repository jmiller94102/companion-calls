"""The written rules that keep keys out: CLAUDE.md and the promise-audit skill."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def flat(path):
    return " ".join((ROOT / path).read_text().split())


def test_claude_md_says_to_pass_a_keys_name():
    assert ("Pass a key's name, never its value, into any function, log, error message, URL or "
            "subagent prompt.") in flat("CLAUDE.md")


def test_no_key_leak_is_a_standing_promise():
    assert ("Standing promise, in every milestone's list: no key is ever printed, logged, "
            "committed or served.") in flat(".claude/skills/promise-audit/SKILL.md")
