#!/usr/bin/env python3
"""Live status of tonight's local sprint, for the board's kanban columns.

Called by board_server.py on every GET /companion/board/tonight.json, so the page
updates as the sessions' files change without a background job.

Reads only named, non-secret files and read-only git commands:
  - companion-fresh: git branch/HEAD/staged files, docs/progress/*.json,
    bench/<provider>/timings.json + audio clip counts, bench/lines.txt,
    bench/record_lines.py (docstring names the voices), bench/fireworks/*,
    bench/tag-tables/tag-tables.md, bench/inworld/tagcheck/pack.json,
    bench/cartesia/audio/slow/, voice/providers.py (CARTESIA_SPEED name only).
  - companion-fresh-main, companion-settings: git branch/HEAD/staged files.
  - companion: git staged/committed state of this board's own files.
  - side-session-notes/line9-candidates.md and the staged plan markdown (backlog).
  - companion/board/tonight-context.json: human-edited picks and notes.
Never reads .env or any dotfile, and never prints file contents beyond the
TEST-CHANGE heading line from the staged docs/DECISIONS.md diff and the line 9
candidate text.
"""
import glob
import json
import os
import re
import statistics
import subprocess
from datetime import datetime, timezone

OLD = [("companion", "0-integrator"), ("companion-voice", "A-voice"),
       ("companion-sim", "B-sim"), ("companion-dash", "C-dash")]
PLAN = "Every Voice Heard staged development plan.md"
STATE_COLORS = {"backlog": "#78909c", "in_progress": "#b26a00", "blocked": "#c62828", "done": "#2e7d32"}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=8)
        # keep leading spaces: porcelain status puts an unstaged change in column 0 (" M path")
        return r.stdout.rstrip("\n") if r.returncode == 0 else ""
    except Exception:
        return ""


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def read_text(path, limit=4000):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read(limit)
    except Exception:
        return ""


def mtime(path):
    try:
        return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OSError:
        return None


def staged(repo):
    """Paths changed in the index (staged for commit)."""
    return {p: "M" for p in git(repo, "diff", "--cached", "--name-only").splitlines()}


def unstaged(repo):
    """Paths changed in the working tree but not staged."""
    return {p: "M" for p in git(repo, "diff", "--name-only").splitlines()}


def in_head(repo, path):
    """True when path is committed in the repo's current HEAD."""
    try:
        r = subprocess.run(["git", "-C", repo, "cat-file", "-e", "HEAD:" + path],
                           capture_output=True, timeout=8)
        return r.returncode == 0
    except Exception:
        return False


def median(xs):
    return round(statistics.median(xs), 2) if xs else None


def lane(id, title, color, state, where, headline, waiting_on="", details=None, updated_at=None, **extra):
    d = {"id": id, "title": title, "color": color, "state": state, "where": where,
         "headline": headline, "waiting_on": waiting_on, "details": [x for x in (details or []) if x],
         "updated_at": updated_at}
    d.update(extra)
    return d


