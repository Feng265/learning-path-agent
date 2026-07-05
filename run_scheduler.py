from __future__ import annotations

from src.agents.learning_agent import LearningAgent
from src.config import load_config
from src.memory.memory_service import MemoryService
from src.scheduler.review_scheduler import ReviewScheduler


def main() -> None:
    config = load_config()
    memory = MemoryService(config)
    agent = LearningAgent(config, memory)
    scheduler = ReviewScheduler(config, memory, agent)
    scheduler.run_forever()


if __name__ == "__main__":
    main()
