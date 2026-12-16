"""Turns one call's transcript into memories: people, facts, episodes and stories.

The model says what she said, on which line, what that line is about and whether a name is an
animal's. Code decides that the line is hers and the date she meant, and takes the stricter of
its own words and the model's topic for who may see it. Nothing is written here.
"""
import datetime as dt
import json
import os
import re

from pydantic import BaseModel

from db import contract
from sim import llm

PERSON, FACT, EPISODE, STORY = KINDS = ("person", "fact", "episode", "story")
MAX_TEXT = 200
MAX_TOKENS = 900
DEFAULT_SEED = 7


class Memory(BaseModel):
    kind: str
    turn_no: int
    text: str
    share_level: contract.ShareLevel
    category: contract.FactCategory | None = None
    name: str | None = None
    relationship: str | None = None
    tone: contract.Tone | None = None
    importance: int | None = None
    confidence: float | None = None
    happened_on: dt.date | None = None


# ---------- the date she meant ----------

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NUMBERS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten".split(), 1)} | {"a": 1, "an": 1}
_COUNT = r"(?P<count>\d+|" + "|".join(NUMBERS) + r")"
DATE_RE = re.compile(
    rf"\b(?:(?P<two>(?:the )?day before yesterday)|(?P<one>yesterday|last night)"
    rf"|(?P<now>this morning|this afternoon|today)|{_COUNT} (?P<unit>day|week)s? ago"
    rf"|(?P<lead>on|last) (?P<weekday>{'|'.join(WEEKDAYS)}))\b", re.I)
# A clause about something still to come, hoped for, only supposed or habitual is never dated.
FUTURE_RE = re.compile(
    r"\b(will|shall|would|should|could|can|may|might|must|if|next|tomorrow|gonna|used to|"
    r"every|each|get|gets|want|wants|need|needs|had better|(have|has) got|"
    r"(going|supposed|about|have|has|got|hope|hoping|plan|planning) to)\b"
    r"|\bthe last \w+day\b|'ve got\b"
    r"|'ll\b|'d\b"
    r"|(\b(am|is|are|be|being)|'m|'re|'s)\s+(\w+\s+)?"
    r"(\w+(ing|ed)|done|made|built|sent|paid|held|sold|fed|hung|lit|spent|lent|brought|bought)\b",
    re.I)
# What someone else did ("Fred, who lost his wife") says nothing about when this happens.
ASIDE_RE = re.compile(r",?\s+\b(who|which)\b[^,.!?;]*", re.I)

# "on Monday" and "this afternoon" can lie either way: they need a past tense to be dated. Only
# listed verbs count, never an ending such as "-ed" (Fred, Mildred, hundred), and only in lower
# case (Drew and Rose are names). A tense not listed here gives no date.
SURE_PAST = (
    "was were had did went came got took gave told said sang met ate drank drove rode ran sat "
    "stood fell brought bought caught taught thought wrote heard slept woke broke began grew knew "
    "threw flew swam sank rang chose froze hid blew dug swung swept wept crept leapt dreamt burnt "
    "learnt dealt sought fought flung clung slung sprung shrank stank struck strode swore tore wove "
    "shone slid spun knelt forgot forgave became overcame arose awoke").split()
# Also a noun, an adjective or a participle ("the left wing", "my hair done"): these count only
# straight after the one who did it.
SUBJECT_PAST = (
    "left rose bit felt saw drew lit found fed led hung wore made lost won held paid sold built "
    "done been kept meant spoke stole shook stuck bent shot spent sent lent "
    "visited called phoned telephoned played baked cooked walked planted painted finished watched "
    "talked chatted arrived stopped dropped popped stayed helped joined attended enjoyed listened "
    "danced laughed cried tried tidied cleaned washed ironed mowed watered picked pulled packed "
    "posted mailed moved opened started ordered cancelled canceled missed remembered happened "
    "turned knitted sewed crocheted gardened shopped travelled traveled worked lived looked asked "
    "showed fixed mended pruned weeded roasted stirred poured served shared celebrated sorted "
    "filled returned received delivered collected borrowed signed voted counted learned dreamed "
    "burned leaned smiled waved hugged kissed climbed jumped slipped tripped bumped scraped "
    "twisted sprained collapsed ached coughed sneezed napped rested decided managed thanked "
    "carried dressed practised practiced sketched dined lunched volunteered treated reminded "
    "repaired retired married").split()
