"""Development-only planner. Cloud calls require explicit local configuration."""
import json
import os

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field


class PlanItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=500)
    note: str = Field(min_length=1, max_length=1000)


class PlanOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tasks: list[PlanItem] = Field(min_length=1, max_length=20)


def plan_tasks(tasks: list[str]) -> tuple[str, list[dict[str, str]]]:
    mode = os.getenv("APP_MODE", "mock").strip().lower()
    if mode == "mock":
        return mode, [{"title": task, "note": "待用户安排时间"} for task in tasks]
    if mode != "openai":
        raise ValueError("APP_MODE must be mock or openai")

    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "").strip()
    if not key or not model:
        raise ValueError("OPENAI_API_KEY and OPENAI_MODEL are required for openai mode")

    kwargs = {"api_key": key, "timeout": 30.0, "max_retries": 0}
    base_url = os.getenv("OPENAI_BASE_URL", "").strip()
    if base_url:
        kwargs["base_url"] = base_url
    client = OpenAI(**kwargs)
    if os.getenv("LANGSMITH_TRACING", "").lower() == "true":
        from langsmith.wrappers import wrap_openai
        client = wrap_openai(client)
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "Return a JSON object with a tasks array. For each provided task, return its title and a short Chinese note suggesting a next step. Do not invent times. This is a draft for the user to confirm."},
            {"role": "user", "content": json.dumps({"tasks": tasks}, ensure_ascii=False)},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise ValueError("Model returned an empty response")
    result = PlanOutput.model_validate_json(content)
    if [item.title for item in result.tasks] != tasks:
        raise ValueError("Model changed the supplied tasks")
    return mode, [item.model_dump() for item in result.tasks]
