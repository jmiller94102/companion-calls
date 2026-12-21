"""Record the 14 test lines on Inworld (Serena) and Cartesia (Rory) for the expressive voice test.

Reads keys from the checkout's .env (never printed or logged; every message is scrubbed) and
writes WAV clips + timings.json under bench/inworld/ and bench/cartesia/ (or --out-dir).
Usage: .venv/bin/python tests/voice/record_lines.py inworld|cartesia [--only N] [--variant name]
        [--force] [--speed F] [--variant-name name] [--out-dir DIR]
  Cartesia --speed F sends generation_config.speed (0.6-1.5) with --variant-name (default
  "slow") as the folder/timings variant for the plain lines, leaving earlier clips untouched.
  --out-dir DIR writes audio/<variant>/lineNN.wav and timings.json under DIR (relative to the
  checkout root, or absolute) instead of bench/<provider>/, so a re-record never touches the
  earlier clips or their timings.json.
"""
import argparse
import base64
import io
import json
import pathlib
import re
import sys
import time
import wave

import httpx
from dotenv import dotenv_values

ROOT = pathlib.Path(__file__).resolve().parents[2]
LINES_PATH = ROOT / "bench/lines.txt"
ENV = dotenv_values(ROOT / ".env")
SECRETS = [v for k, v in ENV.items() if k and k.endswith("_API_KEY") and v]
SAMPLE_RATE = 24000
TAG = re.compile(r"<([a-z]+)>")


def load_lines(path=LINES_PATH):
    return [l.strip() for l in pathlib.Path(path).read_text().splitlines() if l.strip()]


def scrub(text):
    for s in SECRETS:
        text = text.replace(s, "[REDACTED]")
    return text


def plain(text):
    return re.sub(r"\s+", " ", TAG.sub(" ", text)).strip()


# ---------------- Inworld (TTS-2 audio markup: [takes a breath in]/[sigh]/[chuckle]/[laugh], [direction]) ----------------
def inworld_tagged(text, laugh=False):
    if not TAG.search(text):
        return None  # nothing to tag: same as plain
    out = text
    for tag in ("sigh", "chuckle", "breathe", "laugh"):
        word = "laugh" if (tag == "chuckle" and laugh) else tag
        out = out.replace(f"<{tag}>", f" [{word}] ")
    return re.sub(r"\s+", " ", out).strip()


INWORLD_DIRECTIONS = {
    1: "[warm and welcoming]", 2: "[gentle and curious]", 3: "[soft and sympathetic]",
    4: "[bright and delighted]", 5: "[amused and light]", 6: "[calm and reassuring]",
    7: "[kind and unhurried]", 8: "[warm and clear]", 9: "[warm and unhurried]",
    10: "[gentle and a little puzzled]", 11: "[soft and concerned]", 12: "[warm and fond]",
    13: "[calm and soothing]", 14: "[warm and proud]",
}


def inworld_directed(n, text):
    body = inworld_tagged(text, laugh=True) or plain(text)
    return f"{INWORLD_DIRECTIONS[n]} {body}"


# ---------------- Cartesia (inline markup: [laughter], <break time="...ms"/> ) ----------------
CARTESIA_BREAKS = {"sigh": 600, "breathe": 600, "chuckle": 500}


def cartesia_tagged(text):
    if not TAG.search(text):
        return None
    out = text
    for tag, ms in CARTESIA_BREAKS.items():
        if tag == "chuckle":
            out = out.replace("<chuckle>", " [laughter] ")
        else:
            out = out.replace(f"<{tag}>", f' <break time="{ms}ms"/> ')
    return re.sub(r"\s+", " ", out).strip()


def wav_bytes(pcm, rate=SAMPLE_RATE):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def inworld_call(text):
    key = ENV.get("INWORLD_API_KEY")
    payload = {
        "text": text,
        "voiceId": ENV.get("INWORLD_VOICE") or "Serena",
        "modelId": ENV.get("INWORLD_MODEL") or "inworld-tts-2",
        "audioConfig": {"audioEncoding": "PCM", "sampleRateHertz": SAMPLE_RATE},
        "deliveryMode": ENV.get("INWORLD_DELIVERY_MODE") or "BALANCED",
    }
    headers = {"Authorization": f"Basic {key}", "Content-Type": "application/json"}
    t0 = time.perf_counter()
    r = httpx.post("https://api.inworld.ai/tts/v1/voice", json=payload, headers=headers, timeout=180)
    elapsed = time.perf_counter() - t0
    if r.status_code != 200:
        raise RuntimeError(f"inworld HTTP {r.status_code}: {scrub(r.text[:500])}")
    body = r.json()
    pcm = base64.b64decode(body["audioContent"])
    return pcm, elapsed