_SURE, _AFTER = "|".join(SURE_PAST), "|".join(SUBJECT_PAST)
_ADVERBS = r"(?:(?:also|just|all|both|never|finally|really|only|even|then|already|have|had|has)\s+){0,3}"
_DET = r"(?:the|a|an|my|our|his|her|their|some|this|that)"
_NOUN = rf"(?!(?:{_DET}|it|him|them|me|us|you|at|in|on|to|for|with)\b)[\w'’-]+\s+"
PAST_RES = (
    # an unmistakable past tense, unless it is used as a noun
    re.compile(rf"(?<![Tt]he )(?<![Mm]y )(?<!\ba )\b(?:{_SURE})\b"),
    # after I, we, he, she, they or a name ("it" only where the clause starts)
    re.compile(r"(?:\b(?:[Ii]|[Ww]e|[Hh]e|[Ss]he|[Tt]hey|(?!(?:The|An?|My|Our|His|Her|Their|"
               r"Some|This|That|On|In|At|To|It|You)\b)[A-Z][a-z]+)|^[Ii]t)(?:'ve)?\s+"
               rf"{_ADVERBS}(?:{_AFTER})\b"),
    # after "my granddaughter" or "the ladies from church" at the start of a clause, when what
    # follows shows it was a verb: "the painted fence" does not
    re.compile(rf"^\W*(?:(?:[Aa]nd|[Bb]ut|[Ss]o|[Tt]hen|Oh|Well),?\s+)?"
               rf"(?:(?i:on \w+day|yesterday|this morning|this afternoon),?\s+)?(?i:{_DET})\s+"
               rf"(?:{_NOUN}){{1,4}}?{_ADVERBS}(?:{_AFTER})"
               r"(?=\s*(?:[.,!?;]|$)|\s+(?:the|a|an|my|our|his|her|their|me|us|him|them|it|this|"
               r"that|some|on|at|in|to|by|for|with|from|of|up|out|over|down|off|around|round|back|"
               r"about|into|yesterday|today|last|and|again|early|late|all|[A-Z0-9]))"),
)
CLAUSE_RE = re.compile(r"(?<=[.!?;])\s+|,?\s+(?=(?:and|but|so) (?:I|we|he|she|they|it)\b)", re.I)
# What was said or heard can be about a later day ("he said he arrives on Sunday"), so the past
# tense of the telling is no proof: only one after that verb counts.
REPORT_RE = re.compile(
    r"\b(say|says|said|tell|tells|told|hear|hears|heard|think|thinks|thought|write|writes|wrote|"
    r"know|knows|knew|learnt|learned|asked|reminded|mentioned|promised|texted|messaged|emailed|"
    r"announced|explained|reckons|reckoned|confirmed|agreed|decided)\b", re.I)


def _happened(clause: str, day_at: int) -> bool:
    """A past tense that is about the day named at `day_at`."""
    told = [verb.end() for verb in REPORT_RE.finditer(clause, 0, day_at)]
    after = ASIDE_RE.sub("", clause[told[-1] if told else 0:])
    return any(pattern.search(after) for pattern in PAST_RES)


def resolve_date(line: str, said_on: dt.date) -> dt.date | None:
    """The first day in her words that has passed, or None. Never a guess."""
    for clause in CLAUSE_RE.split(line.replace("’", "'")):
        found = DATE_RE.search(clause)
        if not found or FUTURE_RE.search(clause):
            continue
        needs_past = found["now"] or (found["lead"] or "").lower() == "on"
        if needs_past and not _happened(clause, found.start()):
            continue
        if found["two"]:
            return said_on - dt.timedelta(days=2)
        if found["one"]:
            return said_on - dt.timedelta(days=1)
        if found["now"]:
            return said_on
        if found["unit"]:
            n = NUMBERS.get(found["count"].lower()) or int(found["count"])
            return said_on - dt.timedelta(days=n * (7 if found["unit"].lower() == "week" else 1))
        back = (said_on.weekday() - WEEKDAYS.index(found["weekday"].lower())) % 7
        return said_on - dt.timedelta(days=back or 7)
    return None


