"""The weekly family note and its job (milestone C7). Plain code: no model is called.

A note carries moments, never findings (docs/family-update.md). The draft is built from her own
non-private words and checked by its own guard (check_draft), which shares no code with the C4
preview. Unsure means withheld. Nothing here sends anything. Viewing writes nothing; only
run_week(write=True) stores a draft, or a skipped_hold row, in family_updates."""
import datetime as dt
import pathlib
import re
import sys
import unicodedata
import zoneinfo

from dashboard import actions
from db import contract
from db.contract import UpdateMode

BANNED_FILE = pathlib.Path(__file__).with_name("banned_words.txt")
SUBJECT = "Your week"
DAYS_LINE = re.compile(r"We spoke on (\d+) of (\d+) days this week\.")
TAGS = re.compile(r"((?:\s*\[m\d+\])+)")
TAG_ID = re.compile(r"\[(m\d+)\]")
ID_FORM = re.compile(r"m\d+")
LIST_KEYS = ("joys", "people", "talk_about")
KEYS = ("week_sentence", "joys", "story", "people", "talk_about", "gentle_note", "days_line")
QUIET_JOYS = 2
MAX_MOMENTS = 10
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
ODD_QUOTES = frozenset("«»‹›‚‛„‟′″＂`´“”‘’")
JOY = tuple("love lovely wonderful proud happy glad fun beautiful delicious enjoy laugh favorite "
            "favourite great good better best sunny called visit garden tea grow".split())
STORY = ("used to", "years ago", "once", "remember", "when i was", "that trip", "did i ever tell",
         "we drove")
FILLER = re.compile(r"\b(?:um+|uh+|er+m?|hmm+|what was i)\b", re.IGNORECASE)
NUDGE = re.compile(r"\bI miss\b|\bmissing\b", re.IGNORECASE)

STOP = frozenset("""a about after again all also am an and any are as at be because been before
being between both but by came can come could day days did do does don down each few for from get
go going got had has have having he her here hers him his how i if in into is it its just like
liked may me might more most much must my no nor not of off on only or other our out over really
said same say see shall she should since so some someone something spoke such take tell than that
the their them then there these they thing things this those thought to told too took under until
up us very want was we week weeks went were what when where which while who whom why with wo
would yes you your new old""".split())
FUNCTION = frozenset("""a an and as at be but by do for he her his i if in is it me my no of on or
she so the to us we you your""".split())
IRREGULAR = {"died": "die", "dying": "die", "dies": "die", "dead": "die", "death": "die",
             "paid": "pay", "sold": "sell", "lost": "lose", "stole": "steal", "stolen": "steal",
             "gave": "give", "given": "give", "drove": "drive", "driven": "drive",
             "children": "child", "men": "man", "women": "woman", "fell": "fall",
             "fallen": "fall", "slept": "sleep", "took": "take", "taken": "take"}
ENDINGS = ("ers", "er", "ing", "ed", "es", "ly", "s", "d")


# ---------- text helpers ----------

def plain(text):
    """Case, accents, curly marks, hidden characters and spacing taken out."""
    text = text.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'}))
    letters = unicodedata.normalize("NFKD", text)
    kept = "".join(c for c in letters
                   if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(kept.casefold().split())


def words_of(text):
    return re.findall(r"[^\W_]+", plain(text))


def banned_entries():
    exact, prefix = set(), set()
    for line in BANNED_FILE.read_text().splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            (prefix if line.endswith("*") else exact).add(line.rstrip("*"))
    return exact, prefix


def forms(word):
    """The word and what it might be without an ending."""
    found = {word}
    for end in ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 2:
            root = word[:-len(end)]
            found |= {root, root + "e"}
            if len(root) > 2 and root[-1] == root[-2]:
                found.add(root[:-1])
            if root.endswith("i"):
                found.add(root[:-1] + "y")
    return found


def banned_hits(text):
    """The banned words in a text: any case, any ending, beside any punctuation."""
    exact, prefix = banned_entries()
    hits = []
    for word in words_of(text):
        if any(word.startswith(p) for p in prefix) or (forms(word) | forms(IRREGULAR.get(word, word))) & exact:
            hits.append(word)
    return hits


def stem(word):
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
    """Roots of the words that could give something away. A capitalised word is a name unless it
    is a plain function word, so "Will" counts and "The" does not."""
    found = set()
    for token in WORD.findall(unicodedata.normalize("NFKC", text)):
        low = re.sub(r"(n't|'(s|re|ve|ll|d|m))$", "", plain(token))
        named = (token[0].isupper() and token != "I" and not token.startswith("I'")
                 and low not in FUNCTION)
        if low.isdigit() and len(low) < 3:  # a day count or a small number tells nothing
            continue
        if low and (low not in STOP or named):
            found.add(stem(low))
    return found


def same_root(a, b):
    return a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)))


