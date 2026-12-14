"""The C3 promise sweep: break one promise at a time in a temporary copy and run the check.

Every case must go red. dashboard/ here is never touched. Run by hand, .venv/bin first on PATH:
    python tests/dash/mutants/C3_sweep.py [name part ...]
Cases share this folder's fake database, so run no other tests meanwhile."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
CHECK = "tests/dash/test_c3_trends.py"
Q, P, A = "dashboard/queries.py", "dashboard/panels.py", "dashboard/app.py"
T, L, B = (f"dashboard/templates/{n}.html" for n in ["trends", "alerts", "page"])
NONE = "%s::text[] is not null"  # keeps the parameter, drops the filter

# Adds the pages to the app and the menu where the folder has not done so yet.
WIRING = [
    (A, "from dashboard import actions, queries\n", "from dashboard import actions, panels, queries\n"),
    (A, "    @app.get(\"/health\")", "    panels.add_routes(app, page, url, sources)\n\n"
                                      "    @app.get(\"/health\")"),
    (B, '<a href="/residents">Residents</a></nav>',
     '<a href="/residents">Residents</a><a href="/trends">Trends</a><a href="/alerts">Alerts</a></nav>'),
]


def blank(file, expression):
    return (f"blank {expression}", [(file, "{{ " + expression + " }}", "")])


def cut(name, file, text, new=""):
    return (name, [(file, text, new)])


ROUND = 'rounded(c[column], places)'
CASES = [
    # every value shown, blanked one at a time
    *[blank(T, x) for x in [
        "sim(r)", "r.first_name", "r.last_name or ''", "m.label", "b.median", "b.spread",
        "b.n_calls", "b.start", "b.end", "row.left_out", "p.at | local(r.timezone)", "p.value",
        "sim(p)"]],
    *[blank(L, x) for x in [
        "a.first_name or 'System'", "a.kind | replace('_', ' ')", "sim(a)",
        "a.level | replace('_', ' ')", "a.status", "a.created_at | local(a.timezone)",
        "q.turn_no", "q.speaker", "q.text", "a.companion_said"]],
    cut("no notice", T, "Research prototype, not a diagnosis. "),
    cut("illness named", T, "Changes in conversation, for", "Cognitive decline, for"),
    cut("alerts notice gone", L, "most urgent first."),
    # which column, which person, which source
    *[cut(f"wrong column: {name} reads {other}", P, f'("{name}",', f'("{other}",')
      for name, other in [("words_per_minute", "word_count"), ("long_pause_count", "pause_count"),
                          ("fillers_per_100w", "talk_share"),
                          ("reply_delay_ms_median", "word_count"),
                          ("repeats_across_days", "laughs")]],
    cut("one metric dropped", P, '          ("repeats_across_days", "Repeats across days", 0))', ")"),
    cut("another resident's calls", P, 'if c["called"] == r["id"]]', "]"),
    cut("another resident's baseline", P, 'baselines.get((r["id"], column))',
        'next((v for k, v in baselines.items() if k[1] == column), None)'),
    cut("another metric's baseline", P, 'baselines.get((r["id"], column))',
        'next((v for k, v in baselines.items() if k[0] == r["id"]), None)'),
    cut("calls ignore sources", Q, 'where c.data_source = any(%s) and " + CONSENTED_RESIDENT',
        f'where {NONE} and " + CONSENTED_RESIDENT'),
    cut("poor calls drawn", P, 'good = [c for c in mine if c["quality_ok"]]', "good = mine"),
    cut("left out not counted", P, "len(mine) - len(good)", "0"),
    cut("left out counts all", P, "len(mine) - len(good)", "len(mine)"),
    cut("left out counts everyone's", P, "len(mine) - len(good)",
        'len([c for c in calls if not c["quality_ok"]])'),
    cut("another resident's timezone", T, "local(r.timezone)", "local(rows[0].resident.timezone)"),
    cut("system time not UTC", L, "local(a.timezone)", "local(a.timezone or 'Asia/Tokyo')"),
    cut("metric attribute", T, 'data-metric="{{ m.column }}"', 'data-metric="x"'),
    cut("one call plural", T, "{{ '' if row.left_out == 1 else 's' }}", "s"),
    cut("newest first", Q, '" order by c.scheduled_at, c.id"', '" order by c.scheduled_at desc"'),
    cut("missing drawn as zero", P, "have = [c for c in calls if c[column] is not None]",
        "have = [dict(c, **{column: c[column] or 0}) for c in calls]"),
    # rounding
    cut("halves to even", P, "ROUND_HALF_UP", "ROUND_HALF_EVEN"),
    cut("value not rounded", P, f'"value": {ROUND}', '"value": c[column]'),
    cut("value one more decimal", P, f'"value": {ROUND}', '"value": rounded(c[column], places + 1)'),
    cut("median not rounded", P, '"median": rounded(median, 1)', '"median": median'),
    cut("spread not rounded", P, 'rounded(baseline["spread"], 1)', 'baseline["spread"]'),
    cut("median to whole", P, "rounded(median, 1)", "rounded(median, 0)"),
    cut("UTC point times", T, "local(r.timezone)", "local('UTC')"),
    cut("wrong call link", T, 'href="/calls/{{ p.id }}"', 'href="/calls/{{ r.id }}"'),
    cut("wrong call id", T, 'data-call="{{ p.id }}"', 'data-call="{{ r.id }}"'),
    # missing parts
    cut("no baseline message gone", T, "No baseline yet."),
    cut("null median shown", P, 'median = baseline["median"] if baseline else None',
        'median = (baseline["median"] or 0) if baseline else None'),
    cut("null spread shown", T, "{% if b.spread is not none %}", "{% if true %}"),
    cut("null count shown", T, "{% if b.n_calls is not none %}", "{% if true %}"),
    cut("half a window shown", T, "{% if b.start and b.end %}", "{% if b.start or b.end %}"),
    cut("no values message gone", T, "No values yet."),
    cut("no measures message gone", T, "No speech measures yet."),
    cut("no residents message gone", T, "No residents yet."),
    cut("empty metrics for none", P, "for column, label, places in TRENDS] if mine else []",
        "for column, label, places in TRENDS]"),
    cut("no alerts message gone", L, "No alerts are waiting."),
    cut("no alerts message always", L, "{% if not alerts %}", "{% if true %}"),
    # consent
    cut("consent ignored on page", T, "{% if not row.consented %}", "{% if false %}"),
    cut("consent ignored", Q, 'CONSENTED_RESIDENT = CONSENTED.replace("f.resident_id", "r.id")',
        'CONSENTED_RESIDENT = "true"'),
    cut("anyone's consent", Q, 'CONSENTED.replace("f.resident_id", "r.id")',
        'CONSENTED.replace("c.resident_id = f.resident_id", "true")'),
    *[cut(name, Q, 'CONSENTED.replace("f.resident_id", "r.id")',
          f'CONSENTED.replace("f.resident_id", "r.id").replace({old!r}, {new!r})')
      for name, old, new in [
          ("any consent kind", "c.kind = 'speech_analysis' and ", ""),
          ("not consented ok", "and c.consented ", ""),
          ("withdrawn ok", "and c.withdrawn_at is null", ""),
          ("family sharing ok", "('clinician', ", "('family', 'clinician', "),
          ("both not ok", ", 'clinician_and_family'", "")]],
    # the queries on their own, a shared timezone, and reading only
    cut("consents query ignores sources", Q,
        'select r.id from residents r where r.data_source = any(%s)',
        f'select r.id from residents r where {NONE}'),
    cut("baselines query ignores sources", Q,
        'where r.data_source = any(%s) and " + CONSENTED_RESIDENT, [sources]).fetchall()\n\n\ndef call(',
        f'where {NONE} and " + CONSENTED_RESIDENT, [sources]).fetchall()\n\n\ndef call('),
    cut("calls query ignores consent", Q,
        '"where c.data_source = any(%s) and " + CONSENTED_RESIDENT +',
        '"where c.data_source = any(%s) " +'),
    cut("baselines query ignores consent", Q,
        'where r.data_source = any(%s) and " + CONSENTED_RESIDENT, [sources]).fetchall()\n\n\ndef call(',
        'where r.data_source = any(%s) ", [sources]).fetchall()\n\n\ndef call('),
    cut("one timezone for every alert", L, "local(a.timezone)", "local(alerts[0].timezone)"),
    cut("opening the panel acknowledges", P, "found = panel_alerts(conn, sources())",
        "conn.execute(\"update alerts set status = 'acknowledged' where status = 'open'\")\n"
        "            found = panel_alerts(conn, sources())"),
    # the drawing
    cut("no line", T, '{{ x }},{{ y }} {% endfor %}" fill', '{% endfor %}" fill'),
    cut("line unseen", T, 'stroke="#1565c0"', 'stroke="none"'),
    cut("line filled", T, 'fill="none" ', ""),
    cut("no dots", T, 'r="3"', 'r="0"'),
    cut("chart tiny", T, ".chart { display: block; width: 100%; }", ".chart { width: 100px; }"),
    cut("chart hidden", T, ".chart { display: block;", ".chart { display: none;"),
    cut("upside down", P, "return HEIGHT - PAD - (value - low)", "return PAD + (value - low)"),
    cut("flat line", P, "if low == high:", "if True:"),
    cut("zero based scale", P, "low, high = min(values), max(values)", "low, high = 0, max(values)"),
    cut("baseline off scale", P, "values = [value for _, value in points] + ([] if median is None "
        "else [median])", "values = [value for _, value in points]"),
    cut("baseline wrong height", P, "round(y(median), 2)", "round(y(high), 2)"),
    cut("no baseline line", T, "{% if c.base is not none %}", "{% if false %}"),
    cut("baseline solid", T, ' stroke-dasharray="4 4"', ""),
    cut("baseline short", T, 'x2="{{ c.right }}"', 'x2="{{ c.left }}"'),
    cut("evenly spaced", P,
        'return PAD + (at - first) / (last - first) * (WIDTH - 2 * PAD)',
        'return PAD + [a for a, _ in points].index(at) / (len(points) - 1) * (WIDTH - 2 * PAD)'),
    cut("x runs backwards", P, "return PAD + (at - first)", "return WIDTH - PAD - (at - first)"),
    cut("dot off picture", P, "return WIDTH / 2", "return -50"),
    cut("flat one off picture", P, "return HEIGHT / 2", "return -50"),
    # residents and alerts
    cut("residents ignore sources", Q, "r.data_source = any(%s) order by r.first_name",
        f"{NONE} order by r.first_name"),
    cut("name not escaped", T, "{{ r.first_name }}", "{{ r.first_name | safe }}"),
    cut("excerpt not escaped", L, "{{ q.text }}", "{{ q.text | safe }}"),
    cut("said not escaped", L, "{{ a.companion_said }}", "{{ a.companion_said | safe }}"),
    cut("closed alerts listed", Q, "a.status <> %s ", "a.status <> %s || 'x' "),
    cut("alerts ignore sources", Q, "a.data_source = any(%s)", NONE),
    cut("urgent and same day only", P, "queries.alerts(conn, sources), key",
        "queries.needs_alerts(conn, sources), key"),
    cut("levels unsorted", P, 'key=lambda a: order.index(a["level"])', "key=lambda a: 0"),
    cut("newest alert first", Q, "desc, a.created_at, a.id", "desc, a.created_at desc, a.id"),
    cut("one quote only", L, "a.excerpt or []", "(a.excerpt or [])[:1]"),
    cut("no call link", L, "{% if a.call_id %}", "{% if false %}"),
    cut("wrong alert link", L, 'href="/calls/{{ a.call_id }}"', 'href="/calls/{{ a.id }}"'),
    cut("no warn colour", L, "{% if a.level == AlertLevel.URGENT %}", "{% if false %}"),
    cut("all warn colour", L, "{% if a.level == AlertLevel.URGENT %}", "{% if true %}"),
    cut("status attribute", L, 'data-status="{{ a.status }}"', 'data-status="open"'),
    cut("level attribute", L, 'data-level="{{ a.level }}"', 'data-level="urgent"'),
    cut("acknowledge added", L, "</section>", '<button data-testid="acknowledge">x</button></section>'),
    cut("no trends link", B, '<a href="/trends">Trends</a>'),
    cut("no alerts link", B, '<a href="/alerts">Alerts</a>'),
    cut("no banner on trends", T, "{% block content %}",
        "{% block content %}\n<style>.bar { display: none; }</style>"),
    cut("no banner on alerts", L, "{% block content %}",
        "{% block content %}\n<style>.bar { display: none; }</style>"),
    cut("database error leaks", A, "return refused(request, 503, UNREADABLE)",
        'return refused(request, 503, (UNREADABLE[0], str(error)))'),
]


def make_copy(dst):
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in [f for f in listed.split("\0") if f] + [".env"]:
        if (ROOT / name).is_file():
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dst / name)
    for file, old, new in WIRING:
        text = (dst / file).read_text()
        if new not in text:
            assert text.count(old) == 1, ("wiring", file, old)
            (dst / file).write_text(text.replace(old, new))


def run(dst, env):
    r = subprocess.run(["pytest", CHECK, "-q", "-x", "-p", "no:cacheprovider"], cwd=dst, env=env,
                       capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout.strip().splitlines()


def main(picks):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(PATH=f"{ROOT}/.venv/bin:{env['PATH']}", SEED="1234", PYTHONHASHSEED="0")
    cases = [c for c in CASES if not picks or any(p in c[0] for p in picks)]
    survivors = []
    with tempfile.TemporaryDirectory(prefix="c3-sweep-") as tmp:
        dst = pathlib.Path(tmp)
        make_copy(dst)
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                    ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm",
                     "copy"]):
            subprocess.run(cmd, cwd=dst, env=env, check=True)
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
                    assert old in text, (name, f, old)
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