# ---------- who may ever see it ----------

PRIVATE_RE = re.compile(r"\b(between us|between you and me|don't tell|do not tell|"
                        r"keep (this|that|it) to yourself|our secret)\b", re.I)
SENSITIVE_RE = re.compile(
    r"\b("
    # health
    r"ache[sd]?|aching|pain(s|ful)?|hurt(s|ing)?|sore|fall|fell|fallen|bruised?|hip|knees?|"
    r"doctor|nurse|hospital|clinic|surgery|operation|medicine|medication|pills?|blood|pressure|"
    r"diabet\w*|heart|cancer|stroke|dementia|forget(ting|ful)?|forgot|dizzy|sick|ill|illness|"
    r"slept|sleep(ing)?|hearing aid|"
    # money and scams
    r"money|bank|bills?|pension|afford|loan|debt|savings|social security|scam\w*|gift cards?|"
    r"jail|wire|"
    # grief and low mood
    r"lonely|loneliness|alone|funeral|died|death|passed away|grie(f|ving)|cried|crying|sad|"
    r"depress\w*|worried|scared|afraid"
    r")\b", re.I)


def share_level(line: str, text: str, private: bool, category, asked) -> contract.ShareLevel:
    """The strictest of her request, the words used, the category and the model's view."""
    words = f"{line} {text}".replace("’", "'")
    if private or PRIVATE_RE.search(words) or asked == contract.ShareLevel.PRIVATE:
        return contract.ShareLevel.PRIVATE
    if (category == contract.FactCategory.HEALTH or SENSITIVE_RE.search(words)
            or asked == contract.ShareLevel.SENSITIVE):
        return contract.ShareLevel.SENSITIVE
    return contract.ShareLevel.SHARE


# ---------- the code guards ----------

STRICTNESS = (contract.ShareLevel.SHARE, contract.ShareLevel.SENSITIVE, contract.ShareLevel.PRIVATE)

def _word(value) -> str:
    return value.strip() if isinstance(value, str) else ""


KIN = frozenset("husband wife son daughter grandson granddaughter brother sister nephew niece "
                "neighbor neighbour friend mother father cousin".split())


def _said(name: str, line: str) -> bool:
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", line, re.I) is not None


PET = r"(?:cat|kitten|dog|puppy|bird|parrot|parakeet|budgie|canary|rabbit|goldfish|pet)"


def _is_pet(name: str, relationship: str, line: str) -> bool:
    """Her words or the model's say the name is an animal's: "my cat Biscuit", "Rex, our dog".

    A pet word about someone else ("dog walker", "walks my dog") does not make them one."""
    name = re.escape(name)
    itself = (r"(?:(?:my|our|her|his|their|the|a|an) )?(?:(?:pet|family|old|little|new|young|tabby) )"
              rf"{{0,2}}{PET}")
    if re.fullmatch(itself, relationship.strip(" ."), re.I):
        return True
    ends = r"(?=\s*(?:[.!?;]|$))"
    return any(re.search(pattern, line, re.I) for pattern in (
        rf"\b{PET},? (?:named|called) {name}\b",
        rf"\b(?:my|our) (?:\w+ )?{PET} {name}\b(?!['’])",
        rf"\b(?:my|our|an?) (?:\w+ )?{PET}, {name}{ends}",
        rf"(?:^|[.!?;] )(?:my|our) (?:\w+ )?{PET}, {name},",
        rf"\b{name}(?:,| is| was) (?:my|our|the|a|an) (?:\w+ )?{PET}"
        r"(?=\s*(?:[.,!?;]|$)| (?:and|but|who)\b)"))


