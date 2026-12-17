"""The director: pick_move(context, turns) in plain code (CONTRACT.md shared functions)."""

# pick_move returns a contract.DirectorMove. No model, no network, no clock, no random: the
# same context and turns always give the same move. The prompt, voice and tone are not written
# here; they live in voice/companion.yaml and reach the companion through context["companion"]
# (docs/architecture-future.md F2).
#
# Moves (contract.Move), in the order they are tried:
#   comfort   she sounds low, lonely, worried, in pain or grieving
#   laugh     she laughed or found something funny
#   label     she named a feeling (proud, frustrated, embarrassed, happy, angry...)
#   (decline) she said no or declined a topic: FOLLOW_UP, let it go
#   steer     she gave a short, stalled answer, the mission has an open goal, and this call
#             has not steered yet (at most one steer per call)
#   follow_up she asked a question, shared something she did or plans to do, mentioned a
#             person, or has a small problem; also opens the call
#   mirror    a plain statement to reflect back
# latency_ms is None: the live loop measures how long the move took when it logs the move.
# Patterns are short pieces joined below so no long string literal sits in this file.
import re

from db import contract

_COMFORT_WORDS = (
    "lonely", "alone",
    "miss (?:him|her|them|my (?:husband|wife|son|daughter|friend|sister|brother))",
    "passed away", "died", "grief", "grieving", "hurts?", "aching", "ache", "in pain", "sore",
    "sad", "cry", "crying", "cried", r"worr(?:y|ied|ies)", "scared", "afraid", "anxious",
    "overwhelmed", "exhausted", "didn'?t sleep", "slept badly", "bad night", "bad day", "upset",
    "feeling low", "feel low",
)
_COMFORT_TIRED = r"\b(?:i'?m|i am|i feel|i felt|so|really|very|feeling) (?:so |really |very )?tired\b"
COMFORT = re.compile(r"\b(?:" + "|".join(_COMFORT_WORDS) + r")\b|" + _COMFORT_TIRED, re.I)

_LAUGH_WORDS = (
    "ha ha", "ha(?:ha)+", "haha", "laugh(?:ed|ing|s)?", r"giggl\w*", r"chuckl\w*",
    "that'?s funny", "so funny", "too funny", "cracked me up",
    "made me (?:laugh|giggle|smile)",
)
LAUGH = re.compile(r"\b(?:" + "|".join(_LAUGH_WORDS) + r")\b", re.I)

_LABEL_WORDS = (
    r"frustrat\w*", r"embarrass\w*", "proud", "angry", "annoyed", r"irritat\w*", "happy", "glad",
    "excited", "guilty", "ashamed", r"disappoint\w*", "surprised", "relieved", "grateful",
    "thankful", "content", "pleased", "delighted", "thrilled", "love it", "loved it",
    "(?:can'?t|couldn'?t) find the word", "(?:can'?t|couldn'?t) remember the word",
    "lost (?:my )?train of thought", "lost (?:my )?word",
)
LABEL = re.compile(r"\b(?:" + "|".join(_LABEL_WORDS) + r")\b", re.I)

_STALLED_WORDS = (
    "not much", "nothing much", "nothing new", "not really", "not a lot", "same old",
    "i don'?t know", "i dunno", "i guess", "mm+", "hmm+", "fine", "okay", "ok",
)
STALLED = re.compile(r"^(?:(?:oh|well|um|uh)[, ]+)*(?:" + "|".join(_STALLED_WORDS)
                     + r")[.! ]*$", re.I)
_STALLED_PHRASES = (
    "what should we talk about", "what do you want to talk about",
    "don'?t know what to talk about", "nothing new to report", "same as always",
    "same old thing",
)
STALLED_PHRASE = re.compile(r"\b(?:" + "|".join(_STALLED_PHRASES) + r")\b", re.I)

_DID_WORDS = (
    "went", "did", "made", "saw", "visited", "talked", "called", "cooked", "walked", "read",
    "played", "had", "met", "baked", "painted", "planted", "watered", "watched", "listened",
    "finished", "started", "cleaned", "tidied", "joined", "got", "received", "wrote", "drove",
    "took", "spent", "spoke", "heard", "found", "bought", "gave", "helped", "ate", "drank",
    "slept", "woke", "sat", "stood", "ran", "swam", "sang", "danced", "worked", "fixed",
    "built", "sewed", "knitted", "gardened",
)
DID = re.compile(r"\bi (?:" + "|".join(_DID_WORDS) + r")\b", re.I)
_PLAN_WORDS = (
    r"i(?:'m| am) (?:going|planning|hoping|thinking of|about to|trying)", "tomorrow",
    "next week", "this weekend", "later today",
)
PLAN = re.compile(r"\b(?:" + "|".join(_PLAN_WORDS) + r")\b", re.I)
_PROBLEM_WORDS = ("i can'?t find", "i can'?t remember", "i can'?t open", "i can'?t reach")
PROBLEM = re.compile(r"\b(?:" + "|".join(_PROBLEM_WORDS) + r")\b", re.I)

