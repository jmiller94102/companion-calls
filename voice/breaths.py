"""Breath rules: place neutral breath marks in a reply by settings-driven rules.

Staged development plan, "Breath rules": "A small module that places neutral breath marks in
the reply text, and each voice slot translates them: Inworld's [takes a breath in] markup, a
short silence for voices with no tag, or nothing." This module places the neutral tags from voice/tags.py
([breath] and, before a story, [deep breath]); voice/tags.py's translate() turns them into the
active voice's own markup just before sending, and drops them for a voice with no breath tag.

Rules (all settings-driven; the master switch is off by default, so nothing changes today):
    TTS_BREATHS_ENABLED            on | off (default off). Off: place() returns the text
                                   exactly as it came and the speech step is byte-identical
                                   to today.
    TTS_BREATHS_WORDS_PER_GROUP    words in one breath group (default 12, 5 to 30). A breath
                                   goes at the first safe boundary at or after that many
                                   words, preferring a comma, semicolon or dash (or
                                   just before "and", "but", "because"... ) within the next
                                   few words. Sentence ends and line breaks also start
                                   a new group.
    TTS_BREATHS_LINE_BREAKS        on | off (default on). A line break in the reply is a
                                   place to breathe.
    TTS_BREATHS_LONG_SENTENCE      on | off (default on). A breath before a sentence longer
                                   than LONG_SENTENCE_WORDS words.
    TTS_BREATHS_DEEP_BEFORE_STORY  on | off (default on). A deeper breath ([deep breath],
                                   which a voice without a deep-breath tag renders with its
                                   plain breath) before the first sentence that opens a
                                   story ("I remember when...", "When I was...", ...), once
                                   per reply.
    TTS_BREATHS_MAX_PER_REPLY      the most breaths in one text (default 3, 1 to 6). A
                                   measured finding on Inworld Serena: one tag slows the
                                   whole sentence (median +11% speech time, worst +30%, plus
                                   the breath gap), so the rules stay sparing and a story
                                   breath is kept first when the cap trims the rest.

A breath never falls inside a name ("Dr. Patel", "Mary Ann", "St. Mary's"), a number
("$1,200", "10:30 a.m.", "98.6", "555-1234", "50 mg"), a medicine name ("lisinopril 10 mg",
"vitamin D3", "fish oil") or an existing bracketed tag: the gaps inside those spans are not
safe boundaries, and the rules never split a token (hyphen, apostrophe, slash, colon, decimal
or comma stay whole).

Two placement rules come from JM's ear on the first Inworld Kelsey clips (2026-12-21):
  - never right after a short conjunction ("and", "but", "or", "so"): a breath there split
    the sentence oddly ("...all summer, and [breath] today she set..."). A breath just
    BEFORE "and" is still fine and is still a preferred boundary.
  - never inside a time or day phrase ("before Friday", "on Monday", "in the morning",
    "next Tuesday"): a breath between "before" and "Friday" sounded awkward. The phrase is a
    protected span like a name or a number. Named days, months and parts of the day are
    covered, and so are number times after a time word ("at three", "at two o'clock", "at 3",
    "at three o'clock", "around 4 PM") — no breath inside or right before them (JM's second
    ear pass, 2026-12-21; TEST-CHANGE on the locked line-7 test).

The breath sound itself: Inworld TTS-2's documented [breathe] (and every breath sound it
documents, plus free-form [inhale]/[inhales]/[inhales deeply]) measured as a short fading
noise — an exhale. JM heard it as a sigh; the probe clips are in bench/breath-inhale-probe/
(2026-12-21). The Inworld breath markup is now the free-form "[takes a breath in]" (voice/
tags.py; JM's ear, breath markup 06, 2026-12-21), voiced as a short breath in.

Settings errors name the setting only, never a value. This module holds no key and no
provider syntax.
"""
import dataclasses
import os
import re

from voice import tags as tags_mod

