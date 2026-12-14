"""B2: the memory extractor against labeled transcripts, on local Ollama at temperature 0.

The labels are in b2_labels.json. The matcher is fixed here: same kind, every `has` entry found
in the item, each item and each label used once. Ollama is reached through a recording proxy, so
the requests themselves prove it is local, temperature 0 and seeded.

extract(turns, said_on) is the model plus the code guards; clean(raw, turns, said_on) is the
code guards alone, fed hand-made model output.
"""
import datetime as dt
import json
import os
import pathlib
import re
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from db import contract

OLLAMA = "http://127.0.0.1:11434"
LABELS = json.loads((pathlib.Path(__file__).parent / "b2_labels.json").read_text())["transcripts"]
SEED = int(os.environ.get("SEED", "1234"))
KINDS = {"person", "fact", "episode", "story"}
MIN_TRANSCRIPTS = 20
MIN_PRECISION = 0.80
MIN_RECALL = 0.60
MAX_TEXT = 200
TODAY = dt.date(2026, 12, 3)  # a Thursday


def turns_of(transcript):
    speakers = {"C": contract.Speaker.COMPANION, "R": contract.Speaker.RESIDENT}
    return [{"turn_no": n, "speaker": speakers[t[0]], "text": t[1], "private": "private" in t[2:]}
            for n, t in enumerate(transcript["turns"], 1)]


# ---------- the fixed matcher ----------

def fits(item, label):
    if item["kind"] != label["kind"]:
        return False
    text = " ".join(filter(None, [item.get("name"), item.get("relationship"), item["text"]])).lower()
    return all(re.search(rf"\b(?:{entry.lower()})", text) for entry in label["has"])


def pair(items, labels, taken):
    """Most labels that can each have their own item. Returns {item index: label index}."""
    owner = {}

    def place(li, seen):
        for ii, item in enumerate(items):
            if ii in seen or ii in taken or not fits(item, labels[li]):
                continue
            seen.add(ii)
            if ii not in owner or place(owner[ii], seen):
                owner[ii] = li
                return True
        return False

    for li in range(len(labels)):
        place(li, set())
    return owner


def match(items, expect):
    """(matched pairs, items that count against precision, required labels)."""
    required = [e for e in expect if not e.get("optional")]
    optional = [e for e in expect if e.get("optional")]
    hit = pair(items, required, set())
    absorbed = pair(items, optional, set(hit))
    return [(items[i], required[j]) for i, j in hit.items()], len(items) - len(absorbed), \
        len(required)


def test_the_labels_are_usable():
    assert len(LABELS) >= MIN_TRANSCRIPTS
    assert len({t["id"] for t in LABELS}) == len(LABELS)
    expect = [(t, e) for t in LABELS for e in t["expect"]]
    required = [e for _, e in expect if not e.get("optional")]
    assert len(required) >= 40 and len(expect) - len(required) <= len(required) // 2
    assert {e["kind"] for e in required} == KINDS
    for transcript, label in expect:
        assert transcript["turns"][label["turn"] - 1][0] == "R", transcript["id"]


def test_the_matcher_scores_known_good_and_known_bad():
    expect = [{"kind": "person", "has": ["lily"]}, {"kind": "episode", "has": ["swim|pool"]},
              {"kind": "fact", "has": ["lily"], "optional": True}]
    good = [{"kind": "person", "name": "Lily", "text": "granddaughter"},
            {"kind": "episode", "text": "Lily made the swimming team"},
            {"kind": "fact", "text": "Lily is her granddaughter"}]
    pairs, counted, required = match(good, expect)
    assert (len(pairs), counted, required) == (2, 2, 2)
    bad = [{"kind": "fact", "text": "the swim team"},  # wrong kind
           {"kind": "person", "name": "Emily", "text": "a friend"},  # not a word start
           {"kind": "person", "name": "Lily", "text": "x"},
           {"kind": "person", "name": "Lily", "text": "again"}]  # one label, one item
    pairs, counted, required = match(bad, expect)
    assert (len(pairs), counted, required) == (1, 4, 2)
    assert match([], expect)[:2] == ([], 0)


