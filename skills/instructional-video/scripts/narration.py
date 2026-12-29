#!/usr/bin/env python3
"""
narration.py — offline voiceover for a storyboard.json using Chotu-TTS v0.3.

Run with the chotu venv's python:
    ~/Desktop/instructional-video/.venv/bin/python narration.py --spec storyboard.json [--voice af_heart]

What it does
  1. Synthesizes frames[i].narration → narration/NN-<frame id>.wav (24 kHz mono s16)
  2. Sizes every frame: durationSec = max(minSec, lead + speech + tail), rounded up to 0.1 s
     (an explicit frames[i].durationSec is respected if it is long enough)
  3. Writes the durations back into storyboard.json (source of truth)
  4. Writes narration/timeline.json  ({frames:[{id,start,duration,speech,wav}], total, voice})
  5. Lays every line at its scene start (+lead) into ONE narration/narration.wav that
     spans the whole video — this is the file `hv.mjs attach` gives to html-video,
     whose exporter mixes it under the picture (ffmpeg amix) and cuts at video end.

English only (the model's 8 voices are US/UK English).
"""
from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np

SR = 24000
VOICES = ["af_heart", "af_bella", "af_nicole", "am_fenrir", "am_michael", "am_adam", "bf_emma", "bm_lewis"]


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getframerate() == SR and wf.getnchannels() == 1 and wf.getsampwidth() == 2, path
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def write_wav(path: Path, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="path to storyboard.json")
    ap.add_argument("--voice", default=None, help="voice name (default: spec.voice or af_heart)")
    ap.add_argument("--out-dir", default=None, help="default: <spec dir>/narration")
    ap.add_argument("--lead", type=float, default=None, help="silence before each line, sec (default 0.35)")
    ap.add_argument("--tail", type=float, default=None, help="silence after each line, sec (default 0.55)")
    ap.add_argument("--min-sec", type=float, default=None, help="minimum frame duration, sec (default spec.minSec or 3)")
    ap.add_argument("--onnx-model", default="int8_mm", choices=["int8_mm", "int8_all", "fp32"])
    ap.add_argument("--no-writeback", action="store_true", help="do not update durationSec in storyboard.json")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text())

    voice = args.voice or spec.get("voice") or "af_heart"
    if voice not in VOICES:
        print(f"warning: '{voice}' is not one of the 8 built-in voices {VOICES}; the timbre falls back to the G2P accent default.", file=sys.stderr)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else spec_dir / "narration"
    out_dir.mkdir(parents=True, exist_ok=True)

    audio_cfg = spec.get("audio") or {}
    lead = args.lead if args.lead is not None else float(audio_cfg.get("leadSec", 0.35))
    tail = args.tail if args.tail is not None else float(audio_cfg.get("tailSec", 0.55))
    default_min = args.min_sec if args.min_sec is not None else float(spec.get("minSec", 3.0))
    gap = float(audio_cfg.get("gapSec", 0.3))

    # --- load model lazily (downloads ~1 MB from HF Hub on first run, then cached in ~/.cache/chotu-tts)
    from chotu_tts import OnnxBackend, get_onnx_model_path, get_vocab_path, get_voice_path

    tts = OnnxBackend(model_path=get_onnx_model_path(args.onnx_model), vocab_path=get_vocab_path())
    voice_path = str(get_voice_path(voice))

    frames = spec.get("frames", [])
    if not frames:
        print("storyboard has no frames[]", file=sys.stderr)
        return 2

    timeline = []
    start = 0.0
    for i, f in enumerate(frames):
        fid = f.get("id") or f"frame_{i + 1}"
        text = (f.get("narration") or "").strip()
        speech = 0.0
        wav_name = None
        if text:
            audio = np.asarray(tts.synthesize(text, voice=voice, voice_path=voice_path), dtype=np.float32).reshape(-1)
            speech = len(audio) / SR
            wav_name = f"{i + 1:02d}-{fid}.wav"
            write_wav(out_dir / wav_name, audio)
        else:
            # no narration for this frame → just hold it on screen
            speech = 0.0

        min_sec = float(f.get("minSec", default_min))
        needed = (lead + speech + (tail if text else 0.0)) if text else 0.0
        dur = max(min_sec, needed)
        if f.get("durationSec") is not None:
            dur = max(float(f["durationSec"]), needed)
        dur = round(float(np.ceil(dur * 10 - 1e-9) / 10), 1)

        timeline.append({"id": fid, "start": round(start, 3), "duration": dur, "speech": round(speech, 3), "wav": wav_name})
        start = round(start + dur, 3)

    total = round(start, 3)
    timeline_doc = {
        "voice": voice,
        "lead": lead,
        "tail": tail,
        "total": total,
        "frames": timeline,
        "narration_wav": "narration.wav",
    }

    # --- write back durations so the visuals hold for the voice
    for f, t in zip(frames, timeline):
        f["durationSec"] = t["duration"]
        if not f.get("id"):
            f["id"] = t["id"]
    spec["voice"] = voice
    if not args.no_writeback:
        spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")

    # --- full-length single narration track, scene-synced
    n_total = int(round(total * SR))
    track = np.zeros(n_total, dtype=np.float32)
    for t in timeline:
        if not t["wav"]:
            continue
        clip = read_wav(out_dir / t["wav"])
        at = int(round((t["start"] + lead) * SR))
        end = min(n_total, at + len(clip))
        if end <= at:
            continue
        track[at:end] += clip[: end - at]
    # guard against clipping when lines are dense
    peak = float(np.max(np.abs(track))) if n_total else 0.0
    if peak > 0.98:
        track *= 0.98 / peak
    write_wav(out_dir / "narration.wav", track)
    (out_dir / "timeline.json").write_text(json.dumps(timeline_doc, indent=2) + "\n")

    print(f"voice={voice}  frames={len(timeline)}  total={total:.1f}s  -> {out_dir / 'narration.wav'}")
    print(f"{'frame':<16}{'start':>8}{'dur':>8}{'speech':>8}  wav")
    for t in timeline:
        print(f"{t['id']:<16}{t['start']:>8.1f}{t['duration']:>8.1f}{t['speech']:>8.2f}  {t['wav'] or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
