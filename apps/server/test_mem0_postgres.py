"""Opt-in local PostgreSQL smoke test; uses fictional data and fake embeddings."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

os.environ["MEM0_TELEMETRY"] = "false"
os.environ.setdefault("MEM0_DIR", tempfile.gettempdir())

from mem0 import Memory
from test_mem0_offline import FakeEmbedding


@unittest.skipUnless(os.getenv("STUDY_TEST_POSTGRES") == "1", "requires local development PostgreSQL")
class Mem0PostgresTest(unittest.TestCase):
    def test_persistence_user_filter_and_delete(self):
        # A unique table avoids touching any existing memory collection.
        table = "m0_smoke_" + uuid4().hex
        config = {
            "vector_store": {"provider": "pgvector", "config": {
                "collection_name": table,
                "embedding_model_dims": 4,
                "dbname": "study_companion",
                "user": "study",
                "password": "study_dev_only",
                "host": "127.0.0.1",
                "port": int(os.getenv("STUDY_POSTGRES_PORT", "15433")),
                "hnsw": False,
            }},
        }
        with tempfile.TemporaryDirectory() as temp:
            config["history_db_path"] = str(Path(temp) / "history.db")
            with patch("mem0.memory.main.EmbedderFactory.create", return_value=FakeEmbedding()), \
                 patch("mem0.memory.main.LlmFactory.create", return_value=object()):
                memory = Memory.from_config(config)
                reopened = None
                try:
                    added = memory.add("Prefers mornings", user_id="alice", infer=False)
                    memory_id = added["results"][0]["id"]
                    reopened = Memory.from_config(config)
                    alice = reopened.search("preference", filters={"user_id": "alice"})
                    bob = reopened.search("preference", filters={"user_id": "bob"})
                    self.assertEqual(alice["results"][0]["memory"], "Prefers mornings")
                    self.assertEqual(bob["results"], [])
                    reopened.delete(memory_id)
                    self.assertEqual(reopened.search("preference", filters={"user_id": "alice"})["results"], [])
                finally:
                    memory.vector_store.delete_col()
                    if reopened is not None:
                        reopened.vector_store.connection_pool.closeall()
                        reopened.db.close()
                    memory.vector_store.connection_pool.closeall()
                    memory.db.close()
