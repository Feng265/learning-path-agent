from __future__ import annotations

from typing import Any

from src.agents.graph import LearningAgentGraph
from src.config import AppConfig
from src.memory.memory_service import MemoryService
from src.tools.calendar_tool import CalendarTool
from src.tools.search_tool import SearchTool


class LearningAgent:
    def __init__(self, config: AppConfig, memory: MemoryService) -> None:
        self.config = config
        self.memory = memory
        self.search_tool = SearchTool(config)
        self.calendar_tool = CalendarTool(config)
        self.llm = self._build_llm()
        self.graph = LearningAgentGraph(memory, self.search_tool, self.calendar_tool, self.llm)

    def chat(self, user_input: str) -> str:
        result = self.graph.invoke(user_input)
        return result.get("response", "")

    def run_weekly_review(self) -> str:
        result = self.graph.invoke("scheduled weekly review", weekly_review=True)
        return result.get("response", "")

    def _build_llm(self) -> Any | None:
        if not self.config.llm_api_key:
            return None
        try:
            from langchain_openai import ChatOpenAI

            kwargs: dict[str, Any] = {
                "model": self.config.llm_model,
                "api_key": self.config.llm_api_key,
                "temperature": self.config.llm_temperature,
            }
            if self.config.llm_base_url:
                kwargs["base_url"] = self.config.llm_base_url
            return ChatOpenAI(**kwargs)
        except Exception:
            return None