def cartesia_payload(text, speed=None, env=ENV):
    payload = {
        "model_id": env.get("CARTESIA_MODEL") or "sonic-3.6",
        "transcript": text,
        "voice": {"mode": "id", "id": env.get("CARTESIA_VOICE_ID")},
        "output_format": {"container": "wav", "encoding": "pcm_s16le", "sample_rate": SAMPLE_RATE},
        "language": "en",
    }
    if speed is not None:
        payload["generation_config"] = {"speed": speed}
    return payload


def resolve_out_dir(provider, out_dir=None, root=ROOT):
    if out_dir:
        p = pathlib.Path(out_dir)
        return p if p.is_absolute() else pathlib.Path(root) / p
    return pathlib.Path(root) / "bench" / provider


def cartesia_call(text, speed=None):
    key = ENV.get("CARTESIA_API_KEY")
    payload = cartesia_payload(text, speed)
    headers = {"X-API-Key": key, "Cartesia-Version": "2026-03-01", "Content-Type": "application/json"}
    t0 = time.perf_counter()
    r = httpx.post("https://api.cartesia.ai/tts/bytes", json=payload, headers=headers, timeout=180)
    elapsed = time.perf_counter() - t0
    if r.status_code != 200:
        raise RuntimeError(f"cartesia HTTP {r.status_code}: {scrub(r.text[:500])}")
    with wave.open(io.BytesIO(r.content), "rb") as w:
        pcm = w.readframes(w.getnframes())
    return pcm, elapsed


def plan(provider, lines=None):
    """Yield (variant, line_no, text) tuples."""
    for n, line in enumerate(load_lines() if lines is None else lines, 1):
        yield "plain", n, plain(line)
        if provider == "inworld":
            tagged = inworld_tagged(line)
            if tagged:
                yield "tagged", n, tagged
            if n == 5:  # cover [laugh] too
                yield "tagged_laugh", n, inworld_tagged(line, laugh=True)
            yield "directed", n, inworld_directed(n, line)
        else:
            tagged = cartesia_tagged(line)
            if tagged:
                yield "tagged", n, tagged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("provider", choices=["inworld", "cartesia"])
    ap.add_argument("--only", type=int, default=None)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--speed", type=float, default=None, help="Cartesia generation_config.speed")
    ap.add_argument("--variant-name", default="slow",
                    help="folder/timings variant for plain lines when --speed is set")
    ap.add_argument("--out-dir", default=None,
                    help="write audio/ and timings.json here instead of bench/<provider>/")
    args = ap.parse_args()
    provider = args.provider
    if args.speed is not None and provider != "cartesia":
        ap.error("--speed is Cartesia only")
    out_dir = resolve_out_dir(provider, args.out_dir)
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    timings_path = out_dir / "timings.json"
    timings = json.loads(timings_path.read_text()) if timings_path.exists() else []
    done = {(t["variant"], t["line"]) for t in timings if t.get("ok")}
    call = inworld_call if provider == "inworld" else cartesia_call
    for variant, n, text in plan(provider):
        if provider == "cartesia" and args.speed is not None and variant == "plain":
            variant = args.variant_name
        if args.only and n != args.only:
            continue
        if args.variant and variant != args.variant:
            continue
        if (variant, n) in done and not args.force:
            continue
        try:
            if provider == "cartesia" and args.speed is not None:
                pcm, elapsed = call(text, speed=args.speed)
            else:
                pcm, elapsed = call(text)
            audio_sec = len(pcm) / (2 * SAMPLE_RATE)
            path = audio_dir / variant / f"line{n:02d}.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(wav_bytes(pcm))
            try:
                shown = str(path.relative_to(ROOT))
            except ValueError:
                shown = str(path)
            rec = {"variant": variant, "line": n, "text": text, "ok": True,
                   "request_sec": round(elapsed, 3), "audio_sec": round(audio_sec, 3),
                   "bytes": len(pcm), "file": shown}
            if provider == "cartesia":
                rec["speed"] = args.speed if args.speed is not None else 1.0
            print(f"{provider} {variant} line{n:02d}: {elapsed:.2f}s req, {audio_sec:.2f}s audio")
        except Exception as e:  # scrubbed, never the key
            rec = {"variant": variant, "line": n, "text": text, "ok": False, "error": scrub(str(e))[:300]}
            print(f"{provider} {variant} line{n:02d}: FAILED {rec['error']}")
        timings = [t for t in timings if not (t["variant"] == variant and t["line"] == n)] + [rec]
        timings.sort(key=lambda t: (t["variant"], t["line"]))
        timings_path.write_text(json.dumps(timings, indent=1))
        time.sleep(0.3)
    ok = sum(1 for t in timings if t.get("ok"))
    print(f"{provider}: {ok} ok of {len(timings)} recorded")


if __name__ == "__main__":
    main()