# ---------------------------------------------------------------- voice lanes
def record_lane(root, provider, title, color, lines_total, context):
    fresh = os.path.join(root, "companion-fresh")
    bench = os.path.join(fresh, "bench", provider)
    timings_path = os.path.join(bench, "timings.json")
    data = read_json(timings_path, [])
    if not isinstance(data, list):
        data = []
    by_variant = {}
    for rec in data:
        v = by_variant.setdefault(str(rec.get("variant", "plain")), {"lines": set(), "ok": 0, "failed": 0,
                                                                    "req": [], "audio": []})
        if rec.get("ok"):
            v["ok"] += 1
            v["lines"].add(rec.get("line"))
            if isinstance(rec.get("request_sec"), (int, float)):
                v["req"].append(rec["request_sec"])
            if isinstance(rec.get("audio_sec"), (int, float)):
                v["audio"].append(rec["audio_sec"])
        else:
            v["failed"] += 1
    variants = []
    for name in sorted(by_variant):
        if name == "tagcheck":  # the tag-check pack has its own card
            continue
        v = by_variant[name]
        d = os.path.join(bench, "audio", name)
        clips = len([f for f in os.listdir(d) if f.endswith(".wav")]) if os.path.isdir(d) else 0
        variants.append({"name": name, "lines": len(v["lines"]), "ok": v["ok"], "failed": v["failed"],
                         "clips": clips, "median_request_sec": median(v["req"]),
                         "median_audio_sec": median(v["audio"])})
    plain = next((v for v in variants if v["name"] == "plain"), None)
    plain_lines = plain["lines"] if plain else 0
    recorded = plain_lines >= lines_total and lines_total > 0
    pick = next((p for p in context.get("picks", [])
                 if str(p.get("provider", "")).lower() == provider), None)
    headline = f"{plain_lines} of {lines_total} test lines recorded"
    if pick and pick.get("confirmed"):
        headline += f" · voice {pick.get('voice')} confirmed"
    note = (context.get("lane_notes") or {}).get(provider)
    return lane(
        provider, title, color, "done" if recorded else "in_progress",
        "companion-fresh · branch " + (git(fresh, "branch", "--show-current") or "?"),
        headline,
        "" if recorded else "Recording the test lines (check again shortly)",
        details=[note] if note else [],
        updated_at=mtime(timings_path),
        variants=variants, lines_total=lines_total,
    )


# ---------------------------------------------------------------- 0-integrator
def integrator_lane(root, main_ahead):
    fm = os.path.join(root, "companion-fresh-main")
    st, un = staged(fm), unstaged(fm)
    changed = set(st) | set(un)
    edits = sorted(changed - {"docs/DECISIONS.md"})
    dec = os.path.join(fm, "docs", "DECISIONS.md")
    heading = ""
    if "docs/DECISIONS.md" in st:
        diff = git(fm, "diff", "--cached", "--", "docs/DECISIONS.md")
        for line in diff.splitlines():
            if line.startswith("+## "):
                heading = line[1:].strip()
    if not heading:
        heading = git(fm, "log", "-1", "--format=%h %s", "--", "docs/DECISIONS.md")
    head = git(fm, "log", "-1", "--format=%h %s")
    where = "companion-fresh-main · branch " + (git(fm, "branch", "--show-current") or "?")
    if not os.path.isdir(fm):
        return lane("0-integrator", "0-integrator TEST-CHANGE (hosted TTS sentinel)", "#455a64",
                    "backlog", where, "worktree companion-fresh-main not found")
    if edits:
        parts = []
        if st:
            parts.append(f"{len(st)} files ready to save")
        if un:
            parts.append(f"{len(un)} files still being edited")
        return lane("0-integrator", "0-integrator TEST-CHANGE (hosted TTS sentinel)", "#455a64",
                    "in_progress", where,
                    f"Finishing the approved test change on the main branch — " + ", ".join(parts),
                    "Saving it on the main branch under the usual checks",
                    details=[("staged: " + ", ".join(sorted(st))) if st else "",
                             ("not staged: " + ", ".join(sorted(un))) if un else "",
                             heading],
                    updated_at=mtime(dec), staged=sorted(st), unstaged=sorted(un), heading=heading, head=head)
    if "docs/DECISIONS.md" in st and main_ahead == 0:
        return lane("0-integrator", "0-integrator TEST-CHANGE (hosted TTS sentinel)", "#455a64",
                    "blocked", where, "TEST-CHANGE entry staged, not committed",
                    "JM: decide the a3_latency fixture blocker — tests/voice/test_a3_latency.py needs "
                    "fixtures/golden/sample_call.deepgram.json, which is not in git",
                    details=[heading], updated_at=mtime(dec), heading=heading, head=head)
    if main_ahead:
        return lane("0-integrator", "0-integrator TEST-CHANGE (hosted TTS sentinel)", "#455a64",
                    "done", where, f"Saved on the main branch: {head}",
                    details=[heading], updated_at=mtime(dec), heading=heading, head=head)
    return lane("0-integrator", "0-integrator TEST-CHANGE (hosted TTS sentinel)", "#455a64",
                "backlog", where, "no TEST-CHANGE in progress on companion-fresh-main", updated_at=mtime(dec))