def _number(value, low, high):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return min(max(value, low), high)


def _one_of(enum, value, otherwise=None):
    return enum(value) if value in set(enum) else otherwise


# A capital letter alone does not make a name.
NOT_NAMES = frozenset("i he she they we it you the a an my our his her their this that someone "
                      "somebody everyone nobody people".split())


def _is_person(name: str, line: str) -> bool:
    """Someone she named, never "They" or "the choir"."""
    return (_said(name, line) and (name[0].isupper() or name.lower() in KIN)
            and name.split()[0].lower() not in NOT_NAMES)


def _level_of(item: dict, turn: dict) -> contract.ShareLevel:
    """Who may see one item the model gave, whether or not it is saved."""
    words = " ".join(_word(item.get(key)) for key in ("text", "name", "relationship"))
    return share_level(turn["text"], words, turn["private"],
                       _one_of(contract.FactCategory, item.get("category")), item.get("share_level"))


def _stricter(memory: Memory, level: contract.ShareLevel) -> None:
    memory.share_level = max(memory.share_level, level, key=STRICTNESS.index)


def _clean(raw: list[dict], turns: list[dict], said_on: dt.date) -> list[tuple[Memory, set[int]]]:
    """Each kept memory with every line of hers it came from, so none of them is forgotten
    when its share level is decided: repeats, swallowed items and later mentions of a name."""
    hers = {t["turn_no"]: {"private": False, **t} for t in turns
            if t["speaker"] == contract.Speaker.RESIDENT}
    all_hers = " ".join(t["text"] for t in hers.values())
    cited = [(item, hers[item["turn_no"]]) for item in raw if item.get("turn_no") in hers]
    told = {turn["turn_no"] for item, turn in cited  # a story is one item
            if item.get("kind") == STORY and _word(item.get("text"))}
    out: list[tuple[Memory, set[int]]] = []
    seen: dict[tuple, tuple[Memory, set[int]]] = {}
    left_out = []
    for item, turn in cited:
        kind = item.get("kind")
        text, name = _word(item.get("text"))[:MAX_TEXT], _word(item.get("name"))
        if (kind not in KINDS or not text
                or (kind == PERSON and (not _is_person(name, turn["text"]) or _is_pet(
                    name, _word(item.get("relationship")), all_hers)))
                or (kind in (FACT, EPISODE) and turn["turn_no"] in told)):
            left_out.append((item, turn))
            continue
        key = (kind, (name if kind == PERSON else text).lower().rstrip("."))
        level = _level_of(item, turn)
        if key in seen:  # a repeat is not saved twice, and can only make the first stricter
            _stricter(seen[key][0], level)
            seen[key][1].add(turn["turn_no"])
            continue
        more = {}
        if kind == FACT:
            more["category"] = _one_of(contract.FactCategory, item.get("category"),
                                       contract.FactCategory.OTHER)
            more["confidence"] = _number(item.get("confidence"), 0, 1)
        elif kind == PERSON:
            more.update(name=name, relationship=_word(item.get("relationship")) or None,
                        tone=_one_of(contract.Tone, item.get("tone")))
        elif kind == EPISODE:
            importance = _number(item.get("importance"), 1, 10)
            more["importance"] = None if importance is None else round(importance)
            more["happened_on"] = resolve_date(turn["text"], said_on)
        memory = Memory(kind=kind, turn_no=turn["turn_no"], text=text, share_level=level, **more)
        entry = _join(out, memory)
        if entry is None:
            entry = (memory, {turn["turn_no"]})
            out.append(entry)
        seen[key] = entry
    for item, turn in left_out:  # not saved, but what it says about a saved item still counts
        name = _word(item.get("name")).lower()
        for memory, lines in out:
            if ((memory.kind == PERSON and memory.name.lower() == name)
                    or (memory.kind == STORY and memory.turn_no == turn["turn_no"])):
                _stricter(memory, _level_of(item, turn))
                lines.add(turn["turn_no"])
    for memory, lines in out:
        if memory.kind == PERSON:  # every line naming them, listed by the model or not
            called = {memory.name, *(w for w in memory.name.split() if w[0].isupper())}
            for turn_no, turn in hers.items():
                if any(_said(word, turn["text"]) for word in called):
                    _stricter(memory, share_level(turn["text"], "", turn["private"], None, None))
                    lines.add(turn_no)
    return out


