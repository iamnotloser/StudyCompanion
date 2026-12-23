"""Opt-in, local-development task storage. This is not a multi-user service."""
import os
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


def create_task(title: str, *, table: str = "dev_tasks") -> dict:
    with psycopg2.connect(database_url()) as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, title TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            task_id = str(uuid4())
            cursor.execute(sql.SQL("INSERT INTO {} (id, title) VALUES (%s, %s) RETURNING created_at").format(sql.Identifier(table)), (task_id, title))
            created_at = cursor.fetchone()[0]
    return {"id": task_id, "title": title, "created_at": created_at.isoformat()}


def list_tasks(*, table: str = "dev_tasks") -> list[dict]:
    with psycopg2.connect(database_url()) as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, title TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("SELECT id, title, created_at FROM {} ORDER BY created_at, id LIMIT 100").format(sql.Identifier(table)))
            return [{"id": str(row[0]), "title": row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]


def save_plan(plan_id: str, tasks: list[dict], *, table: str = "dev_plans") -> dict:
    with psycopg2.connect(database_url()) as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, tasks JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("INSERT INTO {} (id, tasks) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING").format(sql.Identifier(table)), (plan_id, Json(tasks)))
            cursor.execute(sql.SQL("SELECT id, tasks, created_at FROM {} WHERE id = %s").format(sql.Identifier(table)), (plan_id,))
            row = cursor.fetchone()
            if row[1] != tasks:
                raise PlanConflictError("Plan ID already used for different contents")
            return {"id": str(row[0]), "tasks": row[1], "created_at": row[2].isoformat()}


def list_plans(*, table: str = "dev_plans") -> list[dict]:
    with psycopg2.connect(database_url()) as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id UUID PRIMARY KEY, tasks JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())").format(sql.Identifier(table)))
            cursor.execute(sql.SQL("SELECT id, tasks, created_at FROM {} ORDER BY created_at DESC, id DESC LIMIT 50").format(sql.Identifier(table)))
            return [{"id": str(row[0]), "tasks": row[1], "created_at": row[2].isoformat()} for row in cursor.fetchall()]
