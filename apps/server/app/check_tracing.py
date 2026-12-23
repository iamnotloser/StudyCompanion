"""Verify one fictional LangGraph + model trace in the configured LangSmith project."""
import os
import time
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv


def main() -> int:
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)
    required = ("OPENAI_API_KEY", "OPENAI_MODEL", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT")
    if os.getenv("APP_MODE", "").lower() != "openai" or os.getenv("LANGSMITH_TRACING", "").lower() != "true":
        print("Set APP_MODE=openai and LANGSMITH_TRACING=true in the local .env first.")
        return 1
    if any(not os.getenv(name, "").strip() for name in required):
        print("Model and LangSmith settings are incomplete; check the local .env.")
        return 1

    # Imports occur after loading settings, before the first graph/model invocation.
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from langsmith import Client
    from .graph import graph

    trace_id = uuid4()
    try:
        result = graph.invoke(
            {"tasks": ["Fictional task: practise Python loops"], "draft": [], "mode": ""},
            config={"run_id": trace_id, "run_name": "study-companion-tracing-smoke-test"},
        )
        if result["mode"] != "openai":
            raise ValueError("Unexpected planner mode")
        wait_for_all_tracers()
        client = Client()
        for _ in range(10):
            runs = list(client.list_runs(project_name=os.environ["LANGSMITH_PROJECT"], trace_id=trace_id, limit=50))
            if any(run.run_type == "llm" for run in runs) and any(run.name == "make_draft" for run in runs):
                print(f"SUCCESS: graph node and model call found in trace {trace_id}")
                return 0
            time.sleep(2)
        print(f"INCOMPLETE: model returned, but graph node and model trace were not both visible for {trace_id}")
        return 1
    except Exception as exc:
        # Provider errors can contain request data or credentials; do not print them.
        print(f"FAILED: {type(exc).__name__}; check local configuration and connectivity.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
