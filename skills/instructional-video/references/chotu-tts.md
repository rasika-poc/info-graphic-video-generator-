# Chotu-TTS v0.3 — local voiceover

Repo: `~/Desktop/instructional-video/chotu-tts` (KingNish24/chotu-tts, Apache-2.0)
Model: `KingNish/Chotu-TTS-v0.3` on Hugging Face (Apache-2.0, 792K params, ~1 MB ONNX int8, 24 kHz mono, **English only**).
Speed: ~90–125× realtime on a single CPU core; no GPU needed. No API key, no network after the first ~1 MB model + ~1 KB voice download.

## Install (one-time, no sudo)

`uv` gives its own Python 3.12 (system Python 3.14 has no pip and may lack onnxruntime wheels):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
cd ~/Desktop/instructional-video
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python "chotu-tts[onnx]"
```

Python available afterwards: `~/Desktop/instructional-video/.venv/bin/python`
Check: `~/Desktop/instructional-video/.venv/bin/python -c "import chotu_tts, onnxruntime, numpy; print('ok')"`

**Already done on this machine (2026-12-29):** uv 0.14.0 in `~/.local/bin`, venv at `~/Desktop/instructional-video/.venv` (CPython 3.12.16), `chotu-tts==0.3.4`, `onnxruntime==1.32.0`, `numpy==2.6.0`. First synth downloads `~/.cache/chotu-tts/KingNish--Chotu-TTS-v0.3/` (int8_mm ≈ 1.3 MB + vocab + voice .bin). Verified: `chotu-tts synth "…" --backend onnx --voice af_heart --out x.wav` → 24 kHz mono pcm_s16le, ~70× realtime on this CPU.

## CLI

```bash
CT=~/Desktop/instructional-video/.venv/bin/chotu-tts
$CT voices
$CT synth "Welcome to this quick tutorial." --backend onnx --voice af_heart --out line.wav
```

- Always pass `--backend onnx` (the `auto` default may pick the C++ `ctts` engine which is not needed).
- `--onnx-model int8_mm` is the default (fastest); `int8_all` and `fp32` also exist.
- Output: 16-bit PCM WAV, 24 kHz, mono.
- First run downloads the model from HF Hub into `~/.cache/chotu-tts/KingNish--Chotu-TTS-v0.3/` (override with `CHOTU_CACHE_DIR`). After that it works offline.
- `sounddevice`/PortAudio is only needed for live playback (`stream` or omitting `--out`); WAV synthesis does not need `libportaudio2`.

## Python API (what `scripts/narration.py` uses)

```python
import wave, numpy as np
from chotu_tts import OnnxBackend, get_onnx_model_path, get_vocab_path, get_voice_path

tts = OnnxBackend(model_path=get_onnx_model_path("int8_mm"), vocab_path=get_vocab_path())
audio = tts.synthesize("Hello from Chotu TTS!", voice="af_heart", voice_path=str(get_voice_path("af_heart")))
# audio: float32 mono in [-1,1] at tts.sample_rate (24000)
pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
with wave.open("hello.wav", "wb") as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(tts.sample_rate); wf.writeframes(pcm.tobytes())
```

## Voices (built-in, 8)

| Voice | Accent / gender | UTMOS | Good for |
|---|---|---|---|
| `af_heart` | US female | 4.47 | default, warm explainer voice |
| `af_bella` | US female | 4.41 | alternative female |
| `af_nicole` | US female | 4.00 | softer/younger |
| `am_fenrir` | US male | 4.47 | confident narrator |
| `am_michael` | US male | 4.44 | calm instructor |
| `am_adam` | US male | 4.38 | neutral male |
| `bf_emma` | UK female | 4.31 | British female |
| `bm_lewis` | UK male | 4.31 | British male |

The `voice` argument picks the G2P accent (`af/am_*` US, `bf/bm_*` UK) and the timbre comes from the `.bin` voice vector (224 float32 = 896 B).

### Voice blending

```python
from chotu_tts.cli.voices import blend_voices
blended = blend_voices([get_voice_path("af_heart"), get_voice_path("am_michael")], weights=[0.6, 0.4])
blended.tofile("blend.bin")            # pass voice_path="blend.bin" to synthesize()
```

## Writing narration for TTS

- Write numbers and symbols the way they should be spoken ("about 40 percent", "v two dot three", "A P I" or "api" consistently).
- Short sentences with commas and periods synthesize better than long unpunctuated runs; the model handles normal punctuation.
- 20–30 words ≈ 7–10 s of speech at default pace (no speed flag; to slow down, leave more tail/lead silence rather than time-stretching).
- Spell out acronyms the first time if the voice mangles them ("Application Programming Interface (API)").
- Re-listen impossible? Verify objectively: duration per line (`timeline.json`), `volumedetect` levels, and keep per-line WAVs so the user can audition them.

## Limits

- English only. For Sinhala narration, use the optional F5-TTS engine documented in `f5-sinhala.md`; for other languages, use on-screen text/captions only, record human voice, or choose another TTS engine. All engines should keep the same `narration.wav` contract.
- 24 kHz mono: fine for voice, don't use it for music.
- It is a 792K-param model: clear and natural for its size, but it is not ElevenLabs. Keep sentences short and test one line with the user early.
