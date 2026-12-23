import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.planner import plan_tasks


class PlannerTest(unittest.TestCase):
    def test_mock_never_calls_cloud(self):
        with patch.dict(os.environ, {"APP_MODE": "mock"}, clear=True), patch("app.planner.OpenAI") as client:
            mode, result = plan_tasks(["练习 Python"])
            self.assertEqual(mode, "mock")
            self.assertEqual(result[0]["title"], "练习 Python")
            client.assert_not_called()

    def test_cloud_response_and_changed_task_rejection(self):
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"tasks":[{"title":"A","note":"Start"}]}'))])
        with patch.dict(os.environ, {"APP_MODE": "openai", "OPENAI_API_KEY": "test", "OPENAI_MODEL": "test"}, clear=True), patch("app.planner.OpenAI") as client:
            client.return_value.chat.completions.create.return_value = response
            self.assertEqual(plan_tasks(["A"])[1][0]["note"], "Start")
            with self.assertRaises(ValueError):
                plan_tasks(["B"])

    def test_cloud_requires_explicit_settings(self):
        with patch.dict(os.environ, {"APP_MODE": "openai"}, clear=True), patch("app.planner.OpenAI") as client:
            with self.assertRaises(ValueError):
                plan_tasks(["A"])
            client.assert_not_called()
