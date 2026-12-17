"""Break what the review cases in tests/dash/test_c3_trends.py guard, one at a time, in a temporary copy.

Every case must go red, and C3.sh must still turn the locked check red. dashboard/ here is never
touched. Run by hand, .venv/bin first on PATH:
    python tests/dash/mutants/C3_review_sweep.py [name part ...]
Cases share this folder's fake database, so run no other tests meanwhile."""
import os
import pathlib
import subprocess
import sys
import tempfile

import C3_sweep as locked

Q, P, A, T, L, B = locked.Q, locked.P, locked.A, locked.T, locked.L, locked.B
E = "dashboard/templates/error.html"
CHECK = locked.CHECK


def cut(name, file, old, new=""):
    return name, file, old, new


def writes(name, file, before, query, indent="            "):
    return cut(name, file, before, f"conn.execute('{query}')\n{indent}{before}")


LINE, DOT, BASE = 'data-testid="trend-line" ', 'data-testid="dot" ', 'data-testid="baseline-line" '
END = "{% endblock %}"
ALERTS_READ = "found = panel_alerts(conn, sources())"
TRENDS_READ = "rows = resident_trends(conn, sources())"
REFUSE = '        return page(request, words[0], "error.html"'
CASES = [
    # rounding
    cut("wpm not numeric", Q, "m.words_per_minute::numeric as", "m.words_per_minute as"),
    cut("fillers not numeric", Q, "m.fillers_per_100w::numeric as", "m.fillers_per_100w as"),
    cut("median not numeric", Q, "b.median::numeric as", "b.median as"),
    cut("spread not numeric", Q, "b.spread::numeric as", "b.spread as"),
    # lines, dots and baselines that cannot be seen
    cut("line white", T, 'stroke="#1565c0"', 'stroke="#fff"'),
    cut("line transparent", T, 'stroke="#1565c0"', 'stroke="transparent"'),
    cut("line faint", T, 'stroke="#1565c0"', 'stroke="#eee"'),
    cut("line opacity 0", T, LINE, LINE + 'opacity="0" '),
    cut("line stroke-opacity 0", T, LINE, LINE + 'stroke-opacity="0" '),
    cut("line hidden", T, LINE, LINE + 'visibility="hidden" '),
    cut("line display none", T, LINE, LINE + 'display="none" '),
    cut("line no width", T, 'stroke-width="2"', 'stroke-width="0"'),
    cut("line dashed away", T, LINE, LINE + 'stroke-dasharray="1 200" '),
    cut("baseline white", T, 'stroke="#888"', 'stroke="#fff"'),
    cut("baseline opacity 0", T, BASE, BASE + 'opacity="0" '),
    cut("baseline hidden", T, BASE, BASE + 'visibility="hidden" '),
    cut("baseline solid", T, 'stroke-dasharray="4 4"', 'stroke-dasharray="4 0"'),
    cut("baseline dashed away", T, 'stroke-dasharray="4 4"', 'stroke-dasharray="0.1 200"'),
    cut("dots white", T, 'r="3" fill="#1565c0"', 'r="3" fill="#fff"'),
    cut("dots transparent", T, 'r="3" fill="#1565c0"', 'r="3" fill="transparent"'),
    cut("dots hidden", T, DOT, DOT + 'visibility="hidden" '),
    cut("chart see-through", T, ".chart { display: block;", ".chart { opacity: 0; display: block;"),
    cut("chart covered", T, "    </svg>", '<rect width="600" height="100" fill="#fff"/></svg>'),
    # words that cannot be seen
    cut("values white", T, ".points { columns: 3;", ".points { color: #fff; columns: 3;"),
    cut("values see-through", T, ".points { columns: 3;", ".points { opacity: 0; columns: 3;"),
    cut("values tiny", T, "font-size: 13px", "font-size: 1px"),
    cut("values off page", T, ".points { columns: 3;",
        ".points { position: relative; left: -3000px; columns: 3;"),
    cut("values covered", T, ".points { columns: 3;",
        ".points li { position: relative; } .points li::after { content: ''; position: absolute; "
        "inset: 0; background: #fff; } .points { columns: 3;"),
    cut("baseline text clipped", T, '<p data-testid="baseline">',
        '<p data-testid="baseline" style="clip-path: inset(100%)">'),
    cut("quoted words white", L, "<blockquote>", '<blockquote style="color: white">'),
    cut("error words faint", E, 'role="alert"', 'role="alert" style="color: #eee"'),
    cut("urgent colour gone", B, ".warn { background: #fdecea; }", ".warn { background: #eee; }"),
    cut("sim tag unseen", B, ".sim-tag { background: #b26a00; color: #fff;",
        ".sim-tag { background: #fff; color: #fff;"),
    # words that should not be there
    cut("number outside sections", T, END, "<p>42</p>\n" + END),
    cut("finding outside cards", L, END, "<p>Memory is getting worse.</p>\n" + END),
    cut("loose text in main", L, END, "Score 3\n" + END),
    cut("words added by style", T, ".chart {", "h3::after { content: ' worse'; } .chart {"),
    cut("words in a tooltip", L, "<blockquote>", '<blockquote title="Score 3">'),
    cut("words drawn in a chart", T, "    </svg>", "<text x='1' y='9'>worse</text></svg>"),
    cut("hidden finding", L, END, "<p hidden>Score 3</p>\n" + END),
    cut("number in the bar", B, "</nav>", "</nav><span>3 declining</span>"),
    cut("words after main", B, "</main>", "</main>\n<p>Score 3</p>"),
    cut("error page detail", E, END, "<p>detail</p>\n" + END),
    # writes to tables the locked check does not compare
    writes("alerts page writes a call", P, ALERTS_READ, "update calls set mood = mood"),
    writes("trends page writes a resident", P, TRENDS_READ,
           "update residents set first_name = first_name"),
    writes("trends page deletes a turn", P, TRENDS_READ, "delete from turns where turn_no = 1"),
    cut("refusal writes a fact", A, REFUSE,
        "        with contract.connect(url) as c:\n"
        "            c.execute('update facts set text = text')\n" + REFUSE),
]