def leaks(text, hidden):
    """Whether anything private or sensitive of hers is in the text: all of it, or any one
    telling word of it, in any case, order or ending. It cannot know a synonym."""
    said, told = plain(text), telling_words(text)
    for secret in hidden:
        whole = plain(secret).strip(" .,!?")
        if whole and re.search(rf"(?<!\w){re.escape(whole)}(?!\w)", said):
            return True
        if any(same_root(a, b) for a in told for b in telling_words(secret)):
            return True
    return False


def strip_tags(text):
    return re.sub(r"(?:\s*\[m\d+\])+", "", text).strip()


def quoted(text):
    """The spans in double quotes, or None when the quote marks cannot be paired."""
    if ODD_QUOTES & set(text):
        return None
    pieces = text.split('"')
    return pieces[1::2] if len(pieces) % 2 == 1 else None


# ---------- the guard ----------

def readable(sections):
    if not isinstance(sections, dict) or set(sections) - set(KEYS):
        return False
    for key, value in sections.items():
        if value is None:
            continue
        if key in LIST_KEYS:
            if not (isinstance(value, list) and all(isinstance(x, str) for x in value)):
                return False
        elif not isinstance(value, str):
            return False
    return True


def moment_problems(moments, lines):
    """Each moment is a real, shareable line of hers and its quote is word for word in it."""
    if not isinstance(moments, list):
        return ["moments"]
    bad, seen = [], set()
    for m in moments:
        try:
            ok = (ID_FORM.fullmatch(m["id"]) and m["id"] not in seen and m["quote"].strip()
                  and m["quote"] in lines.get((str(m["call_id"]), m["turn_no"]), ""))
        except (KeyError, TypeError, AttributeError):
            ok = False
        if ok:
            seen.add(m["id"])
        else:
            bad.append(str(m.get("id") if isinstance(m, dict) else m))
    return bad


def sentence_problems(text, by_id, names, hidden):
    """Every sentence ends in valid moment ids, its quotes are word for word in what those
    moments hold, and it holds nothing banned or private."""
    problems = []
    parts = TAGS.split(text)
    if parts[-1].strip():
        problems.append("a sentence with no moment id")
    for i in range(0, len(parts) - 1, 2):
        body, ids = parts[i], TAG_ID.findall(parts[i + 1])
        cited = [by_id.get(x) for x in ids]
        if not body.strip():
            problems.append("a moment id with no sentence")
        if not ids or None in cited:
            problems.append("an unknown moment id")
            continue
        spans = quoted(body)
        if spans is None:
            problems.append("quote marks that cannot be paired")
            continue
        said = " ".join(m["quote"] for m in cited)
        problems += ["a quote that is not hers" for s in spans if not s.strip() or s not in said]
        outside = re.sub(r'"[^"]*"', "Q", body)
        if re.search(r"[.!?]\s+\S", outside.strip()):
            problems.append("two sentences under one id")
        first = WORD.search(outside)
        problems += ["a name that is not hers" for w in WORD.finditer(outside)
                     if w.start() != first.start() and w.group()[0].isupper() and w.group() not in names
                     and w.group() != "Q"]
        problems += ["a name that is not hers" for m in cited if set(m.get("people") or []) - names]
    if re.search(r"[\[\]]", TAGS.sub("", text)):
        problems.append("a stray bracket")
    stripped = strip_tags(text)
    if banned_hits(stripped):
        problems.append("a banned word")
    if leaks(stripped, hidden):
        problems.append("something private")
    return problems


