from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)

from .graph import graph

app = FastAPI(title="Study Companion M0", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:1420", "http://127.0.0.1:1420", "http://tauri.localhost"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class PlanRequest(BaseModel):
    tasks: list[str] = Field(min_length=1, max_length=20)


@app.get("/health")
def health():
    return {"status": "ok", "mode": "mock"}


@app.post("/api/dev/plan")
def draft_plan(request: PlanRequest):
    result = graph.invoke({"tasks": request.tasks, "draft": []})
    return {"status": "draft", "mode": "mock", "tasks": result["draft"]}
