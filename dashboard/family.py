"""The weekly family update preview (milestone C4). Read only: nothing is sent or saved.

Plain code decides the mode and whether an email shows (docs/family-update.md). The mode is the
strictest of the stored status, the note's own mode and the contract's rule."""
import datetime as dt
import re
import unicodedata
import urllib.parse
import uuid

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

from dashboard import actions, family_note, queries
from db import contract
from db.contract import ReasonCode, SetBy, UpdateMode

# A family note carries moments, never findings: any form of any of these withholds the whole note
# (docs/family-update.md "What never goes in"). Unsure means withheld, so "fall" the season goes too.
FINDING_WORDS = re.compile(
    r"\b(scor(?:e[ds]?|ing)|flag(?:s|ged|ging)?|trend(?:s|ed|ing)?|\w*health\w*|memor(?:y|ies)|"
    r"forg[eo]t\w*|declin\w*|paus\w*|repeat\w*|repet\w*|confus\w*|\w*sleep\w*|slept|insomnia|"
    r"pain(?:s|ed|ful\w*|less\w*|killers?)?|alert\w*|scam(?:s|med|ming|mer\w*)?|diagnos\w*|"
    r"cognit\w*|dementia|alzheimer\w*|symptom\w*|risk\w*|worr\w*|fall(?:s|en|ing)?|fell|"
    r"trip(?:s|ped|ping)?|medic\w*|meds|pills?|doctors?|hospital\w*|ill|illness\w*|unwell|"
    r"cancer\w*|stroke\w*|sick\w*|hurt\w*|sore\w*|nurs(?:e[sd]?|ing)|prescri\w*|"
    r"(?:head|back|tooth|stomach|ear)?ach(?:e[ds]?|ing|y)|injur\w*|surger\w*|dizz\w*|"
    r"depress\w*|anxi\w*)\b", re.IGNORECASE)
# Words too common to show that a note repeats something private.
SMALL_WORDS = frozenset("""a about after again all also am an and any are as at be because been
before being between both but by ca came can come could day days did do does down each few for
from get go going got had has have having he her here hers him his how i if in into is it its
just like liked may me might more most much must my no nor not of off on only or other our out
over really said same say see shall she should since so some someone something spoke such take
tell than that the their them then there these they thing things this those thought to told too
took under until up us very want was we week weeks went were what when where which while who
whom why will with wo would yes you your new old""".split())
# A capitalised word is a name unless it is a plain function word, so "Will" counts and "The"
# does not; without this a person's first name that is also a verb would pass unnoticed.
FUNCTION = frozenset("""a an and as at be but by do for he her his i if in is it me my no of on or
she so the to us we you your""".split())
IRREGULAR = {"died": "die", "dying": "die", "dies": "die", "dead": "die", "death": "die",
             "lying": "lie", "lies": "lie", "lied": "lie",
             "fell": "fall", "fallen": "fall", "slept": "sleep", "took": "take", "taken": "take",
             "paid": "pay", "sold": "sell", "lost": "lose", "stole": "steal", "stolen": "steal",
             "gave": "give", "given": "give", "drove": "drive", "driven": "drive",
             "children": "child", "men": "man", "women": "woman"}
# Quote marks the quote check cannot pair up, so a note holding one is withheld.
ODD_QUOTES = frozenset("«»‹›‚‛„‟′″‵‶‷＂＇`´〃〝〞〟「」『』﹁﹂﹃﹄〈〉《》【】〔〕"
                       "❛❜❝❞❠❢❣⟪⟫")
HANDLED_QUOTES = frozenset("\"'“”‘’")
STRAIGHT = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
SINGLE_QUOTED = re.compile(r"(?<!\w)'(.*?)'(?!\w)")
# A plural possessive like "the Smiths' kettle"; a lone s' with no other quote is not a quote.
POSSESSIVE_S = re.compile(r"(?<=\ws)'(?=\s+\w)")
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
PLAIN_SUBJECT = "Your week"
# section, heading, test id, shown in a quiet week (no verdict, no gentle note)
PARTS = (("week_sentence", "The week in a sentence", "email-week-sentence", False),
         ("joys", "Moments of joy", "email-joys", True),
         ("story", "A story from the week", "email-story", False),
         ("people", "People mentioned", "email-people", False),
         ("talk_about", "Things to talk about", "email-talk", True),
         ("gentle_note", "A gentle note", "email-gentle", False),
         ("days_line", None, "email-days", True))
