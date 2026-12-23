"""Explicit opt-in, billable smoke test with synthetic text and a temporary PG table."""
import os
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

os.environ["MEM0_TELEMETRY"] = "false"
os.environ.setdefault("MEM0_DIR", tempfile.gettempdir())


@unittest.skipUnless(os.getenv("STUDY_TEST_REAL_EMBEDDINGS") == "1", "requires explicit cloud embedding test")
class RealEmbeddingTest(unittest.TestCase):
    def test_real_embedding_and_postgres(self):
        load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
        from mem0 import Memory

        model = os.environ["MEM0_EMBEDDING_MODEL"]
        dimensions = int(os.environ["MEM0_EMBEDDING_DIMENSIONS"])
        table = "m0_real_" + uuid4().hex
        with tempfile.TemporaryDirectory() as temp:
            config = {
                "vector_store": {"provider": "pgvector", "config": {
                    "collection_name": table, "connection_string": os.environ["DATABASE_URL"],
                    "embedding_model_dims": dimensions, "hnsw": False,
                }},
                "embedder": {"provider": "openai", "config": {
                    "model": model, "api_key": os.environ["OPENAI_API_KEY"],
                    "embedding_dims": dimensions,
                }},
                "history_db_path": str(Path(temp) / "history.db"),
            }
            memory = Memory.from_config(config)
            try:
                added = memory.add("Fictional preference: study in the morning.", user_id="fictional_alice", infer=False)
                memory_id = added["results"][0]["id"]
                alice = memory.search("preferred study time", filters={"user_id": "fictional_alice"})
                bob = memory.search("preferred study time", filters={"user_id": "fictional_bob"})
                self.assertTrue(any(item["id"] == memory_id for item in alice["results"]))
                self.assertEqual(bob["results"], [])
                memory.delete(memory_id)
                self.assertEqual(memory.search("preferred study time", filters={"user_id": "fictional_alice"})["results"], [])
            finally:
                try:
                    memory.vector_store.delete_col()
                finally:
                    memory.vector_store.connection_pool.closeall()
                    memory.db.close()
