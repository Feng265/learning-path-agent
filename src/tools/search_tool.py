from __future__ import annotations

from typing import Any

import requests

from src.config import AppConfig


class SearchTool:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def search(self, query: str, max_results: int | None = None) -> list[dict[str, str]]:
        limit = max_results or self.config.search_max_results
        if self.config.tavily_api_key:
            results = self._search_tavily(query, limit)
            if results:
                return results
        if self.config.raw.get("search", {}).get("provider") == "duckduckgo":
            results = self._search_duckduckgo(query, limit)
            if results:
                return results
        return self._curated_free_resources(query, limit)

    def _search_tavily(self, query: str, limit: int) -> list[dict[str, str]]:
        try:
            response = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self.config.tavily_api_key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": limit,
                    "include_answer": False,
                },
                timeout=8,
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            return [
                {
                    "title": item.get("title", "Untitled"),
                    "url": item.get("url", ""),
                    "snippet": item.get("content", ""),
                    "source": "tavily",
                }
                for item in payload.get("results", [])
                if item.get("url")
            ]
        except Exception:
            return []

    def _curated_free_resources(self, query: str, limit: int) -> list[dict[str, str]]:
        query_lower = query.lower()
        resources = [
            {
                "title": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/",
                "snippet": "免费的编程、Web、数据分析和项目实践课程。",
                "source": "curated_fallback",
            },
            {
                "title": "Kaggle Learn",
                "url": "https://www.kaggle.com/learn",
                "snippet": "免费的 Python、Pandas、机器学习和数据分析微课程。",
                "source": "curated_fallback",
            },
            {
                "title": "Python 官方教程",
                "url": "https://docs.python.org/zh-cn/3/tutorial/",
                "snippet": "Python 官方中文教程，适合补基础和查标准语法。",
                "source": "curated_fallback",
            },
            {
                "title": "MDN Web Docs Learn",
                "url": "https://developer.mozilla.org/zh-CN/docs/Learn",
                "snippet": "免费的 Web 前端基础与实践文档。",
                "source": "curated_fallback",
            },
            {
                "title": "LangChain Python Docs",
                "url": "https://python.langchain.com/docs/introduction/",
                "snippet": "LangChain 官方 Python 文档，适合学习 Agent 和工具调用。",
                "source": "curated_fallback",
            },
            {
                "title": "LangGraph Docs",
                "url": "https://langchain-ai.github.io/langgraph/",
                "snippet": "LangGraph 官方文档，适合学习状态图、节点和 Agent 工作流。",
                "source": "curated_fallback",
            },
        ]
        if "agent" in query_lower or "langchain" in query_lower or "langgraph" in query_lower:
            ordered = resources[4:] + resources[:4]
        elif "python" in query_lower or "数据" in query or "pandas" in query_lower:
            ordered = [resources[1], resources[2], resources[0], resources[5], resources[4], resources[3]]
        else:
            ordered = resources
        return ordered[:limit]

    def _search_duckduckgo(self, query: str, limit: int) -> list[dict[str, str]]:
        try:
            from duckduckgo_search import DDGS

            with DDGS() as ddgs:
                rows = list(ddgs.text(query, max_results=limit))
            return [
                {
                    "title": item.get("title", "Untitled"),
                    "url": item.get("href", ""),
                    "snippet": item.get("body", ""),
                    "source": "duckduckgo",
                }
                for item in rows
                if item.get("href")
            ]
        except Exception:
            return []
