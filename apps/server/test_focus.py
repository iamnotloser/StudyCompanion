import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from fastapi.testclient import TestClient

from app import focus, storage
from app.main import app


class FocusApiTest(unittest.TestCase):
    def test_completion_and_extension_require_valid_input(self):
        client = TestClient(app)
        result = client.post(f"/api/dev/focus/{uuid4()}/extend", json={"minutes": -1})
        self.assertEqual(result.status_code, 422)
        with patch("app.main.focus.finish", return_value={"session": None, "completed_count": 1}) as finish, \
             patch("app.main.supervision.stop_for_session") as stop_monitor:
            result = client.post(f"/api/dev/focus/{uuid4()}/complete")
            self.assertEqual(result.status_code, 200)
            self.assertTrue(finish.call_args.kwargs["completed"])
            stop_monitor.assert_called_once()


@unittest.skipUnless(os.getenv("STUDY_TEST_POSTGRES") == "1", "requires local development PostgreSQL")
class FocusPostgresTest(unittest.TestCase):
    def test_timer_completion_is_durable_and_idempotent(self):
        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        schema = "focus_test_" + uuid4().hex
        with psycopg2.connect(url) as conn, conn.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "true", "DATABASE_URL": url,
                                        "PGOPTIONS": "-c search_path=" + schema}):
                plan_id, session_id = uuid4(), uuid4()
                data = {"plan": {"tasks": [{"title": "fictional task", "duration_minutes": 30}]}, "save_routine": False}
                storage.save_chat_plan(str(plan_id), data, False)
                first = focus.start(session_id, plan_id, 0)
                self.assertEqual(first["session"]["title"], "fictional task")
                self.assertEqual(focus.start(session_id, plan_id, 0), first)
                with self.assertRaises(focus.FocusConflict):
                    focus.start(uuid4(), plan_id, 0)
                extended = focus.extend(session_id, 5)
                self.assertEqual(extended["session"]["duration_minutes"], 35)
                self.assertEqual(focus.finish(session_id, True)["completed_count"], 1)
                self.assertEqual(focus.finish(session_id, True)["completed_count"], 1)
                state = focus.status()
                self.assertIsNone(state["session"])
                self.assertEqual(state["completed_count"], 1)
                self.assertEqual(state["completed_tasks"], [{"plan_id": str(plan_id), "task_index": 0}])
                with self.assertRaises(focus.FocusConflict):
                    focus.start(uuid4(), plan_id, 0)
                cancelled_id = uuid4()
                second_plan = uuid4()
                storage.save_chat_plan(str(second_plan), data, False)
                focus.start(cancelled_id, second_plan, 0)
                self.assertEqual(focus.finish(cancelled_id, False)["completed_count"], 1)
        finally:
            with psycopg2.connect(url) as conn, conn.cursor() as cur:
                cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