QUIET_MOMENTS = 2


def strictest(*modes):
    order = list(UpdateMode)  # normal, quiet, hold
    return max((UpdateMode(m) for m in modes if m), key=order.index)


def as_list(value):
    return [x for x in (value if isinstance(value, list) else [value]) if x]


def odd_quote(text):
    """Whether the text holds a quote mark the check does not pair up, ornament marks included."""
    return any(c not in HANDLED_QUOTES
               and (c in ODD_QUOTES or unicodedata.category(c) in ("Pi", "Pf")) for c in text)


def quotes_are_hers(text, lines):
    """Every quoted span, single or double, is word for word in something she said."""
    if odd_quote(text):
        return False
    # an apostrophe inside a word is set aside as a curly one, so only quote marks are left
    marked = re.sub(r"(?<=\w)'(?=\w)", "’", text.translate(STRAIGHT))
    pieces = marked.split('"')
    if len(pieces) % 2 == 0:  # a quote mark left open
        return False
    # every mark left after pairing is a quote left open or nested oddly, except a lone
    # plural possessive like "the Smiths' kettle"
    single = SINGLE_QUOTED.findall(marked)
    if "'" in POSSESSIVE_S.sub("", SINGLE_QUOTED.sub("", marked)):
        return False
    said = [line.translate(STRAIGHT) for line in lines]
    for span in [*pieces[1::2], *single]:
        quote = span.replace("’", "'").strip().rstrip(".,")
        whole = rf"(?<![\w'-]){re.escape(quote)}(?![\w'-]|[.,]\d)"
        if not quote or not any(re.search(whole, line) for line in said):
            return False
    return True


def plain(text):
    """The text with case, accents, curly apostrophes and spacing taken out of the comparison."""
    letters = unicodedata.normalize("NFKD", text.translate(STRAIGHT))
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).casefold().split())


def stem(word):
    """A rough root, the same for "move", "moves", "moved" and "moving"."""
    word = IRREGULAR.get(word, word)
    if len(word) > 4 and word.endswith(("ies", "ied")):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 3 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiou":
        word = word[:-1]
    return word


def telling_words(text):
    """The roots of the words that could give something away. A capitalised word is a name
    unless it is a plain function word, so "Will" counts and "The" does not."""
    found = set()
    for token in WORD.findall(unicodedata.normalize("NFKC", text)):
        low = re.sub(r"(n't|'(s|re|ve|ll|d|m))$", "", plain(token))
        named = (token[0].isupper() and token != "I" and not token.startswith("I'")
                 and low not in FUNCTION)
        if low.isdigit() and len(low) < 3:  # a day count or a small number tells nothing
            continue
        if low and (low not in SMALL_WORDS or named):
            found.add(stem(low))
    return found


def same_root(a, b):
    return a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)))


def holds_hidden(text, hidden):
    """Whether any of something private or sensitive of hers is in the text: the whole of it, or
    any one telling word of it, in any case, order or ending. It cannot know a synonym."""
    said, told = plain(text), telling_words(text)
    for secret in hidden:
        whole = plain(secret).strip(" .,!?")
        if whole and re.search(rf"(?<!\w){re.escape(whole)}(?!\w)", said):
            return True
        if any(same_root(a, b) for a in told for b in telling_words(secret)):
            return True
    return False


def readable(sections):
    """Whether every part of a note is words or a list of words."""
    return isinstance(sections, dict) and all(
        value is None or isinstance(value, str)
        or (isinstance(value, list) and all(isinstance(x, str) for x in value))
        for value in sections.values())


def passes(note, lines, hidden):
    """The whole stored note is checked, whatever the mode leaves out."""
    if not readable(note["sections"]):
        return False
    week = (note["week_of"], note["week_of"] + dt.timedelta(days=6))
    own = [line["text"] for line in lines if week[0] <= line["day"] <= week[1]]
    texts = [x for value in [note["subject"], *note["sections"].values()] for x in as_list(value)]
    return all(not FINDING_WORDS.search(x) and not family_note.banned_hits(x)
               and quotes_are_hers(x, own) and not holds_hidden(x, hidden) for x in texts)


