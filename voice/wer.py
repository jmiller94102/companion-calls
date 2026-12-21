"""Word error sampling against a person's transcript, reported per provider (plain code).

Staged development plan, "Call scorecard and evaluation kit", task 3: word error per sampled
call, error rate reported per provider. No model, no network: a person listens to a sampled
call's recording and types what she said; this compares that reference transcript with the
speech-to-text transcript saved in the call's turns (the resident's turns, in order).

How a sample works:

    python -m voice.wer sample --n 5          # picks 5 saved calls (seed 1234) into
                                              # logs/scorecard/wer_samples/
    (a person listens and fixes <call_id>.txt: the speech-to-text draft is a starting point;
     lines starting with # are notes and ignored)
    python -m voice.wer score                 # word error for each sample, appended to
                                              # logs/scorecard/word_errors.jsonl
    python -m voice.wer report                # error rate per provider

A sample file <call_id>.txt holds optional notes (`# provider: deepgram`) and the person's
transcript. The provider is the `# provider:` note when present, else STT_PROVIDER at
scoring time (the listening setting in use; today deepgram). Per-call results carry the
provider so the report groups calls by it. Task 4 (the provider the traffic dial actually
used on that call) waits on the dial's provider log; until then the note is the source.

Word error (WER) = (substitutions + deletions + insertions) / reference words, from the
usual edit-distance alignment. Both texts go through one fixed normalizer: lower case,
curly apostrophes straightened, punctuation dropped, words split on anything that is not a
letter, a digit or an apostrophe inside a word. Numbers stay as written (the person should
type the digits they hear). A call with no reference words is skipped, not scored as 0.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import statistics
import sys
from pathlib import Path

from db import contract

VERSION = 1
KIND = "word_error"
SEED = 1234
HER = str(contract.Speaker.RESIDENT)
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")


def out_dir() -> Path:
    configured = os.environ.get("SCORECARD_DIR", "").strip()
    return Path(configured) if configured else contract.ROOT / "logs" / "scorecard"


def samples_dir() -> Path:
    return out_dir() / "wer_samples"


def results_path() -> Path:
    return out_dir() / "word_errors.jsonl"


def normalize(text: str) -> list[str]:
    """Words for comparison: lower case, punctuation dropped, contractions kept whole."""
    lowered = str(text or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    return _WORD.findall(lowered)


def align(ref: list[str], hyp: list[str]) -> tuple[int, int, int]:
    """(substitutions, deletions, insertions) turning ref into hyp by edit distance."""
    n, m = len(ref), len(hyp)
    # table[i][j] = fewest edits to turn ref[:i] into hyp[:j]
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        table[i][0] = i
    for j in range(m + 1):
        table[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            table[i][j] = min(table[i - 1][j] + 1,        # deletion of ref[i-1]
                              table[i][j - 1] + 1,        # insertion of hyp[j-1]
                              table[i - 1][j - 1] + cost)  # match or substitution
    # walk back from (n, m) and count each kind of edit
    subs = dels = ins = 0
    i, j = n, m
    while i > 0 or j > 0:
        cost = 0 if i > 0 and j > 0 and ref[i - 1] == hyp[j - 1] else 1
        if i > 0 and j > 0 and table[i][j] == table[i - 1][j - 1] + cost:
            subs += cost
            i, j = i - 1, j - 1
        elif i > 0 and table[i][j] == table[i - 1][j] + 1:
            dels += 1
            i -= 1
        else:
            ins += 1
            j -= 1
    return subs, dels, ins


def word_error(reference: str, hypothesis: str) -> dict:
    """Word error of one transcript against the person's reference transcript."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        return {"ref_words": 0, "hyp_words": len(hyp), "substitutions": 0, "deletions": 0,
                "insertions": 0, "errors": 0, "wer": None}
    subs, dels, ins = align(ref, hyp)
    errors = subs + dels + ins
    return {"ref_words": len(ref), "hyp_words": len(hyp), "substitutions": subs,
            "deletions": dels, "insertions": ins, "errors": errors, "wer": errors / len(ref)}


