"""Single-user development memory. Explicit opt-in sends text to an embedding service."""
import os
from functools import lru_cache
from pathlib import Path

from .storage import database_url

DEV_USER = "local-development-user"


@lru_cache(maxsize=1)
def get_memory():
    if os.getenv("DEV_MEMORY_ENABLED", "").lower() != "true":
        raise ValueError("Development memory is disabled")
    url = database_url()
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("MEM0_EMBEDDING_MODEL", "").strip()
    dimensions = int(os.getenv("MEM0_EMBEDDING_DIMENSIONS", "0"))
    if not key or not model or not 1 <= dimensions <= 2000:
        raise ValueError("Embedding key, model, and dimensions are required")
    # Mem0 creates local history on import. Keep it in the ignored project folder.
    data_dir = Path(__file__).resolve().parents[3] / ".mem0-dev"
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["MEM0_TELEMETRY"] = "false"
    os.environ["MEM0_DIR"] = str(data_dir)
    from mem0 import Memory

    return Memory.from_config({
        "vector_store": {"provider": "pgvector", "config": {
            "collection_name": "dev_memories",
            "connection_string": url,
            "embedding_model_dims": dimensions,
            "hnsw": False,
        }},
        "embedder": {"provider": "openai", "config": {
            "model": model,
            "api_key": key,
            "embedding_dims": dimensions,
        }},
        "history_db_path": str(data_dir / "history.db"),
    })