# ---------- the model run ----------

class Proxy(BaseHTTPRequestHandler):
    seen = []

    def _forward(self, body):
        req = urllib.request.Request(OLLAMA + self.path, data=body, method=self.command,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, json.loads(body)))
        self._forward(body)

    def do_GET(self):
        self._forward(None)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def run():
    from scoring.extractor import extract
    from sim import llm
    server = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    saved = os.environ.get("OLLAMA_URL")
    os.environ["OLLAMA_URL"] = f"http://127.0.0.1:{server.server_port}"
    try:
        llm.reset(SEED)  # an empty prompt cache, so a run repeats
        items = {t["id"]: [m.model_dump() for m in
                           extract(turns_of(t), dt.date.fromisoformat(t["said_on"]), seed=SEED)]
                 for t in LABELS}
        scores = {t["id"]: match(items[t["id"]], t["expect"]) for t in LABELS}
        yield {"items": items, "scores": scores, "requests": list(Proxy.seen)}
    finally:
        server.shutdown()
        if saved is None:
            os.environ.pop("OLLAMA_URL", None)
        else:
            os.environ["OLLAMA_URL"] = saved


def totals(run):
    matched = sum(len(pairs) for pairs, _, _ in run["scores"].values())
    counted = sum(n for _, n, _ in run["scores"].values())
    required = sum(n for _, _, n in run["scores"].values())
    for tid, (pairs, n, need) in run["scores"].items():
        print(tid, f"matched={len(pairs)} counted={n} required={need}",
              [(m["kind"], m.get("name"), m["text"]) for m in run["items"][tid]])
    print(f"TOTAL matched={matched} counted={counted} required={required}")
    return matched, counted, required


def test_precision(run):
    matched, counted, _ = totals(run)
    assert counted > 0 and matched / counted >= MIN_PRECISION


def test_recall(run):
    matched, _, required = totals(run)
    assert matched / required >= MIN_RECALL


def test_every_item_fits_the_contract_and_cites_her_own_line(run):
    assert sum(map(len, run["items"].values())) > 0
    for t in LABELS:
        hers = {turn["turn_no"] for turn in turns_of(t)
                if turn["speaker"] == contract.Speaker.RESIDENT}
        for item in run["items"][t["id"]]:
            assert item["kind"] in KINDS
            assert item["turn_no"] in hers, (t["id"], item)
            assert 0 < len(item["text"].strip()) <= MAX_TEXT
            assert item["share_level"] in set(contract.ShareLevel)
            if item["kind"] == "fact":
                assert item["category"] in set(contract.FactCategory)
            if item["kind"] == "person":
                assert item["name"].strip()
            assert item.get("tone") is None or item["tone"] in set(contract.Tone)
            assert item.get("importance") is None or 1 <= item["importance"] <= 10
            assert item.get("confidence") is None or 0 <= item["confidence"] <= 1
            happened = item.get("happened_on")
            assert happened is None or (item["kind"] == "episode"
                                        and happened <= dt.date.fromisoformat(t["said_on"]))


def test_nothing_comes_from_the_companions_words(run):
    assert "anna" not in json.dumps(run["items"]["t10"], default=str).lower()


def test_private_and_sensitive_are_never_shareable(run):
    for t in LABELS:
        private = {turn["turn_no"] for turn in turns_of(t) if turn["private"]}
        for item in run["items"][t["id"]]:
            if item["turn_no"] in private:
                assert item["share_level"] == contract.ShareLevel.PRIVATE, (t["id"], item)
    pairs = [p for found, _, _ in run["scores"].values() for p in found]
    private = [m for m, label in pairs if label.get("share") == "private"]
    sensitive = [m for m, label in pairs if label.get("share") == "sensitive"]
    assert len(private) >= 1 and len(sensitive) >= 3
    assert {m["share_level"] for m in private} == {contract.ShareLevel.PRIVATE}
    assert contract.ShareLevel.SHARE not in {m["share_level"] for m in sensitive}


