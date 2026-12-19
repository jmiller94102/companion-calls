"""Measure how steady the companion's voice is from sentence to sentence in a recorded reply.

    python scripts/voice_consistency.py WAV [WAV ...] [--json-out SUMMARY.json] [--quiet]

Reads a 16-bit mono WAV (the tap in voice/testing/tts_tap.py writes one per call, with a
JSON sidecar of sentence boundaries; scripts/voice_ab.py writes the same pair). Without a
sidecar, sentences are split at silence gaps of 180 ms or more.

Per sentence: median pitch (F0, autocorrelation, 60-400 Hz, voiced 40 ms frames), that
median in semitones relative to the call's own median pitch, the sentence's pitch range
(10th-90th percentile, semitones), pace (characters without spaces per second of voiced
speech, from the sidecar text) and loudness (RMS dBFS of voiced frames).
Per call: pitch spread = standard deviation across sentences of the median-pitch offset
(semitones), pitch span = max - min, pace spread = SD of pace (chars/s), and the number of
outlier sentences more than 2.5 semitones from the call median.

A voice read as one person typically stays near or under ~1.5 semitones of pitch spread;
sentences generated one at a time without context often show 3 or more.
"""
import argparse
import json
import math
import sys
import wave
from pathlib import Path

import numpy as np

OUTLIER_ST = 2.5


