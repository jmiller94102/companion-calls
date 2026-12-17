"""B3: speech metrics in plain code. Every expected value here was worked out by hand.

call_metrics(turns, said_on, earlier=()) takes turns in the shape of the turns table and returns
the call_speech_metrics columns that code can measure from them. earlier is [(date, turns), ...].
No model, no network, no database.

Definitions the numbers follow:
- her words are the entries in her turns' `words`; an entry with no letter or digit is not a word
- talk time is first word start to last word end, summed over her turns
- a pause is a gap over 250 ms between two words of one turn; long is over 2000 ms
- pause_ratio is pause time over talk time
- ratios are None when there is nothing to measure; mattr needs 50 words (fillers left out)
- short answer: a turn with at most 3 words that are not fillers
- quality_ok: every turn of hers has words, mean confidence >= 0.80 and 30 s or more of talk
- a repeat is a turn with a sentence whose content words (3 or more) overlap an earlier sentence
  of hers by 0.6 (Jaccard); across days means a call 3 to 10 days before
"""
import datetime as dt

from db import contract

TOLERANCE = 1e-9
TODAY = dt.date(2026, 12, 10)

# What a call with no speech from her measures. Every fixture starts from this.
NOTHING = {
    "features_version": "b3-v1", "quality_ok": False, "asr_mean_confidence": None,
    "user_speech_seconds": 0.0, "word_count": 0, "words_per_minute": None, "pause_count": 0,
    "long_pause_count": 0, "pause_ratio": None, "fillers_per_100w": None,
    "reply_delay_ms_median": None, "mattr": None, "vague_words_per_100w": None,
    "mean_utterance_words": None, "repeats_within_call": 0, "repeats_across_days": 0,
    "mood_words_per_100w": None, "clarification_requests": 0, "talk_share": None,
    "short_answer_ratio": None,
}


def her(turn_no, words, delay=None, conf=0.9):
    """words: (word, start_ms, end_ms) or (word, start_ms, end_ms, True) for a filler."""
    entries = [{"word": w[0], "start_ms": w[1], "end_ms": w[2], "conf": conf,
                "filler": len(w) > 3} for w in words]
    return {"turn_no": turn_no, "speaker": contract.Speaker.RESIDENT,
            "text": " ".join(w[0] for w in words), "started_ms": words[0][1],
            "ended_ms": words[-1][2], "words": entries, "reply_delay_ms": delay}


def said(turn_no, text, start=None, **kwargs):
    """Her turn from a line of text: 300 ms words, 100 ms apart."""
    start = turn_no * 100_000 if start is None else start
    return her(turn_no, [(w, start + i * 400, start + i * 400 + 300)
                         for i, w in enumerate(text.split())], **kwargs)


def him(turn_no, text, start, end):
    return {"turn_no": turn_no, "speaker": contract.Speaker.COMPANION, "text": text,
            "started_ms": start, "ended_ms": end, "words": None, "reply_delay_ms": None}


def measure(turns, earlier=()):
    from scoring import metrics  # here, so the check is collected before the code exists

    return metrics.call_metrics(turns, TODAY, earlier=earlier)


def assert_value(name, got, want):
    if want is None:
        assert got is None, f"{name}: {got} is not None"
    elif isinstance(want, float):
        assert got is not None and abs(got - want) <= TOLERANCE, f"{name}: {got} != {want}"
    else:
        assert type(got) is type(want) and got == want, f"{name}: {got!r} != {want!r}"


def assert_all(got, **changes):
    want = {**NOTHING, **changes}
    assert set(got) == set(want)
    for name, value in want.items():
        assert_value(name, got[name], value)


def assert_some(got, **want):
    for name, value in want.items():
        assert_value(name, got[name], value)


# ---------- edge fixtures with every value worked out ----------

def test_no_turns_at_all():
    assert_all(measure([]))


def test_only_the_companion_spoke():
    assert_all(measure([him(1, "Hello there, how are you today?", 0, 2000)]), talk_share=0.0)


def test_a_one_word_answer():
    turns = [him(1, "Did you sleep well?", 0, 1500), her(2, [("Yes.", 2000, 2400)], delay=500)]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=0.4, word_count=1,
            words_per_minute=150.0, pause_ratio=0.0, fillers_per_100w=0.0,
            reply_delay_ms_median=500, vague_words_per_100w=0.0, mean_utterance_words=1.0,
            mood_words_per_100w=0.0, talk_share=0.4 / 1.9, short_answer_ratio=1.0)


def test_pause_boundaries_250_and_2000_ms():
    # gaps: 250 (not a pause), 251, 2000 (a pause, not long), 2001 (long)
    turns = [her(1, [("we", 0, 100), ("had", 350, 450), ("a", 701, 800), ("lovely", 2800, 2900),
                     ("lunch", 4901, 5000)])]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=5.0, word_count=5,
            words_per_minute=60.0, pause_count=3, long_pause_count=1, pause_ratio=4.252 / 5.0,
            fillers_per_100w=0.0, vague_words_per_100w=0.0, mean_utterance_words=5.0,
            mood_words_per_100w=0.0, talk_share=1.0, short_answer_ratio=0.0)


