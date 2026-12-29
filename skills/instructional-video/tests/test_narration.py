import importlib.util
import json
import sys
import tempfile
import types
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np


SCRIPT = Path(__file__).parents[1] / "scripts" / "narration.py"
SPEC = importlib.util.spec_from_file_location("narration", SCRIPT)
narration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(narration)


def f5_modules(infer_process):
    hub = types.ModuleType("huggingface_hub")
    hub.snapshot_download = Mock(return_value="/cache/tts-si-F5-TTS")

    f5 = types.ModuleType("f5_tts")
    f5.__path__ = []
    infer = types.ModuleType("f5_tts.infer")
    infer.__path__ = []
    utils = types.ModuleType("f5_tts.infer.utils_infer")
    utils.infer_process = infer_process
    utils.load_model = Mock(return_value="loaded-model")
    utils.load_vocoder = Mock(return_value="loaded-vocoder")
    utils.preprocess_ref_audio_text = Mock(return_value=("clean-ref.wav", "clean Sinhala transcript"))
    model = types.ModuleType("f5_tts.model")
    model.DiT = object
    return {
        "huggingface_hub": hub,
        "f5_tts": f5,
        "f5_tts.infer": infer,
        "f5_tts.infer.utils_infer": utils,
        "f5_tts.model": model,
    }, hub, utils


class F5SinhalaTests(unittest.TestCase):
    def test_synthesizer_uses_reference_and_returns_mono_float_audio(self):
        infer_process = Mock(return_value=(np.array([0.1, -0.2]), 24000, None))
        modules, hub, utils = f5_modules(infer_process)

        with patch.dict(sys.modules, modules):
            synthesize = narration.load_f5_sinhala_synth(
                Path("/voice/reference.wav"),
                "reference transcript",
            )
            result = synthesize("සිංහල කථනය")

        self.assertEqual(result.dtype, np.float32)
        np.testing.assert_allclose(result, [0.1, -0.2])
        self.assertEqual(infer_process.call_args.args[:3], (
            "clean-ref.wav",
            "clean Sinhala transcript",
            "සිංහල කථනය",
        ))
        self.assertEqual(hub.snapshot_download.call_args.kwargs["repo_id"], narration.F5_MODEL_ID)
        utils.preprocess_ref_audio_text.assert_called_once_with(
            "/voice/reference.wav",
            "reference transcript",
        )

    def test_synthesizer_rejects_unexpected_sample_rate(self):
        infer_process = Mock(return_value=(np.array([0.1]), 22050, None))
        modules, _, _ = f5_modules(infer_process)

        with patch.dict(sys.modules, modules):
            synthesize = narration.load_f5_sinhala_synth(
                Path("/voice/reference.wav"),
                "reference transcript",
            )
            with self.assertRaisesRegex(RuntimeError, "expected 24000 Hz"):
                synthesize("සිංහල කථනය")


