import base64
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from app import voice


class ProviderResponse:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def raise_for_status(self): pass
    def iter_lines(self):
        for code, data in [(0, b"part-1"), (0, b"part-2"), (20000000, None)]:
            yield json.dumps({"code": code, "data": base64.b64encode(data).decode() if data else None})


class ProviderClient:
    def __init__(self, *args, **kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def stream(self, *args, **kwargs): return ProviderResponse()


class VoiceTest(unittest.TestCase):
    def test_provider_stream_joins_chunks(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}), patch.object(voice.httpx, "Client", ProviderClient):
            self.assertEqual(voice.synthesize("test"), b"part-1part-2")

    def test_voice_routes_handle_invalid_audio_and_provider_failure(self):
        client = TestClient(app)
        self.assertEqual(client.post("/api/dev/voice/transcribe", content=b"not a wave", headers={"Content-Type": "audio/wav"}).status_code, 422)
        with patch.object(voice, "synthesize", side_effect=RuntimeError("secret provider detail")):
            response = client.post("/api/dev/voice/speech", json={"text": "test"})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("secret", response.text)

    def test_cloud_mode_routes_audio_and_does_not_fallback(self):
        client = TestClient(app)
        with patch.object(voice, "transcribe_cloud", return_value="明天下午两点") as cloud:
            response = client.post("/api/dev/voice/transcribe", content=b"recording", headers={"Content-Type": "audio/wav"})
            self.assertEqual(response.json(), {"text": "明天下午两点"})
            cloud.assert_called_once_with(b"recording")
        with patch.object(voice, "transcribe_cloud", side_effect=RuntimeError("private detail")):
            response = client.post("/api/dev/voice/transcribe", content=b"recording")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private detail", response.text)


if __name__ == "__main__":
    unittest.main()
