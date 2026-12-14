"""Text in place of audio: clean a model's line and give it made-up, seeded word timings."""
import random
import re

FILLERS = {"um", "uh", "er", "erm", "hmm"}
PAUSE_MS, LONG_PAUSE_MS = 250, 2000  # the gaps CONTRACT.md counts on turns


def clean(line: str) -> str:
    """Only the spoken words: no stage directions, speaker label or wrapping quotes."""
    line = re.sub(r"\([^)]*\)|\[[^\]]*\]|\*[^*]*\*", " ", line)
    line = " ".join(line.split())
    line = re.sub(r"^(?:assistant\b:?|[A-Z][a-z]+:)\s*", "", line).strip('"').strip()
    if not line:
        raise ValueError("the model returned no spoken words")
    return line


def time_words(text: str, start_ms: int, rng: random.Random, word_ms: tuple[int, int],
               long_pause_chance: float) -> list[dict]:
    """One entry per word, in the contract's Word shape."""
    words, at = [], start_ms
    for i, word in enumerate(text.split()):
        if i:
            roll = rng.random()
            if roll < long_pause_chance:
                at += rng.randint(2100, 3500)
            elif roll < long_pause_chance + 0.08:
                at += rng.randint(300, 900)
            else:
                at += rng.randint(40, 180)
        end = at + rng.randint(*word_ms)
        words.append({"word": word, "start_ms": at, "end_ms": end, "conf": 1.0,
                      "filler": word.strip(".,!?;:-").lower() in FILLERS})
        at = end
    return words


def counts(words: list[dict]) -> dict:
    gaps = [b["start_ms"] - a["end_ms"] for a, b in zip(words, words[1:])]
    return {"filler_count": sum(w["filler"] for w in words),
            "pause_count": sum(g > PAUSE_MS for g in gaps),
            "long_pause_count": sum(g > LONG_PAUSE_MS for g in gaps)}