def coqui_modules(model_dir, waveform):
    hub = types.ModuleType("huggingface_hub")
    hub.snapshot_download = Mock(return_value=str(model_dir))

    cleaners = types.ModuleType("TTS.tts.utils.text.cleaners")
    text = types.ModuleType("TTS.tts.utils.text")
    text.__path__ = []
    text.cleaners = cleaners

    class VitsConfig:
        def __init__(self):
            self.audio = types.SimpleNamespace(sample_rate=16000)
            self.model_args = types.SimpleNamespace(max_inference_len=500)

        def load_json(self, _path):
            pass

    synthesize_calls = []

    class Vits:
        def __init__(self, _config, _audio_processor, _tokenizer, _speaker_manager):
            self.synthesized = []

        def load_state_dict(self, _state_dict, strict):
            self.strict = strict

        def eval(self):
            pass

        def synthesize(self, phrase, config, speaker):
            self.synthesized.append((phrase, config, speaker))
            synthesize_calls.append((phrase, config.model_args.max_inference_len, speaker))
            return {"wav": waveform}

    class SpeakerManager:
        num_speakers = 2

        @staticmethod
        def init_from_config(_config):
            return SpeakerManager()

    class TTSTokenizer:
        @staticmethod
        def init_from_config(config):
            return "tokenizer", config

    class AudioProcessor:
        @staticmethod
        def init_from_config(_config):
            return "audio-processor"

    tts_package = types.ModuleType("TTS")
    tts_package.__path__ = []
    tts = types.ModuleType("TTS.tts")
    tts.__path__ = []
    configs = types.ModuleType("TTS.tts.configs")
    configs.__path__ = []
    vits_config = types.ModuleType("TTS.tts.configs.vits_config")
    vits_config.VitsConfig = VitsConfig
    models = types.ModuleType("TTS.tts.models")
    models.__path__ = []
    vits_module = types.ModuleType("TTS.tts.models.vits")
    vits_module.Vits = Vits
    utils = types.ModuleType("TTS.tts.utils")
    utils.__path__ = []
    speakers = types.ModuleType("TTS.tts.utils.speakers")
    speakers.SpeakerManager = SpeakerManager
    text.TTSTokenizer = TTSTokenizer
    audio = types.ModuleType("TTS.utils.audio")
    audio.AudioProcessor = AudioProcessor
    tts_utils = types.ModuleType("TTS.utils")
    tts_utils.__path__ = []

    safetensors = types.ModuleType("safetensors")
    safetensors.__path__ = []
    safetensors_torch = types.ModuleType("safetensors.torch")
    safetensors_torch.load_file = Mock(return_value={"weights": "fake"})
    scipy = types.ModuleType("scipy")
    scipy.__path__ = []
    scipy_signal = types.ModuleType("scipy.signal")
    scipy_signal.resample_poly = lambda values, up, down: np.repeat(values, up)[::down]
    torch = types.ModuleType("torch")
    torch.no_grad = nullcontext

    modules = {
        "huggingface_hub": hub,
        "TTS": tts_package,
        "TTS.tts": tts,
        "TTS.tts.configs": configs,
        "TTS.tts.configs.vits_config": vits_config,
        "TTS.tts.models": models,
        "TTS.tts.models.vits": vits_module,
        "TTS.tts.utils": utils,
        "TTS.tts.utils.speakers": speakers,
        "TTS.tts.utils.text": text,
        "TTS.tts.utils.text.cleaners": cleaners,
        "TTS.utils": tts_utils,
        "TTS.utils.audio": audio,
        "safetensors": safetensors,
        "safetensors.torch": safetensors_torch,
        "scipy": scipy,
        "scipy.signal": scipy_signal,
        "torch": torch,
    }
    return modules, hub, synthesize_calls


