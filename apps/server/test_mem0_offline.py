"""Offline Mem0 integration smoke test. No cloud model or real user data."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Must be set before importing mem0; tests should not send telemetry.
os.environ["MEM0_TELEMETRY"] = "false"
os.environ.setdefault("MEM0_DIR", tempfile.gettempdir())

from mem0 import Memory


class FakeEmbedding:
    def embed(self, text, memory_action=None):
        # Constant vectors test storage and filtering, not semantic quality.
        return [1.0, 0.0, 0.0, 0.0]


class Mem0OfflineTest(unittest.TestCase):
    def test_add_search_isolate_and_delete(self):
        with tempfile.TemporaryDirectory() as temp:
            config = {
                "vector_store": {"provider": "qdrant", "config": {
                    "collection_name": "m0_test",
                    "path": str(Path(temp) / "vectors"),
                    "embedding_model_dims": 4,
                }},
                "history_db_path": str(Path(temp) / "history.db"),
            }
            with patch("mem0.memory.main.EmbedderFactory.create", return_value=FakeEmbedding()), \
                 patch("mem0.memory.main.LlmFactory.create", return_value=object()):
                memory = Memory.from_config(config)
                try:
                    added = memory.add("Prefers mornings", user_id="alice", infer=False)
                    self.assertEqual(len(added["results"]), 1)
                    memory_id = added["results"][0]["id"]
                    alice = memory.search("preference", filters={"user_id": "alice"})
                    bob = memory.search("preference", filters={"user_id": "bob"})
                    self.assertEqual(alice["results"][0]["memory"], "Prefers mornings")
                    self.assertEqual(bob["results"], [])
                    memory.delete(memory_id)
                    self.assertEqual(memory.search("preference", filters={"user_id": "alice"})["results"], [])
                finally:
                    memory.db.close()
                    memory.vector_store.client.close()


if __name__ == "__main__":
    unittest.main()
