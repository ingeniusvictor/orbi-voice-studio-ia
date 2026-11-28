"""Test ORBI voice-library lifecycle with a fake FFmpeg WAV (no real mic/GPU)."""
import io
import tempfile
import unittest
import wave
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from fastapi import HTTPException
from starlette.datastructures import UploadFile
from starlette.requests import Request

import main


def local_request():
    return Request({
        "type": "http", "method": "POST",
        "headers": [(b"origin", b"http://127.0.0.1:8091")],
    })


class VoiceLibraryTests(unittest.IsolatedAsyncioTestCase):
    async def test_add_select_and_delete_own_voice(self):
        def fake_ffmpeg(cmd, **_):
            output = Path(cmd[-1])
            with wave.open(str(output), "wb") as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(24000)
                writer.writeframes(b"\x00\x00" * (10 * 24000))
            return CompletedProcess(cmd, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "voces"
            no_legacy = Path(temp) / "legacy-missing"
            wav = UploadFile(file=io.BytesIO(b"RIFFTEST"), filename="test.wav")
            with patch.object(main, "ORBI_VOICES", root), \
                 patch.object(main, "VOICE_ROOT", no_legacy), \
                 patch.object(main.shutil, "which", return_value="ffmpeg"), \
                 patch.object(main.subprocess, "run", side_effect=fake_ffmpeg):
                added = await main.add_voice(
                    request=local_request(), audio=wav,
                    nombre="Voz autorizada", consentimiento=True,
                )
                self.assertTrue(added["id"].startswith("orbi_"))
                self.assertEqual(added["duration_seconds"], 10.0)
                self.assertEqual(main.public_voices(), [
                    {"id": added["id"], "name": "Voz autorizada"},
                ])
                self.assertTrue(main.voice_wav_path(added["id"]).is_file())
                self.assertEqual(main.delete_voice(added["id"], local_request()), {"ok": True})
                self.assertEqual(main.public_voices(), [])

    async def test_requires_consent(self):
        wav = UploadFile(file=io.BytesIO(b"data"), filename="test.wav")
        with self.assertRaises(HTTPException) as error:
            await main.add_voice(local_request(), wav, "Voz", False)
        self.assertEqual(error.exception.status_code, 400)

    async def test_reject_cross_origin_request(self):
        request = Request({
            "type": "http", "method": "POST",
            "headers": [(b"origin", b"https://example.com")],
        })
        wav = UploadFile(file=io.BytesIO(b"data"), filename="test.wav")
        with self.assertRaises(HTTPException) as error:
            await main.add_voice(request, wav, "Voz", True)
        self.assertEqual(error.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