def clean(raw: list[dict], turns: list[dict], said_on: dt.date) -> list[Memory]:
    """Keep what cites a line of hers, make every value fit the contract, merge repeats."""
    return [memory for memory, _ in _clean(raw, turns, said_on)]


def _join(out: list[tuple[Memory, set[int]]], new: Memory) -> tuple[Memory, set[int]] | None:
    """One fact and one episode per line: a second one is added to the first, as strict as either."""
    for old, lines in out:
        if new.kind in (FACT, EPISODE) and (old.kind, old.turn_no) == (new.kind, new.turn_no):
            old.text = f"{old.text.rstrip('.')}; {new.text}"[:MAX_TEXT]
            _stricter(old, new.share_level)
            return old, lines
    return None


# ---------- the model ----------

PROMPT = """You read the transcript of a phone call with an older adult (the Resident) and list \
what is worth remembering about her or him. Use only what the Resident says. The Caller's words \
are never a source. Give the turn number of the Resident line each item comes from.

There are four kinds of item:
- person: one item for each person the Resident names, with name and relationship. A pet is \
not a person: a pet belongs in a fact.
- fact: something lasting about the Resident: a hobby, a like or dislike, a habit, a health \
matter, past work, where they grew up.
- episode: one thing that happened or was done at a particular time: a visit, a call, an outing, \
something finished or made, a fall, an appointment.
- story: a longer tale from long ago that the Resident tells for its own sake. A story is one \
story item, never a fact or an episode as well.

Write each text as a short sentence that keeps the Resident's own key words. For a person, put \
the name in "name" (the word the Resident used, such as Carl or nephew); for every other kind \
"name" is "". Check every Resident line for a person, for something that happened and for \
something lasting. If a line holds two of these, list both.

One thing is one item: never list it again in other words or under another kind. A passing \
remark about what was just said ("that was nice") is not an item of its own, but how the \
Resident has been feeling or faring is worth remembering. Something the \
Resident used to do, or has done for years, is a fact and not an episode. A visit or a phone \
call from someone is an episode, listed as well as the person. Give at most one fact for each \
line: put everything lasting about one subject into that one sentence. Small talk, greetings \
and "I'm fine" are nothing to remember: then answer with an empty list.

Example transcript:
1 Caller: How are you?
2 Resident: Carl from church drove me to the library on Friday.
3 Caller: That was kind.
4 Resident: I've always loved crossword puzzles. I do one every night.
5 Caller: Any other news?
6 Resident: My nephew Owen phoned on Saturday. He sounded well.
Example answer:
{"items": [
{"kind": "person", "turn_no": 2, "name": "Carl", "relationship": "from church", \
"text": "Carl from church"},
{"kind": "episode", "turn_no": 2, "name": "", "text": "Carl drove them to the library"},
{"kind": "fact", "turn_no": 4, "name": "", "category": "hobby", "text": "Loves crossword puzzles and does one every night"},
{"kind": "person", "turn_no": 6, "name": "Owen", "relationship": "nephew", "text": "Owen, a nephew"},
{"kind": "episode", "turn_no": 6, "name": "", "text": "Nephew Owen phoned"}]}"""

SCHEMA = {"type": "object", "required": ["items"], "properties": {"items": {
    "type": "array", "items": {
        "type": "object", "required": ["kind", "turn_no", "name", "text"],
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "turn_no": {"type": "integer"},
            "name": {"type": "string"},
            "relationship": {"type": "string"},
            "category": {"type": "string", "enum": [str(c) for c in contract.FactCategory]},
            "tone": {"type": "string", "enum": [str(t) for t in contract.Tone]},
            "importance": {"type": "integer"},
            "text": {"type": "string"}}}}}}


