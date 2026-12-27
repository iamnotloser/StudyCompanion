from pathlib import Path
import os
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Annotated
from typing import Literal
from uuid import UUID

load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)

from .graph import graph
from . import focus, memory, storage, voice, supervision
from .planner import PlanItem
from .scheduling import Routine, ScheduleRequest, schedule
from .conversation import ConversationRequest, ProposedPlan, chat_graph, validate_plan_time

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


class ConfirmChatPlanRequest(BaseModel):
    id: UUID
    plan: ProposedPlan
    save_routine: bool = False


class StartFocusRequest(BaseModel):
    id: UUID
    plan_id: UUID
    task_index: int = Field(ge=0, le=19)


class ExtendFocusRequest(BaseModel):
    minutes: int = Field(ge=1, le=120)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000, pattern=r".*\S.*")


class SupervisionConsent(BaseModel):
    consent: Literal[True]


class SupervisionHeartbeat(BaseModel):
    lease: str = Field(min_length=32, max_length=128)


@app.post("/api/dev/voice/transcribe")
async def transcribe_voice(request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > voice.MAX_WAV_BYTES:
            raise HTTPException(status_code=413, detail="录音过长，请缩短后重试。")
    try:
        from starlette.concurrency import run_in_threadpool
        text = await run_in_threadpool(voice.transcribe_cloud, bytes(data))
        return {"text": text}
    except ValueError:
        raise HTTPException(status_code=422, detail="无法读取录音，请重试。") from None
    except Exception:
        raise HTTPException(status_code=503, detail="云端语音识别暂时不可用，请检查网络与服务配置。") from None


@app.post("/api/dev/voice/speech")
def speak(payload: SpeechRequest):
    try:
        audio = voice.synthesize(payload.text.strip())
        return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(status_code=503, detail="语音回复暂时不可用，文字回复仍可使用。") from None


@app.get("/health")
def health():
    return {"status": "ok", "mode": os.getenv("APP_MODE", "mock").strip().lower()}


@app.get("/api/dev/identity")
def dev_identity():
    return {"service": "study-companion-dev"}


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


@app.post("/api/dev/conversation")
def converse(request: ConversationRequest):
    try:
        saved_routine = storage.get_routine()
        saved_memories = []
        if request.use_memory:
            hits = memory.get_memory().search(request.messages[-1].content, filters={"user_id": memory.DEV_USER}, top_k=3)
            saved_memories = [str(item["memory"])[:1000] for item in hits["results"] if item.get("memory")]
        result = chat_graph.invoke({"request": request, "routine": saved_routine, "memories": saved_memories})["result"]
        return result.model_dump(mode="json")
    except Exception:
        raise HTTPException(status_code=503, detail="暂时无法生成回复，请检查本地数据库和模型配置后重试。") from None


@app.get("/api/dev/memory-availability")
def memory_availability():
    return {"available": os.getenv("DEV_MEMORY_ENABLED", "").strip().lower() == "true"
            and os.getenv("DEV_STORAGE_ENABLED", "").strip().lower() == "true"
            and bool(os.getenv("OPENAI_API_KEY", "").strip())
            and bool(os.getenv("MEM0_EMBEDDING_MODEL", "").strip())
            and bool(os.getenv("MEM0_EMBEDDING_DIMENSIONS", "").strip())}


@app.post("/api/dev/chat-plans")
def confirm_chat_plan(payload: ConfirmChatPlanRequest):
    try:
        validate_plan_time(payload.plan, datetime.now())
    except ValueError:
        raise HTTPException(status_code=422, detail="计划时间已过，请重新生成。") from None
    data = {"plan": payload.plan.model_dump(mode="json"), "save_routine": payload.save_routine}
    try:
        return storage.save_chat_plan(str(payload.id), data, payload.save_routine)
    except storage.PlanConflictError:
        raise HTTPException(status_code=409, detail="计划编号已使用，请重新生成草案。") from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法保存计划，请检查本地数据库。") from None


@app.get("/api/dev/chat-plans")
def get_chat_plans():
    try:
        return {"plans": storage.list_chat_plans()}
    except Exception:
        raise HTTPException(status_code=503, detail="无法读取计划，请检查本地数据库。") from None


@app.get("/api/dev/focus")
def get_focus():
    try:
        return focus.status()
    except Exception:
        raise HTTPException(status_code=503, detail="无法读取专注状态。") from None


@app.get("/api/dev/supervision")
def get_supervision():
    return supervision.status()


@app.post("/api/dev/supervision/start")
def start_supervision(payload: SupervisionConsent, request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in {"http://localhost:19000", "http://127.0.0.1:19000", "http://tauri.localhost"}:
        raise HTTPException(status_code=403, detail="来源不受支持。")
    try:
        return supervision.start()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法启动监督，请检查本地服务。") from None


@app.post("/api/dev/supervision/stop")
def stop_supervision():
    return supervision.stop()


@app.post("/api/dev/supervision/heartbeat")
def supervision_heartbeat(payload: SupervisionHeartbeat, request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in {"http://localhost:19000", "http://127.0.0.1:19000", "http://tauri.localhost"}:
        raise HTTPException(status_code=403, detail="来源不受支持。")
    try:
        return supervision.heartbeat(payload.lease)
    except ValueError:
        raise HTTPException(status_code=409, detail="监督已停止或连接已失效。") from None


@app.post("/api/dev/focus")
def start_focus(payload: StartFocusRequest):
    try:
        return focus.start(payload.id, payload.plan_id, payload.task_index)
    except focus.FocusConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法开始专注，请检查本地数据库。") from None


@app.post("/api/dev/focus/{session_id}/extend")
def extend_focus(session_id: UUID, payload: ExtendFocusRequest):
    try:
        return focus.extend(session_id, payload.minutes)
    except focus.FocusConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法延长计时。") from None


@app.post("/api/dev/focus/{session_id}/complete")
def complete_focus(session_id: UUID):
    try:
        result = focus.finish(session_id, completed=True)
        supervision.stop_for_session(session_id)
        return result
    except focus.FocusConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法保存完成状态。") from None


@app.post("/api/dev/focus/{session_id}/cancel")
def cancel_focus(session_id: UUID):
    try:
        result = focus.finish(session_id, completed=False)
        supervision.stop_for_session(session_id)
        return result
    except focus.FocusConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="无法结束当前专注。") from None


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