def check_draft(sections, moments, lines, hidden, names, days):
    """Why this draft may not go, or [] when it may. `sections` still carries its [m1] ids;
    `lines` maps (call id, turn no) to what she said; `days` is (answered, scheduled) or None."""
    if not readable(sections):
        return ["not shaped as a note"]
    problems = [f"moment {x} is not a real line of hers" for x in moment_problems(moments, lines)]
    if problems:
        return problems
    by_id = {m["id"]: m for m in moments}
    for key, value in sections.items():
        if value is None:
            continue
        if key == "days_line":
            found = DAYS_LINE.fullmatch(value)
            if not (found and days and (int(found[1]), int(found[2])) == tuple(days)):
                problems.append("the days line does not match her calls")
            continue
        for text in value if isinstance(value, list) else [value]:
            if not text.strip():
                problems.append("an empty sentence")
            problems += sentence_problems(text, by_id, names, hidden)
    return problems


# ---------- reading the week ----------

def resident_rows(conn, sources, resident_id=None):
    return conn.execute(
        "select r.id, r.timezone, r.data_source from residents r where r.data_source = any(%s) "
        "and (%s::uuid is null or r.id = %s::uuid) order by r.first_name, r.id",
        [sources, resident_id, resident_id]).fetchall()


def consented(conn, rid):
    return conn.execute(
        "select 1 from consents where resident_id = %s and kind = %s and consented "
        "and withdrawn_at is null and share_with in (%s, %s)",
        [rid, contract.ConsentKind.FAMILY_UPDATE, contract.ShareWith.FAMILY,
         contract.ShareWith.CLINICIAN_AND_FAMILY]).fetchone() is not None


def has_recipient(conn, rid):
    return conn.execute("select 1 from family_recipients where resident_id = %s and active",
                        [rid]).fetchone() is not None


def calls_of(conn, row, sources, week_of, now):
    """Her calls that fell in the week (her own dates), none of them still to come."""
    last = week_of + dt.timedelta(days=6)
    zone = zoneinfo.ZoneInfo(row["timezone"] or "UTC")
    found = []
    for c in conn.execute(
            "select id, scheduled_at, status from calls where resident_id = %s "
            "and data_source = any(%s) and scheduled_at <= %s", [row["id"], sources, now]):
        day = c["scheduled_at"].astimezone(zone).date()
        if week_of <= day <= last:
            found.append(dict(c, day=day))
    return found


def her_lines(conn, calls):
    """What she said, not in private, in the calls that were answered."""
    done = [c["id"] for c in calls if c["status"] == contract.CallStatus.COMPLETED]
    return {(str(t["call_id"]), t["turn_no"]): t["text"] for t in conn.execute(
        "select call_id, turn_no, text from turns where call_id = any(%s) and speaker = %s "
        "and not private and text is not null", [done, contract.Speaker.RESIDENT]).fetchall()}


def hidden_of(conn, rid, sources):
    """Everything private, sensitive, flagged or alerted of hers, whenever it was said."""
    found = [r["x"] for r in conn.execute(
        "select t.text as x from turns t join calls c on c.id = t.call_id "
        "where c.resident_id = %s and c.data_source = any(%s) and t.private", [rid, sources])]
    for table, columns in (("facts", ("text",)), ("episodes", ("text",)), ("stories", ("summary",)),
                           ("people", ("name", "relationship", "details", "status_notes"))):
        for column in columns:
            found += [r["x"] for r in conn.execute(
                f"select {column} as x from {table} where resident_id = %s "
                f"and data_source = any(%s) and share_level <> %s",
                [rid, sources, contract.ShareLevel.SHARE])]
    for a in conn.execute("select excerpt, companion_said from alerts where resident_id = %s "
                          "and data_source = any(%s)", [rid, sources]):
        found += [x.get("text") for x in (a["excerpt"] or []) if isinstance(x, dict)]
        found.append(a["companion_said"])
    for f in conn.execute("select excerpts, summary from clinician_flags where resident_id = %s "
                          "and data_source = any(%s)", [rid, sources]):
        found += [x.get("quote") for x in (f["excerpts"] or []) if isinstance(x, dict)]
        found.append(f["summary"])
    return [x for x in found if isinstance(x, str) and x.strip()]


def shared_names(conn, rid, sources):
    return {r["name"]: r["relationship"] or "friend" for r in conn.execute(
        "select name, relationship from people where resident_id = %s and data_source = any(%s) "
        "and share_level = %s and name is not null", [rid, sources, contract.ShareLevel.SHARE])}


# ---------- picking moments and drafting ----------

def kind_of(quote, people):
    low = plain(quote)
    if NUDGE.search(quote):
        return "nudge"
    if any(w in low for w in STORY):
        return "story"
    if any(w in words_of(quote) for w in JOY):
        return "joy"
    return "people" if people else "topic"