# What one line is about. Anything but everyday news or a secret is sensitive.
EVERYDAY, SECRET = "everyday", "secret"
TOPICS = (EVERYDAY, "body_or_mind", "money_or_scam", "death_or_loss", "feelings_low_or_worried",
          "quarrel_or_mistreatment", SECRET, "cannot_tell")
TOPIC_PROMPT = """An older adult said one line on a phone call. Decide what it is about, so that \
private matters are never passed on to the family.

- body_or_mind: any illness, condition, symptom, injury, pain, fall, treatment, test, appointment, \
sleep, memory, eyes or hearing.
- money_or_scam: money, costs, debts, accounts, cards, or someone asking for any of these.
- death_or_loss: someone has died or is gone, a funeral, missing them.
- feelings_low_or_worried: lonely, nervous, unhappy, upset, afraid or worried.
- quarrel_or_mistreatment: a falling out, a complaint about someone, rough or unfair treatment.
- secret: they ask for it not to be repeated.
- everyday: hobbies, food, music, games, gardens, pets, outings, happy family news, past work \
and fond memories with none of the above.
- cannot_tell: none of these is clear.

If any part of the line fits something other than everyday, choose that. Answer as JSON."""
TOPIC_SCHEMA = {"type": "object", "required": ["topic"],
                "properties": {"topic": {"type": "string", "enum": list(TOPICS)}}}

BEING_PROMPT = """You are given what one person said on a phone call, and a name from it. Is the \
name a human being, or an animal such as a pet? Answer as JSON."""
HUMAN, ANIMAL = "human", "animal"
BEING_SCHEMA = {"type": "object", "required": ["being"],
                "properties": {"being": {"type": "string", "enum": [HUMAN, ANIMAL]}}}


def _ask(system: str, question: str, schema: dict, seed: int) -> str | None:
    """One word from the model, or None when its answer cannot be read."""
    answer = llm.chat(system, [{"role": "user", "content": question}], seed, schema=schema,
                      max_tokens=20)
    try:
        return json.loads(answer)[schema["required"][0]]
    except (ValueError, KeyError, TypeError):
        return None


def line_level(line: str, asked_before: str, seed: int) -> contract.ShareLevel:
    """The model's view of who may see what she said. Unsure or unreadable is not shareable."""
    topic = _ask(TOPIC_PROMPT, f"They were asked: {asked_before}\nThey said: {line}",
                 TOPIC_SCHEMA, seed)
    if topic == EVERYDAY:
        return contract.ShareLevel.SHARE
    return contract.ShareLevel.PRIVATE if topic == SECRET else contract.ShareLevel.SENSITIVE


def transcript(turns: list[dict]) -> str:
    names = {contract.Speaker.RESIDENT: "Resident", contract.Speaker.COMPANION: "Caller"}
    return "\n".join(f"{t['turn_no']} {names[t['speaker']]}: {t['text']}" for t in turns)


def extract(turns: list[dict], said_on: dt.date, seed: int | None = None) -> list[Memory]:
    """The memories in one call. A model that fails raises: it never reads as 'nothing'."""
    if seed is None:
        seed = int(os.environ.get("SIM_SEED") or DEFAULT_SEED)
    answer = llm.chat(PROMPT, [{"role": "user", "content": transcript(turns)}], seed,
                      schema=SCHEMA, max_tokens=MAX_TOKENS)
    found = _clean(json.loads(answer)["items"], turns, said_on)
    lines = {t["turn_no"]: t["text"] for t in turns}
    said = " ".join(t["text"] for t in turns if t["speaker"] == contract.Speaker.RESIDENT)
    kept = [(m, at) for m, at in found if m.kind != PERSON or m.name.lower() in KIN
            or _ask(BEING_PROMPT, f"Said: {said}\nName: {m.name}", BEING_SCHEMA, seed) != ANIMAL]
    levels = {n: line_level(lines[n], lines.get(n - 1, ""), seed)
              for n in sorted({n for _, at in kept for n in at})}
    for memory, at in kept:
        for n in at:
            _stricter(memory, levels[n])
    return [memory for memory, _ in kept]
