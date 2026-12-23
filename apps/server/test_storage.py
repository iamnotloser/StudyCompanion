import os
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from fastapi.testclient import TestClient

from app import memory, storage
from app.main import app
from test_mem0_offline import FakeEmbedding


class StorageDisabledTest(unittest.TestCase):
    def test_storage_and_memory_are_disabled_by_default(self):
        with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "false", "DEV_MEMORY_ENABLED": "false"}, clear=True):
            client = TestClient(app)
            self.assertEqual(client.get("/api/dev/tasks").status_code, 503)
            self.assertEqual(client.get("/api/dev/plans").status_code, 503)
            self.assertEqual(client.post("/api/dev/memories", json={"text": "fictional"}).status_code, 503)

    def test_blank_title_is_rejected(self):
        self.assertEqual(TestClient(app).post("/api/dev/tasks", json={"title": "   "}).status_code, 422)

    def test_memory_delete_checks_user(self):
        with patch("app.main.memory.get_memory") as factory:
            client = TestClient(app)
            factory.return_value.get.return_value = {"user_id": "someone-else"}
            response = client.delete(f"/api/dev/memories/{uuid4()}")
            self.assertEqual(response.status_code, 404)
            factory.return_value.delete.assert_not_called()


@unittest.skipUnless(os.getenv("STUDY_TEST_POSTGRES") == "1", "requires local development PostgreSQL")
class StoragePostgresTest(unittest.TestCase):
    def test_chat_confirmation_and_routine_are_atomic_and_idempotent(self):
        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        plan_table, routine_table = "m2_chat_" + uuid4().hex, "m2_routine_" + uuid4().hex
        plan_id = str(uuid4())
        routine = {"start": "09:00", "end": "18:00", "unavailable": []}
        payload = {"plan": {"routine": routine}, "save_routine": True}
        with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "true", "DATABASE_URL": url}):
            try:
                result = storage.save_chat_plan(plan_id, payload, True, table=plan_table, routine_table=routine_table)
                self.assertEqual(storage.get_routine(table=routine_table), routine)
                self.assertEqual(storage.save_chat_plan(plan_id, payload, True, table=plan_table, routine_table=routine_table), result)
                with self.assertRaises(storage.PlanConflictError):
                    storage.save_chat_plan(plan_id, {"plan": {"routine": {"start": "08:00"}}, "save_routine": True}, True, table=plan_table, routine_table=routine_table)
                self.assertEqual(storage.get_routine(table=routine_table), routine)
            finally:
                with psycopg2.connect(url) as conn, conn.cursor() as cursor:
                    for table in (plan_table, routine_table):
                        cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))

    def test_routine_and_schedule_persist_without_affecting_existing_tables(self):
        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        routine_table = "m1_routine_" + uuid4().hex
        schedule_table = "m1_schedule_" + uuid4().hex
        schedule_id = str(uuid4())
        routine = {"start": "09:00", "end": "18:00", "unavailable": [{"start": "12:00", "end": "13:00"}]}
        plan = {"schedule": {"date": "2030-01-02", "tasks": [], "unscheduled": []}, "mode": "mock"}
        with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "true", "DATABASE_URL": url}):
            try:
                self.assertIsNone(storage.get_routine(table=routine_table))
                storage.save_routine(routine, table=routine_table)
                self.assertEqual(storage.get_routine(table=routine_table), routine)
                saved = storage.save_schedule(schedule_id, plan, table=schedule_table)
                self.assertEqual(storage.save_schedule(schedule_id, plan, table=schedule_table), saved)
                self.assertEqual(storage.list_schedules(table=schedule_table), [saved])
                with self.assertRaises(storage.PlanConflictError):
                    storage.save_schedule(schedule_id, {"different": True}, table=schedule_table)
            finally:
                with psycopg2.connect(url) as conn, conn.cursor() as cursor:
                    for table in (routine_table, schedule_table):
                        cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))

    def test_confirm_plan_is_persistent_and_idempotent(self):
        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        table = "m0_plans_" + uuid4().hex
        plan_id = str(uuid4())
        items = [{"title": "fictional task", "note": "start here"}]
        with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "true", "DATABASE_URL": url}):
            try:
                self.assertEqual(storage.list_plans(table=table), [])
                saved = storage.save_plan(plan_id, items, table=table)
                self.assertEqual(storage.save_plan(plan_id, items, table=table), saved)
                self.assertEqual(storage.list_plans(table=table), [saved])
                with self.assertRaises(storage.PlanConflictError):
                    storage.save_plan(plan_id, [{"title": "changed", "note": "no"}], table=table)
                self.assertEqual(storage.list_plans(table=table), [saved])
            finally:
                with psycopg2.connect(url) as conn, conn.cursor() as cursor:
                    cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))

    def test_create_and_list(self):
        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        table = "m0_tasks_" + uuid4().hex
        with patch.dict(os.environ, {"DEV_STORAGE_ENABLED": "true", "DATABASE_URL": url}):
            try:
                created = storage.create_task("fictional task", table=table)
                self.assertEqual(storage.list_tasks(table=table)[0]["id"], created["id"])
            finally:
                with psycopg2.connect(url) as conn, conn.cursor() as cursor:
                    cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))

    def test_memory_api_with_postgres_and_fake_embedding(self):
        from mem0 import Memory

        port = int(os.getenv("STUDY_POSTGRES_PORT", "15433"))
        url = f"postgresql://study:study_dev_only@127.0.0.1:{port}/study_companion"
        table = "m0_memory_" + uuid4().hex
        original = Memory.from_config
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
            "DEV_STORAGE_ENABLED": "true", "DEV_MEMORY_ENABLED": "true",
            "DATABASE_URL": url, "OPENAI_API_KEY": "fictional",
            "MEM0_EMBEDDING_MODEL": "fictional", "MEM0_EMBEDDING_DIMENSIONS": "4",
        }), patch("mem0.memory.main.EmbedderFactory.create", return_value=FakeEmbedding()), \
             patch("mem0.memory.main.LlmFactory.create", return_value=object()):
            def isolated(config):
                config["vector_store"]["config"]["collection_name"] = table
                config["history_db_path"] = os.path.join(temp, "history.db")
                return original(config)

            memory.get_memory.cache_clear()
            store = None
            try:
                with patch.object(Memory, "from_config", side_effect=isolated):
                    client = TestClient(app)
                    response = client.post("/api/dev/memories", json={"text": "Fictional preference"})
                    self.assertEqual(response.status_code, 200)
                    memory_id = response.json()["results"][0]["id"]
                    store = memory.get_memory()
                    self.assertEqual(client.get("/api/dev/memories").json()["results"][0]["memory"], "Fictional preference")
                    self.assertEqual(client.delete(f"/api/dev/memories/{memory_id}").status_code, 200)
                    self.assertEqual(client.get("/api/dev/memories").json()["results"], [])
            finally:
                if store:
                    store.vector_store.delete_col()
                    store.vector_store.connection_pool.closeall()
                    store.db.close()
                memory.get_memory.cache_clear()
