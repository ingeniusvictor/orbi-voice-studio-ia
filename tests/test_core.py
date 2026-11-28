"""Unit tests for ORBI's backend (do not need GPU or model downloads)."""
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess

import main


class OrbiCoreTests(unittest.TestCase):
    def test_voice_library_reads_only_local_valid_voices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            valid = root / "abc123abc123"
            valid.mkdir()
            (valid / "referencia.wav").write_bytes(b"sample")
            (valid / "voz.json").write_text(json.dumps({"nombre": "Narrador1"}), encoding="utf-8")
            invalid = root / "not-a-voice"
            invalid.mkdir()
            (invalid / "referencia.wav").write_bytes(b"sample")
            (invalid / "voz.json").write_text(json.dumps({"nombre": "Ignore"}), encoding="utf-8")
            with patch.object(main, "VOICE_ROOT", root), \
                 patch.object(main, "ORBI_VOICES", root / "new-voices-none"):
                result = main.public_voices()
            self.assertEqual(result, [{"id": "abc123abc123", "name": "Narrador1"}])

    def test_asus_gpu_command_generates_valid_wav(self):
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            target = Path(cmd[cmd.index("-o") + 1])
            with wave.open(str(target), "wb") as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(24000)
                writer.writeframes(b"\x00\x00" * 24000)
            return CompletedProcess(cmd, 0, stdout="ok", stderr="")

        with tempfile.TemporaryDirectory() as temp:
            with patch.object(main, "OUTPUTS", Path(temp)), \
                 patch.object(main, "source_ready", return_value=True), \
                 patch.object(main.subprocess, "run", side_effect=fake_run):
                result = main.generate(main.GenerateRequest(text="Hola ORBI"))
                self.assertTrue(result["ok"])
                self.assertEqual(result["duration_seconds"], 1.0)
                self.assertEqual(result["sample_rate"], 24000)
                self.assertEqual(result["voice_used"], False)

        command = captured["cmd"]
        self.assertEqual(command[command.index("-c") + 1], "2048")
        self.assertEqual(command[command.index("--device") + 1], "Vulkan0")
        self.assertEqual(command[command.index("-mmdev") + 1], "Vulkan0")
        self.assertNotIn("--tts-speaker-file", command)


if __name__ == "__main__":
    unittest.main()
