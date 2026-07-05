from __future__ import annotations

import time
from datetime import date

import schedule

from src.agents.learning_agent import LearningAgent
from src.config import AppConfig
from src.memory.memory_service import MemoryService
from src.scheduler.notifications import Notifier


class ReviewScheduler:
    def __init__(self, config: AppConfig, memory: MemoryService, agent: LearningAgent) -> None:
        self.config = config
        self.memory = memory
        self.agent = agent
        title = config.raw.get("scheduler", {}).get("notify_title", "Learning Path Agent")
        self.notifier = Notifier(title)

    def run_forever(self) -> None:
        interval = int(self.config.raw.get("scheduler", {}).get("check_interval_minutes", 30))
        weekly_time = self.config.raw.get("scheduler", {}).get("weekly_review_time", "20:00")

        schedule.every(interval).minutes.do(self.check_reviews)
        schedule.every().sunday.at(weekly_time).do(self.run_weekly_review)

        print(f"Scheduler started. Review check every {interval} minutes. Weekly review Sunday {weekly_time}.")
        self.check_reviews()
        while True:
            schedule.run_pending()
            time.sleep(1)

    def check_reviews(self) -> None:
        due = self.memory.due_reviews(date.today())
        if not due:
            return

        first = due[0]
        message = (
            f"{len(due)} 个复习任务到期。\n"
            f"测试题：{first['question']}"
        )
        self.notifier.send(message)

    def run_weekly_review(self) -> None:
        message = self.agent.run_weekly_review()
        self.notifier.send(message)