ENABLED_SETTING = "TTS_BREATHS_ENABLED"
WORDS_PER_GROUP_SETTING = "TTS_BREATHS_WORDS_PER_GROUP"
LINE_BREAKS_SETTING = "TTS_BREATHS_LINE_BREAKS"
LONG_SENTENCE_SETTING = "TTS_BREATHS_LONG_SENTENCE"
DEEP_STORY_SETTING = "TTS_BREATHS_DEEP_BEFORE_STORY"
MAX_SETTING = "TTS_BREATHS_MAX_PER_REPLY"

DEFAULT_WORDS_PER_GROUP = 12
MIN_WORDS_PER_GROUP = 5
MAX_WORDS_PER_GROUP = 30
DEFAULT_MAX_PER_REPLY = 3
MAX_PER_REPLY = 6
LONG_SENTENCE_WORDS = 18
GROUP_LOOKAHEAD_WORDS = 4

BREATH = tags_mod.NEUTRAL_TAGS[0]       # "breath"
DEEP_BREATH = tags_mod.NEUTRAL_TAGS[1]  # "deep breath"

# Sentences that open a story (lower case, matched at the start of a sentence).
STORY_OPENERS = (
    "i remember", "i still remember", "i recall", "remember when", "i'll never forget",
    "when i was", "when we were", "when i lived", "when you were", "back when", "years ago",
    "i once", "once upon", "one time", "let me tell you", "there was a time", "i used to",
    "growing up",
)

_TOKEN = re.compile(r"\S+")
_BRACKET_TAG = re.compile(r"\[[^\]]*\]")
_EDGE = "\"'“”‘’()[]{}"
_TRAIL = ".,;:!?…"
_SENTENCE_END = ".!?…"
_NUM_RE = re.compile(
    r"^(?:[$€£]?\d[\d,]*(?:\.\d+)?%?"
    r"|\d+/\d+"
    r"|\d{1,2}:\d{2}(?::\d{2})?"
    r"|\(?\d{3}\)?[-.]\d{3}[-.]\d{4}"
    r"|\d+(?:st|nd|rd|th))$")
_ABBREV_RE = re.compile(r"^(?:[a-z]\.){1,3}$")

_NUMBER_WORDS = frozenset((
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
    "hundred", "thousand", "million", "billion"))
_UNITS = frozenset((
    "mg", "mcg", "ml", "g", "kg", "lb", "lbs", "oz", "percent", "degrees", "degree",
    "hours", "hour", "hrs", "hr", "minutes", "minute", "mins", "min", "days", "day",
    "weeks", "week", "months", "month", "years", "year", "dollars", "dollar", "cents",
    "cent", "bucks", "o'clock", "am", "pm", "times", "pounds", "pound", "ounces", "ounce",
    "inches", "inch", "feet", "foot", "miles", "mile", "cups", "cup", "tablespoons",
    "tablespoon", "teaspoons", "teaspoon", "mg/dl", "mmol/l", "glasses", "glass"))
# Words a breath reads well before, when no punctuation is near the group boundary.
_CONJUNCTIONS = frozenset((
    "and", "but", "so", "because", "which", "when", "while", "until", "then", "if", "or",
    "that", "who", "where"))
_CONNECTORS = frozenset((
    "of", "the", "and", "de", "la", "le", "van", "von", "del", "da", "di", "bin", "al", "el"))
# A breath never falls right after one of these short joining words (JM's ear, 2026-12-21).
_SHORT_CONJUNCTIONS = frozenset(("and", "but", "or", "so"))
# Time and day phrases are protected spans: a time word (optional article / "next") and the
# day, month or part of the day it belongs to ("before Friday", "on Monday", "in the morning").
_TIME_PREPOSITIONS = frozenset((
    "before", "after", "on", "at", "by", "around", "about", "until", "till", "til", "since",
    "from", "in", "this", "next", "every", "for", "near", "past", "during"))
