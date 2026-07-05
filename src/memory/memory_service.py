from __future__ import annotations

from datetime import date
from typing import Any

from src.config import AppConfig
from src.memory.sqlite_store import SQLiteStore
from src.memory.vector_store import VectorMemory


class MemoryService:
    def __init__(self, config: AppConfig) -> None:
        self.sqlite = SQLiteStore(config.sqlite_path)
        self.vector = VectorMemory(config.chroma_path, config.collection_name)

    def save_profile(self, goal: str, foundation: str, available_time: str) -> None:
        self.sqlite.save_profile(goal, foundation, available_time)

    def get_profile(self) -> dict[str, Any] | None:
        return self.sqlite.get_profile()

    def next_week_number(self) -> int:
        return self.sqlite.next_week_number()

    def save_plan(self, week_number: int, strategy: str, days: list[dict[str, Any]]) -> int:
        return self.sqlite.save_plan(week_number, strategy, days)

    def get_today_task(self) -> dict[str, Any] | None:
        return self.sqlite.get_today_task()

    def complete_task(self, task_id: int, rating: str, note: str, actual_minutes: int) -> None:
        self.sqlite.complete_task(task_id, rating, note, actual_minutes)
        if note:
            kind = "error" if rating == "difficult" else "note"
            self.add_note("task-feedback", note, kind=kind)

    def add_note(self, topic: str, text: str, kind: str = "note") -> str:
        return self.vector.add(topic, text, kind=kind)

    def search_notes(self, query: str, kind: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        return self.vector.search(query, kind=kind, limit=limit)

    def due_reviews(self, today: date | None = None) -> list[dict[str, Any]]:
        return self.sqlite.due_reviews(today)

    def mark_review_completed(self, review_id: int) -> None:
        self.sqlite.mark_review_completed(review_id)

    def weekly_completion_stats(self) -> dict[str, Any]:
        return self.sqlite.weekly_completion_stats()

    def log_event(self, kind: str, content: dict[str, Any]) -> None:
        self.sqlite.log_event(kind, content)
