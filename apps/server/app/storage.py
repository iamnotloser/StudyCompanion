"""Opt-in, local-development task storage. This is not a multi-user service."""
import os
from contextlib import contextmanager
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json


class PlanConflictError(Exception):
    pass


def database_url() -> str:
    if os.getenv("DEV_STORAGE_ENABLED", "").lower() != "true":
        raise ValueError("Development storage is disabled")
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise ValueError("DATABASE_URL is required")
    return url


@contextmanager
def connection():
    conn = psycopg2.connect(database_url())
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def create_task(title: str, *, table: str = "dev_tasks") -> dict:
    with connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, title TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            task_id = str(uuid4())
            cursor.execute(sql.SQL("INSERT INTO {} (id, title) VALUES (%s, %s) RETURNING created_at").format(sql.Identifier(table)), (task_id, title))
            created_at = cursor.fetchone()[0]
    return {"id": task_id, "title": title, "created_at": created_at.isoformat()}


def list_tasks(*, table: str = "dev_tasks") -> list[dict]:
    with connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, title TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("SELECT id, title, created_at FROM {} ORDER BY created_at, id LIMIT 100").format(sql.Identifier(table)))
            return [{"id": str(row[0]), "title": row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]


def save_plan(plan_id: str, tasks: list[dict], *, table: str = "dev_plans") -> dict:
    with connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, tasks JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("INSERT INTO {} (id, tasks) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING").format(sql.Identifier(table)), (plan_id, Json(tasks)))
            cursor.execute(sql.SQL("SELECT id, tasks, created_at FROM {} WHERE id = %s").format(sql.Identifier(table)), (plan_id,))
            row = cursor.fetchone()
            if row[1] != tasks:
                raise PlanConflictError("Plan ID already used for different contents")
            return {"id": str(row[0]), "tasks": row[1], "created_at": row[2].isoformat()}


def list_plans(*, table: str = "dev_plans") -> list[dict]:
    with connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, tasks JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("SELECT id, tasks, created_at FROM {} ORDER BY created_at DESC, id DESC LIMIT 50").format(sql.Identifier(table)))
            return [{"id": str(row[0]), "tasks": row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]


def get_routine(*, table: str = "dev_routine"):
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
        cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id BOOLEAN PRIMARY KEY DEFAULT true CHECK (id), data JSONB NOT NULL)").format(sql.Identifier(table)))
        cursor.execute(sql.SQL("SELECT data FROM {} WHERE id = true").format(sql.Identifier(table)))
        row = cursor.fetchone()
        return row[0] if row else None


def save_routine(routine: dict, *, table: str = "dev_routine"):
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
        cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id BOOLEAN PRIMARY KEY DEFAULT true CHECK (id), data JSONB NOT NULL)").format(sql.Identifier(table)))
        cursor.execute(sql.SQL("INSERT INTO {} (id, data) VALUES (true, %s) ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data").format(sql.Identifier(table)), (Json(routine),))
    return routine


def save_schedule(schedule_id: str, data: dict, *, table: str = "dev_schedules"):
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
        cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, data JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
        cursor.execute(sql.SQL("INSERT INTO {} (id, data) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING").format(sql.Identifier(table)), (schedule_id, Json(data)))
        cursor.execute(sql.SQL("SELECT data, created_at FROM {} WHERE id = %s").format(sql.Identifier(table)), (schedule_id,))
        saved, created = cursor.fetchone()
        if saved != data:
            raise PlanConflictError("Schedule ID already used for different contents")
        return {"id": schedule_id, **saved, "created_at": created.isoformat()}


def list_schedules(*, table: str = "dev_schedules"):
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
        cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, data JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
        cursor.execute(sql.SQL("SELECT id, data, created_at FROM {} ORDER BY created_at DESC, id DESC LIMIT 50").format(sql.Identifier(table)))
        return [{"id": str(row[0]), **row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]


def save_chat_plan(plan_id: str, data: dict, save_routine_setting: bool, *, table: str = "dev_chat_plans", routine_table: str = "dev_routine"):
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
        cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, data JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
        cursor.execute(sql.SQL("INSERT INTO {} (id, data) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING").format(sql.Identifier(table)), (plan_id, Json(data)))
        inserted = cursor.rowcount == 1
        cursor.execute(sql.SQL("SELECT data, created_at FROM {} WHERE id = %s").format(sql.Identifier(table)), (plan_id,))
        saved, created = cursor.fetchone()
        if saved != data:
            raise PlanConflictError("Plan ID already used for different contents")
        if inserted and save_routine_setting:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (routine_table,))
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id BOOLEAN PRIMARY KEY DEFAULT true CHECK (id), data JSONB NOT NULL)").format(sql.Identifier(routine_table)))
            cursor.execute(sql.SQL("INSERT INTO {} (id, data) VALUES (true, %s) ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data").format(sql.Identifier(routine_table)), (Json(data["plan"]["routine"]),))
        return {"id": plan_id, **saved, "created_at": created.isoformat()}


def list_chat_plans():
    with connection() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dev_chat_plans",))
        cursor.execute("CREATE TABLE IF NOT EXISTS dev_chat_plans (id UUID PRIMARY KEY, data JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        cursor.execute("SELECT id, data, created_at FROM dev_chat_plans ORDER BY created_at DESC, id DESC LIMIT 50")
        return [{"id": str(row[0]), **row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]