def shaped(mode, note):
    """The email as this mode allows it."""
    quiet = mode == UpdateMode.QUIET
    parts = []
    for key, heading, testid, in_quiet in PARTS:
        value = note["sections"].get(key)
        said = as_list(value)
        if quiet:
            said = said[:QUIET_MOMENTS] if key == "joys" else said if in_quiet else []
        if said:
            parts.append({"heading": heading, "testid": testid, "said": said,
                          "bullets": isinstance(value, list)})
    subject = PLAIN_SUBJECT if quiet else note["subject"] or PLAIN_SUBJECT
    return {"subject": subject, "parts": parts}


def preview(mode, note, consented, recipients, lines, hidden):
    """Why no email shows, or the email."""
    why = email = None
    if mode == UpdateMode.HOLD:
        why = "held"
    elif not consented:
        why = "no-consent"
    elif not note:
        why = "no-note"
    elif not note["sections"]:
        why = "not-written"
    elif not recipients:
        why = "no-recipient"
    elif not passes(note, lines, hidden):
        why = "withheld"
    else:
        email = dict(shaped(mode, note), to=recipients)
    return {"mode": mode, "held": mode == UpdateMode.HOLD, "note": note, "why": why,
            "email": email}


def hold_reason(status):
    """Why a hold holds, as the contract's ReasonCode and words, or None (J3 staff page).
    Only the two reasons the contract names: staff set the hold, or an urgent alert raised in the
    last 7 days holds her. Other stored holds show the held notice alone."""
    if not status:
        return None
    if status["set_by"] == SetBy.STAFF and status["mode"] == UpdateMode.HOLD:
        return {"code": str(ReasonCode.STAFF), "text": "Held by staff."}
    if status["urgent_alert"]:
        return {"code": str(ReasonCode.URGENT_ALERT),
                "text": "Held: an urgent alert was raised in the last 7 days."}
    return None


def contact_time(text):
    """A datetime-local value read as UTC; None if it is blank or not a datetime."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return when.astimezone(dt.UTC)


def previews(conn, sources):
    """One entry per resident."""
    notes = {n["resident_id"]: n for n in queries.family_notes(conn, sources)}
    consented = {c["resident_id"] for c in queries.family_consents(conn, sources)}
    names = {n["resident_id"]: n["name"] for n in queries.family_names(conn, sources)}
    recipients = queries.family_recipients(conn, sources)
    lines, hidden = queries.family_lines(conn, sources), queries.family_hidden(conn, sources)
    holds = {h["resident_id"]: h for h in queries.family_holds(conn, sources)}
    found = []
    for r in queries.residents(conn, sources):
        who, note = r["id"], notes.get(r["id"])
        mode = strictest(r["family_mode"], note and note["mode"],
                         contract.family_update_mode(conn, who))
        shown = preview(mode, note, who in consented,
                        [p["name"] for p in recipients if p["resident_id"] == who],
                        [x for x in lines if x["resident_id"] == who],
                        [h["text"] for h in hidden if h["resident_id"] == who])
        reason = hold_reason(holds.get(who)) if mode == UpdateMode.HOLD else None
        found.append(dict(shown, resident=r, family_name=names[who], reason=reason,
                          refused=False))
    return found


def add_routes(app, page, url, sources):
    @app.get("/family")
    def family(request: Request):
        refused = request.query_params.get("lift-refused")
        with contract.connect(url) as conn:
            rows = previews(conn, sources())
        for row in rows:
            row["refused"] = refused is not None and refused == str(row["resident"]["id"])
        return page(request, "Family update preview", "family.html", rows=rows)

    @app.post("/family/{resident_id}/lift-hold")
    async def lift_hold(request: Request, resident_id: uuid.UUID):
        origin = request.headers.get("origin")  # a form on someone else's page sends theirs
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403)
        body = (await request.body()).decode("utf-8", "replace")
        sent = urllib.parse.parse_qs(body, keep_blank_values=True).get(
            "family_contacted_at", [""])[0]
        with contract.connect(url) as conn:
            known = {h["resident_id"]: h for h in queries.family_holds(conn, sources())}
            if resident_id not in known:
                raise HTTPException(404)
            contacted = contact_time(sent) or known[resident_id]["family_contacted_at"]
            if contacted is None:
                return RedirectResponse(f"/family?lift-refused={resident_id}", status_code=303)
            actions.lift_hold(conn, sources(), resident_id, contacted)
        return RedirectResponse("/family", status_code=303)
