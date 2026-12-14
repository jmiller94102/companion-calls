"""Milestone 13 (plan 11.0.1): the split of JM's recording agrees with JM's labels.

Marked slow so make verify does not fail while JM's three files are still missing; the
milestone's Check line runs it."""
import array
import csv
import io
import json
import re
import wave

import pytest

from tests.contract.docspec import ROOT

pytestmark = pytest.mark.slow
G = ROOT / "fixtures/golden"
ROLE = {"R": "resident", "C": "companion", "resident": "resident", "companion": "companion"}


def load(name):
    return json.loads((G / name).read_text())


def words():
    return load("sample_call.deepgram.json")["results"]["channels"][0]["alternatives"][0]["words"]


def roles():
    return load("speaker_roles.json")


def segments():
    return load("sample_call.speakers.json")


def labels():
    """JM's stretch as start,end,role; Audacity's label track writes tabs."""
    text = (G / "sample_call.handlabels.csv").read_text().replace("\t", ",")
    rows = [r for r in csv.reader(io.StringIO(text)) if r and re.match(r"\s*[\d.]+$", r[0])]
    return [(float(a), float(b), ROLE[c.strip()]) for a, b, c, *_ in rows]


def holding(t):
    return [s for s in segments() if s["start"] <= t < s["end"]]


def test_exactly_two_speakers_each_with_a_role():
    assert {str(w["speaker"]) for w in words()} == set(roles())
    assert sorted(roles().values()) == ["companion", "resident"]


def test_segments_are_sorted_apart_and_long_enough():
    got = segments()
    assert len(got) >= 10
    assert all(s["role"] in ("resident", "companion") for s in got)
    assert all(s["end"] - s["start"] >= 0.2 - 1e-9 for s in got)
    assert all(a["end"] <= b["start"] + 1e-9 for a, b in zip(got, got[1:]))


def test_every_word_is_in_one_segment_of_its_speakers_role():
    for w in words():
        found = holding((w["start"] + w["end"]) / 2)
        assert len(found) == 1, (w["start"], found)
        assert found[0]["role"] == roles()[str(w["speaker"])], w["start"]


def test_the_labelled_stretch_is_big_enough_to_judge():
    got = labels()
    assert got and got[-1][1] - got[0][0] >= 60
    assert sum(a[2] != b[2] for a, b in zip(got, got[1:])) >= 6


SOUND = 146  # RMS of a 10 ms frame of 16-bit audio above this is someone speaking


def speaking():
    """For each 10 ms frame of the recording: does it have sound?"""
    with wave.open(str(G / "raw/sample_call.wav")) as w:
        step = w.getframerate() // 100
        audio = array.array("h", w.readframes(w.getnframes()))
    return [sum(v * v for v in audio[i:i + step]) / step > SOUND ** 2
            for i in range(0, len(audio) - step + 1, step)]


def test_the_split_agrees_with_jm_on_95_percent_of_frames():
    frames = hits = 0
    heard = speaking()
    for start, end, role in labels():
        for i in range(int(round(start * 100)), int(round(end * 100))):
            if not heard[i]:  # silence inside a mark: nobody speaks, so nothing to agree on
                continue
            found = holding(i / 100 + 0.005)
            frames += 1
            hits += bool(found) and found[0]["role"] == role
    assert frames >= 3000 and hits / frames >= 0.95, (hits, frames)


def test_every_change_jm_marked_is_in_the_split():
    got = labels()
    ours = [b["start"] for a, b in zip(segments(), segments()[1:]) if a["role"] != b["role"]]
    missed = [b[0] for a, b in zip(got, got[1:])
              if a[2] != b[2] and not any(abs(b[0] - t) <= 0.5 for t in ours)]
    assert missed == []


def plain(text):
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("-", " ")).split()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


@pytest.mark.parametrize("role", ["resident", "companion"])
def test_the_word_error_rate_against_jms_transcript(role):
    lines = (G / "sample_call.txt").read_text().splitlines()
    assert all(line.startswith(("R:", "C:")) for line in lines if line.strip()), "not corrected yet"
    want = [w for line in lines if line.startswith(role[0].upper() + ":") for w in plain(line[2:])]
    got = [w for x in words() if roles()[str(x["speaker"])] == role for w in plain(x["word"])]
    assert len(want) >= 100
    assert distance(want, got) / len(want) <= 0.15


def test_the_resident_speaks_for_a_minute():
    assert sum(s["end"] - s["start"] for s in segments() if s["role"] == "resident") >= 60


def pcm(path, start=None, end=None):
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        if start is None:
            return rate, w.readframes(w.getnframes())
        w.setpos(int(round(start * rate)))
        return rate, w.readframes(int(round(end * rate)) - int(round(start * rate)))


def test_three_resident_clips_cut_at_segment_edges():
    clips = load("resident/clips.json")
    assert len(clips) >= 3 and len({c["file"] for c in clips}) == len(clips)
    mine = [(s["start"], s["end"]) for s in segments() if s["role"] == "resident"]
    for c in clips:
        assert (c["start"], c["end"]) in mine, c  # one whole resident segment, so no companion
        assert 10 <= c["end"] - c["start"] <= 60, c
        source = pcm(G / "raw/sample_call.wav", c["start"], c["end"])
        assert pcm(G / "resident" / c["file"]) == source, c["file"]
