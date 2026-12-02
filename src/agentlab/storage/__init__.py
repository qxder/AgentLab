"""Local SQLite persistence for sanitized runs and evaluation reports."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from agentlab.contracts import Run, RunConfig
from agentlab.runtime import Runtime

DEFAULT_DB = Path(".agentlab") / "experiments.sqlite3"


def encode(data) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False)


class Store:
    def __init__(self, path: Path = DEFAULT_DB):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, started_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS runs_started_at ON runs (started_at DESC);
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def save_run(self, run: Run) -> None:
        with self.connection() as db:
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                (run.id, run.started_at, encode(asdict(run))),
            )

    def get_run(self, identifier: str) -> dict | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM runs WHERE id=?", (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def history(self, limit: int = 20, offset: int = 0) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                """SELECT payload FROM runs ORDER BY started_at DESC, id DESC LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()
        return [{key: value for key, value in json.loads(row[0]).items() if key != "events"}
                for row in rows]

    def save_report(self, report: dict) -> None:
        with self.connection() as db:
            db.execute("INSERT INTO reports VALUES (?, ?, ?)",
                       (report["id"], report["created_at"], encode(report)))

    def get_report(self, identifier: str) -> dict | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM reports WHERE id=?", (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def reports(self, limit: int = 20, offset: int = 0) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT payload FROM reports ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [{key: value for key, value in json.loads(row[0]).items() if key != "cases"}
                for row in rows]

    def clear_history(self) -> dict:
        with self.connection() as db:
            runs = db.execute("DELETE FROM runs").rowcount
            reports = db.execute("DELETE FROM reports").rowcount
        return {"runs": runs, "reports": reports}


async def execute_run(
    runtime: Runtime, store: Store, task: str, config: RunConfig, *, record: Run | None = None
) -> Run:
    if record is None:
        record = runtime.prepare(task, config)
        store.save_run(record)
    run = await runtime.run(task, config, record=record)
    store.save_run(run)
    return run