class CoquiSinhalaTests(unittest.TestCase):
    def test_synthesizer_loads_named_speaker_and_resamples_to_project_rate(self):
        waveform = np.array([0.1, -0.2], dtype=np.float32)
        with tempfile.TemporaryDirectory() as temp_dir:
            model_dir = Path(temp_dir)
            (model_dir / "config.json").write_text("{}")
            (model_dir / "speakers.json").write_text(json.dumps({"mettananda": 0}))
            (model_dir / "sinhala_tts_vits_model.safetensors").write_bytes(b"weights")
            modules, hub, synthesize_calls = coqui_modules(model_dir, waveform)
            with patch.dict(sys.modules, modules):
                synthesize = narration.load_coqui_sinhala_synth("mettananda")
                result = synthesize("සිංහල කථනය")

        self.assertEqual(result.dtype, np.float32)
        self.assertEqual(len(result), 3)
        self.assertEqual(hub.snapshot_download.call_args.kwargs["repo_id"], narration.COQUI_SINHALA_MODEL_ID)
        self.assertEqual(synthesize_calls[0][1], 500)

    def test_long_lines_raise_model_inference_limit(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            model_dir = Path(temp_dir)
            (model_dir / "speakers.json").write_text(json.dumps({"mettananda": 0}))
            modules, _, synthesize_calls = coqui_modules(model_dir, np.array([0.1], dtype=np.float32))
            with patch.dict(sys.modules, modules):
                synthesize = narration.load_coqui_sinhala_synth("mettananda")
                synthesize(" ".join(["සිංහල"] * 20))

        self.assertEqual(synthesize_calls[0][1], 800)

    def test_synthesizer_rejects_unknown_speaker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            model_dir = Path(temp_dir)
            (model_dir / "speakers.json").write_text(json.dumps({"mettananda": 0}))
            modules, _, _ = coqui_modules(model_dir, np.array([0.1], dtype=np.float32))
            with patch.dict(sys.modules, modules):
                with self.assertRaisesRegex(ValueError, "Unknown Sinhala VITS speaker"):
                    narration.load_coqui_sinhala_synth("not-a-speaker")


class NarrationCliTests(unittest.TestCase):
    def test_default_engine_remains_chotu(self):
        fake_chotu = types.ModuleType("chotu_tts")
        synthesize = Mock(return_value=np.full(1000, 0.1, dtype=np.float32))
        fake_chotu.OnnxBackend = Mock(return_value=types.SimpleNamespace(synthesize=synthesize))
        fake_chotu.get_onnx_model_path = Mock(return_value="model.onnx")
        fake_chotu.get_vocab_path = Mock(return_value="vocab.json")
        fake_chotu.get_voice_path = Mock(return_value="voice.bin")

        with tempfile.TemporaryDirectory() as temp_dir:
            spec_path = Path(temp_dir) / "storyboard.json"
            spec_path.write_text(json.dumps({
                "frames": [{"id": "intro", "narration": "Hello", "minSec": 0.5}],
                "audio": {"leadSec": 0.1, "tailSec": 0.1},
            }))
            with patch.dict(sys.modules, {"chotu_tts": fake_chotu}), patch(
                "sys.argv", ["narration.py", "--spec", str(spec_path)]
            ):
                self.assertEqual(narration.main(), 0)

            updated_spec = json.loads(spec_path.read_text())
            self.assertEqual(updated_spec["ttsEngine"], "chotu")
            self.assertEqual(updated_spec["voice"], "af_heart")
            synthesize.assert_called_once_with("Hello", voice="af_heart", voice_path="voice.bin")
            self.assertTrue((Path(temp_dir) / "narration" / "narration.wav").is_file())

    def test_sinhala_requires_reference_audio_and_transcript(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            spec_path = Path(temp_dir) / "storyboard.json"
            spec_path.write_text(json.dumps({"frames": [{"id": "intro", "narration": "ආයුබෝවන්"}]}))
            with patch("sys.argv", [
                "narration.py",
                "--spec",
                str(spec_path),
                "--engine",
                "f5-sinhala",
            ]):
                with self.assertRaises(SystemExit) as error:
                    narration.main()
            self.assertEqual(error.exception.code, 2)

    def test_coqui_sinhala_defaults_to_builtin_speaker_without_reference(self):
        synthesize = Mock(return_value=np.full(240, 0.1, dtype=np.float32))
        with tempfile.TemporaryDirectory() as temp_dir:
            spec_path = Path(temp_dir) / "storyboard.json"
            spec_path.write_text(json.dumps({
                "frames": [{"id": "intro", "narration": "ආයුබෝවන්", "minSec": 0.1}],
                "audio": {"leadSec": 0, "tailSec": 0},
            }))
            with patch.object(narration, "load_coqui_sinhala_synth", return_value=synthesize) as load_synth, patch(
                "sys.argv",
                ["narration.py", "--spec", str(spec_path), "--engine", "coqui-sinhala-vits"],
            ):
                self.assertEqual(narration.main(), 0)

            updated_spec = json.loads(spec_path.read_text())
            self.assertEqual(updated_spec["speaker"], "mettananda")
            self.assertEqual(updated_spec["ttsEngine"], "coqui-sinhala-vits")
            load_synth.assert_called_once_with("mettananda")
            synthesize.assert_called_once_with("ආයුබෝවන්")


if __name__ == "__main__":
    unittest.main()