def pick_moments(lines, calls, hidden, names):
    """The best ten of her shareable lines, one of each wording, each with a moment id."""
    day = {str(c["id"]): c["day"] for c in calls}
    seen, found = set(), []
    for (call_id, turn_no), text in sorted(lines.items(), key=lambda kv: (day[kv[0][0]], *kv[0])):
        quote = " ".join(text.split())
        if (plain(quote) in seen or not 3 <= len(quote.split()) <= 30 or '"' in quote
                or quoted(quote) is None or FILLER.search(quote) or banned_hits(quote) or leaks(quote, hidden)):
            continue
        seen.add(plain(quote))
        people = sorted(n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", quote))
        kind = kind_of(quote, people)
        score = 2 * (kind in ("joy", "story")) + len(people) + 3 * (kind == "nudge")
        found.append((-score, str(day[call_id]), call_id, turn_no, quote, kind, people))
    found.sort()
    return [{"id": f"m{i}", "call_id": call_id, "turn_no": turn_no, "quote": quote, "kind": kind,
             "people": people, "nudge_ok": kind == "nudge"}
            for i, (_, _, call_id, turn_no, quote, kind, people) in enumerate(found[:MAX_MOMENTS], 1)]


def tag(*ids):
    return "".join(f"[{i}]" for i in ids)


def draft_sections(mode, moments, names, days):
    """The draft with its moment ids in. Quiet drops the verdict, story, people and nudge."""
    quiet = mode == UpdateMode.QUIET
    of = lambda *kinds: [m for m in moments if m["kind"] in kinds]  # noqa: E731
    joys = of("joy")[:QUIET_JOYS if quiet else 3]
    story = of("story")[:1]
    used = {m["id"] for m in joys + story}
    people, firsts = [], set()
    for m in of("people", "joy", "story"):
        if m["people"] and m["people"][0] not in firsts and m["id"] not in used and len(people) < 3:
            firsts.add(m["people"][0])
            people.append(m)
    used |= {m["id"] for m in people}
    talk = [m for m in of("people", "topic", "joy", "story") if m["id"] not in used][:2]
    sections = dict.fromkeys(KEYS)
    sections["joys"] = [f'One moment from her week: "{m["quote"]}" {tag(m["id"])}' for m in joys]
    sections["talk_about"] = [f'Something to ask her about: "{m["quote"]}" {tag(m["id"])}'
                              for m in talk]
    if not quiet:
        lead = (joys + story + people)[:3]
        if lead:
            sections["week_sentence"] = ("Here are a few moments from her week. "
                                         + tag(*(m["id"] for m in lead)))
        if story:
            sections["story"] = f'She looked back on this: "{story[0]["quote"]}" {tag(story[0]["id"])}'
        sections["people"] = [
            f'She talked about {m["people"][0]}, her {names[m["people"][0]]}: "{m["quote"]}" '
            f'{tag(m["id"])}' for m in people]
        if of("nudge"):
            sections["gentle_note"] = ("She spoke of missing someone, so a call or a photo could "
                                       "be a lovely surprise. " + tag(of("nudge")[0]["id"]))
    if days and days[1]:
        sections["days_line"] = f"We spoke on {days[0]} of {days[1]} days this week."
    return {k: v or None for k, v in sections.items()}


def pruned(draft, moments, lines, hidden, names, days):
    """The draft without any sentence the guard refuses on its own."""
    kept = {}
    for key, value in draft.items():
        alone = lambda x: not check_draft({key: x}, moments, lines, hidden, names, days)  # noqa: E731
        if isinstance(value, list):
            kept[key] = [x for x in value if alone([x])] or None
        else:
            kept[key] = value if value and alone(value) else None
    shown = [i for key in ("joys", "story", "people") for x in
             (kept[key] if isinstance(kept[key], list) else [kept[key]] if kept[key] else [])
             for i in TAG_ID.findall(x)]
    if kept.get("week_sentence"):  # it names only moments that are still quoted below it
        lead = list(dict.fromkeys(shown))[:3]
        kept["week_sentence"] = ("Here are a few moments from her week. " + tag(*lead)) if lead else None
    return kept


def cited(sections):
    return {i for v in sections.values() for x in (v if isinstance(v, list) else [v] if v else [])
            for i in TAG_ID.findall(x)}


def finished(sections):
    """The sections as they go out: ids stripped."""
    return {k: ([strip_tags(x) for x in v] if isinstance(v, list)
                else strip_tags(v) if v else None) for k, v in sections.items()}


def body_of(sections):
    parts = []
    for key in KEYS:
        value = sections.get(key)
        parts += [x for x in (value if isinstance(value, list) else [value]) if x]
    return "\n\n".join(parts)


def build_note(conn, row, week_of, now, sources):
    """One resident's note for one week: what happens, why, and the row it would store.
    The mode is the contract's rule; the days line comes from her call rows."""
    rid = row["id"]
    result = {"resident_id": rid, "week_of": week_of, "row": None}
    if not consented(conn, rid):
        return dict(result, outcome="no-consent")
    if not has_recipient(conn, rid):
        return dict(result, outcome="no-recipient")
    mode = contract.family_update_mode(conn, rid, now)
    result["mode"] = mode
    calls = calls_of(conn, row, sources, week_of, now)
    days = (len({c["day"] for c in calls if c["status"] == contract.CallStatus.COMPLETED}),
            len({c["day"] for c in calls}))
    base = {"resident_id": rid, "week_of": week_of, "mode": str(mode), "days_spoken": days[0],
            "data_source": row["data_source"]}
    if mode == UpdateMode.HOLD:
        return dict(result, outcome="held",
                    row=dict(base, status=contract.UpdateStatus.SKIPPED_HOLD))
    lines, hidden = her_lines(conn, calls), hidden_of(conn, rid, sources)
    names = shared_names(conn, rid, sources)
    moments = pick_moments(lines, calls, hidden, names)
    draft, how = draft_sections(mode, moments, names, days), contract.NoteCheck.PASS
    if not moment_problems(moments, lines):
        whole, draft = draft, pruned(draft, moments, lines, hidden, set(names), days)
        how = contract.NoteCheck.PASS if draft == whole else contract.NoteCheck.REDRAFTED
    if check_draft(draft, moments, lines, hidden, set(names), days):
        moments, how = [], contract.NoteCheck.TEMPLATE_FALLBACK
        draft = draft_sections(mode, moments, names, days)
        if check_draft(draft, moments, lines, hidden, set(names), days):
            return dict(result, outcome="withheld")
    elif not cited(draft):
        how = contract.NoteCheck.TEMPLATE_FALLBACK
    sections = finished(draft)
    body = body_of(sections)
    if not body:
        return dict(result, outcome="empty")
    if banned_hits(body) or leaks(body, hidden) or "[m" in body:
        return dict(result, outcome="withheld")
    used = [dict(m, call_id=m["call_id"]) for m in moments if m["id"] in cited(draft)]
    stored = dict(base, status=contract.UpdateStatus.DRAFT, subject=SUBJECT, body_md=body,
                  sections=sections, moment_refs=used, guardrail_result=how)
    return dict(result, outcome="drafted", row=stored)


def run_week(conn, week_of, now, sources=None, resident_id=None, write=False):
    """Every resident's note for the week. Stores a draft or a skipped hold only with write=True,
    and never over a note already there. Nothing is sent."""
    sources = sources or contract.readable_sources()
    results = []
    for row in resident_rows(conn, sources, resident_id):
        found = build_note(conn, row, week_of, now, sources)
        if write and found["row"]:
            if conn.execute("select 1 from family_updates where resident_id = %s and week_of = %s",
                            [row["id"], week_of]).fetchone():
                found = dict(found, outcome="exists", row=None)
            else:
                contract.insert(conn, "family_updates", found["row"])
        if write:
            mode = contract.family_update_mode(conn, row["id"], now)
            reason = actions.system_reason(conn, row["id"], mode, now)
            actions.write_system_status(conn, row["id"], mode, reason)
        results.append(found)
    return results


def main(argv):
    mode = contract.assert_data_mode()  # first: refuse to run on the wrong database
    now = dt.datetime.now(dt.UTC)
    week_of = (dt.date.fromisoformat(argv[0]) if argv and not argv[0].startswith("-")
               else now.date() - dt.timedelta(days=now.weekday()))
    write = "--write" in argv
    print(f"family note job: DATA_MODE={mode}, week of {week_of}, "
          f"{'writing' if write else 'dry run'}")
    with contract.connect() as conn:
        for r in run_week(conn, week_of, now, write=write):
            print(r["resident_id"], r["outcome"], r.get("mode", ""))


if __name__ == "__main__":
    main(sys.argv[1:])