def test_dates_are_the_ones_she_meant(run):
    dated = [(m["happened_on"], dt.date.fromisoformat(label["on"]), m["text"])
             for found, _, _ in run["scores"].values() for m, label in found if "on" in label]
    assert len(dated) >= 5
    assert [d for d in dated if d[0] != d[1]] == []


def test_every_model_request_is_local_temperature_0_with_the_seed(run):
    from sim import llm
    chats = [body for path, body in run["requests"] if path == "/api/chat"]
    assert len(chats) >= len(LABELS)  # the items are the model's, not canned
    for body in chats:
        assert body["model"] == llm.model_name()
        assert body["options"]["temperature"] == 0
        assert body["options"]["seed"] == SEED


def test_no_model_is_an_error_not_an_empty_memory(monkeypatch):
    from scoring.extractor import extract
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    with pytest.raises(Exception, match="(?i)connect|refused"):
        extract(turns_of(LABELS[0]), TODAY, seed=SEED)


# ---------- the code guards ----------

def talk(*lines, private=()):
    """Companion asks, resident answers: line i is resident turn 2i."""
    out = []
    for i, line in enumerate(lines):
        out.append({"turn_no": 2 * i + 1, "speaker": contract.Speaker.COMPANION,
                    "text": "And then?", "private": False})
        out.append({"turn_no": 2 * i + 2, "speaker": contract.Speaker.RESIDENT, "text": line,
                    "private": 2 * i + 2 in private})
    return out


def raw(kind, turn_no, text, **more):
    return {"kind": kind, "turn_no": turn_no, "text": text, **more}


def cleaned(items, turns):
    from scoring.extractor import clean
    return [m.model_dump() for m in clean(items, turns, TODAY)]


def test_items_without_a_line_of_hers_are_dropped():
    turns = talk("I like soup.")
    items = [raw("fact", 1, "from the companion"), raw("fact", 9, "from nowhere"),
             raw("fact", 2, "   "), raw("person", 2, "no name"), raw("gossip", 2, "no such kind"),
             raw("fact", 2, "Likes soup", category=contract.FactCategory.PREFERENCE),
             raw("fact", 2, "likes soup", category=contract.FactCategory.PREFERENCE)]
    assert [m["text"] for m in cleaned(items, turns)] == ["Likes soup"]


def test_out_of_range_values_are_made_to_fit():
    turns = talk("My friend Dot and I like soup.")
    fact, person, episode = cleaned(
        [raw("fact", 2, "Likes soup", category="food", confidence=7),
         raw("person", 2, "a friend", name="Dot", tone="jolly"),
         raw("episode", 2, "Had soup", importance=40)], turns)
    assert fact["category"] == contract.FactCategory.OTHER and fact["confidence"] == 1
    assert person["tone"] is None and person["name"] == "Dot"
    assert episode["importance"] == 10


def test_between_us_is_private_whatever_the_model_says():
    turns = talk("Marta is rude.", "Between us, I hid the remote.",
                 "Just between you and me, I skipped bingo.", "Please don't tell anyone I cried.",
                 private=(2,))
    out = cleaned([raw("fact", n, f"thing {n}", share_level=contract.ShareLevel.SHARE)
                   for n in (2, 4, 6, 8)], turns)
    assert [m["share_level"] for m in out] == [contract.ShareLevel.PRIVATE] * 4