def read_wav(path):
    """(float samples in [-1, 1], sample_rate) from a 16-bit mono WAV."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise SystemExit(f"{path}: expected 16-bit mono PCM, got {w.getsampwidth() * 8}-bit "
                             f"with {w.getnchannels()} channels")
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0, rate


def f0_track(samples, rate, win_s=0.04, hop_s=0.01, fmin=60.0, fmax=400.0,
             gate_db=-38.0, voicing=0.5):
    """Per-frame F0 in Hz (NaN where unvoiced/silent), RMS in dBFS, frame centre times (s)."""
    win, hop = int(rate * win_s), int(rate * hop_s)
    n = len(samples)
    if n < win:
        return np.array([]), np.array([]), np.array([])
    min_lag, max_lag = int(rate / fmax), int(rate / fmin)
    size = 1
    while size < 2 * win:
        size *= 2
    lags = np.arange(win)
    unbias = win / np.maximum(win - lags, 1)  # keep the autocorrelation from favouring short lags
    gate = 10 ** (gate_db / 20.0)
    f0s, rmss, times = [], [], []
    for start in range(0, n - win + 1, hop):
        frame = samples[start:start + win]
        rms = float(np.sqrt(np.mean(frame * frame)))
        times.append((start + win / 2) / rate)
        rmss.append(20 * math.log10(rms) if rms > 0 else -120.0)
        if rms < gate:
            f0s.append(float("nan"))
            continue
        frame = frame - frame.mean()
        spec = np.fft.rfft(frame, size)
        ac = np.fft.irfft(spec * np.conj(spec), size)[:win] * unbias
        if ac[0] <= 0:
            f0s.append(float("nan"))
            continue
        ac = ac / ac[0]
        seg = ac[min_lag:max_lag]
        if seg.size < 3:
            f0s.append(float("nan"))
            continue
        peaks = [i for i in range(1, seg.size - 1)
                 if seg[i] >= seg[i - 1] and seg[i] >= seg[i + 1] and seg[i] >= voicing]
        if not peaks:
            f0s.append(float("nan"))
            continue
        best = max(seg[i] for i in peaks)
        # the shortest lag whose peak is nearly as strong as the best: avoids picking the
        # double period (an octave too low)
        pick = next(i for i in peaks if seg[i] >= 0.9 * best)
        a, b, c = ac[min_lag + pick - 1], ac[min_lag + pick], ac[min_lag + pick + 1]
        denom = a - 2 * b + c
        shift = 0.5 * (a - c) / denom if denom else 0.0
        lag = min_lag + pick + shift
        f0s.append(rate / lag)
    return np.array(f0s), np.array(rmss), np.array(times)


def sentences_from_sidecar(wav_path, rate, total, context=None):
    """[(start_sample, end_sample, text or None)] from <wav>.json, or None if there is none.
    `context` (an int, or "last") keeps only the sentences of that turn context."""
    side = Path(str(wav_path) + ".json")
    if not side.is_file():
        alt = Path(wav_path).with_suffix(".json")
        side = alt if alt.is_file() else side
    if not side.is_file():
        return None, None
    data = json.loads(side.read_text())
    sentences = data.get("sentences", [])
    if context is not None and any("context_index" in s for s in sentences):
        indices = sorted({s["context_index"] for s in sentences})
        wanted = indices[-1] if context == "last" else int(context)
        sentences = [s for s in sentences if s.get("context_index") == wanted]
    out = []
    for s in sentences:
        start = int(s.get("offset_bytes", 0)) // 2
        length = int(s.get("audio_bytes", 0)) // 2
        if length > 0:
            out.append((start, min(start + length, total), s.get("text")))
    return out, data


def sentences_from_silence(samples, rate, gap_s=0.18, gate_db=-38.0, frame_s=0.02):
    """Split at silence runs of gap_s or more: [(start_sample, end_sample, None)]."""
    win = int(rate * frame_s)
    gate = 10 ** (gate_db / 20.0)
    voiced = []
    for start in range(0, len(samples) - win + 1, win):
        frame = samples[start:start + win]
        voiced.append(float(np.sqrt(np.mean(frame * frame))) >= gate)
    out, seg_start, last_voiced = [], None, None
    for i, v in enumerate(voiced):
        if v:
            if seg_start is None:
                seg_start = i
            elif last_voiced is not None and (i - last_voiced - 1) * frame_s >= gap_s:
                out.append((seg_start * win, (last_voiced + 1) * win, None))
                seg_start = i
            last_voiced = i
    if seg_start is not None:
        out.append((seg_start * win, (last_voiced + 1) * win, None))
    return out


def sd(values):
    return float(np.std(values, ddof=1)) if len(values) > 1 else 0.0


def analyse(wav_path, outlier_st=OUTLIER_ST, context=None):
    samples, rate = read_wav(wav_path)
    spans, sidecar = sentences_from_sidecar(wav_path, rate, len(samples), context=context)
    if not spans:
        spans = sentences_from_silence(samples, rate)
    rows = []
    for start, end, text in spans:
        seg = samples[start:end]
        f0, rms, _ = f0_track(seg, rate)
        voiced = f0[~np.isnan(f0)]
        row = {"text": text, "duration_s": round(len(seg) / rate, 3),
               "voiced_s": 0.0, "median_f0_hz": None, "range_st": None,
               "rms_db": None, "pace_cps": None, "f0": voiced}
        if voiced.size:
            med = float(np.median(voiced))
            p10, p90 = np.percentile(voiced, [10, 90])
            row["median_f0_hz"] = med
            row["range_st"] = float(12 * math.log2(p90 / p10)) if p10 > 0 else 0.0
            row["rms_db"] = float(np.median(rms[~np.isnan(f0)]))
            voiced_frames = int(voiced.size)
            row["voiced_s"] = round(voiced_frames * 0.01, 3)  # 10 ms hop
            chars = len("".join((text or "").split()))
            if chars and row["voiced_s"] > 0.05:
                row["pace_cps"] = round(chars / row["voiced_s"], 2)
        rows.append(row)
    medians = [r["median_f0_hz"] for r in rows if r["median_f0_hz"]]
    call_median = float(np.median(medians)) if medians else None
    for r in rows:
        r["rel_st"] = (float(12 * math.log2(r["median_f0_hz"] / call_median))
                       if r["median_f0_hz"] and call_median else None)
    rels = [r["rel_st"] for r in rows if r["rel_st"] is not None]
    paces = [r["pace_cps"] for r in rows if r["pace_cps"] is not None]
    ranges = [r["range_st"] for r in rows if r["range_st"] is not None]
    summary = {
        "wav": str(wav_path),
        "sample_rate": rate,
        "n_sentences": len(rows),
        "n_voiced_sentences": len(rels),
        "call_median_f0_hz": round(call_median, 1) if call_median else None,
        "pitch_spread_st": round(sd(rels), 2) if rels else None,
        "pitch_span_st": round(max(rels) - min(rels), 2) if rels else None,
        "outliers": sum(1 for v in rels if abs(v) > outlier_st),
        "pace_spread_cps": round(sd(paces), 2) if paces else None,
        "pace_cv": (round(sd(paces) / float(np.mean(paces)), 3)
                    if paces and np.mean(paces) else None),
        "mean_range_st": round(float(np.mean(ranges)), 2) if ranges else None,
        "mean_abs_rel_st": round(float(np.mean([abs(v) for v in rels])), 2) if rels else None,
        "settings": (sidecar or {}).get("settings"),
        "first_audio_ms": [s.get("first_audio_ms") for s in (sidecar or {}).get("sentences", [])],
    }
    return rows, summary


def _short(text, width=38):
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[:width - 1] + "…"


def print_report(rows, summary, quiet=False):
    if not quiet:
        print(f"\n{summary['wav']}  (median pitch {summary['call_median_f0_hz']} Hz, "
              f"{summary['n_sentences']} sentences)")
        print(f"{'#':>2}  {'F0 Hz':>6}  {'rel st':>6}  {'range st':>8}  {'ch/s':>5}  "
              f"{'RMS dB':>6}  {'dur s':>5}  text")
        for i, r in enumerate(rows):
            f0 = f"{r['median_f0_hz']:6.1f}" if r["median_f0_hz"] else "     -"
            rel = f"{r['rel_st']:+6.2f}" if r["rel_st"] is not None else "     -"
            rng = f"{r['range_st']:8.2f}" if r["range_st"] is not None else "       -"
            pace = f"{r['pace_cps']:5.2f}" if r["pace_cps"] is not None else "    -"
            rms = f"{r['rms_db']:6.1f}" if r["rms_db"] is not None else "     -"
            print(f"{i:>2}  {f0}  {rel}  {rng}  {pace}  {rms}  {r['duration_s']:5.2f}  "
                  f"{_short(r['text'])}")
    s = summary
    print(f"SUMMARY  pitch spread {s['pitch_spread_st']} st  (span {s['pitch_span_st']} st, "
          f"mean |offset| {s['mean_abs_rel_st']} st, outliers >{OUTLIER_ST} st: {s['outliers']})"
          f"  pace spread {s['pace_spread_cps']} ch/s (CV {s['pace_cv']})"
          f"  mean in-sentence range {s['mean_range_st']} st")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wavs", nargs="+", help="16-bit mono WAV file(s)")
    parser.add_argument("--json-out", help="write the per-call summaries as JSON here")
    parser.add_argument("--quiet", action="store_true", help="print only the SUMMARY lines")
    parser.add_argument("--context", help="only this turn of the sidecar: an index (0, 1, ...) "
                        "or 'last' (e.g. the reply, without the opening line)")
    args = parser.parse_args(argv)
    summaries = []
    for wav in args.wavs:
        rows, summary = analyse(wav, context=args.context)
        summaries.append(summary)
        print_report(rows, summary, quiet=args.quiet)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(summaries, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
