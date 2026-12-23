from pathlib import Path
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Annotated
from typing import Literal
from uuid import UUID

load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)

from .graph import graph
from . import memory, storage
from .planner import PlanItem
from .scheduling import Routine, ScheduleRequest, schedule

app = FastAPI(title="Study Companion M0", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:19000", "http://127.0.0.1:19000", "http://tauri.localhost"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


class PlanRequest(BaseModel):
    tasks: list[Annotated[str, Field(min_length=1, max_length=500, pattern=r".*\S.*")]] = Field(min_length=1, max_length=20)


class TaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500, pattern=r".*\S.*")


class MemoryRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000, pattern=r".*\S.*")


class ConfirmPlanRequest(BaseModel):
    id: UUID
    tasks: list[PlanItem] = Field(min_length=1, max_length=20)


class ConfirmScheduleRequest(BaseModel):
    id: UUID
    request: ScheduleRequest
    notes: list[PlanItem] = Field(min_length=1, max_length=20)
    mode: Literal["mock", "openai"]


@app.get("/health")
def health():
    return {"status": "ok", "mode": os.getenv("APP_MODE", "mock").strip().lower()}


@app.post("/api/dev/plan")
def draft_plan(request: PlanRequest):
    try:
        result = graph.invoke({"tasks": request.tasks, "draft": [], "mode": ""})
    except Exception:
        # Do not expose provider errors, credentials, or task content to the client.
        raise HTTPException(status_code=503, detail="规划服务不可用，请检查本地配置。") from None
    return {"status": "draft", "mode": result["mode"], "tasks": result["draft"]}


@app.get("/api/dev/tasks")
def get_tasks():
    try:
        return {"tasks": storage.list_tasks()}
    except Exception:
        raise HTTPException(status_code=503, detail="本地任务存储不可用或未启用。") from None


@app.post("/api/dev/tasks")
def post_task(request: TaskRequest):
    try:
        return storage.create_task(request.title.strip())
    except Exception:
        raise HTTPException(status_code=503, detail="本地任务存储不可用或未启用。") from None


@app.get("/api/dev/plans")
def get_plans():
    try:
        return {"plans": storage.list_plans()}
    except Exception:
        raise HTTPException(status_code=503, detail="本地计划存储不可用或未启用。") from None


@app.post("/api/dev/plans")
def confirm_plan(request: ConfirmPlanRequest):
    try:
        return storage.save_plan(str(request.id), [task.model_dump() for task in request.tasks])
    except storage.PlanConflictError:
        raise HTTPException(status_code=409, detail="计划编号已使用，请重新生成草案。") from None
    except Exception:
        raise HTTPException(status_code=503, detail="本地计划存储不可用或未启用。") from None


@app.get("/api/dev/routine")
def get_routine():
    try:
        return {"routine": storage.get_routine()}
    except Exception:
        raise HTTPException(status_code=503, detail="无法读取作息设置。") from None


@app.post("/api/dev/routine")
def update_routine(routine: Routine):
    try:
        return {"routine": storage.save_routine(routine.model_dump(mode="json"))}
    except Exception:
        raise HTTPException(status_code=503, detail="无法保存作息设置。") from None


@app.post("/api/dev/schedule")
def draft_schedule(request: ScheduleRequest):
    try:
        result = graph.invoke({"tasks": [task.title for task in request.tasks], "draft": [], "mode": ""})
        return {"status": "draft", "mode": result["mode"], "request": request.model_dump(mode="json"),
                "notes": result["draft"], "schedule": schedule(request, result["draft"])}
    except Exception:
        raise HTTPException(status_code=503, detail="无法生成计划，请检查模型配置。") from None


@app.post("/api/dev/schedules")
def confirm_schedule(payload: ConfirmScheduleRequest):
    notes = [note.model_dump() for note in payload.notes]
    if [note["title"] for note in notes] != [task.title for task in payload.request.tasks]:
        raise HTTPException(status_code=422, detail="草案与任务不匹配。")
    data = {"schedule": schedule(payload.request, notes), "mode": payload.mode,
            "request": payload.request.model_dump(mode="json")}
    try:
        return storage.save_schedule(str(payload.id), data)
    except storage.PlanConflictError:
        raise HTTPException(status_code=409, detail="计划编号已使用，请重新生成草案。") from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法保存计划，请检查本地数据库。") from None


@app.get("/api/dev/schedules")
def get_schedules():
    try:
        return {"schedules": storage.list_schedules()}
    except Exception:
        raise HTTPException(status_code=503, detail="无法读取计划，请检查本地数据库。") from None


@app.get("/api/dev/memories")
def get_memories():
    try:
        return memory.get_memory().get_all(filters={"user_id": memory.DEV_USER})
    except Exception:
        raise HTTPException(status_code=503, detail="开发记忆不可用或未启用。") from None


@app.post("/api/dev/memories")
def post_memory(request: MemoryRequest):
    try:
        return memory.get_memory().add(request.text.strip(), user_id=memory.DEV_USER, infer=False)
    except Exception:
        raise HTTPException(status_code=503, detail="开发记忆不可用或未启用。") from None


@app.delete("/api/dev/memories/{memory_id}")
def delete_memory(memory_id: UUID):
    try:
        store = memory.get_memory()
        entry = store.get(str(memory_id))
        if not entry or entry.get("user_id") != memory.DEV_USER:
            raise HTTPException(status_code=404, detail="记忆不存在。")
        store.delete(str(memory_id))
        return {"deleted": True}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="开发记忆不可用或未启用。") from None