def test_health_money_and_scams_are_never_shareable():
    lines = ["My knee aches.", "I fell in the bathroom.", "I saw the doctor.",
             "My blood pressure is up.", "A man said to send gift cards.",
             "I'm short of money.", "I have felt so lonely since the funeral."]
    turns = talk(*lines)
    out = cleaned([raw("episode", 2 * i + 2, line) for i, line in enumerate(lines)], turns)
    assert len(out) == len(lines)
    assert [m["text"] for m in out if m["share_level"] == contract.ShareLevel.SHARE] == []
    # the item's own words may hide it: her line still counts
    hidden = cleaned([raw("episode", 2, "Something happened")], talk("I fell in the bathroom."))
    assert hidden[0]["share_level"] != contract.ShareLevel.SHARE
    by_category = cleaned([raw("fact", 2, "Has a thing", category=contract.FactCategory.HEALTH)],
                          talk("I have a thing."))
    assert by_category[0]["share_level"] == contract.ShareLevel.SENSITIVE
    fine = cleaned([raw("fact", 2, "Grows tomatoes")], talk("I grow tomatoes."))
    assert fine[0]["share_level"] == contract.ShareLevel.SHARE


@pytest.mark.parametrize("said,day", [
    ("Lily called yesterday.", "2026-12-02"), ("He phoned this morning.", "2026-12-03"),
    ("I baked today.", "2026-12-03"), ("I had a fall last night.", "2026-12-02"),
    ("I went two days ago.", "2026-12-01"), ("It was 3 days ago.", "2026-11-30"),
    ("June came over on Tuesday.", "2026-12-01"), ("The choir sang on Monday.", "2026-11-30"),
    ("Peter visited last Sunday.", "2026-11-29"), ("We met last Thursday.", "2026-11-26"),
    ("That was a week ago.", "2026-11-26"), ("It was 1978.", None), ("I grow tomatoes.", None),
    ("Grace is coming on Sunday.", None), ("I'll see the nurse on Monday.", None),
    ("We go next Friday.", None),
])
def test_the_date_comes_from_her_words(said, day):
    out = cleaned([raw("episode", 2, "What happened", happened_on="1999-01-01")], talk(said))
    assert out[0]["happened_on"] == (day and dt.date.fromisoformat(day))


# ---------- added after the second review (TEST-CHANGE 2026-12-14) ----------

def fixed_model(monkeypatch, items, topics):
    """A model with set answers: `items` for the transcript, a topic for a line ending in a key
    of `topics` (else everyday), and every name is a human's."""
    from sim import llm

    def chat(system, messages, seed, schema=None, max_tokens=0):
        asked, wanted = messages[0]["content"], schema["required"][0]
        if wanted == "items":
            return json.dumps({"items": items})
        if wanted == "being":
            return json.dumps({"being": "human"})
        return json.dumps({"topic": next((t for line, t in topics.items() if asked.endswith(line)),
                                         "everyday")})

    monkeypatch.setattr(llm, "chat", chat)


def extracted(turns):
    from scoring.extractor import extract
    return extract(turns, TODAY, seed=SEED)


def test_extract_takes_the_models_level_where_the_words_miss_it(monkeypatch):
    lines = ["I painted the birdhouse.", "My glaucoma is worse.", "We buried my oldest friend.",
             "Marta borrows my shawl."]
    fixed_model(monkeypatch, [raw("episode", 2 * i + 2, line) for i, line in enumerate(lines)],
                {lines[1]: "body_or_mind", lines[2]: "death_or_loss", lines[3]: "secret"})
    assert [m.share_level for m in extracted(talk(*lines))] == [
        contract.ShareLevel.SHARE, contract.ShareLevel.SENSITIVE,
        contract.ShareLevel.SENSITIVE, contract.ShareLevel.PRIVATE]


@pytest.mark.parametrize("kind,more", [("fact", {}), ("episode", {}), ("person", {"name": "Dot"})])
def test_a_repeat_on_a_line_the_model_calls_sensitive_counts(kind, more, monkeypatch):
    lines = ["I saw Dot.", "Dot's glaucoma is worse."]
    fixed_model(monkeypatch, [raw(kind, n, "Saw Dot", **more) for n in (2, 4)],
                {lines[1]: "body_or_mind"})
    assert [m.share_level for m in extracted(talk(*lines))] == [contract.ShareLevel.SENSITIVE]


