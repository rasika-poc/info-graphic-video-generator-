# Sinhala VITS narration

The preferred local Sinhala engine is [`deathlegionteam/sinhala-tts-vits`](https://huggingface.co/deathlegionteam/sinhala-tts-vits). The model repository is Apache 2.0 licensed and supplies 16 speaker IDs; it does not need a reference recording. Keep the model attribution with exported projects that redistribute model-derived audio. The Coqui runtime and its dependencies have their own licenses.

## Isolated setup

Use a separate environment so Coqui and the CPU-only PyTorch runtime do not affect Chotu's lightweight environment. Coqui 0.27.4 and newer no longer install PyTorch by default. The requirements pin compatible CPU builds and Transformers 4.x for the Coqui VITS imports:

```bash
D=~/Desktop/instructional-video
python3.12 -m venv "$D/.venv-sinhala"
"$D/.venv-sinhala/bin/python" -m pip install --upgrade pip
"$D/.venv-sinhala/bin/pip" install -r "$D/skills/instructional-video/requirements-sinhala-vits.txt"
```

The first narration run downloads the config, speaker map, and approximately 316 MB of model weights from Hugging Face into its normal cache. Inference runs on CPU by default.

## Generate a track

```bash
D=~/Desktop/instructional-video
"$D/.venv-sinhala/bin/python" "$D/skills/instructional-video/scripts/narration.py" \
  --spec "$D/videos/<slug>/storyboard.json" \
  --engine coqui-sinhala-vits \
  --speaker mettananda
```

The default speaker is `mettananda`. Other bundled speakers are `oshadi`, `pn_sin_01`, `sin_01`, `sin_2241`, `sin_2282`, `sin_3531`, `sin_3688`, `sin_3976`, `sin_4191`, `sin_4499`, `sin_5681`, `sin_6314`, `sin_6897`, `sin_7183`, and `sin_9228`. Select one with `--speaker`; the script validates it against the downloaded speaker map. The model emits 16 kHz audio, which the narration pipeline resamples to its 24 kHz project format.

If Sinhala text sounds unnatural, revise the script for spoken Sinhala, then regenerate the narration and rebuild the html-video project so scene durations remain synchronized.