# She declined a topic or a suggestion. The companion lets it go: FOLLOW_UP, never STEER,
# and voice/missions.py drops the goal for the rest of the call (the good sample, line 16).
_DECLINE_PHRASES = (
    "no thanks?", "no thank you", "not now", "not today", "i'?d rather not", "i would rather not",
    r"rather not (?:talk|say|discuss)", r"don'?t want to (?:talk|discuss)", "do not want to (?:talk|discuss)",
    "let'?s not", "skip (?:that|it)", "no,? i'?m fine", "no,? i'?m good",
)
DECLINE = re.compile(r"^(?:(?:oh|well|um|uh)[, ]+)*no[.! ]*$|\b(?:" + "|".join(_DECLINE_PHRASES) + r")\b", re.I)


def _last_resident_text(turns):
    """Her latest line, or None if she has not spoken yet."""
    for turn in reversed(turns):
        if str(turn.get("speaker")) == str(contract.Speaker.RESIDENT):
            return str(turn.get("text", ""))
    return None


def _open_goal(context):
    """The first open mission goal's id, or None."""
    mission = context.get("mission") or {}
    for goal in mission.get("goals") or []:
        if goal.get("status") == contract.GoalStatus.OPEN:
            return goal.get("id")
    return None


def _steered_before(turns):
    """True if an earlier turn in this call already steered: at most one steer per call."""
    return any(str(turn.get("move", "")).lower() == str(contract.Move.STEER) for turn in turns)


def _mentions_person(context, text):
    """True if she named someone in context["memory"]["people"]."""
    memory = context.get("memory") or {}
    for person in memory.get("people") or []:
        name = str(person.get("name", "")).strip()
        if name and re.search(rf"\b{re.escape(name)}\b", text, re.I):
            return True
    return False


def _choose(context, turns):
    """(move, reason, mission_goal_id) for the companion's reply to her last turn."""
    text = _last_resident_text(turns)
    if text is None or not text.strip():
        return contract.Move.FOLLOW_UP, "open the call", None
    if COMFORT.search(text):
        return contract.Move.COMFORT, "she sounded low or worried", None
    if LAUGH.search(text):
        return contract.Move.LAUGH, "she laughed", None
    if LABEL.search(text):
        return contract.Move.LABEL, "she named a feeling", None
    if DECLINE.search(text):
        return contract.Move.FOLLOW_UP, "she declined; let it go and move on warmly", None
    words = re.findall(r"[a-z']+", text.lower())
    stalled = (STALLED.match(text.strip()) is not None
               or STALLED_PHRASE.search(text) is not None
               or (len(words) <= 2 and "?" not in text))
    if stalled:
        goal_id = None if _steered_before(turns) else _open_goal(context)
        if goal_id is not None:
            return contract.Move.STEER, "she gave a short answer; steer to an open goal", goal_id
        return contract.Move.FOLLOW_UP, "she gave a short answer; let her lead", None
    if "?" in text:
        return contract.Move.FOLLOW_UP, "she asked a question", None
    if DID.search(text) or PLAN.search(text) or PROBLEM.search(text):
        return contract.Move.FOLLOW_UP, "she shared something to ask about", None
    if _mentions_person(context, text):
        return contract.Move.FOLLOW_UP, "she mentioned someone to ask about", None
    return contract.Move.MIRROR, "reflect back what she said", None


def pick_move(context, turns) -> contract.DirectorMove:
    """The move that fits her last turn; does not change context or turns."""
    turns = list(turns or [])
    move, reason, goal = _choose(context, turns)
    if turns:
        last = max(int(turn.get("turn_no", index + 1)) for index, turn in enumerate(turns))
    else:
        last = 0
    return contract.DirectorMove(turn_no=last + 1, move=move, reason=reason,
                                 mission_goal_id=goal, latency_ms=None)