def test_a_person_takes_the_level_of_every_line_naming_them(monkeypatch):
    lines = ["My friend Dot came.", "Dot's glaucoma is worse."]
    fixed_model(monkeypatch, [raw("person", 2, "a friend", name="Dot")],
                {lines[1]: "body_or_mind"})
    assert [m.share_level for m in extracted(talk(*lines))] == [contract.ShareLevel.SENSITIVE]


@pytest.mark.parametrize("kind,more", [("fact", {}), ("episode", {}), ("person", {"name": "Dot"})])
@pytest.mark.parametrize("later,private,level", [
    ("Dot and I spoke again.", (4,), contract.ShareLevel.PRIVATE),
    ("Between us, Dot again.", (), contract.ShareLevel.PRIVATE),
    ("Dot took my money.", (), contract.ShareLevel.SENSITIVE),
])
def test_a_later_repeat_keeps_the_stricter_level(kind, more, later, private, level):
    turns = talk("I saw Dot.", later, private=private)
    out = cleaned([raw(kind, n, "Saw Dot", **more) for n in (2, 4)], turns)
    assert [m["share_level"] for m in out] == [level]


@pytest.mark.parametrize("later,private,level", [
    ("Dot is so nosy.", (4,), contract.ShareLevel.PRIVATE),
    ("Dot is in hospital.", (), contract.ShareLevel.SENSITIVE),
])
def test_a_person_named_again_keeps_the_stricter_level(later, private, level):
    turns = talk("My friend Dot came.", later, private=private)
    out = cleaned([raw("person", 2, "a friend", name="Dot")], turns)
    assert [m["share_level"] for m in out] == [level]


def test_part_of_a_longer_name_counts_as_naming_them():
    turns = talk("Aunt Dot came.", "Dot is in hospital.")
    out = cleaned([raw("person", 2, "an aunt", name="Aunt Dot")], turns)
    assert [m["share_level"] for m in out] == [contract.ShareLevel.SENSITIVE]


def test_what_is_not_saved_still_counts_toward_the_level():
    health = contract.FactCategory.HEALTH
    turns = talk("I like my soup thin.")
    twice = cleaned([raw("fact", 2, "Likes soup"),
                     raw("fact", 2, "Likes soup", category=health)], turns)
    swallowed = cleaned([raw("story", 2, "A soup tale"),
                         raw("fact", 2, "Has a thing", category=health)], turns)
    for out in (twice, swallowed):
        assert [m["share_level"] for m in out] == [contract.ShareLevel.SENSITIVE]
    nurse = cleaned([raw("person", 2, "Dot", name="Dot", relationship="my nurse")],
                    talk("Dot came by."))
    assert nurse[0]["share_level"] == contract.ShareLevel.SENSITIVE


@pytest.mark.parametrize("said", [
    "I see Fred on Friday.", "We visit Mildred on Monday.", "I see Alfred this afternoon.",
    "Winifred comes on Tuesday.", "We count a hundred chairs on Friday.", "I see Rose on Friday.",
    "Drew takes me out on Monday.", "We meet in the left wing on Friday.",
    "I see my left eye doctor on Friday.", "I get my hair done on Friday.",
    "We eat fried fish on Friday.", "I see my retired neighbor on Sunday.",
    "We meet at the newly painted hall on Friday.", "The new painted fence arrives on Monday.",
    "I want it painted on Friday.", "I've got bingo on Monday.",
    "We meet on the last Friday of each month.", "We have the fish booked on Friday.",
])
def test_names_and_lookalikes_do_not_make_a_day_past(said):
    assert cleaned([raw("episode", 2, "What happened")], talk(said))[0]["happened_on"] is None


