"""What the companion remembers and at most one gentle intention (the good-sample pattern).

brief(context, turns=(), move=None) -> str, plain code: no model, no network, no clock, no
random, inputs not changed. It renders context from voice/precall.py load_context (the same
dict sim and live share) into a short block appended to the companion prompt (voice/companion.yaml)
for the brain request. The prompt itself stays in companion.yaml (docs/architecture-future.md F2);
this module only renders her data and one nudge from voice/missions.py next_nudge.

Rules taken from the good sample (fixtures/golden/sample_call.txt):
  - her memory comes first: a few facts (hobby and preference first), people, one recent
    episode or story;
  - at most ONE thing to bring up, and only when it fits: never after a low or tender turn
    (move comfort or label), never when she is telling a long story (her last turn over
    LONG_TURN_WORDS words), and never after she declined (missions.next_nudge returns None);
  - the whole block is at most MAX_CHARS characters."""
import re

from db import contract
from voice import missions

MAX_CHARS = 600
LONG_TURN_WORDS = 30  # her turn longer than this is a story: no intention, let her finish
NO_INTENTION_MOVES = (contract.Move.COMFORT, contract.Move.LABEL, contract.Move.LAUGH)
FIRST_CATEGORIES = (contract.FactCategory.HOBBY, contract.FactCategory.PREFERENCE)
MAX_FACTS = 4
MAX_PEOPLE = 3

HEADER = "What you remember is below."
HEADER_WITH_INTENTION = ("What you remember and one thing you might gently bring up are "
                         "below. If she does not pick it up, let it go.")
# JM 2026-12-18: she may speak Korean or mix English and Korean. The instruction is not in
# voice/companion.yaml (the locked A6 context fixture pins the prompt text exactly and the
# locked A3/A10 requests cap the prompt alone at 1500 characters) and not inside brief() (the
# locked A9 check needs the 600-character brief to keep her people, recent story and one
# intention; the line would push them out): voice/pipeline.py Brain._write appends it to the
# system message right after the brief, only when a companion context is present.
REPLY_IN_HER_LANGUAGE = ("Reply in the language she uses with you: if she speaks Korean, reply "
                         "in Korean; if she mixes Korean and English, match her mix.")
# JM 2026-12-18: the brain kept opening replies with a standalone "Oh," or "That's alright.",
# which the voice reads as a bright pitch spike on its own. Fold the acknowledgement into
# the sentence that follows instead. (The speaking-style line, voice/style.py NATURAL, only
# has room for "not alone"; this is the full rule. It sits after her name line so that on
# a very long memory block the drop loop sheds it before her facts.)
OPENER = ('Never open with a lone "Oh," "Mm," "Hmm," "Well," "Ah," "I see." or '
          '"That\'s alright." — fold it into the sentence that follows.')


def _plain(value):
    return str(value).strip() if value is not None else ""


def _facts(memory):
    facts = [f for f in memory.get("facts") or [] if _plain(f.get("text"))]
    facts.sort(key=lambda f: (0 if str(f.get("category")) in FIRST_CATEGORIES else 1,
                              str(f.get("id", ""))))
    return [re.sub(r"\s+", " ", _plain(f["text"])) for f in facts[:MAX_FACTS]]


def _people(memory):
    out = []
    for person in memory.get("people") or []:
        name = _plain(person.get("name"))
        if not name:
            continue
        relationship = _plain(person.get("relationship"))
        out.append(f"{name} ({relationship})" if relationship else name)
    return out[:MAX_PEOPLE]


def _recent(memory):
    episodes = [e for e in memory.get("episodes") or [] if _plain(e.get("text"))]
    if episodes:
        latest = max(episodes, key=lambda e: (str(e.get("happened_on", "")), str(e.get("id", ""))))
        return re.sub(r"\s+", " ", _plain(latest["text"]))
    stories = [s for s in memory.get("stories") or [] if _plain(s.get("summary"))]
    return re.sub(r"\s+", " ", _plain(stories[0]["summary"])) if stories else ""


def _last_resident_text(turns):
    for turn in reversed(turns):
        if str(turn.get("speaker")) == str(contract.Speaker.RESIDENT):
            return str(turn.get("text", ""))
    return ""


def _last_companion_text(turns):
    for turn in reversed(turns):
        if str(turn.get("speaker")) == str(contract.Speaker.COMPANION):
            return str(turn.get("text", ""))
    return ""


def _intention(context, turns, move):
    if move is not None and str(move) in NO_INTENTION_MOVES:
        return None
    if len(re.findall(r"[a-z']+", _last_resident_text(turns).lower())) > LONG_TURN_WORDS:
        return None
    if _last_companion_text(turns).rstrip().endswith("?"):
        return None  # one question at a time: the last reply already asked one
    nudge = missions.next_nudge(context, turns)
    return nudge["text"] if nudge else None


def brief(context, turns=(), move=None) -> str:
    """The memory block for the system message; at most MAX_CHARS characters."""
    context = context or {}
    turns = list(turns or [])
    resident = context.get(str(contract.Speaker.RESIDENT)) or {}
    name = _plain(resident.get("preferred_name") or resident.get("first_name")) or "her"
    memory = context.get("memory") or {}
    text = _intention(context, turns, move)
    lines = [HEADER_WITH_INTENTION if text else HEADER]
    facts = _facts(memory)
    if facts:
        # JM 2026-12-18: with "About Howard: Knee and hips have been hurting" the brain began
        # speaking of Howard as a third person in her life ("how Howard's knee has been
        # bothering him"), and the resident asked "who is Howard?". Say plainly that the name
        # is the person on the call. The "About {name}:" prefix stays: a locked A9 check pins it.
        lines.append(f"About {name}: her own facts (that's her on this call — say \"you\"): "
                     + "; ".join(facts) + ".")
    lines.append(OPENER)
    people = _people(memory)
    if people:
        lines.append("People: " + ", ".join(people) + ".")
    recent = _recent(memory)
    if recent:
        lines.append("Recently: " + recent)
    if text:
        lines.append("If it fits, you may gently bring up: " + text + ".")
    out = "\n".join(lines)
    if len(out) <= MAX_CHARS:
        return out
    # Drop lines from the end (intention, then recent, then people) until it fits; the header
    # and her name stay.
    while len(lines) > 2 and len("\n".join(lines)) > MAX_CHARS:
        lines.pop()
    out = "\n".join(lines)
    return out[:MAX_CHARS].rstrip()