_TIME_LEADS = frozenset(("the", "a", "an", "next", "coming"))
_TIME_WORDS = frozenset((
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
    "today", "tonight", "tomorrow", "yesterday", "morning", "afternoon", "evening", "night",
    "noon", "midnight", "weekend", "weekday"))
# Clock hours as words ("at three", "at two o'clock"): a number time after a time word.
_CLOCK_HOURS = frozenset((
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve"))
_TITLES = frozenset((
    "dr", "mr", "mrs", "ms", "st", "mt", "rev", "prof", "sister", "nurse", "aunt", "uncle",
    "pastor", "father", "brother", "grandma", "grandpa", "miss", "saint"))
_MEDICINES = frozenset((
    "aspirin", "ibuprofen", "acetaminophen", "tylenol", "advil", "motrin", "aleve", "naproxen",
    "celebrex", "benadryl", "claritin", "zyrtec", "flonase", "pepcid", "prilosec", "omeprazole",
    "nexium", "tums", "mylanta", "metformin", "glipizide", "glyburide", "januvia", "jardiance",
    "insulin", "lantus", "humalog", "glucophage", "lisinopril", "losartan", "valsartan",
    "amlodipine", "norvasc", "metoprolol", "atenolol", "propranolol", "carvedilol", "furosemide",
    "lasix", "hydrochlorothiazide", "spironolactone", "atorvastatin", "lipitor", "simvastatin",
    "zocor", "rosuvastatin", "crestor", "pravastatin", "levothyroxine", "synthroid",
    "gabapentin", "neurontin", "lyrica", "pregabalin", "sertraline", "zoloft", "escitalopram",
    "lexapro", "citalopram", "celexa", "fluoxetine", "prozac", "paroxetine", "paxil",
    "venlafaxine", "effexor", "duloxetine", "cymbalta", "bupropion", "wellbutrin", "mirtazapine",
    "trazodone", "alprazolam", "xanax", "lorazepam", "ativan", "clonazepam", "klonopin",
    "diazepam", "valium", "zolpidem", "ambien", "melatonin", "hydrocodone", "oxycodone",
    "tramadol", "morphine", "codeine", "prednisone", "prednisolone", "albuterol", "proair",
    "symbicort", "spiriva", "advair", "fluticasone", "montelukast", "singulair", "eliquis",
    "xarelto", "warfarin", "coumadin", "plavix", "clopidogrel", "apixaban", "rivaroxaban",
    "calcium", "potassium", "magnesium", "multivitamin", "zinc", "folate", "niacin", "coq10",
    "miralax", "colace", "senna", "dulcolax", "zantac", "famotidine", "sudafed", "robitussin",
    "mucinex", "nyquil", "dayquil", "voltaren", "lidocaine", "cortisone"))
_MEDICINE_PAIRS = frozenset((("fish", "oil"), ("blood", "thinner"), ("blood", "thinners")))


@dataclasses.dataclass(frozen=True)
class BreathRules:
    """The breath placement settings for one reply (defaults: switch off, rules ready)."""
    enabled: bool = False
    words_per_group: int = DEFAULT_WORDS_PER_GROUP
    line_breaks: bool = True
    long_sentence: bool = True
    deep_before_story: bool = True
    max_per_reply: int = DEFAULT_MAX_PER_REPLY


# ---------- Settings ----------

def _switch(name, default):
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw not in tags_mod.SWITCH_VALUES:
        raise ValueError(f"{name} must be on or off")
    return tags_mod.SWITCH_VALUES[raw]


def _whole(name, default, low, high):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a whole number from {low} to {high}") from None
    if not low <= value <= high:
        raise ValueError(f"{name} must be a whole number from {low} to {high}")
    return value


def rules_from_env():
    """The breath rules from the TTS_BREATHS_* settings. A bad value names the setting only."""
    return BreathRules(
        enabled=_switch(ENABLED_SETTING, False),
        words_per_group=_whole(WORDS_PER_GROUP_SETTING, DEFAULT_WORDS_PER_GROUP,
                               MIN_WORDS_PER_GROUP, MAX_WORDS_PER_GROUP),
        line_breaks=_switch(LINE_BREAKS_SETTING, True),
        long_sentence=_switch(LONG_SENTENCE_SETTING, True),
        deep_before_story=_switch(DEEP_STORY_SETTING, True),
        max_per_reply=_whole(MAX_SETTING, DEFAULT_MAX_PER_REPLY, 1, MAX_PER_REPLY))


def breaths_enabled():
    """TTS_BREATHS_ENABLED: off unless set to on/1/true/yes. A bad value names the setting."""
    return _switch(ENABLED_SETTING, False)


# ---------- Reading the text ----------

def _core(tok):
    return tok.strip(_EDGE + _TRAIL)


def _is_word(tok):
    return any(ch.isalnum() for ch in tok)


def _is_number(tok):
    return bool(_NUM_RE.match(_core(tok)))


def _is_abbrev(tok):
    low = tok.rstrip(_EDGE).lower()
    return low in {"dr.", "mr.", "mrs.", "ms.", "st.", "mt.", "rev.", "prof.", "sr.", "jr.",
                   "vs.", "etc.", "a.m.", "p.m."} or bool(_ABBREV_RE.match(low))


def _ends_sentence(tok):
    t = tok.rstrip(_EDGE)
    if not t or t[-1] not in _SENTENCE_END:
        return False
    if t[-1] == "." and (_is_abbrev_or_number(tok)):
        return False
    return True


def _is_abbrev_or_number(tok):
    return _is_abbrev(tok) or _is_number(tok)


def _is_title(tok):
    return tok.rstrip(_EDGE).rstrip(".").lower() in _TITLES


def _is_cap(tok):
    c = _core(tok)
    return bool(c) and c[0].isupper() and any(ch.isalpha() for ch in c) and not _is_number(tok)


def _lower(tok):
    # curly apostrophes count as straight ones, so "two o’clock" is one protected unit like
    # "two o'clock" (the companion's text uses ’; a breath split "two [breath] o’clock")
    return _core(tok).lower().replace("’", "'").replace("‘", "'").replace("ʼ", "'")


def _is_numberish(tok):
    return _is_number(tok) or _lower(tok) in _NUMBER_WORDS


def _merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _protected_spans(tokens, text):
    """Token-index spans a breath must never fall inside: bracketed tags, names, numbers
    (with their units) and medicine names (with their dose). Returns (spans, tag_spans)."""
    n = len(tokens)
    tag_spans = []
    for match in _BRACKET_TAG.finditer(text):
        hit = [i for i, (s, e, _) in enumerate(tokens) if s < match.end() and e > match.start()]
        if hit:
            tag_spans.append((hit[0], hit[-1]))
    spans = list(tag_spans)

    # Names: a run of two or more capitalised words (titles and small connectors allowed).
    i = 0
    while i < n:
        tok = tokens[i][2]
        if _is_cap(tok) and (not _ends_sentence(tok) or _is_title(tok)):
            j = i
            while j + 1 < n:
                nxt = tokens[j + 1][2]
                if _is_cap(nxt) and (not _ends_sentence(nxt) or _is_title(nxt)):
                    j += 1
                elif _lower(nxt) in _CONNECTORS and j + 2 < n \
                        and _is_cap(tokens[j + 2][2]):
                    j += 2
                else:
                    break
            if j > i:
                spans.append((i, j))
            i = j + 1
        else:
            i += 1

    # Numbers: a number or number word with its units and number words that follow it.
    for i in range(n):
        if not _is_numberish(tokens[i][2]):
            continue
        j = i
        while j + 1 < n:
            nxt = tokens[j + 1][2]
            low = _lower(nxt)
            if _is_numberish(nxt) or low in _UNITS or low in {"a.m", "p.m"}:
                j += 1
            elif low in {"and", "over"} and j + 2 < n \
                    and _is_numberish(tokens[j + 2][2]):
                j += 1  # "120 over 80", "one hundred and twenty"
            elif low == "out" and j + 3 < n and _lower(tokens[j + 2][2]) == "of" \
                    and _is_numberish(tokens[j + 3][2]):
                j += 1  # "two out of three"
            else:
                break
        if j > i:
            spans.append((i, j))

    # Medicine names: a listed medicine (or a medicine pair like "vitamin D3", "fish oil")
    # together with any dose number right after it.
    for i in range(n):
        low = _lower(tokens[i][2])
        end = None
        if low in _MEDICINES:
            end = i
        elif low == "vitamin" and i + 1 < n:
            end = i + 1  # "vitamin D3", "vitamin B12", "vitamin C"
        elif i + 1 < n and (low, _lower(tokens[i + 1][2])) in _MEDICINE_PAIRS:
            end = i + 1
        if end is None:
            continue
        while end + 1 < n and (_is_numberish(tokens[end + 1][2])
                               or _lower(tokens[end + 1][2]) in _UNITS):
            end += 1
        spans.append((i, end))

    # Time and day phrases ("before Friday", "on Monday", "in the morning", "next Tuesday").
    spans.extend(_time_spans(tokens))
    return _merge(spans), tag_spans


def _time_spans(tokens):
    """Token-index spans of time and day phrases: a time word, an optional article or "next",
    then one or more day, month or part-of-day words ("on Monday morning" is one span), or a
    number time after a time word ("at three", "at two o'clock", "at 3", "around 4 PM"; the
    number rule joins "o'clock", "am" and "pm" to the number, and _merge joins them to this)."""
    n = len(tokens)
    out = []
    for i in range(n):
        if _lower(tokens[i][2]) not in _TIME_PREPOSITIONS:
            continue
        j = i + 1
        while j < n and j - i <= 2 and _lower(tokens[j][2]) in _TIME_LEADS:
            j += 1
        if j < n and _lower(tokens[j][2]) in _TIME_WORDS:
            while j + 1 < n and _lower(tokens[j + 1][2]) in _TIME_WORDS:
                j += 1
            out.append((i, j))
        elif j < n and (_lower(tokens[j][2]) in _CLOCK_HOURS or _is_number(tokens[j][2])):
            out.append((i, j))
    return out


def _sentences(tokens, text):
    """(first, last) token index of each sentence; a sentence ends at . ! ? … (not inside
    an abbreviation or a number)."""
    out, start = [], 0
    for i, (s, e, tok) in enumerate(tokens):
        if _ends_sentence(tok) and i + 1 < len(tokens):
            out.append((start, i))
            start = i + 1
    if tokens:
        out.append((start, len(tokens) - 1))
    return out


def _is_story(tokens, a, b):
    words = " ".join(_lower(tokens[i][2]) for i in range(a, b + 1)).lstrip("\"'“”‘’")
    return any(words == cue or words.startswith(cue + " ") or words.startswith(cue + ",")
               or words.startswith(cue + "'") or words.startswith(cue + "’")
               for cue in STORY_OPENERS)


# ---------- Placing the marks ----------

def place(text, table=None, rules=None):
    """Place neutral breath marks ([breath], and [deep breath] before a story) in a reply by
    the breath rules. Returns the text unchanged when the switch is off, when the voice has
    no breath tag in its table, or when no rule asks for a breath. The voice's translate()
    turns the marks into its own markup (or drops them) just before sending."""
    rules = rules if rules is not None else rules_from_env()
    if not rules.enabled or not text or not text.strip():
        return text
    table = table or tags_mod.active_table()
    if BREATH in table.supported:
        mark, mark_deep = BREATH, (DEEP_BREATH if DEEP_BREATH in table.supported else BREATH)
    elif DEEP_BREATH in table.supported:
        mark = mark_deep = DEEP_BREATH
    else:
        return text  # this voice has no breath tag: nothing to place

    tokens = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(text)]
    n = len(tokens)
    if n < 2:
        return text
    spans, tag_spans = _protected_spans(tokens, text)
    time_starts = {a for a, _ in _time_spans(tokens)}
    tag_tokens = set()
    for a, b in tag_spans:
        tag_tokens.update(range(a, b + 1))

    def gap(i):
        return text[tokens[i][1]:tokens[i + 1][0]]

    def inside_span(i):
        return any(a <= i < b for a, b in spans)

    def allowed(i):
        if not 0 <= i < n - 1:
            return False
        if inside_span(i) or i in tag_tokens or i + 1 in tag_tokens:
            return False
        if i + 1 in time_starts:
            return False  # never right before a time or day phrase ("... [breath] on Monday")
        left, right = tokens[i][2], tokens[i + 1][2]
        if not _core(left):
            return False  # nothing to stand between (a lone bracket or quote)
        if right[0] in ",.;:!?)]}…":
            return False
        if left[-1] in "-'’/:":
            return False  # a word broken by hand: never split it
        if _lower(left) in _SHORT_CONJUNCTIONS:
            return False  # never right after "and", "but", "or", "so"
        return True

    def punct(i):
        tok = tokens[i][2].rstrip(_EDGE)
        return bool(tok) and tok[-1] in ",;:—–" or tok in {"-", "--"}

    placements = []  # (priority, gap index or None for a leading mark, neutral tag)
    taken = set()

    # Line breaks: a breath where the reply starts a new line, when there is speech both sides.
    line_gaps = set()
    if rules.line_breaks:
        for i in range(n - 1):
            if "\n" in gap(i) and allowed(i) and _is_word(tokens[i][2]) \
                    and _is_word(tokens[i + 1][2]):
                line_gaps.add(i)
                taken.add(i)
                placements.append((2, i, mark))

    story_done = False
    for a, b in _sentences(tokens, text):
        words = [i for i in range(a, b + 1) if i not in tag_tokens and _is_word(tokens[i][2])]
        count_words = len(words)
        # A breath before a story (deepest, once) or before a long sentence.
        lead = None
        if rules.deep_before_story and not story_done and _is_story(tokens, a, b):
            story_done = True
            lead = (0, mark_deep)
        elif rules.long_sentence and count_words > LONG_SENTENCE_WORDS:
            lead = (1, mark)
        if lead is not None:
            slot = None if a == 0 else a - 1
            if slot not in taken and (slot is None or allowed(slot)):
                taken.add(slot)
                placements.append((lead[0], slot, lead[1]))

        # Group breaths inside the sentence.
        count = 0
        i = a
        while i <= b:
            if i in tag_tokens:
                i += 1
                continue
            if _is_word(tokens[i][2]):
                count += 1
            if i < b:
                if i in line_gaps:
                    count = 0
                elif i not in taken and count >= rules.words_per_group:
                    chosen = None
                    for k in range(i, min(b, i + GROUP_LOOKAHEAD_WORDS)):
                        if k not in taken and allowed(k) and (
                                punct(k) or _lower(tokens[k + 1][2]) in _CONJUNCTIONS):
                            chosen = k
                            break
                    if chosen is None:
                        for k in range(i, b):
                            if k not in taken and allowed(k):
                                chosen = k
                                break
                    if chosen is not None:
                        taken.add(chosen)
                        placements.append((2, chosen, mark))
                        count = 0
                        i = chosen
            i += 1

    if not placements:
        return text
    # The cap: a story breath is kept first, the rest in the order they fall in the reply.
    if len(placements) > rules.max_per_reply:
        placements.sort(key=lambda p: (p[0], p[1] if p[1] is not None else -1))
        keep = placements[:rules.max_per_reply]
        placements = keep
    marks = {slot: tag for _, slot, tag in placements}
    out = []
    if None in marks:
        out.append(f"[{marks[None]}] ")
    for i, (s, e, tok) in enumerate(tokens):
        out.append(tok)
        if i < n - 1:
            out.append(f" [{marks[i]}] " if i in marks else gap(i))
    return "".join(out)
