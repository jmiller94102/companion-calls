"""Word error sampling against a person's transcript (voice/wer.py, task 3), offline.

What is checked:
  - the fixed normalizer: lower case, curly apostrophes straightened, punctuation dropped,
    contractions and digits kept;
  - word_error(): exact match 0, substitutions, deletions, insertions, mixed edits, an empty
    reference is None (skipped, never scored 0);
  - her_transcript(): only the resident's turns, in turn_no order;
  - sample files: write_sample() lays down notes plus the speech-to-text draft and never
    overwrites a person's work; parse_sample() ignores # notes and reads the provider note;
  - score_dir() scores every sample against the call's saved turns, skips unknown calls and
    empty references, and uses the provider note else the default provider;
  - pick_calls() is deterministic (fixed seed); report() gives the error rate per provider
    (corpus WER over reference words, mean and median per call);
  - record()/read_results() round-trip one JSON line per sampled call.
"""
import json
import uuid

from db import contract
from tests.contract.seeded import seeded_url
from voice import wer


# ---------- normalize and word_error ----------

def test_normalize_lowercases_drops_punctuation_and_keeps_contractions_and_digits():
    assert wer.normalize("Good morning, Margaret! It\u2019s 4 PM \u2014 isn't it?") == [
        "good", "morning", "margaret", "it's", "4", "pm", "isn't", "it"]
    assert wer.normalize("  ") == []
    assert wer.normalize(None) == []


def test_word_error_of_an_exact_match_is_zero():
    result = wer.word_error("How did you sleep last night?", "how did you sleep last night")
    assert result == {"ref_words": 6, "hyp_words": 6, "substitutions": 0, "deletions": 0,
                      "insertions": 0, "errors": 0, "wer": 0.0}


def test_word_error_counts_substitutions_deletions_and_insertions():
    sub = wer.word_error("I took my pills at two", "I took my pills at four")
    assert (sub["substitutions"], sub["deletions"], sub["insertions"]) == (1, 0, 0)
    assert sub["errors"] == 1 and sub["wer"] == 1 / 6

    dele = wer.word_error("the neighbour grew tomatoes all summer", "the neighbour tomatoes summer")
    assert (dele["substitutions"], dele["deletions"], dele["insertions"]) == (0, 2, 0)
    assert dele["errors"] == 2 and dele["ref_words"] == 6 and dele["wer"] == 2 / 6

    ins = wer.word_error("my daughter called", "my daughter linda called today")
    assert (ins["substitutions"], ins["deletions"], ins["insertions"]) == (0, 0, 2)
    assert ins["errors"] == 2 and ins["wer"] == 2 / 3


def test_word_error_mixed_edits_and_the_usual_alignment():
    # "she" matches, "set" -> "put", then "a" and "out" are missed: one swap and two misses
    result = wer.word_error("she set a basket out", "she put basket")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (1, 2, 0)
    assert result["errors"] == 3 and result["ref_words"] == 5
    assert abs(result["wer"] - 0.6) < 1e-9


def test_an_empty_reference_is_not_scored_as_zero():
    result = wer.word_error("", "some speech to text output")
    assert result["wer"] is None and result["ref_words"] == 0 and result["hyp_words"] == 5
    result = wer.word_error("\u2014 ... \u2014", "anything")
    assert result["wer"] is None


# ---------- transcripts and sample lines ----------

def test_her_transcript_keeps_only_her_turns_in_turn_order():
    turns = [
        {"turn_no": 3, "speaker": "resident", "text": "and then he waved."},
        {"turn_no": 1, "speaker": "companion", "text": "Hi, this is Elise."},
        {"turn_no": 2, "speaker": "resident", "text": "Hello."},
        {"turn_no": 4, "speaker": "companion", "text": "Lovely."},
    ]
    assert wer.her_transcript(turns) == "Hello. and then he waved."
    assert wer.her_transcript([]) == ""


def test_score_sample_line_carries_call_provider_and_error_rate():
    turns = [{"turn_no": 1, "speaker": "companion", "text": "Hi"},
             {"turn_no": 2, "speaker": "resident", "text": "I took my pills at four"}]
    line = wer.score_sample("call-1", "I took my pills at two", turns, "deepgram")
    assert line["kind"] == "word_error" and line["v"] == 1
    assert line["call_id"] == "call-1" and line["provider"] == "deepgram"
    assert line["errors"] == 1 and line["ref_words"] == 6 and abs(line["wer"] - 1 / 6) < 1e-9
    assert wer.format_line(line).startswith("word error call call-1 (deepgram): 16.7%")


# ---------- sample files ----------

def test_write_sample_writes_notes_and_draft_and_never_overwrites(tmp_path):
    path = tmp_path / "abc.txt"
    wer.write_sample("abc", "deepgram", "I took my pills", {"audio_path": "logs/call.wav"},
                     path=path)
    text = path.read_text(encoding="utf-8")
    assert "# provider: deepgram" in text and "# call: abc" in text
    assert "# audio: logs/call.wav" in text
    provider, reference = wer.parse_sample(text)
    assert provider == "deepgram" and reference == "I took my pills"
    path.write_text("# provider: deepgram\nI took my pills at two\n", encoding="utf-8")
    wer.write_sample("abc", "deepgram", "I took my pills", path=path)  # a person's edit stays
    assert wer.read_sample(path)[1] == "I took my pills at two"


