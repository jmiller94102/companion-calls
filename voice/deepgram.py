"""Every Deepgram lever in one place: today's values are the defaults (staged plan,
"Listening settings check", tasks 1, 3, 4 and 5).

Deepgram is called two ways and both read their values from here:

  live   the WebSocket during a call: voice/providers.py _deepgram_stt builds
         pipeline.Deepgram (a Pipecat DeepgramSTTService) from live_settings() and
         live_init(); filler_words rides on the connection itself (per connection, read
         at call start, overridable per call by the caller).
  batch  one WAV's bytes to the REST API: voice/stt.py transcribe_bytes sends
         batch_params().

Service and version: Deepgram Nova-3 (model "nova-3") over the live WebSocket
(wss://api.deepgram.com/v1/listen) and the batch REST endpoint
https://api.deepgram.com/v1/listen, through Pipecat 1.18.0 and deepgram-sdk 7.23.0.

Levers table (setting -> Deepgram parameter; default = today's value at main 4f39b93):

  Setting                      Deepgram parameter  Default  Used by    Notes
  DEEPGRAM_MODEL               model               nova-3   live+batch
  STT_LANGUAGE                 language            multi    live       Korean + English code-switching
                                                                       (JM 2026-12-18)
  STT_LANGUAGE_HINT            language_hint       en,ko    live       comma list; only with nova-3
                                                                       and language=multi
  DEEPGRAM_BATCH_LANGUAGE      language            en       batch      batch default is English
  DEEPGRAM_FILLER_WORDS        filler_words        true     live+batch live: on the connection
                                                                       (request_options additional
                                                                       query); batch: query param
  DEEPGRAM_PUNCTUATE           punctuate           true     live+batch live: unset leaves Pipecat's
                                                                       punctuate=True alone
  DEEPGRAM_KEYTERMS_COMMUNITY  keyterm             (unset)  live+batch voice/keyterms/<community>.txt,
                                                                       one term per line, repeated
                                                                       keyterm param (name boosting)
  DEEPGRAM_REDACT_USAGE        redact_usage        (off)    live+batch privacy: keyterms (and other
                                                                       usage fields) hidden in
                                                                       Deepgram's usage records
  DEEPGRAM_OPT_OUT             mip_opt_out         (off)    live+batch privacy: opt out of Deepgram's
                                                                       model improvement program
  DEEPGRAM_TIMEOUT_S           (httpx timeout)     30       batch      not sent to Deepgram

Fixed, not levers:
  URL  https://api.deepgram.com/v1/listen: a setting must not send the key elsewhere.
  sample_rate 16000, encoding linear16, channels 1, multichannel false: the call audio's own
  format (pipeline.SAMPLE_RATE); changing one without the audio would mis-hear every word.
  Pipecat 1.18.0 defaults sent on the live connection and left alone: interim_results=true,
  smart_format=false, diarize=false, dictation=false, numerals=false, detect_entities=false.
  Not sent today: endpointing, utterance_end_ms, keywords, redact, replace, search,
  profanity_filter, version, tag, callback, addons.

Unset (or blank) means today's value, so with no setting set the live and batch requests
are byte-for-byte today's (tests/voice/test_x_listening_settings.py pins both). A bad value
is refused with ValueError naming the setting only, never echoing what was written.
"""
import math
import os
import pathlib
import re

# The key's name lives in voice/stt.py and voice/providers.py (the files that read it), not
# here: this module only shapes requests and never touches the key.
URL = "https://api.deepgram.com/v1/listen"  # fixed: a setting must not send the key elsewhere

# Today's values: the defaults when the setting is unset.
DEEPGRAM_MODEL = "nova-3"
DEEPGRAM_BATCH_LANGUAGE = "en"      # batch default: English
DEEPGRAM_LIVE_LANGUAGE = "multi"    # live default: multilingual (Korean + English)
DEEPGRAM_LANGUAGE_HINT = ("en", "ko")
DEEPGRAM_FILLER_WORDS = "true"
DEEPGRAM_PUNCTUATE = "true"
DEEPGRAM_TIMEOUT_S = 30
DEEPGRAM_SAMPLE_RATE = 16000

# Deepgram Nova-3 keyterm prompting: at most 100 terms, each at most 50 characters.
KEYTERM_MAX = 100
KEYTERM_MAX_CHARS = 50
KEYTERM_DIR = pathlib.Path(__file__).resolve().parent / "keyterms"
KEYTERM_SUFFIX = ".txt"
COMMUNITY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

_TRUE = ("1", "true", "on")
_FALSE = ("0", "false", "off")


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


def flag_value(name, value):
    """A true/false value as "true" or "false"; a bad value names `name` only."""
    if isinstance(value, bool):
        return "true" if value else "false"
    raw = str(value).strip().lower()
    if raw in _TRUE:
        return "true"
    if raw in _FALSE:
        return "false"
    raise ValueError(f"{name} must be true or false")


def _flag(name, default):
    """A true/false Deepgram value from a setting, or `default` when unset or blank."""
    raw = os.environ.get(name, "").strip()
    return default if not raw else flag_value(name, raw)


def filler_words():
    """filler_words on the connection (live) and in the batch request: DEEPGRAM_FILLER_WORDS,
    default "true" (today). Deepgram drops "um" and "uh" unless this is on."""
    return _flag("DEEPGRAM_FILLER_WORDS", DEEPGRAM_FILLER_WORDS)


