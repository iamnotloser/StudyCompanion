import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.scheduling import Routine, ScheduleRequest, schedule


def task(title, priority, duration):
    return {"id": str(uuid4()), "title": title, "priority": priority, "duration_minutes": duration}


class SchedulingTest(unittest.TestCase):
    def test_priority_breaks_and_unallocated_tasks(self):
        data = {"date": "2030-01-02", "not_before": "09:00",
                "routine": {"start": "09:00", "end": "12:00",
                            "unavailable": [{"start": "10:00", "end": "10:30"},
                                            {"start": "10:20", "end": "11:00"}]},
                "tasks": [task("low", "low", 40), task("high", "high", 60), task("medium", "medium", 40)]}
        request = ScheduleRequest.model_validate(data)
        notes = [{"title": t.title, "note": "next"} for t in request.tasks]
        result = schedule(request, notes)
        self.assertEqual([(t["title"], t["start"], t["end"]) for t in result["tasks"]],
                         [("high", "09:00", "10:00"), ("medium", "11:00", "11:40")])
        self.assertEqual([t["title"] for t in result["unscheduled"]], ["low"])

    def test_long_task_does_not_block_shorter_task(self):
        request = ScheduleRequest.model_validate({
            "date": "2030-01-02", "not_before": "09:00",
            "routine": {"start": "09:00", "end": "10:00", "unavailable": []},
            "tasks": [task("long", "high", 90), task("short", "low", 30)]})
        result = schedule(request, [{"title": t.title, "note": "next"} for t in request.tasks])
        self.assertEqual([t["title"] for t in result["tasks"]], ["short"])
        self.assertEqual([t["title"] for t in result["unscheduled"]], ["long"])

    def test_lower_priority_can_fill_gap_before_long_high_priority_task(self):
        request = ScheduleRequest.model_validate({
            "date": "2030-01-02", "not_before": "09:00",
            "routine": {"start": "09:00", "end": "13:00", "unavailable": [{"start": "10:00", "end": "11:00"}]},
            "tasks": [task("long", "high", 90), task("short", "low", 30)]})
        result = schedule(request, [{"title": t.title, "note": "next"} for t in request.tasks])
        self.assertEqual([(t["title"], t["start"], t["end"]) for t in result["tasks"]],
                         [("short", "09:00", "09:30"), ("long", "11:00", "12:30")])

    def test_reject_invalid_times_and_duplicate_ids(self):
        with self.assertRaises(ValidationError):
            Routine.model_validate({"start": "22:00", "end": "08:00", "unavailable": []})
        with self.assertRaises(ValidationError):
            Routine.model_validate({"start": "09:00:20", "end": "10:00"})
        item = task("same", "high", 30)
        with self.assertRaises(ValidationError):
            ScheduleRequest.model_validate({"date": "2030-01-02", "not_before": "09:00",
                "routine": {"start": "09:00", "end": "10:00"}, "tasks": [item, item]})

    def test_draft_does_not_write_and_confirm_checks_task_identity(self):
        payload = {"date": "2030-01-02", "not_before": "09:00",
                   "routine": {"start": "09:00", "end": "10:00"}, "tasks": [task("A", "high", 30)]}
        with patch.dict("os.environ", {"APP_MODE": "mock", "LANGSMITH_TRACING": "false"}), \
             patch("app.main.storage.save_schedule") as save:
            client = TestClient(app)
            draft = client.post("/api/dev/schedule", json=payload)
            self.assertEqual(draft.status_code, 200)
            save.assert_not_called()
            result = draft.json()
            result["notes"][0]["title"] = "different"
            confirmed = client.post("/api/dev/schedules", json={
                "id": str(uuid4()), "request": result["request"], "notes": result["notes"], "mode": result["mode"]})
            self.assertEqual(confirmed.status_code, 422)
            save.assert_not_called()
