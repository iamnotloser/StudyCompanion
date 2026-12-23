import unittest
from unittest.mock import patch

from pydantic import ValidationError
from app.main import PlanRequest, draft_plan, health


class M0Test(unittest.TestCase):
    def test_health_and_plan(self):
        with patch.dict("os.environ", {"APP_MODE": "mock", "LANGSMITH_TRACING": "false"}):
            self.assertEqual(health(), {"status": "ok", "mode": "mock"})
            response = draft_plan(PlanRequest(tasks=["学习 Python"]))
            self.assertEqual(response["tasks"][0]["title"], "学习 Python")
            self.assertEqual(response["status"], "draft")

    def test_empty_task_list_rejected(self):
        with self.assertRaises(ValidationError):
            PlanRequest(tasks=[])


if __name__ == "__main__":
    unittest.main()