def her_transcript(turns) -> str:
    """What speech-to-text saved for her: the resident turns' text, in turn order."""
    rows = [dict(t) for t in (turns or []) if str(t.get("speaker", "")) == HER]
    if rows and all(t.get("turn_no") is not None for t in rows):
        rows.sort(key=lambda t: t["turn_no"])
    return " ".join(str(t.get("text", "")).strip() for t in rows if str(t.get("text", "")).strip())


def score_sample(call_id: str, reference: str, turns, provider: str) -> dict:
    """One sampled call's word error line."""
    result = word_error(reference, her_transcript(turns))
    return {"v": VERSION, "kind": KIND,
            "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "call_id": str(call_id), "provider": str(provider), **result}


# ---------- sample files ----------

def parse_sample(text: str) -> tuple[str | None, str]:
    """(provider note or None, the person's transcript) from a sample file's text."""
    provider, body = None, []
    for line in str(text).splitlines():
        if line.lstrip().startswith("#"):
            note = line.lstrip()[1:].strip()
            if note.lower().startswith("provider:"):
                provider = note.split(":", 1)[1].strip().lower() or None
            continue
        body.append(line)
    return provider, "\n".join(body).strip()


def write_sample(call_id: str, provider: str, draft: str, call: dict | None = None,
                 path: Path | None = None) -> Path:
    """Write one sample file for a person to listen and fix; never overwrites an existing one."""
    target = Path(path) if path is not None else samples_dir() / f"{call_id}.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return target
    header = [f"# provider: {provider}", f"# call: {call_id}"]
    if call:
        if call.get("audio_path"):
            header.append(f"# audio: {call['audio_path']}")
        if call.get("scheduled_at") is not None:
            header.append(f"# call date: {call['scheduled_at']}")
    header += [
        "#",
        "# Word error sample. Listen to the recording and make the text below match what she",
        "# really said, word for word (lines starting with # are notes and ignored).",
        "# The draft below is what speech-to-text saved; fix it, do not start from scratch.",
    ]
    target.write_text("\n".join(header) + "\n" + (draft.strip() + "\n" if draft else ""),
                      encoding="utf-8")
    return target


def read_sample(path: Path) -> tuple[str | None, str]:
    return parse_sample(Path(path).read_text(encoding="utf-8"))


def pick_calls(call_ids, n: int, seed: int = SEED) -> list[str]:
    """A deterministic sample of up to n call ids, shuffled with the fixed seed."""
    ordered = sorted(str(c) for c in call_ids)
    if n >= len(ordered):
        chosen = list(ordered)
    else:
        chosen = random.Random(seed).sample(ordered, n)
    return chosen


def score_dir(directory: Path, turns_for, default_provider: str) -> list[dict]:
    """Score every <call_id>.txt in a directory. `turns_for(call_id)` returns the call's turn
    rows (or None when the call is unknown: that sample is skipped)."""
    results = []
    for path in sorted(Path(directory).glob("*.txt")):
        note, reference = read_sample(path)
        call_id = path.stem
        turns = turns_for(call_id)
        if turns is None:
            print(f"wer: {call_id}: no such saved call, skipped", file=sys.stderr)
            continue
        line = score_sample(call_id, reference, turns, note or default_provider)
        if line["wer"] is None:
            print(f"wer: {call_id}: empty reference transcript, skipped", file=sys.stderr)
            continue
        results.append(line)
    return results


def record(lines, path=None) -> Path:
    target = Path(path) if path is not None else results_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
    return target


def read_results(path=None) -> list[dict]:
    target = Path(path) if path is not None else results_path()
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def format_line(line: dict) -> str:
    return (f"word error call {line['call_id'][:8]} ({line['provider']}):"
            f" {line['wer'] * 100:.1f}% ({line['errors']} of {line['ref_words']} words:"
            f" {line['substitutions']} swapped, {line['deletions']} missed,"
            f" {line['insertions']} added)")


def report(lines) -> str:
    """Error rate per provider: calls, reference words, corpus WER, mean and median per call."""
    by_provider: dict[str, list[dict]] = {}
    for line in lines:
        if line.get("wer") is not None:
            by_provider.setdefault(line.get("provider") or "(not named)", []).append(line)
    if not by_provider:
        return "no word error samples scored yet"
    out = [f"{'provider':<12} {'calls':>5} {'words':>6} {'wer':>7} {'mean call':>10} {'median call':>12} {'worst call':>11}"]
    for provider in sorted(by_provider):
        rows = by_provider[provider]
        words = sum(r["ref_words"] for r in rows)
        errors = sum(r["errors"] for r in rows)
        wers = [r["wer"] for r in rows]
        out.append(f"{provider:<12} {len(rows):>5} {words:>6} {errors / words * 100:>6.1f}%"
                   f" {statistics.mean(wers) * 100:>9.1f}% {statistics.median(wers) * 100:>11.1f}%"
                   f" {max(wers) * 100:>10.1f}%")
    return "\n".join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--sample", action="store_true",
                       help="pick saved calls into sample files for a person to fix")
    group.add_argument("--score", action="store_true",
                       help="score every sample file in the samples folder")
    group.add_argument("--report", action="store_true", help="error rate per provider")
    parser.add_argument("--n", type=int, default=5, help="with --sample: how many calls")
    parser.add_argument("--seed", type=int, default=SEED, help="with --sample: shuffle seed")
    parser.add_argument("--dir", default=None, help="the samples folder (default: SCORECARD_DIR/wer_samples)")
    parser.add_argument("--data-source", choices=[str(s) for s in contract.DataSource],
                        default=None, help="with --sample: only calls of this data source")
    parser.add_argument("--provider", default=None,
                        help="with --sample: provider written in the sample (default: STT_PROVIDER)")
    parser.add_argument("--no-record", action="store_true",
                        help="with --score: print only, do not append to word_errors.jsonl")
    args = parser.parse_args(argv)

    if args.report:
        print(report(read_results()))
        return 0
    contract.assert_data_mode()  # every entry point calls the guard first and logs its one line
    if args.sample:
        from voice import providers
        provider = (args.provider or providers.stt_provider()).lower()
        with contract.connect() as conn:
            sql = ("select c.id, c.scheduled_at, c.audio_path from calls c"
                   " where exists (select 1 from turns t where t.call_id = c.id"
                   " and t.speaker = %s)")
            params = [HER]
            if args.data_source:
                sql += " and c.data_source = %s"
                params.append(str(args.data_source))
            calls = {str(r["id"]): dict(r) for r in conn.execute(sql, params).fetchall()}
            chosen = pick_calls(calls, args.n, args.seed)
            if not chosen:
                print("no saved calls with her turns to sample", file=sys.stderr)
                return 1
            directory = Path(args.dir) if args.dir else samples_dir()
            for call_id in chosen:
                draft = her_transcript(conn.execute(
                    "select turn_no, speaker, text from turns where call_id = %s order by turn_no",
                    [call_id]).fetchall())
                path = write_sample(call_id, provider, draft, calls[call_id],
                                    path=directory / f"{call_id}.txt")
                print(f"sample {path}")
        return 0
    # --score
    from voice import providers
    directory = Path(args.dir) if args.dir else samples_dir()

    def turns_for(call_id):
        with contract.connect() as conn:
            call = conn.execute("select id from calls where id = %s", [call_id]).fetchone()
            if call is None:
                return None
            return [dict(r) for r in conn.execute(
                "select turn_no, speaker, text from turns where call_id = %s order by turn_no",
                [call_id]).fetchall()]

    lines = score_dir(directory, turns_for, providers.stt_provider())
    for line in lines:
        print(format_line(line))
    if lines and not args.no_record:
        record(lines)
    return 0 if lines else 1


if __name__ == "__main__":
    raise SystemExit(main())
