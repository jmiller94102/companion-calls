"""The C4 promise sweep: break one promise at a time in a temporary copy and run the check.

Every case must go red. dashboard/ here is never touched. The data-mode guard runs first; the
copy carries no .env (the data-mode settings come from this process's environment). Run by hand,
.venv/bin first on PATH, with no other tests running (cases share this folder's fake database):
    python tests/dash/mutants/C4_sweep.py [name part ...]"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from db import contract  # noqa: E402

CHECK = "tests/dash/test_c4_family.py"
Q, F, A = "dashboard/queries.py", "dashboard/family.py", "dashboard/app.py"
T, B = "dashboard/templates/family.html", "dashboard/templates/page.html"


def blank(expression):
    return (f"blank {expression}", [(T, "{{ " + expression + " }}", "")])


def cut(name, file, text, new=""):
    return (name, [(file, text, new)])


def anysource(function):
    """This one query stops filtering on the source."""
    return (f"any source: {function}", [(Q, f"def {function}(conn, sources):",
        f"def {function}(conn, sources):\n    sources = ['fake', 'sim', 'live']")])


CASES = [
    # every value and word shown
    *[blank(x) for x in [
        "sim(r)", "r.first_name", "r.last_name or ''", "row.mode", "row.note.week_of",
        "row.note.status.replace('_', ' ')", "row.email.to | join(', ')", "row.email.subject",
        "part.heading", "said", "row.family_name"]],
    cut("blank single part words", T, "<p>{{ said }}</p>", "<p></p>"),
    cut("blank list words", T, "<li>{{ said }}</li>", "<li></li>"),
    *[cut(f"reason text {why}", T, f'data-testid="{why}">', f'data-testid="{why}">Note: ')
      for why in ["held", "no-consent", "no-note", "not-written", "no-recipient", "withheld"]],
    cut("notice gone", T, "Nothing is sent from this page."),
    cut("sign-off gone", T, "They share moments, not medical information."),
    cut("empty message gone", T, "No residents yet."),
    cut("hold tag not red", T, "{% if row.held %} warn{% endif %}"),
    cut("words run as HTML", T, "<p>{{ said }}</p>", "<p>{{ said | safe }}</p>"),
    cut("list runs as HTML", T, "<li>{{ said }}</li>", "<li>{{ said | safe }}</li>"),
    cut("hidden email kept in the page", T, "{% if row.email %}",
        "{% if row.note and row.note.sections and not row.email %}<div hidden>{{ row.note.sections }}</div>{% endif %}\n  {% if row.email %}"),
    # the mode
    cut("hold shows the email", F, "if mode == UpdateMode.HOLD:", "if False:"),
    cut("stored status ignored", F, 'strictest(r["family_mode"], ', "strictest("),
    cut("note mode ignored", F, 'note and note["mode"],\n', "\n"),
    cut("contract rule ignored", F, ",\n                         contract.family_update_mode(conn, who))", ")"),
    cut("another resident's rule", F, "contract.family_update_mode(conn, who)",
        "contract.family_update_mode(conn, 'fa4e0000-0000-0000-0000-00000000a002')"),
    cut("most lenient mode wins", F, "return max((", "return min(("),
    cut("quiet keeps the verdict", F, '"email-week-sentence", False)', '"email-week-sentence", True)'),
    cut("quiet keeps the story", F, '"email-story", False)', '"email-story", True)'),
    cut("quiet keeps the people", F, '"email-people", False)', '"email-people", True)'),
    cut("quiet keeps the gentle note", F, '"email-gentle", False)', '"email-gentle", True)'),
    cut("quiet keeps every joy", F, "QUIET_MOMENTS = 2", "QUIET_MOMENTS = 9"),
    cut("quiet keeps one joy", F, "QUIET_MOMENTS = 2", "QUIET_MOMENTS = 1"),
    cut("quiet drops the talk openers", F, '"email-talk", True)', '"email-talk", False)'),
    cut("quiet keeps the subject", F, 'PLAIN_SUBJECT if quiet else note', 'note'),
    cut("quiet shaping off", F, "quiet = mode == UpdateMode.QUIET", "quiet = False"),
    # consent, recipients, note
    cut("consent ignored", F, "elif not consented:", "elif False:"),
    cut("no consent kind filter", Q, "c.kind = '{ConsentKind.FAMILY_UPDATE}' ", "true "),
    cut("refusal counts", Q, '"and c.consented and c.withdrawn_at', '"and c.withdrawn_at'),
    cut("withdrawn counts", Q, "and c.withdrawn_at is null \"\n        f\"and c.share_with in ('{ShareWith.FAMILY}'",
        "\"\n        f\"and c.share_with in ('{ShareWith.FAMILY}'"),
    cut("clinician sharing counts", Q, "('{ShareWith.FAMILY}', '{ShareWith.CLINICIAN_AND_FAMILY}')",
        "('{ShareWith.FAMILY}', '{ShareWith.CLINICIAN_AND_FAMILY}', '{ShareWith.CLINICIAN}')"),
    cut("family+clinician refused", Q, ", '{ShareWith.CLINICIAN_AND_FAMILY}')\",\n        [sources]",
        ")\",\n        [sources]"),
    cut("no recipient check", F, "elif not recipients:", "elif False:"),
    cut("removed recipients written to", Q, "and f.active order by", "order by"),
    cut("everyone's recipients", F, ' for p in recipients if p["resident_id"] == who]',
        " for p in recipients]"),
    cut("recipients unordered", Q, "order by f.name, f.id", "order by f.name desc, f.id"),
    cut("oldest note", Q, "order by resident_id, week_of desc\", [sources]).fetchall()\n\n\ndef family_consents",
        "order by resident_id, week_of\", [sources]).fetchall()\n\n\ndef family_consents"),
    cut("another resident's note", F, 'notes.get(r["id"])', "next(iter(notes.values()), None)"),
    cut("another family name", F, "family_name=names[who]", "family_name=sorted(names.values())[0]"),
    cut("family name ignored", Q, "nullif(p.family_name, ''), ", ""),
    cut("preferred name ignored", Q, "nullif(r.preferred_name, ''), ", ""),
    cut("empty parts padded", F, "if x]\n\n\ndef odd_quote", "if x is not None]\n\n\ndef odd_quote"),
    # what may never reach a family
    cut("no safety check", F, "elif not passes(note, lines, hidden):", "elif False:"),
    cut("no finding words", F, "not FINDING_WORDS.search(x) and ", ""),
    cut("banned list unchecked", F, "not family_note.banned_hits(x)", "True"),
    *[cut(f"finding word dropped: {w}", F, pattern)
      for w, pattern in [("score", "scor(?:e[ds]?|ing)|"), ("flag", "flag(?:s|ged|ging)?|"),
                         ("trend", "trend(?:s|ed|ing)?|"), ("health", r"\w*health\w*|"),
                         ("memory", "memor(?:y|ies)|"), ("forgot", r"forg[eo]t\w*|"),
                         ("decline", r"declin\w*|"), ("pause", r"paus\w*|"),
                         ("repeat", r"repeat\w*|repet\w*|"), ("confusion", r"confus\w*|"),
                         ("sleep", r"\w*sleep\w*|"), ("slept", "slept|"),
                         ("pain", r"pain(?:s|ed|ful\w*|less\w*|killers?)?|"),
                         ("alert", r"alert\w*|"), ("scam", r"scam(?:s|med|ming|mer\w*)?|"),
                         ("diagnos", r"diagnos\w*|"), ("cognit", r"cognit\w*|"),
                         ("dementia", "dementia|"), ("symptom", r"symptom\w*|"),
                         ("risk", r"risk\w*|"), ("worried", r"worr\w*|"),
                         ("fall", r"fall(?:s|en|ing)?|fell|"), ("trip", r"trip(?:s|ped|ping)?|"),
                         ("medication", r"medic\w*|"), ("doctor", "doctors?|"),
                         ("hospital", r"hospital\w*|"), ("ill", r"ill|illness\w*|unwell|"),
                         ("cancer", r"cancer\w*|stroke\w*|"), ("sick", r"sick\w*|"),
                         ("hurt", r"hurt\w*|"), ("sore", r"sore\w*|"),
                         ("nurse", r"nurs(?:e[sd]?|ing)|"), ("prescription", r"prescri\w*|"),
                         ("ache", r"(?:head|back|tooth|stomach|ear)?ach(?:e[ds]?|ing|y)|"),
                         ("injury", r"injur\w*|"), ("surgery", r"surger\w*|"),
                         ("dizzy", r"dizz\w*|"), ("depressed", r"depress\w*|"),
                         ("anxious", r"anxi\w*")]],
    cut("finding words case sensitive", F, ", re.IGNORECASE)", ")"),
    cut("subject unchecked", F, 'for value in [note["subject"], *note', "for value in [*note"),
    cut("sections unchecked", F, ', *note["sections"].values()] for', "] for"),
    cut("only shown parts checked", F, '*note["sections"].values()]',
        '*[note["sections"].get("days_line")]]'),
    cut("quotes unchecked", F, "and quotes_are_hers(x, own)", ""),
    cut("odd quotes ignored", F, "if odd_quote(text):", "if False:"),
    cut("handled quotes widened", F, "HANDLED_QUOTES = frozenset(\"\\\"'“”‘’\")",
        "HANDLED_QUOTES = frozenset(\"\\\"'“”‘’「」\")"),
    cut("odd quote marks not refused", F, "c in ODD_QUOTES or ", ""),
    cut("open double quote allowed", F, "if len(pieces) % 2 == 0:  # a quote mark left open",
        "if False:"),
    cut("leftover single quote allowed", F,
        "if \"'\" in POSSESSIVE_S.sub(\"\", SINGLE_QUOTED.sub(\"\", marked)):", "if False:"),
    cut("plural possessive refused", F, 'POSSESSIVE_S = re.compile(r"(?<=\\ws)\'(?=\\s+\\w)")',
        'POSSESSIVE_S = re.compile(r"(?<=\\ws)\'")'),
    cut("single quotes unchecked", F, "for span in [*pieces[1::2], *single]:",
        "for span in [*pieces[1::2]]:"),
    cut("first quote only", F, "for span in [*pieces[1::2], *single]:",
        "for span in [*pieces[1:2], *single]:"),
    cut("curly quotes unseen", F, "text.translate(STRAIGHT))", "text)"),
    cut("comma not allowed inside", F, 'strip().rstrip(".,")', 'strip().rstrip(".")'),
    ("quote ignores case", [
        (F, "quote = span.replace(\"’\", \"'\").strip().rstrip(\".,\")",
         "quote = span.replace(\"’\", \"'\").strip().rstrip(\".,\").lower()"),
        (F, "re.search(whole, line) for line in said", "re.search(whole, line.lower()) for line in said")]),
    cut("word boundary around quote dropped", F,
        r"(?<![\w'-]){re.escape(quote)}(?![\w'-]|[.,]\d)", r"{re.escape(quote)}"),
    cut("any week's words", F, 'if week[0] <= line["day"] <= week[1]]', "]"),
    cut("week one day long at the end", F, "dt.timedelta(days=6)", "dt.timedelta(days=7)"),
    cut("week short", F, "dt.timedelta(days=6)", "dt.timedelta(days=5)"),
    cut("UTC day", Q, "(c.scheduled_at at time zone r.timezone)::date as day",
        "(c.scheduled_at at time zone 'UTC')::date as day"),
    cut("another's words count", F, '[x for x in lines if x["resident_id"] == who],', "lines,"),
    cut("companion words count", Q, "and t.speaker = %s and not t.private\",\n        [sources, Speaker.RESIDENT]",
        "and %s::text is not null and not t.private\",\n        [sources, Speaker.RESIDENT]"),
    cut("private words quotable", Q, "t.speaker = %s and not t.private", "t.speaker = %s"),
    cut("hidden unchecked", F, "and not holds_hidden(x, hidden) for", "for"),
    cut("another's secrets count", F, 'for h in hidden if h["resident_id"] == who]', "for h in hidden]"),
    cut("hidden case sensitive", F, ").casefold().split())", ").split())"),
    cut("hidden inside words", F, 'rf"(?<!\\w){re.escape(whole)}(?!\\w)"', "re.escape(whole)"),
    cut("names not counted", F, "or named)", "or False)"),
    cut("irregular lie dropped", F, '"lying": "lie", "lies": "lie", "lied": "lie",', ""),
    *[cut(f"hidden dropped: {t}.{c}", Q, f'("{t}", "{c}")', '("facts", "text")')
      for t, c in [("episodes", "text"), ("stories", "summary"), ("people", "name"),
                   ("people", "relationship"), ("people", "details"), ("people", "status_notes")]],
    cut("hidden dropped: facts", Q, 'for table, column in (("facts", "text"), ', "for table, column in ("),
    cut("hidden dropped: private turns", Q, "and t.private\" + memory", "and t.private and false\" + memory"),
    cut("alerts dropped", Q, 'and t.private" + memory + alerts + flags',
        'and t.private" + memory + flags'),
    cut("alert excerpt dropped", Q,
        '"where a.data_source = any(%(sources)s) and a.resident_id is not null "',
        '"where false and a.data_source = any(%(sources)s) and a.resident_id is not null "'),
    cut("alert companion words dropped", Q, '"and a.companion_said is not null"', '"and false"'),
    cut("flags dropped", Q, 'and t.private" + memory + alerts + flags',
        'and t.private" + memory + alerts'),
    cut("flag excerpt dropped", Q,
        '"where f.data_source = any(%(sources)s) and e->>\'quote\' is not null "',
        '"where false and f.data_source = any(%(sources)s) and e->>\'quote\' is not null "'),
    cut("flag summary dropped", Q, '"where f.data_source = any(%(sources)s) and f.summary is not null"',
        '"where false"'),
    cut("sensitive allowed", Q, "share_level <> '{ShareLevel.SHARE}' ", "share_level = '{ShareLevel.PRIVATE}' "),
    cut("private allowed", Q, "share_level <> '{ShareLevel.SHARE}' ", "share_level = '{ShareLevel.SENSITIVE}' "),
    cut("shareable treated as secret", Q, "share_level <> '{ShareLevel.SHARE}' ", "true "),
    # sources, writes, the page itself
    *[anysource(f) for f in ["family_notes", "family_consents", "family_recipients", "family_names",
                             "family_lines", "family_hidden"]],
    cut("any source: residents", F, "for r in queries.residents(conn, sources):",
        "for r in queries.residents(conn, ['fake', 'sim', 'live']):"),
    cut("viewing writes", F, "            rows = previews(conn, sources())\n",
        "            rows = previews(conn, sources())\n"
        "            conn.execute('update family_update_status set updated_at = now()')\n"),
    cut("home link gone", B, '<a href="/family">Family update preview</a>'),
    cut("error detail shown", A, "return refused(request, 500, FAILED)",
        "return refused(request, 500, (FAILED[0], str(error)))"),
]


def make_copy(dst):
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in [f for f in listed.split("\0") if f]:
        if (ROOT / name).is_file():
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dst / name)


def run(dst, env):
    r = subprocess.run(["pytest", CHECK, "-q", "-x", "-r", "fE", "--tb=short", "-p",
                        "no:cacheprovider"], cwd=dst, env=env,
                       capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout.strip().splitlines()


def main(picks):
    contract.assert_data_mode()  # first: refuse to run on the wrong database
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(PATH=f"{ROOT}/.venv/bin:{env['PATH']}", SEED="1234", PYTHONHASHSEED="0")
    cases = [c for c in CASES if not picks or any(p in c[0] for p in picks)]
    survivors = []
    with tempfile.TemporaryDirectory(prefix="c4-sweep-") as tmp:
        dst = pathlib.Path(tmp)
        make_copy(dst)
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                    ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm",
                     "copy"]):
            subprocess.run(cmd, cwd=dst, env=env, check=True)
        # every edit must find its text, before any run is spent
        for name, edits in cases:
            for f, old, _ in edits:
                assert old in (dst / f).read_text(), (name, f, old)
        code, out = run(dst, env)
        print(f"unbroken: {out[-1]}", flush=True)
        if code != 0:
            print("\n".join(out[-80:]))
            return 1
        for name, edits in cases:
            originals = {f: (dst / f).read_text() for f, _, _ in edits}
            try:
                for f, old, new in edits:
                    text = (dst / f).read_text()
                    (dst / f).write_text(text.replace(old, new, 1))
                code, out = run(dst, env)
            finally:
                for f, text in originals.items():
                    (dst / f).write_text(text)
            red = code == 1 and " failed" in out[-1]
            if not red:
                survivors.append(name)
            print(f"{'red' if red else 'SURVIVED':8} {name}: {out[-1]}", flush=True)
    print(f"{len(cases) - len(survivors)} of {len(cases)} red; survivors: {survivors}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
