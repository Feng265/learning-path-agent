from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator


class SQLiteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init_db(self) -> None:
        with self.session() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    goal TEXT NOT NULL,
                    foundation TEXT NOT NULL,
                    available_time TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    week_number INTEGER NOT NULL,
                    strategy TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plan_id INTEGER NOT NULL,
                    task_date TEXT NOT NULL,
                    title TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    topics_json TEXT NOT NULL,
                    resources_json TEXT NOT NULL,
                    planned_minutes INTEGER NOT NULL DEFAULT 60,
                    actual_minutes INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'pending',
                    completed_at TEXT,
                    FOREIGN KEY(plan_id) REFERENCES plans(id)
                );

                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    rating TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id)
                );

                CREATE TABLE IF NOT EXISTS review_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    source_task_id INTEGER,
                    learned_on TEXT NOT NULL,
                    review_on TEXT NOT NULL,
                    interval_days INTEGER NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def save_profile(self, goal: str, foundation: str, available_time: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO profiles(id, goal, foundation, available_time, created_at, updated_at)
                VALUES(1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    goal=excluded.goal,
                    foundation=excluded.foundation,
                    available_time=excluded.available_time,
                    updated_at=excluded.updated_at
                """,
                (goal, foundation, available_time, now, now),
            )

    def get_profile(self) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE id = 1").fetchone()
        return dict(row) if row else None

    def next_week_number(self) -> int:
        with self.session() as conn:
            row = conn.execute("SELECT COALESCE(MAX(week_number), 0) + 1 AS week_number FROM plans").fetchone()
        return int(row["week_number"])

    def save_plan(self, week_number: int, strategy: str, days: list[dict[str, Any]]) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self.session() as conn:
            cursor = conn.execute(
                "INSERT INTO plans(week_number, strategy, content_json, created_at) VALUES(?, ?, ?, ?)",
                (week_number, strategy, json.dumps(days, ensure_ascii=False), now),
            )
            plan_id = int(cursor.lastrowid)
            for day in days:
                conn.execute(
                    """
                    INSERT INTO tasks(
                        plan_id, task_date, title, objective, topics_json, resources_json, planned_minutes
                    ) VALUES(?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan_id,
                        day["date"],
                        day["title"],
                        day["objective"],
                        json.dumps(day.get("topics", []), ensure_ascii=False),
                        json.dumps(day.get("resources", []), ensure_ascii=False),
                        int(day.get("planned_minutes", 60)),
                    ),
                )
        return plan_id

    def get_today_task(self, today: date | None = None) -> dict[str, Any] | None:
        day = (today or date.today()).isoformat()
        with self.session() as conn:
            row = conn.execute(
                """
                SELECT * FROM tasks
                WHERE task_date = ? AND status = 'pending'
                ORDER BY id DESC
                LIMIT 1
                """,
                (day,),
            ).fetchone()
        return self._task_from_row(row) if row else None

    def complete_task(self, task_id: int, rating: str, note: str, actual_minutes: int) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.session() as conn:
            task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not task:
                return
            conn.execute(
                """
                UPDATE tasks
                SET status='completed', actual_minutes=?, completed_at=?
                WHERE id=?
                """,
                (actual_minutes, now, task_id),
            )
            conn.execute(
                "INSERT INTO feedback(task_id, rating, note, created_at) VALUES(?, ?, ?, ?)",
                (task_id, rating, note, now),
            )
            topics = json.loads(task["topics_json"])
            self._schedule_reviews(conn, task_id, topics, date.fromisoformat(task["task_date"]))

    def _schedule_reviews(
        self,
        conn: sqlite3.Connection,
        task_id: int,
        topics: list[str],
        learned_on: date,
    ) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        for topic in topics:
            for interval in (1, 3, 7, 14):
                conn.execute(
                    """
                    INSERT INTO review_items(topic, source_task_id, learned_on, review_on, interval_days, created_at)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (topic, task_id, learned_on.isoformat(), (learned_on + timedelta(days=interval)).isoformat(), interval, now),
                )

    def due_reviews(self, today: date | None = None) -> list[dict[str, Any]]:
        day = (today or date.today()).isoformat()
        with self.session() as conn:
            rows = conn.execute(
                """
                SELECT * FROM review_items
                WHERE completed = 0 AND review_on <= ?
                ORDER BY review_on ASC, id ASC
                """,
                (day,),
            ).fetchall()
        return [
            {
                **dict(row),
                "question": f"请不用资料解释：{row['topic']} 的核心概念、常见错误和一个例子。",
            }
            for row in rows
        ]

    def mark_review_completed(self, review_id: int) -> None:
        with self.session() as conn:
            conn.execute("UPDATE review_items SET completed = 1 WHERE id = ?", (review_id,))

    def weekly_completion_stats(self) -> dict[str, Any]:
        start = date.today() - timedelta(days=6)
        with self.session() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS count FROM tasks WHERE task_date >= ?",
                (start.isoformat(),),
            ).fetchone()["count"]
            completed = conn.execute(
                "SELECT COUNT(*) AS count FROM tasks WHERE task_date >= ? AND status = 'completed'",
                (start.isoformat(),),
            ).fetchone()["count"]
            difficult = conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM feedback
                WHERE created_at >= ? AND rating = 'difficult'
                """,
                (start.isoformat(),),
            ).fetchone()["count"]
        return {
            "total": total,
            "completed": completed,
            "difficult_count": difficult,
            "completion_rate": completed / total if total else 0.0,
        }

    def log_event(self, kind: str, content: dict[str, Any]) -> None:
        with self.session() as conn:
            conn.execute(
                "INSERT INTO agent_events(kind, content_json, created_at) VALUES(?, ?, ?)",
                (kind, json.dumps(content, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")),
            )

    def _task_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["topics"] = json.loads(data.pop("topics_json"))
        data["resources"] = json.loads(data.pop("resources_json"))
        return data