def test_a_gap_between_turns_is_no_pause_and_a_half_median_rounds_up():
    turns = [him(1, "Hello", 0, 1000),
             her(2, [("I", 1500, 1700), ("did", 1800, 2000)], delay=500),
             him(3, "And then?", 2500, 3000),
             her(4, [("We", 9000, 9200), ("walked", 9300, 9800)], delay=601)]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=1.3, word_count=4,
            words_per_minute=240 / 1.3, pause_ratio=0.0, fillers_per_100w=0.0,
            reply_delay_ms_median=551, vague_words_per_100w=0.0, mean_utterance_words=2.0,
            mood_words_per_100w=0.0, talk_share=1.3 / 2.8, short_answer_ratio=1.0)


def test_fillers_short_answers_and_an_odd_median():
    turns = [
        her(2, [("Um,", 0, 300, True), ("uh", 400, 600, True), ("well,", 700, 1000),
                ("yes.", 1100, 1500)], delay=900),
        her(4, [("I", 10000, 10100), ("walked", 10200, 10600), ("to", 10700, 10800),
                ("the", 10900, 11000), ("mailbox", 11100, 11600), ("today", 11700, 12000)],
            delay=200),
        her(6, [("Um", 20000, 20300, True), ("it", 20400, 20500), ("was", 20600, 20800),
                ("very", 20900, 21100), ("warm", 21200, 21500), ("out", 21600, 21800)],
            delay=400),
        her(8, [("Yes", 30000, 30500)]),  # no reply delay recorded
    ]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=5.8, word_count=17,
            words_per_minute=17 * 60 / 5.8, pause_ratio=0.0, fillers_per_100w=300 / 17,
            reply_delay_ms_median=400, vague_words_per_100w=0.0, mean_utterance_words=4.25,
            mood_words_per_100w=0.0, talk_share=1.0, short_answer_ratio=0.5)


def test_a_four_word_answer_is_not_short():
    # short is at most 3 words: the step past the limit, 4 words, is not a short answer
    turns = [her(1, [("We", 0, 200), ("went", 300, 500), ("to", 600, 700),
                     ("town.", 800, 1100)])]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=1.1, word_count=4,
            words_per_minute=4 * 60_000 / 1100, pause_ratio=0.0, fillers_per_100w=0.0,
            vague_words_per_100w=0.0, mean_utterance_words=4.0, mood_words_per_100w=0.0,
            talk_share=1.0, short_answer_ratio=0.0)


def test_a_mark_with_no_letters_is_not_a_word():
    turns = [her(1, [("I", 0, 100), ("don’t", 200, 500), ("—", 600, 700),
                     ("know", 1500, 1800)])]
    assert_all(measure(turns), asr_mean_confidence=0.9, user_speech_seconds=1.8, word_count=3,
            words_per_minute=100.0, pause_count=1, pause_ratio=1.0 / 1.8, fillers_per_100w=0.0,
            vague_words_per_100w=0.0, mean_utterance_words=3.0, mood_words_per_100w=0.0,
            talk_share=1.0, short_answer_ratio=1.0)


def test_overlapping_word_times_are_no_pause():
    turns = [her(1, [("good", 0, 500), ("morning", 400, 1000)])]
    assert_some(measure(turns), pause_count=0, pause_ratio=0.0, user_speech_seconds=1.0)


def test_a_turn_with_no_words_at_all_is_left_out():
    turns = [her(1, [("…", 0, 300)])]
    assert_all(measure(turns), asr_mean_confidence=None, talk_share=None)


# ---------- lexical diversity ----------

def test_mattr_needs_fifty_words():
    words = [f"w{i}" for i in range(50)]
    assert_some(measure([said(1, " ".join(words[:49]))]), mattr=None, word_count=49)
    assert_some(measure([said(1, " ".join(words))]), mattr=1.0, word_count=50)


def test_mattr_is_the_mean_over_moving_windows():
    # 51 words; the last repeats w1. Window 1 has 50 different, window 2 has 49: (1 + 0.98) / 2.
    words = [(f"w{i}", i * 400, i * 400 + 300) for i in range(50)]
    words += [("um", 20000, 20300, True), ("W1.", 20400, 20700)]
    assert_some(measure([her(1, words)]), mattr=0.99, word_count=52)


# ---------- words ----------

def test_vague_words():
    turns = [said(1, "that thing with the stuff you, know."),
             said(2, "Nothing something things you"),
             said(3, "know")]  # "you" and "know" in two turns are not "you know"
    assert_some(measure(turns), word_count=12, vague_words_per_100w=400 / 12)


