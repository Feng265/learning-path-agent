"""Learning Path Architect 的本地 JSON 记忆模块。

这个项目没有引入数据库，而是用 learning_memory.json 保存学习画像、
当前计划、反馈历史和复习时间。这样更适合教学和本地运行。
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any


class MemoryManager:
    """负责读取和写入学习状态。

    文件保持人类可读，便于调试，也方便学习者手动查看或备份自己的进度。
    """

    def __init__(self, file_path: str | Path = "learning_memory.json") -> None:
        self.file_path = Path(file_path)

    def exists(self) -> bool:
        """判断本地记忆文件是否已经存在。"""

        return self.file_path.exists()

    def default_data(self) -> dict[str, Any]:
        """创建应用默认数据结构。

        新用户第一次打开网页时，会以这个结构初始化 learning_memory.json。
        """

        return {
            "profile": {},
            "plan": {"week": 1, "days": []},
            "week_number": 1,
            "current_day_index": 0,
            "completed_topics": [],
            "feedback_history": [],
            "review_schedule": [],
        }

    def load(self) -> dict[str, Any]:
        """从磁盘读取记忆，并补齐缺失的顶层字段。"""

        if not self.exists():
            return self.default_data()

        with self.file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        defaults = self.default_data()
        for key, value in defaults.items():
            data.setdefault(key, value)
        return data

    def save(self, data: dict[str, Any]) -> None:
        """把学习状态保存为格式化 JSON。"""

        with self.file_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)

    def add_review_items(self, data: dict[str, Any], topics: list[str], learned_on: str | None = None) -> dict[str, Any]:
        """按照艾宾浩斯节奏为知识点安排 1、3、7 天后的复习。"""

        learned_date = date.fromisoformat(learned_on) if learned_on else date.today()
        intervals = [1, 3, 7]

        for topic in topics:
            for interval in intervals:
                data["review_schedule"].append(
                    {
                        "topic": topic,
                        "learned_on": learned_date.isoformat(),
                        "review_on": (learned_date + timedelta(days=interval)).isoformat(),
                        "interval_days": interval,
                        "completed": False,
                    }
                )
        return data

    def get_due_reviews(self, today: str | None = None, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """获取今天及以前已经到期、但还没完成的复习任务。"""

        data = data or self.load()
        today_value = today or date.today().isoformat()
        return [
            item
            for item in data.get("review_schedule", [])
            if not item.get("completed") and item.get("review_on", "") <= today_value
        ]

    def mark_due_reviews_complete(self, today: str | None = None, data: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """把所有到期复习任务标记为完成。"""

        external_data = data is not None
        data = data or self.load()
        today_value = today or date.today().isoformat()
        for item in data.get("review_schedule", []):
            if not item.get("completed") and item.get("review_on", "") <= today_value:
                item["completed"] = True
        if external_data:
            return data
        self.save(data)
        return None
