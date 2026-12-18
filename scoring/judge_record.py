"""Record the judge's replies for the B5 labeled set once (DECISIONS 2026-12-17 budget note).

    python -m scoring.judge_record [--limit N]

Asks the judge model (scoring/judge.py model_name(): qwen/qwen3.8-27b on Groq, the TEST key
from the environment, never Llama or gpt-oss) about each call in tests/scoring/b5_labels.json,
paced at most 10 requests a minute, and saves the raw replies to
tests/scoring/recorded/b5_judge.json together with the model name, the rubric version and the
rubric sha256, so a reply recorded for another model or another rubric is never replayed. The
locked check (tests/scoring/test_b5_judge.py) replays this file three times offline.
"""
import argparse
import json
import pathlib
import time

from dotenv import load_dotenv

from db import contract
from scoring import judge

LABELS = pathlib.Path(__file__).parent.parent / "tests/scoring/b5_labels.json"
RECORDED = pathlib.Path(__file__).parent.parent / "tests/scoring/recorded/b5_judge.json"
SECONDS_BETWEEN = 6.5  # 10 requests a minute at most
RETRIES = 6
MAX_TOKENS = 800  # the reply is one small JSON object; qwen's output limit is 1000 a minute


def prompt_for(call: dict, conn=None) -> str:
    """The judge's user message for one labeled call: instructions, rubric and the call.
    Seed calls go through judge._prompt (the live judge's own prompt: turns, moves, goals and
    the resident's memory store from the database); fixture calls use their own memory field."""
    if call["source"] != "fixture":
        body = judge._prompt(conn, call["call_id"])
    else:
        body = judge.build_prompt(call["turns"], call.get("moves", []), [], call.get("memory") or {})
    return judge.INSTRUCTIONS + "\n\n" + judge.rubric_text() + "\n\n" + body


def record(limit: int | None = None) -> dict:
    load_dotenv(contract.ROOT / ".env")
    contract.assert_data_mode()  # the entry point's guard and one startup line
    labels = json.loads(LABELS.read_text())
    saved = {"model": judge.model_name(), "rubric_version": judge.RUBRIC_VERSION,
             "rubric_sha256": judge.rubric_sha(), "replies": {}}
    if RECORDED.exists():
        old = json.loads(RECORDED.read_text())
        if old.get("model") == saved["model"] and old.get("rubric_sha256") == saved["rubric_sha256"]:
            saved["replies"] = old.get("replies", {})
    calls = [c for c in labels["calls"] if c["id"] not in saved["replies"]]
    if limit is not None:
        calls = calls[:limit]
    import litellm
    litellm.drop_params = True  # gemini-3.5-flash-lite refuses temperature; groq accepts it
    with contract.connect() as conn:
        for n, call in enumerate(calls):
            if n:
                time.sleep(SECONDS_BETWEEN)
            for attempt in range(RETRIES):
                try:
                    prompt = prompt_for(call, conn)
                except LookupError as error:  # the fake DB must hold every seed call
                    raise SystemExit(f"judge_record: {error}") from error
                try:
                    reply = litellm.completion(model=saved["model"], temperature=0,
                                               max_tokens=MAX_TOKENS, messages=[
                                                   {"role": "user", "content": prompt}])
                    text = reply.choices[0].message.content or ""
                    if "{" not in text:
                        raise ValueError("no JSON object in the reply")
                    saved["replies"][call["id"]] = text
                    break
                except Exception as error:  # a rate limit waits; anything else is retried too
                    if attempt == RETRIES - 1:
                        raise
                    print(f"judge_record: {call['id']} attempt {attempt + 1} failed: {error}",
                          flush=True)
                    time.sleep(30)
            RECORDED.write_text(json.dumps(saved, indent=1))
            print(f"judge_record: {call['id']} recorded ({len(saved['replies'])} of "
                  f"{len(labels['calls'])})", flush=True)
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    saved = record(args.limit)
    print(f"judge_record: {len(saved['replies'])} replies for {saved['model']}, "
          f"rubric {saved['rubric_sha256'][:12]}")


if __name__ == "__main__":
    main()