def test_mood_words_and_requests_to_say_it_again():
    lines = ["I was sad and lonely.", "My knee hurts, I am tired.", "What?",
             "Could you say that again?", "Pardon me.", "I know what you mean.",
             "What a nice day.", "What was that? Say that again."]
    turns = [said(n, line) for n, line in enumerate(lines, 1)]
    assert_some(measure(turns), word_count=34, mood_words_per_100w=400 / 34,
              clarification_requests=4)


def test_the_companions_words_count_for_nothing():
    turns = [him(1, "What? Um, that sad thing. Say that again?", 0, 3000),
             said(2, "It was a fine morning", start=4000)]
    assert_some(measure(turns), word_count=5, vague_words_per_100w=0.0, mood_words_per_100w=0.0,
              clarification_requests=0, talk_share=1.9 / 4.9)


# ---------- repeats ----------

GOAT = "The goat got into the church picnic."


def test_repeats_within_a_call():
    turns = [him(1, GOAT, 0, 2000),  # the companion saying it first is nothing
             said(2, GOAT),
             said(3, "I went to the store with my daughter."),
             said(4, "I went to the doctor with my son."),  # same frame, another story
             said(5, "Yes I did. Yes I did."),  # too short to be a story
             said(6, "Um, that goat got into our church picnic, you know!"),
             said(7, "The goat got into the church picnic. I went to the store with my daughter.")]
    assert_some(measure(turns), repeats_within_call=2, repeats_across_days=0)


def test_the_overlap_and_length_boundaries():
    def count(first, second):
        return measure([said(1, first), said(2, second)])["repeats_within_call"]

    assert count(GOAT, "The goat got into it.") == 1  # 3 of 5 content words, 0.6
    assert count(GOAT, "The goat got into the church shed barn.") == 0  # 4 of 7
    assert count("I love my garden.", "I love my garden.") == 0  # 2 content words
    assert count("I love my rose garden.", "I love my rose garden.") == 1  # 3 content words


def test_a_repeat_across_days_is_3_to_10_days_old():
    def call(days_ago, line):
        return TODAY - dt.timedelta(days=days_ago), [said(1, line)]

    store = "I went to the store with my daughter."
    tomato = "The red tomato plants are tall."
    choir = "The choir sang two old hymns."
    jay = "A blue jay visited the feeder."
    earlier = [call(2, GOAT), call(3, store), call(10, tomato), call(11, choir),
               (TODAY - dt.timedelta(days=5), [him(1, jay, 0, 1000)])]
    today = [said(1, GOAT), said(2, store), said(3, tomato), said(4, choir), said(5, jay)]
    assert_some(measure(today, earlier), repeats_across_days=2, repeats_within_call=0)
    both = [said(1, f"{store} {tomato}")]
    assert_some(measure(both, earlier), repeats_across_days=1)
    # the window edges, one earlier call at a time: 3 and 10 days back count, 2 and 11 do not
    for days_ago, want in ((3, 1), (10, 1), (2, 0), (11, 0)):
        assert_some(measure([said(1, GOAT)], [call(days_ago, GOAT)]),
                    repeats_across_days=want)


# ---------- quality ----------

def two_words(end, conf):
    return [her(1, [("hello", 0, 1000), ("there", 29000, end)], conf=conf)]


def test_thirty_seconds_of_clear_speech_is_a_good_call():
    assert_all(measure(two_words(30000, 0.8)), quality_ok=True, asr_mean_confidence=0.8,
            user_speech_seconds=30.0, word_count=2, words_per_minute=4.0, pause_count=1,
            long_pause_count=1, pause_ratio=28.0 / 30.0, fillers_per_100w=0.0,
            vague_words_per_100w=0.0, mean_utterance_words=2.0, mood_words_per_100w=0.0,
            talk_share=1.0, short_answer_ratio=1.0)


def test_too_little_speech_or_unclear_speech_is_not():
    assert measure(two_words(29999, 0.8))["quality_ok"] is False
    assert measure(two_words(30000, 0.79))["quality_ok"] is False


def test_confidence_is_the_mean_over_her_words():
    turns = two_words(30000, 1.0) + [her(2, [("yes", 40000, 40500)], conf=0.5)]
    assert_some(measure(turns), asr_mean_confidence=2.5 / 3, quality_ok=True)


def test_a_turn_of_hers_without_word_times_spoils_the_call():
    lost = dict(said(2, "and then we went home"), words=None, reply_delay_ms=700)
    got = measure(two_words(30000, 0.9) + [lost])
    assert_some(got, quality_ok=False, word_count=2, user_speech_seconds=30.0,
              reply_delay_ms_median=700, mean_utterance_words=2.0, short_answer_ratio=1.0)


# ---------- the contract ----------

def test_every_value_fits_its_column():
    columns = contract.TABLES["call_speech_metrics"]
    kinds = {"text": str, "bool": bool, "int4": int, "float4": float}
    turns = [said(n, f"um the thing was sad {n}", delay=600) for n in range(1, 4)]
    for got in (measure(turns), measure([])):
        for name, value in got.items():
            assert value is None or type(value) is kinds[columns[name]], name