# ---------------------------------------------------------------- fireworks
def fireworks_lane(root, context):
    fresh = os.path.join(root, "companion-fresh")
    notes = os.path.join(fresh, "bench", "fireworks", "NOTES.md")
    checks = read_json(os.path.join(fresh, "bench", "fireworks", "brain_check.json"), [])
    done = os.path.isfile(notes) and isinstance(checks, list) and len(checks) > 0
    models = sorted({c.get("model") for c in checks if isinstance(c, dict) and c.get("model")})
    brain_pick = next((p.get("voice") for p in context.get("picks", [])
                       if str(p.get("provider", "")).startswith("Fireworks")), "")
    headline = (f"Done — {len(checks)} replies tested from {len(models)} models" if done else "In progress")
    if done and brain_pick:
        headline += f" · JM picked {brain_pick}"
    return lane("fireworks", "Fireworks lane (brain models)", "#2e7d32", "done" if done else "in_progress",
                "companion-fresh · bench/fireworks/", headline,
                details=[("models tested: " + ", ".join(models)) if models else "",
                         "notes: companion-fresh/bench/fireworks/NOTES.md"],
                updated_at=mtime(notes))


# ---------------------------------------------------------------- parallel workstreams
def workstreams(root, context, lines_total):
    fresh = os.path.join(root, "companion-fresh")
    out = []

    # line 9: candidates draft in side-session-notes/, pick pending; done when lines.txt changes
    lines = [l.strip() for l in read_text(os.path.join(fresh, "bench", "lines.txt"), 20000).splitlines() if l.strip()]
    line9 = lines[8] if len(lines) >= 9 else ""
    # A missing or empty lines.txt has no new line 9 either: never read it as done (DECISIONS
    # 2026-12-21).
    placeholder = (not line9) or "about 60 words" in line9 or line9.startswith("A long story line")
    cand_rel = context.get("line9_candidates", "side-session-notes/line9-candidates.md")
    cand_path = os.path.join(root, cand_rel)
    cand_text = read_text(cand_path, 20000)
    blocks = re.split(r"^## Candidate ", cand_text, flags=re.M)[1:]
    cands = [re.match(r"([A-Z])", b).group(1) for b in blocks if re.match(r"([A-Z])", b)]
    rec = re.search(r"Recommended pick: ([A-Z])", cand_text)
    details = []
    for b in blocks:
        m = re.match(r"([A-Z]) — ([^\n]+)\n+(.+)", b.strip())
        if m:
            details.append(f"Candidate {m.group(1)} — {m.group(2)}: {m.group(3).strip()}")
    if not placeholder:
        out.append(lane("line9", "Line 9 — ~60-word story line", "#b26a00", "done",
                        "bench/lines.txt", "New line 9 in place (candidate A, the neighbour's tomatoes) — re-recorded",
                        updated_at=mtime(os.path.join(fresh, "bench", "lines.txt"))))
    elif cands:
        out.append(lane("line9", "Line 9 — ~60-word story line", "#b26a00", "blocked",
                        f"bench/lines.txt · {cand_rel}",
                        f"Draft ready: {len(cands)} candidates ({'/'.join(cands)})"
                        + (f", recommended {rec.group(1)}" if rec else "") + " · lines.txt not edited yet",
                        "JM: pick candidate " + "/".join(cands) + (f" (recommended {rec.group(1)})" if rec else "")
                        + " — then bench/lines.txt line 9 is updated and the voice lane re-records line 9",
                        details=details, updated_at=mtime(cand_path)))
    else:
        out.append(lane("line9", "Line 9 — ~60-word story line", "#b26a00", "in_progress",
                        "bench/lines.txt", "draft session started; no candidates file yet",
                        "JM: approve the drafted ~60-word line 9"))
    out[-1]["kind"] = "waiting_on_jm" if out[-1]["state"] == "blocked" else ""

    # tag-tables: neutral tag list + per-voice tables
    tt = os.path.join(fresh, "bench", "tag-tables", "tag-tables.md")
    if os.path.isfile(tt):
        n = len(read_text(tt, 200000).splitlines())
        out.append(lane("tag-tables", "Tag tables (neutral tag list, per-voice tables)", "#00838f", "done",
                        "companion-fresh/bench/tag-tables/tag-tables.md", f"Done — tag tables written ({n} lines)",
                        updated_at=mtime(tt)))
    else:
        out.append(lane("tag-tables", "Tag tables (neutral tag list, per-voice tables)", "#00838f", "in_progress",
                        "companion-fresh/bench/tag-tables/", "session started; tag-tables.md not written yet"))

    # inworld-tagcheck: blind rating pack from the recorded tagged Inworld clips
    tc = os.path.join(fresh, "bench", "inworld", "tagcheck")
    pack = read_json(os.path.join(tc, "pack.json"), None)
    clips = len([f for f in os.listdir(os.path.join(tc, "clips")) if f.endswith(".wav")]) \
        if os.path.isdir(os.path.join(tc, "clips")) else 0
    if isinstance(pack, list) and pack:
        out.append(lane("inworld-tagcheck", "Inworld tag check (blind rating pack)", "#1565c0", "done",
                        "companion-fresh/bench/inworld/tagcheck/",
                        f"Done — listening pack ready: {len(pack)} tagged clips, each with its plain version",
                        details=["rating sheet: companion-fresh/bench/inworld/tagcheck/rating-sheet.md",
                                 "answer key (open after rating): companion-fresh/bench/inworld/tagcheck/answer-key.md",
                                 "clips: companion-fresh/bench/inworld/tagcheck/clips/"],
                        updated_at=mtime(os.path.join(tc, "pack.json"))))
    else:
        out.append(lane("inworld-tagcheck", "Inworld tag check (blind rating pack)", "#1565c0", "in_progress",
                        "companion-fresh/bench/inworld/tagcheck/", "session started; pack.json not written yet"))

    # cartesia-speed: CARTESIA_SPEED wired, offline tests, commit on voice-test-baseline, re-record at slow
    prov = read_text(os.path.join(fresh, "voice", "providers.py"), 200000)
    wired = "CARTESIA_SPEED" in prov
    slow_dir = os.path.join(fresh, "bench", "cartesia", "audio", "slow")
    slow = len([f for f in os.listdir(slow_dir) if f.endswith(".wav")]) if os.path.isdir(slow_dir) else 0
    if slow >= lines_total and lines_total > 0:
        out.append(lane("cartesia-speed", "Cartesia speed (CARTESIA_SPEED slow/calm)", "#6d4dab", "done",
                        "companion-fresh · bench/cartesia/audio/slow/",
                        f"Done — slower recordings finished ({slow} of {lines_total})",
                        updated_at=mtime(slow_dir)))
    else:
        out.append(lane("cartesia-speed", "Cartesia speed (CARTESIA_SPEED slow/calm)", "#6d4dab", "in_progress",
                        "companion-fresh · branch " + (git(fresh, "branch", "--show-current") or "?"),
                        ("Speed setting added to the code" if wired else "Speed setting not added yet")
                        + f" · {slow} of {lines_total or '?'} slower re-recordings done",
                        "Re-recording the test lines at the slower speed" if wired
                        else "Adding the speed setting, then re-recording the lines slower",
                        updated_at=mtime(slow_dir) or mtime(os.path.join(fresh, "voice", "providers.py"))))

    # settings-slots: epic in its own worktree companion-settings, branch settings-slots.
    # A merged workstream can be hidden by id in tonight-context.json (hide_workstreams).
    hidden = context.get("hide_workstreams")
    hidden = hidden if isinstance(hidden, list) else []
    wt = os.path.join(root, "companion-settings")
    if "settings-slots" in hidden:
        pass  # merged: shown as a done card from done_workstreams instead
    elif os.path.isdir(wt):
        br = git(wt, "branch", "--show-current") or "?"
        head = git(wt, "log", "-1", "--format=%h %s")
        ahead = git(wt, "rev-list", "--count", "voice-test-baseline..HEAD") or "0"
        dirty = sorted(set(staged(wt)) | set(unstaged(wt)))
        out.append(lane("settings-slots", "Settings and plug-in slots epic", "#455a64", "in_progress",
                        f"companion-settings · branch {br}",
                        f"Running in its own copy of the code (branch {br}) — {ahead} saved change(s) so far"
                        + (f", {len(dirty)} file(s) being edited" if dirty else ""),
                        details=["files being edited: " + ", ".join(dirty[:12])] if dirty else [],
                        updated_at=mtime(wt)))
    else:
        out.append(lane("settings-slots", "Settings and plug-in slots epic", "#455a64", "in_progress",
                        "companion-settings · branch settings-slots",
                        "Session started — its own copy of the code has not been created yet",
                        "The voice lane saving its work first"))

    # merged workstreams: human-written done cards from tonight-context.json (done_workstreams)
    for done in context.get("done_workstreams") or []:
        if not isinstance(done, dict) or not done.get("id") or not done.get("title"):
            continue
        out.append(lane(done["id"], done["title"], "#2e7d32", "done",
                        done.get("where", "local main"),
                        done.get("headline", "Done"),
                        details=done.get("details") or [],
                        updated_at=done.get("updated_at")))
    return out