def test_parse_sample_without_a_provider_note_gives_none():
    assert wer.parse_sample("just words\n# a note\nmore words") == (None, "just words\nmore words")


def test_pick_calls_is_deterministic_and_takes_all_when_fewer_than_n():
    ids = [f"c{n:02d}" for n in range(10)]
    first = wer.pick_calls(ids, 4, seed=1234)
    assert first == wer.pick_calls(list(reversed(ids)), 4, seed=1234)
    assert sorted(first) == sorted(wer.pick_calls(ids, 4, seed=1234)) and len(first) == 4
    assert wer.pick_calls(ids, 4, seed=1234) != wer.pick_calls(ids, 4, seed=99)
    assert wer.pick_calls(ids[:2], 5) == ["c00", "c01"]


# ---------- score_dir, record, report ----------

def test_score_dir_scores_every_sample_against_the_saved_turns(tmp_path):
    turns = {"a": [{"turn_no": 1, "speaker": "resident", "text": "my cat stole the sandwich"}],
             "b": [{"turn_no": 1, "speaker": "resident", "text": "I slept well"}]}
    (tmp_path / "a.txt").write_text("# provider: deepgram\nMy cat stole the sandwich.\n")
    (tmp_path / "b.txt").write_text("I slept very well\n")  # no note: default provider
    (tmp_path / "missing.txt").write_text("nobody knows this call\n")
    (tmp_path / "empty.txt").write_text("# provider: deepgram\n# nothing typed yet\n")
    turns["empty"] = [{"turn_no": 1, "speaker": "resident", "text": "hello"}]
    lines = wer.score_dir(tmp_path, turns.get, default_provider="elevenlabs")
    assert [line["call_id"] for line in lines] == ["a", "b"]
    assert lines[0]["provider"] == "deepgram" and lines[0]["wer"] == 0.0
    assert lines[1]["provider"] == "elevenlabs" and lines[1]["errors"] == 1
    assert abs(lines[1]["wer"] - 0.25) < 1e-9


def test_record_and_read_results_round_trip(tmp_path):
    target = tmp_path / "word_errors.jsonl"
    a = wer.score_sample("a", "one two three", [{"turn_no": 1, "speaker": "resident",
                                                  "text": "one two three"}], "deepgram")
    b = wer.score_sample("b", "one two three", [{"turn_no": 1, "speaker": "resident",
                                                  "text": "one two"}], "elevenlabs")
    wer.record([a, b], path=target)
    rows = wer.read_results(target)
    assert [r["call_id"] for r in rows] == ["a", "b"]
    assert wer.read_results(tmp_path / "missing.jsonl") == []


def test_report_gives_the_error_rate_per_provider():
    def line(call_id, provider, ref, hyp):
        return wer.score_sample(call_id, ref, [{"turn_no": 1, "speaker": "resident",
                                                 "text": hyp}], provider)
    rows = [
        line("d1", "deepgram", "one two three four", "one two three four"),   # 0.00
        line("d2", "deepgram", "one two three four", "one two three"),        # 0.25
        line("e1", "elevenlabs", "one two three four", "one two"),            # 0.50
    ]
    text = wer.report(rows)
    deep = next(r for r in text.splitlines() if r.startswith("deepgram"))
    eleven = next(r for r in text.splitlines() if r.startswith("elevenlabs"))
    fields = deep.split()
    assert fields[1] == "2" and fields[2] == "8"      # 2 calls, 8 reference words
    assert fields[3] == "12.5%"                       # corpus WER: 1 error of 8 words
    assert fields[4] == "12.5%" and fields[5] == "12.5%" and fields[6] == "25.0%"
    eleven_fields = eleven.split()
    assert eleven_fields[1] == "1" and eleven_fields[3] == "50.0%"
    assert wer.report([]) == "no word error samples scored yet"


# ---------- the sample command against the database ----------

def test_sample_command_writes_files_for_saved_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    monkeypatch.setenv("DATA_MODE", "fake")
    call_ids = []
    with contract.connect(seeded_url(), autocommit=True) as c:
        call_ids = [str(r["id"]) for r in c.execute(
            "select id from calls c where exists (select 1 from turns t where t.call_id = c.id"
            " and t.speaker = %s)", [contract.Speaker.RESIDENT]).fetchall()]
        assert call_ids, "seed.py --reset puts calls with her turns in the fake database"
        expected = wer.pick_calls(call_ids, 2)  # the fixed seed picks the same two every run
        assert wer.main(["--sample", "--n", "2", "--provider", "deepgram",
                         "--data-source", "fake"]) == 0
    files = sorted((tmp_path / "wer_samples").glob("*.txt"))
    assert sorted(f.stem for f in files) == sorted(expected)
    for f in files:
        provider, reference = wer.read_sample(f)
        assert provider == "deepgram" and reference  # the speech-to-text draft is the starting point
