from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from src.tools.calendar_tool import CalendarTool
from src.tools.search_tool import SearchTool


class AgentState(TypedDict, total=False):
    user_input: str
    actions: list[str]
    reason: str
    tool_results: dict[str, Any]
    response: str
    weekly_review: bool


class LearningAgentGraph:
    def __init__(self, memory: Any, search_tool: SearchTool, calendar_tool: CalendarTool, llm: Any = None) -> None:
        self.memory = memory
        self.search_tool = search_tool
        self.calendar_tool = calendar_tool
        self.llm = llm
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(AgentState)
        graph.add_node("planner", self.planner)
        graph.add_node("executor", self.executor)
        graph.add_node("reflector", self.reflector)
        graph.set_entry_point("planner")
        graph.add_edge("planner", "executor")
        graph.add_edge("executor", "reflector")
        graph.add_edge("reflector", END)
        return graph.compile()

    def invoke(self, user_input: str, weekly_review: bool = False) -> AgentState:
        return self.graph.invoke({"user_input": user_input, "weekly_review": weekly_review})

    def planner(self, state: AgentState) -> AgentState:
        if state.get("weekly_review"):
            return {"actions": ["weekly_review"], "reason": "scheduled weekly review"}

        text = state.get("user_input", "")
        lowered = text.lower()
        actions: list[str] = []

        if any(key in text for key in ["免费课程", "课程", "资源", "链接", "找个", "推荐资料"]):
            actions.append("search_resources")
        if any(key in text for key in ["时间段", "日历", "明天", "今天几点", "有空"]):
            actions.append("recommend_calendar_slots")
        if any(key in text for key in ["以前", "犯过什么错", "历史错误", "错题", "卡点"]):
            actions.append("retrieve_mistakes")
        if any(key in text for key in ["计划", "学习路径", "本周", "下周"]):
            actions.append("create_week_plan")
        if any(key in lowered for key in ["done", "completed", "完成"]) or "打卡" in text:
            actions.append("record_progress")
        if not actions:
            actions.append("answer_directly")

        return {"actions": actions, "reason": "rule-based intent planning"}

    def executor(self, state: AgentState) -> AgentState:
        text = state.get("user_input", "")
        tool_results: dict[str, Any] = {}
        actions = state.get("actions", [])

        if "search_resources" in actions:
            query = text if text else "免费学习课程"
            tool_results["search_resources"] = self.search_tool.search(query)

        if "recommend_calendar_slots" in actions:
            target_date = date.today() + timedelta(days=1) if "明天" in text else date.today()
            tool_results["calendar_slots"] = self.calendar_tool.recommend_slots(target_date)

        if "retrieve_mistakes" in actions:
            tool_results["mistakes"] = self.memory.search_notes(text, kind="error", limit=5)

        if "create_week_plan" in actions:
            tool_results["plan"] = self._create_week_plan("review")

        if "record_progress" in actions:
            task = self.memory.get_today_task()
            if task:
                self.memory.complete_task(task["id"], "medium", "自然语言打卡完成", 0)
                tool_results["record_progress"] = {"status": "completed", "task": task["title"]}
            else:
                tool_results["record_progress"] = {"status": "no_task"}

        if "weekly_review" in actions:
            tool_results["weekly_review"] = self._run_weekly_review()

        return {"tool_results": tool_results}

    def reflector(self, state: AgentState) -> AgentState:
        results = state.get("tool_results", {})
        actions = state.get("actions", [])
        self.memory.log_event("agent_cycle", {"actions": actions, "results": results})

        if "weekly_review" in results:
            review = results["weekly_review"]
            response = (
                f"周复盘完成。\n"
                f"- 本周完成率：{review['completion_rate']:.0%}\n"
                f"- Agent 决策：{review['decision']}\n"
                f"- 原因：{review['reason']}\n"
                f"- 新计划已写入 SQLite 记忆。"
            )
            return {"response": response}

        parts: list[str] = []
        if "search_resources" in results:
            resources = results["search_resources"]
            if resources:
                has_fallback = any(item.get("source") == "curated_fallback" for item in resources)
                if has_fallback:
                    parts.append("网页搜索暂不可用或未配置 Tavily Key，先给你这些真实可访问的官方/公开免费入口：")
                else:
                    parts.append("找到这些真实资源：")
                for item in resources:
                    parts.append(f"- {item['title']}: {item['url']}")
            else:
                parts.append("暂时没有拿到可用搜索结果。请检查 Tavily Key 或网络。")

        if "calendar_slots" in results:
            slots = results["calendar_slots"]
            if slots:
                parts.append("根据本地日历，推荐学习时间段：")
                for slot in slots[:3]:
                    parts.append(f"- {slot['start']} - {slot['end']} ({slot['reason']})")
            else:
                parts.append("没有找到足够长的空闲时间段。")

        if "mistakes" in results:
            mistakes = results["mistakes"]
            if mistakes:
                parts.append("你以前相关的错误/卡点：")
                for item in mistakes:
                    parts.append(f"- {item['topic']}: {item['text']}")
            else:
                parts.append("向量记忆里没有检索到相关历史错误。")

        if "plan" in results:
            plan = results["plan"]
            parts.append(f"已生成第 {plan['week_number']} 周计划，策略：{plan['strategy']}。")

        if "record_progress" in results:
            status = results["record_progress"]["status"]
            parts.append("已记录今日完成。" if status == "completed" else "今天没有可打卡任务。")

        if not parts:
            parts.append(self._direct_answer(state.get("user_input", "")))

        return {"response": "\n".join(parts)}

    def _direct_answer(self, text: str) -> str:
        if self.llm:
            try:
                result = self.llm.invoke(f"用中文简洁回答学习规划问题：{text}")
                return result.content if hasattr(result, "content") else str(result)
            except Exception:
                pass
        profile = self.memory.get_profile()
        if not profile:
            return "我还没有你的学习画像。先运行 /profile，之后我可以按目标、基础和时间做计划。"
        return "我可以帮你规划、搜索真实课程、读取日历空闲时间，并从历史错题里召回提醒。你可以直接说：找个免费课程、明天安排学习时间、我以前这里犯过什么错。"

    def _create_week_plan(self, strategy: str) -> dict[str, Any]:
        profile = self.memory.get_profile()
        if not profile:
            return {"week_number": 1, "strategy": strategy, "days": []}

        resources = self.search_tool.search(f"{profile['goal']} 免费课程 入门", max_results=3)
        days = []
        today = date.today()
        focus_prefix = {
            "accelerate": "进阶加速",
            "review": "复习巩固",
            "switch_resource": "更换资源",
        }.get(strategy, "稳态推进")

        for index in range(7):
            day = today + timedelta(days=index)
            resource = resources[index % len(resources)] if resources else {"title": "本地练习", "url": ""}
            days.append(
                {
                    "date": day.isoformat(),
                    "title": f"{focus_prefix} Day {index + 1}",
                    "objective": f"围绕 {profile['goal']} 完成一个可验证的小任务。",
                    "topics": [profile["goal"], focus_prefix, f"day-{index + 1}"],
                    "resources": [resource],
                    "planned_minutes": 60,
                }
            )

        week_number = self.memory.next_week_number()
        self.memory.save_plan(week_number, strategy, days)
        return {"week_number": week_number, "strategy": strategy, "days": days}

    def _run_weekly_review(self) -> dict[str, Any]:
        stats = self.memory.weekly_completion_stats()
        completion_rate = stats["completion_rate"]
        difficult_count = stats["difficult_count"]

        if completion_rate >= 0.85 and difficult_count <= 1:
            decision = "accelerate"
            reason = "完成率高且困难反馈少，下周提高任务挑战。"
        elif completion_rate >= 0.55:
            decision = "review"
            reason = "完成率中等，下周优先巩固高频知识点。"
        else:
            decision = "switch_resource"
            reason = "完成率偏低，下周降低阻力并更换资源。"

        plan = self._create_week_plan(decision)
        self.memory.log_event("weekly_review", {"stats": stats, "decision": decision, "plan": plan})
        return {
            "completion_rate": completion_rate,
            "difficult_count": difficult_count,
            "decision": decision,
            "reason": reason,
            "plan": plan,
        }