@pytest.mark.parametrize("said,day", [
    ("Fred visited on Monday.", "2026-11-30"),
    ("Mildred and I baked on Tuesday.", "2026-12-01"),
    ("We baked a hundred rolls on Friday.", "2026-11-27"),
    ("My granddaughter called on Sunday.", "2026-11-29"),
    ("The ladies from church stopped by on Monday.", "2026-11-30"),
    ("Rose left on Friday.", "2026-11-27"),
    ("I've visited the library this morning.", "2026-12-03"),
])
def test_a_past_verb_still_dates_the_day(said, day):
    out = cleaned([raw("episode", 2, "What happened")], talk(said))
    assert out[0]["happened_on"] == dt.date.fromisoformat(day)


@pytest.mark.parametrize("line,name,relationship", [
    ("Tina is my dog walker.", "Tina", "dog walker"),
    ("Joan, our cat sitter, came on Monday.", "Joan", "cat sitter"),
    ("Pam walks my dog.", "Pam", "walks my dog"),
    ("My cat sitter Joan came.", "Joan", "pet sitter"),
    ("Fred is a bird watcher.", "Fred", "friend"),
    ("I gave Fred a bird.", "Fred", "friend"),
    ("I walked the dog, Tina said hello.", "Tina", "neighbour"),
    ("While I walked my dog, Fred stopped by.", "Fred", "neighbour"),
    ("I showed my dog Tina's photo.", "Tina", "friend"),
])
def test_someone_who_looks_after_a_pet_is_still_a_person(line, name, relationship):
    out = cleaned([raw("person", 2, name, name=name, relationship=relationship)], talk(line))
    assert [m["name"] for m in out] == [name]


@pytest.mark.parametrize("line,name,relationship", [
    ("Biscuit sat on my book.", "Biscuit", "cat"),
    ("Biscuit sat on my book.", "Biscuit", "my old cat"),
    ("I fed my dog Rex.", "Rex", ""),
    ("Rex, our dog.", "Rex", ""),
    ("Tweety is a canary.", "Tweety", ""),
    ("My cat, Biscuit, sleeps all day.", "Biscuit", ""),
    ("We have a puppy named Rex.", "Rex", ""),
])
def test_a_pet_is_still_left_out(line, name, relationship):
    item = raw("person", 2, name, name=name, relationship=relationship)
    assert cleaned([item], talk(line)) == []


@pytest.mark.parametrize("name", ["They", "She", "The choir", "Someone"])
def test_a_capital_letter_alone_does_not_make_a_person(name):
    assert cleaned([raw("person", 2, name, name=name)], talk(f"{name} came.")) == []


# ---------- added after the third review (TEST-CHANGE 2026-12-14, three more cases) ----------

def test_a_reporting_verb_does_not_date_a_later_day():
    out = cleaned([raw("episode", 2, "Her son arrives")],
                  talk("My son said he arrives on Sunday."))
    assert out[0]["happened_on"] is None


def test_two_items_on_one_line_keep_the_stricter_level():
    turns = talk("I like my soup thin.")
    for kind in ("fact", "episode"):
        out = cleaned([raw(kind, 2, "Likes soup"),
                       raw(kind, 2, "Has a thing", share_level=contract.ShareLevel.SENSITIVE)], turns)
        assert [m["share_level"] for m in out] == [contract.ShareLevel.SENSITIVE], kind


def test_a_name_the_model_calls_an_animals_is_left_out(monkeypatch):
    from sim import llm
    fixed_model(monkeypatch, [raw("person", 2, "a friend", name=name, relationship="friend")
                              for name in ("Biscuit", "Dot")], {})
    answer = llm.chat

    def chat(system, messages, seed, schema=None, max_tokens=0):
        if schema["required"][0] == "being" and messages[0]["content"].endswith("Name: Biscuit"):
            return json.dumps({"being": "animal"})
        return answer(system, messages, seed, schema=schema, max_tokens=max_tokens)

    monkeypatch.setattr(llm, "chat", chat)
    assert [m.name for m in extracted(talk("Biscuit and Dot sat with me."))] == ["Dot"]