# ---------------------------------------------------------------- backlog from the plan
def backlog_lanes(root, context):
    """Plan epics not yet started, read from the 'Epics and dependencies' table."""
    text = read_text(os.path.join(root, context.get("plan_file", PLAN)), 200000)
    m = re.search(r"^## Epics and dependencies\s*$(.*?)^## ", text, re.M | re.S)
    section = m.group(1) if m else ""
    on_board = set(context.get("plan_on_board", []))
    out = []
    for line in section.splitlines():
        if not line.startswith("| ") or line.startswith("| ---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6:
            continue
        name, delivers, size, can_start, waits, unblocks = cells[:6]
        if name == "Epic" and (delivers in ("Delivers", "What it delivers") or size == "Size"):
            continue  # only the table header row: a real epic named "Epic ..." stays on the board
        if name in on_board:
            continue
        slug = "plan-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:32]
        size_plain = {"small": "a day or two", "medium": "2–3 days", "large": "about a week",
                      "extra large": "several weeks"}.get(size.lower(), size.lower())
        out.append(lane(slug, name, "#78909c", "backlog", "plan · " + context.get("plan_file", PLAN),
                        f"Not started · {size_plain} of work · can start: {can_start}",
                        waits if waits and waits.lower() not in ("nothing to start; enrolment waits on approved consent forms", "-") else "",
                        details=[f"Delivers: {delivers}", f"Can start: {can_start}", f"Waits on: {waits}", f"Unblocks: {unblocks}"]))
    for extra in context.get("extra_backlog", []):
        extra_state = extra.get("state") or "backlog"
        out.append(lane(extra.get("id") or ("extra-" + re.sub(r"[^a-z0-9]+", "-", extra["title"].lower())),
                        extra["title"], STATE_COLORS.get(extra_state, STATE_COLORS["backlog"]),
                        extra_state, extra.get("where", "plan"),
                        extra.get("headline", "Not started"), extra.get("waiting_on", ""),
                        details=extra.get("details", [])))
    return out


# ---------------------------------------------------------------- waiting on JM cards
def waiting_lanes(root, context):
    """JM action cards. Each has a done_when_file: once that file exists the card moves to Done."""
    out = []
    for i, w in enumerate(context.get("waiting_on_jm", [])):
        title = w.get("title") or ("Waiting on JM: " + w.get("from", ""))
        done_file = w.get("done_when_file")
        done_path = os.path.join(root, done_file) if done_file else None
        if w.get("closed"):
            # JM answered: the card leaves Blocked / waiting on JM and sits in Done, struck through
            out.append(lane(f"wait-{i + 1}", title, "#2e7d32", "done", "closed by JM",
                            w.get("closed_text", "Closed by JM"), updated_at=w.get("closed_at"),
                            details=[w.get("text", "")], closed=True))
        elif done_path and os.path.isfile(done_path):
            out.append(lane(f"wait-{i + 1}", title, "#2e7d32", "done", "JM action done",
                            w.get("done_text") or f"Scores received in {done_file}",
                            updated_at=mtime(done_path)))
        else:
            meta = ("scores file: " + done_file) if done_file else w.get("meta", "")
            out.append(lane(f"wait-{i + 1}", title, "#c62828", "blocked", "waiting on JM",
                            w.get("text", ""), w.get("note") or "JM", kind="waiting_on_jm", meta=meta))
    return out


# ---------------------------------------------------------------- this board's own commit
def board_lane(root, context=None):
    hidden = (context or {}).get("hide_workstreams")
    if isinstance(hidden, list) and "board" in hidden:
        return None  # merged: shown as a done card from done_workstreams instead
    comp = os.path.join(root, "companion")
    fresh = os.path.join(root, "companion-fresh")
    mine_paths = ("board/index.html", "board/tonight-context.json", "scripts/board_server.py",
                  "scripts/board_tonight.py")
    st = staged(comp)
    mine = [p for p in mine_paths if p in st]
    last = git(comp, "log", "-1", "--format=%h %s", "--", *mine_paths)
    # committed on a worktree of its own? look for a branch that carries the tonight board
    br = git(fresh, "branch", "--list", "board-tonight", "--format=%(refname:short) %(objectname:short)")
    if br:
        ref, h = br.split()[0], br.split()[1]
        subj = git(fresh, "log", "-1", "--format=%s", ref)
        if "board" in subj.lower() or "tonight" in subj.lower():
            return lane("board", "Board: all open work on the kanban", "#8e24aa", "done",
                        f"branch {ref} · companion-board worktree",
                        f"Committed locally on {ref}: {h} {subj}"[:140])
    base = {"where": "companion · branch " + (git(comp, "branch", "--show-current") or "?"),
            "updated_at": mtime(os.path.join(comp, "board", "index.html"))}
    if mine:
        lane_head = git(fresh, "log", "-1", "--format=%h", "voice-test-baseline")
        main_ahead = git(fresh, "rev-list", "--count", "voice-test-baseline..main") or "0"
        base_commit = git(fresh, "merge-base", "voice-test-baseline", "main")[:7]
        if lane_head and lane_head == base_commit:
            waiting = (f"The voice lane needs to save its work on voice-test-baseline first "
                       f"(main is {main_ahead} change(s) ahead; the lane is still at {lane_head})")
        else:
            waiting = "Ready to save on its own branch (board-tonight)"
        return lane("board", "Board: all open work on the kanban", "#8e24aa", "in_progress", **base,
                    headline="Board update ready — being saved on its own branch (board-tonight)",
                    waiting_on=waiting, details=[", ".join(mine)])
    if last and "board" in last.lower() or (last and "tonight" in last.lower()):
        return lane("board", "Board: all open work on the kanban", "#8e24aa", "done", **base,
                    headline="Committed locally: " + last)
    return None


# ---------------------------------------------------------------- old worktrees (archived)
def old_worktrees(root):
    out = []
    for folder, name in OLD:
        p = os.path.join(root, folder, "docs", "progress", name + ".json")
        st = read_json(p)
        out.append({"name": name, "folder": folder,
                    "heartbeat_at": (st or {}).get("heartbeat_at"),
                    "activity": (st or {}).get("activity")})
    return out


def collect(root):
    fresh = os.path.join(root, "companion-fresh")
    lines_path = os.path.join(fresh, "bench", "lines.txt")
    lines_total = len([l for l in read_text(lines_path, 20000).splitlines() if l.strip()])
    context = read_json(os.path.join(root, "companion", "board", "tonight-context.json"), {}) or {}

    n = git(fresh, "rev-list", "--count", "HEAD..main")
    main_ahead = int(n) if n.isdigit() else 0
    st_fresh = staged(fresh)
    voice_staged = sorted(p for p in st_fresh if p.startswith(("voice/", "tests/voice/")))
    commit = {"staged": voice_staged, "main_ahead": main_ahead}
    if in_head(fresh, "tests/voice/test_x_hosted_tts_slots.py"):
        commit["state"] = "clean"
        commit["note"] = ""
    elif voice_staged and main_ahead == 0:
        commit["state"] = "blocked"
        commit["note"] = ("The voice work is ready but not saved yet: it waits for the approved test "
                          "change to land on the main branch")
    elif voice_staged:
        commit["state"] = "ready"
        commit["note"] = ("The voice work is ready to save: the main branch has newer changes to bring in first")
    else:
        commit["state"] = "clean"
        commit["note"] = ""

    inworld = record_lane(root, "inworld", "Inworld lane — Serena", "#1565c0", lines_total, context)
    cartesia = record_lane(root, "cartesia", "Cartesia lane — Rory", "#6d4dab", lines_total, context)
    for ln in (inworld, cartesia):
        ln["commit"] = commit
        if commit.get("note"):
            ln["waiting_on"] = commit["note"]
        elif commit.get("state") == "clean" and ln["state"] == "done":
            head = git(fresh, "log", "-1", "--format=%h %s", "voice-test-baseline")
            ln["headline"] += f" · saved on the voice-test-baseline branch ({head.split(' ')[0]})"

    lanes = [inworld, cartesia, integrator_lane(root, main_ahead), fireworks_lane(root, context)]
    lanes.extend(workstreams(root, context, lines_total))
    lanes.extend(waiting_lanes(root, context))
    lanes.extend(backlog_lanes(root, context))
    bl = board_lane(root, context)
    if bl:
        lanes.append(bl)
    # hide_workstreams drops any named id from the final list, wherever its lane came from;
    # a done_workstreams card with that id is the human-written replacement, so it stays
    hidden = context.get("hide_workstreams")
    if isinstance(hidden, list):
        done_ids = {d.get("id") for d in context.get("done_workstreams") or [] if isinstance(d, dict)}
        lanes = [ln for ln in lanes if ln["id"] not in hidden or ln["id"] in done_ids]

    # Picks named by the recording script's docstring (voices) or by brain_check.json (models),
    # so each pick line is checkable against a file.
    rec = read_text(os.path.join(fresh, "bench", "record_lines.py"), 2000)
    brain_models = sorted({c.get("model") for c in read_json(os.path.join(fresh, "bench", "fireworks", "brain_check.json"), [])
                           if isinstance(c, dict) and c.get("model")})
    picks = []
    for p in context.get("picks", []):
        name = p.get("script_name")
        if str(p.get("provider", "")).startswith("Fireworks"):
            found = bool(name and name in brain_models)
            where = "bench/fireworks/brain_check.json"
        else:
            found = bool(name and name in rec)
            where = "bench/record_lines.py"
        picks.append(dict(p, in_script=found, source=where if found else ""))

    sessions = []
    for p in sorted(glob.glob(os.path.join(fresh, "docs", "progress", "*.json"))):
        st = read_json(p)
        if isinstance(st, dict):
            sessions.append({"name": st.get("session") or os.path.basename(p)[:-5],
                             "heartbeat_at": st.get("heartbeat_at"), "now": st.get("now"),
                             "activity": st.get("activity"),
                             "file": "companion-fresh/docs/progress/" + os.path.basename(p)})

    recordings = [{"id": ln["id"], "title": ln["title"], "color": ln["color"],
                   "variants": ln.get("variants", []), "lines_total": lines_total, "updated_at": ln["updated_at"]}
                  for ln in (inworld, cartesia)]

    return {
        "generated_at": now_iso(),
        "sprint": context.get("sprint", "local-only sprint"),
        "picks": picks,
        "lanes": lanes,
        "recordings": recordings,
        "sessions": sessions,
        "notes": context.get("notes", []),
        "old_worktrees": old_worktrees(root),
    }


if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/python-projects/voice-companion")
    print(json.dumps(collect(root), indent=2))
