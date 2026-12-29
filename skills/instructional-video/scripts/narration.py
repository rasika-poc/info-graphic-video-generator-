#!/usr/bin/env python3
"""
narration.py — offline voiceover for a storyboard.json using Chotu-TTS or Sinhala TTS models.

Chotu:
    ~/Desktop/instructional-video/.venv/bin/python narration.py --spec storyboard.json [--voice af_heart]
Sinhala VITS:
    ~/Desktop/instructional-video/.venv-sinhala/bin/python narration.py --spec storyboard.json --engine coqui-sinhala-vits
Alternative F5 Sinhala:
    ~/Desktop/instructional-video/.venv-f5/bin/python narration.py --spec storyboard.json --engine f5-sinhala --ref-audio ref.wav --ref-text "..."

What it does
  1. Synthesizes frames[i].narration → narration/NN-<frame id>.wav (24 kHz mono s16)
  2. Sizes every frame: durationSec = max(minSec, lead + speech + tail), rounded up to 0.1 s
     (an explicit frames[i].durationSec is respected if it is long enough)
  3. Writes the durations back into storyboard.json (source of truth)
  4. Writes narration/timeline.json  ({frames:[{id,start,duration,speech,wav}], total, voice})
  5. Lays every line at its scene start (+lead) into ONE narration/narration.wav that
     spans the whole video — this is the file `hv.mjs attach` gives to html-video,
     whose exporter mixes it under the picture (ffmpeg amix) and cuts at video end.

"""
from __future__ import annotations

import argparse
import json
import re
import sys
import wave
from pathlib import Path
from typing import Callable

import numpy as np

SR = 24000
VOICES = ["af_heart", "af_bella", "af_nicole", "am_fenrir", "am_michael", "am_adam", "bf_emma", "bm_lewis"]
F5_MODEL_ID = "tharindumihi/tts-si-F5-TTS"
COQUI_SINHALA_MODEL_ID = "deathlegionteam/sinhala-tts-vits"
COQUI_SINHALA_SR = 16000
COQUI_MAX_INFERENCE_LEN = 2000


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


def load_f5_sinhala_synth(ref_audio: Path, ref_text: str) -> Callable[[str], np.ndarray]:
    try:
        from huggingface_hub import snapshot_download
        from f5_tts.infer.utils_infer import (
            infer_process,
            load_model,
            load_vocoder,
            preprocess_ref_audio_text,
        )
        from f5_tts.model import DiT
    except ImportError as exc:
        raise RuntimeError(
            "Sinhala F5-TTS dependencies are missing; install them in the dedicated F5 environment "
            "using references/f5-sinhala.md."
        ) from exc

    model_dir = Path(
        snapshot_download(
            repo_id=F5_MODEL_ID,
            allow_patterns=[
                "ckpts/f5_TTS/model_230000_reduced.pt",
                "ckpts/f5_TTS/vocab.txt",
            ],
        )
    )
    checkpoint = model_dir / "ckpts/f5_TTS/model_230000_reduced.pt"
    vocab = model_dir / "ckpts/f5_TTS/vocab.txt"
    vocoder = load_vocoder(vocoder_name="vocos", is_local=False, local_path=None)
    model_cfg = dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4)
    model = load_model(DiT, model_cfg, str(checkpoint), mel_spec_type="vocos", vocab_file=str(vocab))
    clean_ref_audio, clean_ref_text = preprocess_ref_audio_text(str(ref_audio), ref_text)

    def synthesize(text: str) -> np.ndarray:
        audio, sample_rate, _ = infer_process(
            clean_ref_audio,
            clean_ref_text,
            text,
            model,
            vocoder,
            prediction_model=None,
            mel_spec_type="vocos",
            speed=1.0,
        )
        if int(sample_rate) != SR:
            raise RuntimeError(f"Sinhala F5-TTS returned {sample_rate} Hz; expected {SR} Hz.")
        return np.asarray(audio, dtype=np.float32).reshape(-1)

    return synthesize


