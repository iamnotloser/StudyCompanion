import json
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import supervision
from app.main import app


class SupervisionTest(unittest.TestCase):
    def tearDown(self):
        supervision.stop()

    def test_requires_consent_and_rejects_other_origin(self):
        client = TestClient(app)
        with patch.object(supervision, "start") as start:
            self.assertEqual(client.post("/api/dev/supervision/start", json={}).status_code, 422)
            self.assertEqual(client.post("/api/dev/supervision/start", json={"consent": True}, headers={"Origin": "https://example.com"}).status_code, 403)
            start.assert_not_called()

    def test_heartbeat_api_requires_valid_lease_and_origin(self):
        client = TestClient(app)
        with patch("app.supervision.focus.status", return_value={"session": {"id": "test", "title": "fictional"}}), \
             patch("app.supervision._run"):
            started = client.post("/api/dev/supervision/start", json={"consent": True}, headers={"Origin": "http://localhost:19000"})
            self.assertEqual(started.status_code, 200)
            lease = started.json()["lease"]
            self.assertNotIn("lease", client.get("/api/dev/supervision").json())
            self.assertEqual(client.post("/api/dev/supervision/heartbeat", json={"lease": lease}, headers={"Origin": "https://example.com"}).status_code, 403)
            self.assertEqual(client.post("/api/dev/supervision/heartbeat", json={"lease": "x" * 43}).status_code, 409)
            self.assertEqual(client.post("/api/dev/supervision/heartbeat", json={"lease": lease}, headers={"Origin": "http://localhost:19000"}).status_code, 200)
            client.post("/api/dev/supervision/stop")
            self.assertEqual(client.post("/api/dev/supervision/heartbeat", json={"lease": lease}).status_code, 409)

    def test_classifier_uses_audio_free_image_input_and_boolean(self):
        class Response:
            def raise_for_status(self): pass
            def json(self): return {"choices": [{"message": {"content": json.dumps({"unrelated": True})}}]}
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test"}), patch("app.supervision.httpx.post", return_value=Response()) as post:
            result = supervision.classify({"app": "test-app", "domain": "example.test", "image": "aW1hZ2U="}, "fictional task")
            self.assertTrue(result)
            self.assertEqual(post.call_args.args[0], "https://api.agicto.cn/v1/chat/completions")
            self.assertEqual(post.call_args.kwargs["json"]["messages"][0]["content"][1]["type"], "image_url")

    def test_cannot_start_without_focus(self):
        with patch("app.supervision.focus.status", return_value={"session": None}):
            with self.assertRaises(ValueError):
                supervision.start()
            self.assertFalse(supervision.status()["enabled"])

    def test_stop_during_capture_prevents_upload(self):
        entered = threading.Event()
        release = threading.Event()
        def fake_capture():
            entered.set()
            release.wait(2)
            return {"app": "fake", "domain": "", "image": "fake"}
        with patch("app.supervision.focus.status", return_value={"session": {"id": "test", "title": "fictional"}}), \
             patch("app.supervision.capture", side_effect=fake_capture), \
             patch("app.supervision.classify") as classify:
            supervision.start()
            self.assertTrue(entered.wait(2))
            supervision.stop()
            release.set()
            supervision._thread.join(timeout=2)
            classify.assert_not_called()
            self.assertFalse(supervision.status()["enabled"])

    def test_heartbeat_requires_lease_and_status_read_does_not_extend_it(self):
        with patch("app.supervision.focus.status", return_value={"session": {"id": "test", "title": "fictional"}}), \
             patch("app.supervision.threading.Thread.start"), \
             patch("app.supervision.time.monotonic", return_value=10):
            started = supervision.start()
            self.assertNotIn("lease", supervision.status())
        with patch("app.supervision.time.monotonic", return_value=20):
            supervision.status()
            self.assertEqual(supervision._heartbeat, 10)
            with self.assertRaises(ValueError):
                supervision.heartbeat("wrong")
            supervision.heartbeat(started["lease"])
            self.assertEqual(supervision._heartbeat, 20)
        supervision.stop()
        with self.assertRaises(ValueError):
            supervision.heartbeat(started["lease"])

    def test_expired_heartbeat_after_capture_prevents_upload(self):
        session = {"id": "test", "title": "fictional"}
        def capture_after_disconnect():
            supervision._heartbeat = 0
            return {"app": "fake", "domain": "", "image": "fake"}
        with patch("app.supervision.focus.status", return_value={"session": session}), \
             patch("app.supervision.threading.Thread.start"), \
             patch("app.supervision.time.monotonic", return_value=100), \
             patch("app.supervision.capture", side_effect=capture_after_disconnect), \
             patch("app.supervision.classify") as classify:
            supervision.start()
            supervision._run(supervision._stop, "test")
            classify.assert_not_called()
            self.assertFalse(supervision.status()["enabled"])

    def test_expired_lease_cannot_restart_supervision(self):
        with patch("app.supervision.focus.status", return_value={"session": {"id": "test", "title": "fictional"}}), \
             patch("app.supervision.threading.Thread.start"), \
             patch("app.supervision.time.monotonic", return_value=10):
            started = supervision.start()
        with patch("app.supervision.time.monotonic", return_value=26):
            with self.assertRaises(ValueError):
                supervision.heartbeat(started["lease"])
            self.assertFalse(supervision.status()["enabled"])

    def test_changed_session_after_capture_prevents_upload(self):
        first = {"id": "one", "title": "fictional"}
        second = {"id": "two", "title": "other"}
        with patch("app.supervision.focus.status", side_effect=[{"session": first}, {"session": first}, {"session": second}]), \
             patch("app.supervision.threading.Thread.start"), \
             patch("app.supervision.capture", return_value={"app": "fake", "domain": "", "image": "fake"}), \
             patch("app.supervision.classify") as classify:
            supervision.start()
            supervision._run(supervision._stop, "one")
            classify.assert_not_called()
            self.assertFalse(supervision.status()["enabled"])

    def test_finished_session_stops_only_matching_supervision(self):
        with patch("app.supervision.focus.status", return_value={"session": {"id": "one", "title": "fictional"}}), \
             patch("app.supervision.threading.Thread.start"):
            supervision.start()
            supervision.stop_for_session("other")
            self.assertTrue(supervision.status()["enabled"])
            supervision.stop_for_session("one")
            self.assertFalse(supervision.status()["enabled"])


if __name__ == "__main__":
    unittest.main()
