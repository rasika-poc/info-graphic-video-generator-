# Sinhala narration with F5-TTS

The optional `f5-sinhala` engine uses [tharindumihi/tts-si-F5-TTS](https://huggingface.co/tharindumihi/tts-si-F5-TTS), a single-speaker Sinhala model built on F5-TTS. It writes the same 24 kHz mono per-frame WAVs and scene-synced `narration.wav` as Chotu-TTS.

## License and voice reference

- The model is licensed **CC BY-NC 4.0**. Do not use it for commercial or monetized videos. Include attribution to the model repository and a link to the license in the published description, for example: “Sinhala voice generated with [tts-si-F5-TTS](https://huggingface.co/tharindumihi/tts-si-F5-TTS), licensed [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).”
- Inference requires a reference voice recording and its exact Sinhala transcript. Supply a recording you own or have permission to use; don't assume the model repo's sample recording is authorized for a new production. The reference audio is only used locally for inference.
- This model is for Sinhala, not a replacement for Chotu's English voices. CPU inference is supported by F5-TTS but can be slow; this machine has no detected CUDA GPU.

## Install (separate environment)

Keep F5-TTS separate from the lightweight Chotu environment because its PyTorch stack and model files are substantially larger.

```bash
D=~/Desktop/instructional-video
uv venv "$D/.venv-f5" --python 3.12
uv pip install --python "$D/.venv-f5/bin/python" f5-tts
```

The checkpoint is downloaded lazily from Hugging Face on first narration run (about 1.35 GB, plus the vocoder assets) and cached by `huggingface_hub`. Use a disk with enough free space. The code follows the model repository's documented F5-TTS API (`DiT`, `vocos`, and the repository's 1024-dimension model configuration).

Check the environment:

```bash
"$D/.venv-f5/bin/python" -c "import f5_tts, huggingface_hub; print('F5-TTS ready')"
```

## Generate a storyboard narration

Write the spoken copy in Sinhala in `frames[].narration`, then run:

```bash
D=~/Desktop/instructional-video
"$D/.venv-f5/bin/python" "$D/skills/instructional-video/scripts/narration.py" \
  --spec "$D/videos/<slug>/storyboard.json" \
  --engine f5-sinhala \
  --ref-audio /path/to/authorized-sinhala-reference.wav \
  --ref-text "Exact Sinhala transcript of the reference recording"
```

This creates one WAV per narrated frame, updates `durationSec`, writes `narration/timeline.json`, and assembles `narration/narration.wav`. Continue with the normal `hv.mjs attach`, export, and finalize steps. `ttsEngine: "f5-sinhala"` is saved in the storyboard; the reference audio path and transcript are not stored there, so provide them again on later runs.

Do not pass `--voice` with this engine; it is a single-speaker Sinhala model. If the F5 dependencies, model download, or inference fail, the narration command reports the error rather than falling back to an English voice.