def load_coqui_sinhala_synth(speaker: str) -> Callable[[str], np.ndarray]:
    try:
        import torch
        from huggingface_hub import snapshot_download
        from safetensors.torch import load_file
        from scipy.signal import resample_poly
        import TTS.tts.utils.text.cleaners as cleaners_module
        from TTS.tts.configs.vits_config import VitsConfig
        from TTS.tts.models.vits import Vits
        from TTS.tts.utils.speakers import SpeakerManager
        from TTS.tts.utils.text import TTSTokenizer
        from TTS.utils.audio import AudioProcessor
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Sinhala VITS dependencies are missing; install them in the dedicated environment "
            "using references/sinhala-vits.md."
        ) from exc

    if not hasattr(cleaners_module, "sinhala_cleaners"):
        def sinhala_cleaners(text: str) -> str:
            text = re.sub(r"\s+", " ", text).strip()
            return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)

        cleaners_module.sinhala_cleaners = sinhala_cleaners

    model_dir = Path(
        snapshot_download(
            repo_id=COQUI_SINHALA_MODEL_ID,
            allow_patterns=[
                "config.json",
                "speakers.json",
                "sinhala_tts_vits_model.safetensors",
            ],
        )
    )
    config_path = model_dir / "config.json"
    speakers_path = model_dir / "speakers.json"
    weights_path = model_dir / "sinhala_tts_vits_model.safetensors"
    speakers = json.loads(speakers_path.read_text())
    if speaker not in speakers:
        available = ", ".join(speakers)
        raise ValueError(f"Unknown Sinhala VITS speaker '{speaker}'. Available speakers: {available}")

    config = VitsConfig()
    config.load_json(str(config_path))
    if int(config.audio.sample_rate) != COQUI_SINHALA_SR:
        raise RuntimeError(
            f"Sinhala VITS config uses {config.audio.sample_rate} Hz; expected {COQUI_SINHALA_SR} Hz."
        )
    config.speakers_file = str(speakers_path)
    audio_processor = AudioProcessor.init_from_config(config)
    tokenizer, inference_config = TTSTokenizer.init_from_config(config)
    speaker_manager = SpeakerManager.init_from_config(config)
    if speaker_manager is None or speaker_manager.num_speakers == 0:
        speaker_manager = SpeakerManager()
        speaker_manager.load_ids_from_file(str(speakers_path))

    model = Vits(inference_config, audio_processor, tokenizer, speaker_manager)
    model.load_state_dict(load_file(str(weights_path)), strict=False)
    model.eval()

    def synthesize(text: str) -> np.ndarray:
        word_count = max(1, len(text.split()))
        inference_config.model_args.max_inference_len = max(
            int(inference_config.model_args.max_inference_len),
            min(COQUI_MAX_INFERENCE_LEN, word_count * 40),
        )
        with torch.no_grad():
            outputs = model.synthesize(text, config=inference_config, speaker=speaker)
        audio = outputs.get("wav")
        if audio is None:
            raise RuntimeError("Sinhala VITS returned no waveform.")
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
        if peak > 1e-8:
            audio *= 0.95 / peak
        return np.asarray(resample_poly(audio, up=3, down=2), dtype=np.float32)

    return synthesize


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="path to storyboard.json")
    ap.add_argument("--engine", choices=["chotu", "f5-sinhala", "coqui-sinhala-vits"], default=None,
                    help="TTS engine (default: spec.ttsEngine or chotu)")
    ap.add_argument("--voice", default=None, help="voice name (default: spec.voice or af_heart)")
    ap.add_argument("--speaker", default=None, help="Coqui Sinhala speaker (default: spec.speaker or mettananda)")
    ap.add_argument("--ref-audio", default=None, help="F5-Sinhala reference recording you have rights to use")
    ap.add_argument("--ref-text", default=None, help="exact Sinhala transcript of --ref-audio")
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
    frames = spec.get("frames", [])
    if not frames:
        print("storyboard has no frames[]", file=sys.stderr)
        return 2

    engine = args.engine or spec.get("ttsEngine") or "chotu"
    if engine not in ("chotu", "f5-sinhala", "coqui-sinhala-vits"):
        ap.error(f"unsupported TTS engine in storyboard: {engine}")
    if engine == "f5-sinhala":
        if args.voice or args.speaker:
            ap.error("--voice is only for chotu and --speaker is only for coqui-sinhala-vits")
        if args.ref_audio is None or args.ref_text is None or not args.ref_text.strip():
            ap.error("--engine f5-sinhala requires --ref-audio and a non-empty --ref-text")
        ref_audio = Path(args.ref_audio).expanduser().resolve()
        if not ref_audio.is_file():
            ap.error(f"reference audio does not exist: {ref_audio}")
        voice = "f5-sinhala"
        print("F5-Sinhala is CC BY-NC 4.0: use non-commercially and provide attribution. First use downloads about 1.35 GB of model weights.")
        synthesize = load_f5_sinhala_synth(ref_audio, args.ref_text.strip())
    elif engine == "coqui-sinhala-vits":
        if args.voice or args.ref_audio or args.ref_text:
            ap.error("Coqui Sinhala VITS uses --speaker; --voice and F5 reference options do not apply")
        speaker = args.speaker or spec.get("speaker") or "mettananda"
        voice = speaker
        print("Sinhala VITS model: Apache 2.0. Default speaker: mettananda.")
        synthesize = load_coqui_sinhala_synth(speaker)
    else:
        if args.speaker or args.ref_audio or args.ref_text:
            ap.error("--speaker is only for coqui-sinhala-vits and reference options are only for f5-sinhala")
        configured_voice = args.voice or spec.get("voice")
        voice = configured_voice if configured_voice in VOICES else "af_heart"
        if args.voice and args.voice not in VOICES:
            print(f"warning: '{args.voice}' is not one of the 8 built-in voices {VOICES}; the timbre falls back to the G2P accent default.", file=sys.stderr)
        from chotu_tts import OnnxBackend, get_onnx_model_path, get_vocab_path, get_voice_path

        tts = OnnxBackend(model_path=get_onnx_model_path(args.onnx_model), vocab_path=get_vocab_path())
        voice_path = str(get_voice_path(voice))

    out_dir = Path(args.out_dir).resolve() if args.out_dir else spec_dir / "narration"
    out_dir.mkdir(parents=True, exist_ok=True)

    audio_cfg = spec.get("audio") or {}
    lead = args.lead if args.lead is not None else float(audio_cfg.get("leadSec", 0.35))
    tail = args.tail if args.tail is not None else float(audio_cfg.get("tailSec", 0.55))
    default_min = args.min_sec if args.min_sec is not None else float(spec.get("minSec", 3.0))
    gap = float(audio_cfg.get("gapSec", 0.3))

    timeline = []
    start = 0.0
    for i, f in enumerate(frames):
        fid = f.get("id") or f"frame_{i + 1}"
        text = (f.get("narration") or "").strip()
        speech = 0.0
        wav_name = None
        if text:
            if engine == "chotu":
                audio = np.asarray(tts.synthesize(text, voice=voice, voice_path=voice_path), dtype=np.float32).reshape(-1)
            else:
                audio = synthesize(text)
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
        "engine": engine,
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
    spec["ttsEngine"] = engine
    if engine == "coqui-sinhala-vits":
        spec["speaker"] = speaker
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
