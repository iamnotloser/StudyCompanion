"""Single-device development timer and durable visual growth."""
from uuid import UUID

from . import storage


class FocusConflict(Exception):
    pass


def _prepare(cur):
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dev_focus",))
    cur.execute("""CREATE TABLE IF NOT EXISTS dev_focus_sessions (
        id UUID PRIMARY KEY, plan_id UUID NOT NULL, task_index INTEGER NOT NULL,
        title TEXT NOT NULL, duration_minutes INTEGER NOT NULL,
        ends_at TIMESTAMPTZ NOT NULL, state TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
    cur.execute("""CREATE TABLE IF NOT EXISTS dev_pet_growth (
        id BOOLEAN PRIMARY KEY DEFAULT true CHECK (id), completed_count INTEGER NOT NULL DEFAULT 0)""")


def _session(row):
    if row is None:
        return None
    return {"id": str(row[0]), "plan_id": str(row[1]), "task_index": row[2],
            "title": row[3], "duration_minutes": row[4], "ends_at": row[5].isoformat(),
            "state": row[6]}


def _count(cur):
    cur.execute("SELECT completed_count FROM dev_pet_growth WHERE id = true")
    row = cur.fetchone()
    return row[0] if row else 0


def _completed_tasks(cur):
    cur.execute("SELECT DISTINCT plan_id, task_index FROM dev_focus_sessions WHERE state = 'completed'")
    return [{"plan_id": str(row[0]), "task_index": row[1]} for row in cur.fetchall()]


def status():
    with storage.connection() as conn, conn.cursor() as cur:
        _prepare(cur)
        cur.execute("SELECT id, plan_id, task_index, title, duration_minutes, ends_at, state FROM dev_focus_sessions WHERE state = 'running' ORDER BY created_at DESC LIMIT 1")
        return {"session": _session(cur.fetchone()), "completed_count": _count(cur), "completed_tasks": _completed_tasks(cur)}


def start(session_id: UUID, plan_id: UUID, task_index: int):
    with storage.connection() as conn, conn.cursor() as cur:
        _prepare(cur)
        cur.execute("SELECT id, plan_id, task_index, title, duration_minutes, ends_at, state FROM dev_focus_sessions WHERE id = %s", (str(session_id),))
        existing = _session(cur.fetchone())
        if existing:
            if existing["plan_id"] != str(plan_id) or existing["task_index"] != task_index:
                raise FocusConflict("计时编号已使用")
            return {"session": existing, "completed_count": _count(cur), "completed_tasks": _completed_tasks(cur)}
        cur.execute("SELECT 1 FROM dev_focus_sessions WHERE state = 'running' LIMIT 1")
        if cur.fetchone():
            raise FocusConflict("已有正在进行的专注任务")
        cur.execute("SELECT 1 FROM dev_focus_sessions WHERE plan_id = %s AND task_index = %s AND state = 'completed' LIMIT 1", (str(plan_id), task_index))
        if cur.fetchone():
            raise FocusConflict("这项任务已经完成")
        cur.execute("SELECT data FROM dev_chat_plans WHERE id = %s", (str(plan_id),))
        row = cur.fetchone()
        if not row:
            raise FocusConflict("未找到已保存的计划")
        tasks = row[0]["plan"]["tasks"]
        if task_index < 0 or task_index >= len(tasks):
            raise FocusConflict("未找到任务")
        task = tasks[task_index]
        cur.execute("""INSERT INTO dev_focus_sessions (id, plan_id, task_index, title, duration_minutes, ends_at, state)
                       VALUES (%s,%s,%s,%s,%s,now() + (%s * interval '1 minute'),'running')
                       RETURNING id, plan_id, task_index, title, duration_minutes, ends_at, state""",
                    (str(session_id), str(plan_id), task_index, task["title"], task["duration_minutes"], task["duration_minutes"]))
        return {"session": _session(cur.fetchone()), "completed_count": _count(cur), "completed_tasks": _completed_tasks(cur)}


def extend(session_id: UUID, minutes: int):
    with storage.connection() as conn, conn.cursor() as cur:
        _prepare(cur)
        cur.execute("""UPDATE dev_focus_sessions SET ends_at = GREATEST(ends_at, now()) + (%s * interval '1 minute'),
                       duration_minutes = duration_minutes + %s WHERE id = %s AND state = 'running'
                       RETURNING id, plan_id, task_index, title, duration_minutes, ends_at, state""",
                    (minutes, minutes, str(session_id)))
        session = _session(cur.fetchone())
        if not session:
            raise FocusConflict("未找到正在进行的任务")
        return {"session": session, "completed_count": _count(cur), "completed_tasks": _completed_tasks(cur)}


def finish(session_id: UUID, completed: bool):
    with storage.connection() as conn, conn.cursor() as cur:
        _prepare(cur)
        cur.execute("SELECT state FROM dev_focus_sessions WHERE id = %s", (str(session_id),))
        row = cur.fetchone()
        if not row or (row[0] != "running" and row[0] != ("completed" if completed else "cancelled")):
            raise FocusConflict("任务状态已改变")
        if row[0] == "running":
            state = "completed" if completed else "cancelled"
            cur.execute("UPDATE dev_focus_sessions SET state = %s WHERE id = %s", (state, str(session_id)))
            if completed:
                cur.execute("""INSERT INTO dev_pet_growth (id, completed_count) VALUES (true, 1)
                               ON CONFLICT (id) DO UPDATE SET completed_count = dev_pet_growth.completed_count + 1""")
        cur.execute("SELECT id, plan_id, task_index, title, duration_minutes, ends_at, state FROM dev_focus_sessions WHERE state = 'running' ORDER BY created_at DESC LIMIT 1")
        return {"session": _session(cur.fetchone()), "completed_count": _count(cur), "completed_tasks": _completed_tasks(cur)}