def timeout_seconds():
    """The batch request's timeout in seconds: DEEPGRAM_TIMEOUT_S, default 30."""
    raw = os.environ.get("DEEPGRAM_TIMEOUT_S", "").strip()
    if not raw:
        return DEEPGRAM_TIMEOUT_S
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("DEEPGRAM_TIMEOUT_S must be a number of seconds") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError("DEEPGRAM_TIMEOUT_S must be a positive number of seconds")
    return value


def redact_usage():
    """DEEPGRAM_REDACT_USAGE on: "true" asks Deepgram to store keyterms and other usage
    fields as [REDACTED] in its usage records. Unset or false = today (not sent)."""
    return _flag("DEEPGRAM_REDACT_USAGE", "false") == "true"


def opt_out():
    """DEEPGRAM_OPT_OUT on: "true" sends mip_opt_out=true, Deepgram's model improvement
    program opt-out. Unset or false = today (not sent)."""
    return _flag("DEEPGRAM_OPT_OUT", "false") == "true"


def keyterms_community():
    """The community whose keyterms file is used (DEEPGRAM_KEYTERMS_COMMUNITY), or "" when
    unset (today: no keyterms). The name picks voice/keyterms/<name>.txt; anything but
    letters, digits, - and _ is refused, so a setting can never point outside that folder."""
    name = _setting("DEEPGRAM_KEYTERMS_COMMUNITY", "")
    if not name:
        return ""
    if not COMMUNITY_RE.match(name.lower()):
        raise ValueError("DEEPGRAM_KEYTERMS_COMMUNITY must be a community name "
                         "(letters, digits, - and _)")
    return name.lower()


def keyterms_path(community):
    """The keyterms file of one community: voice/keyterms/<community>.txt."""
    return KEYTERM_DIR / f"{community}{KEYTERM_SUFFIX}"


def load_keyterms(path):
    """The terms in one keyterms file: one term per line; blank lines and lines starting
    with # are ignored. A file over Deepgram Nova-3's limits (100 terms, 50 characters a
    term) is refused naming the file and line, never the term."""
    path = pathlib.Path(path)
    terms, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        term = line.strip()
        if not term or term.startswith("#"):
            continue
        if len(term) > KEYTERM_MAX_CHARS:
            raise ValueError(f"{path.name} line {number}: a keyterm is at most "
                             f"{KEYTERM_MAX_CHARS} characters")
        if term.casefold() in seen:
            continue
        seen.add(term.casefold())
        terms.append(term)
    if len(terms) > KEYTERM_MAX:
        raise ValueError(f"{path.name}: {len(terms)} keyterms; Deepgram Nova-3 takes at most "
                         f"{KEYTERM_MAX}")
    return terms


def keyterms():
    """The keyterm list for DEEPGRAM_KEYTERMS_COMMUNITY's community, or [] when unset
    (today: no keyterm parameter)."""
    community = keyterms_community()
    if not community:
        return []
    path = keyterms_path(community)
    if not path.is_file():
        raise ValueError(f"DEEPGRAM_KEYTERMS_COMMUNITY: no keyterms file for community "
                         f"{community!r} (voice/keyterms/{community}{KEYTERM_SUFFIX})")
    terms = load_keyterms(path)
    if not terms:
        raise ValueError(f"DEEPGRAM_KEYTERMS_COMMUNITY: the keyterms file for community "
                         f"{community!r} has no terms")
    return terms


def batch_params():
    """The Deepgram REST /v1/listen query parameters (voice/stt.py). Unset settings give
    exactly today's four: model, language, filler_words, punctuate. keyterm, redact_usage
    and mip_opt_out are added only when their settings are on."""
    params = {"model": _setting("DEEPGRAM_MODEL", DEEPGRAM_MODEL),
              "language": _setting("DEEPGRAM_BATCH_LANGUAGE", DEEPGRAM_BATCH_LANGUAGE),
              "filler_words": filler_words(),
              "punctuate": _flag("DEEPGRAM_PUNCTUATE", DEEPGRAM_PUNCTUATE)}
    terms = keyterms()
    if terms:
        params["keyterm"] = terms
    if redact_usage():
        params["redact_usage"] = "true"
    if opt_out():
        params["mip_opt_out"] = "true"
    return params


def live_settings():
    """The Pipecat DeepgramSTTService.Settings values for the live WebSocket. Unset settings
    give exactly today's three: model nova-3, language multi, language_hint [en, ko].
    punctuate, keyterm and redact_usage are added only when their settings say so."""
    options = {"model": _setting("DEEPGRAM_MODEL", DEEPGRAM_MODEL)}
    language = _setting("STT_LANGUAGE", DEEPGRAM_LIVE_LANGUAGE)
    if language:
        options["language"] = language
    raw_hints = _setting("STT_LANGUAGE_HINT", ",".join(DEEPGRAM_LANGUAGE_HINT))
    hints = [h.strip() for h in raw_hints.split(",") if h.strip()]
    if hints:
        options["language_hint"] = hints
    punctuate = _flag("DEEPGRAM_PUNCTUATE", None)
    if punctuate is not None:
        options["punctuate"] = punctuate == "true"
    terms = keyterms()
    if terms:
        options["keyterm"] = terms
    if redact_usage():
        options["redact_usage"] = True
    return options


def live_init():
    """The extra keyword arguments for the live Deepgram service. filler_words always rides
    on the connection (today: "true"); mip_opt_out is passed only when DEEPGRAM_OPT_OUT is
    on."""
    init = {"filler_words": filler_words()}
    if opt_out():
        init["mip_opt_out"] = True
    return init
