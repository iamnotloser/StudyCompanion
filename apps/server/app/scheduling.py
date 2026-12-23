"""Single-day scheduling for the local development preview."""
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Title = Annotated[str, Field(min_length=1, max_length=500)]
Priority = Literal["high", "medium", "low"]


class TimeBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: time
    end: time

    @field_validator("start", "end")
    @classmethod
    def local_minute(cls, value):
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError("请输入不带时区的小时和分钟")
        return value

    @model_validator(mode="after")
    def check_order(self):
        if self.start >= self.end:
            raise ValueError("结束时间必须晚于开始时间；暂不支持跨天时段")
        return self


class Routine(TimeBlock):
    unavailable: list[TimeBlock] = Field(default_factory=list, max_length=20)


class StudyTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    title: Title
    priority: Priority
    duration_minutes: int = Field(ge=5, le=720)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("任务名称不能为空")
        return value


class ScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: date
    not_before: time
    routine: Routine
    tasks: list[StudyTask] = Field(min_length=1, max_length=20)

    @field_validator("not_before")
    @classmethod
    def local_minute(cls, value):
        return TimeBlock.local_minute(value)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({task.id for task in self.tasks}) != len(self.tasks):
            raise ValueError("任务编号重复")
        return self


def schedule(request: ScheduleRequest, notes: list[dict[str, str]]) -> dict:
    if len(notes) != len(request.tasks):
        raise ValueError("任务建议数量不匹配")
    day = request.date
    start = datetime.combine(day, max(request.routine.start, request.not_before))
    end = datetime.combine(day, request.routine.end)
    blocks = sorted(
        (datetime.combine(day, b.start), datetime.combine(day, b.end))
        for b in request.routine.unavailable
    )
    priority_order = {"high": 0, "medium": 1, "low": 2}
    ordered = sorted(enumerate(request.tasks), key=lambda item: priority_order[item[1].priority])
    scheduled, unscheduled = [], []
    for index, task in ordered:
        duration = timedelta(minutes=task.duration_minutes)
        candidate = start
        for block_start, block_end in blocks:
            if block_end <= candidate:
                continue
            if candidate + duration <= block_start:
                break
            candidate = max(candidate, block_end)
        item = task.model_dump(mode="json")
        item["note"] = notes[index]["note"]
        if candidate + duration <= end:
            item["start"] = candidate.strftime("%H:%M")
            item["end"] = (candidate + duration).strftime("%H:%M")
            scheduled.append(item)
            blocks.append((candidate, candidate + duration))
            blocks.sort()
        else:
            unscheduled.append(item)
    scheduled.sort(key=lambda item: item["start"])
    return {"date": day.isoformat(), "not_before": request.not_before.isoformat(timespec="minutes"),
            "routine": request.routine.model_dump(mode="json"), "tasks": scheduled, "unscheduled": unscheduled}