def run(dst, env, check):
    r = subprocess.run(["pytest", check, "-q", "-x", "-p", "no:cacheprovider"], cwd=dst, env=env,
                       capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout.strip().splitlines()


def main(picks):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(PATH=f"{locked.ROOT}/.venv/bin:{env['PATH']}", SEED="1234", PYTHONHASHSEED="0")
    cases = [c for c in CASES if not picks or any(p in c[0] for p in picks)]
    survivors = []
    with tempfile.TemporaryDirectory(prefix="c3-review-") as tmp:
        dst = pathlib.Path(tmp)
        locked.make_copy(dst)
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                    ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm",
                     "copy"]):
            subprocess.run(cmd, cwd=dst, env=env, check=True)
        code, out = run(dst, env, CHECK)
        print(f"unbroken: {out[-1]}", flush=True)
        if code != 0:
            print("\n".join(out[-60:]))
            return 1
        for name, f, old, new in cases:
            text = (dst / f).read_text()
            assert old in text, (name, f, old)
            (dst / f).write_text(text.replace(old, new, 1))
            try:
                code, out = run(dst, env, CHECK)
            finally:
                (dst / f).write_text(text)
            red = code == 1 and " failed" in out[-1]
            if not red:
                survivors.append(name)
            why = next((x for x in out if x.startswith("FAILED")), "")[:140]
            print(f"{'red' if red else 'SURVIVED':8} {name}: {why}", flush=True)
        # the locked mutant must still turn the locked check red
        subprocess.run(["bash", "tests/dash/mutants/C3.sh"], cwd=dst, env=env, check=True)
        code, out = run(dst, env, locked.CHECK)
        print(f"C3.sh: exit {code}: {out[-1]}")
        if code != 1:
            survivors.append("C3.sh")
    missing = [name for name, edits in locked.CASES for f, old, _ in edits
               if old not in (locked.ROOT / f).read_text()]
    print(f"locked sweep cases whose text is gone: {missing}")
    print(f"{len(cases)} cases, survivors: {survivors}")
    return 1 if survivors or missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
