"""Learning Path Architect 的命令行入口。

当前主项目已经升级为 Web 版，这个 CLI 文件保留下来作为轻量备用入口。
它只负责命令行交互；计划逻辑仍然复用 planner.py，本地记忆复用 memory_manager.py。
"""

from __future__ import annotations

from datetime import date
from typing import Callable

from memory_manager import MemoryManager
from planner import (
    build_review_tasks,
    generate_initial_plan,
    get_today_plan,
    normalize_feedback,
    register_completed_day,
    update_plan_with_feedback,
)


def ask(prompt: str, validator: Callable[[str], bool] | None = None) -> str:
    """循环提问，直到用户输入非空且通过校验。"""

    while True:
        answer = input(f"Agent: {prompt}\nUser: ").strip()
        if not answer:
            print("Agent: 请输入有效内容。")
            continue
        if validator and not validator(answer):
            print("Agent: 输入格式不符合要求，请重新输入。")
            continue
        return answer


def collect_profile() -> dict:
    """首次运行 CLI 时采集学习画像。"""

    print("Agent: 欢迎使用 Learning Path Architect！")
    goal = ask("请告诉我你想学习什么技能？例如：'3个月内从零学会做数据分析'。")
    foundation = ask("好的。你目前的基础如何？例如：'了解Python基础语法，但不会用pandas'。")
    available_time = ask("你每周/每天能投入多少时间学习？例如：'工作日每天1小时，周末每天3小时'。")

    return {
        "goal": goal,
        "foundation": foundation,
        "available_time": available_time,
        "created_at": date.today().isoformat(),
    }


def show_plan(plan: dict) -> None:
    """在命令行中格式化展示周计划。"""

    print("\nAgent: 这是为你生成的第一周学习计划：")
    for day in plan["days"]:
        status = "已完成" if day.get("completed") else "待学习"
        print(f"\n第 {day['day']} 天 [{status}]：{day['title']}")
        print(f"  目标：{day['objective']}")
        print("  学习内容：")
        for item in day["topics"]:
            print(f"    - {item}")
        print("  免费资源：")
        for resource in day["resources"]:
            print(f"    - {resource['name']}：{resource['url']}")
        print("  自测练习：")
        for exercise in day["exercises"]:
            print(f"    - {exercise}")
        if day.get("adjustment_note"):
            print(f"  调整说明：{day['adjustment_note']}")


def show_today(memory: MemoryManager) -> None:
    """展示今天的学习任务和到期复习任务。"""

    data = memory.load()
    today = date.today().isoformat()
    due_reviews = memory.get_due_reviews(today)

    if due_reviews:
        print("\nAgent: 今天有复习任务，先巩固再学习新内容：")
        for task in build_review_tasks(due_reviews):
            print(f"  - {task}")
    else:
        print("\nAgent: 今天没有到期复习任务。")

    today_plan = get_today_plan(data["plan"], data["current_day_index"])
    if not today_plan:
        print("Agent: 当前周计划已完成。你可以输入 'new' 生成下一周计划，或输入 'plan' 查看历史计划。")
        return

    print(f"\nAgent: 今天建议学习：第 {today_plan['day']} 天 - {today_plan['title']}")
    print(f"  目标：{today_plan['objective']}")
    print("  学习内容：")
    for topic in today_plan["topics"]:
        print(f"    - {topic}")
    print("  自测练习：")
    for exercise in today_plan["exercises"]:
        print(f"    - {exercise}")


def record_feedback(memory: MemoryManager) -> None:
    """记录每日反馈，并触发计划动态调整。"""

    data = memory.load()
    current_day = get_today_plan(data["plan"], data["current_day_index"])
    if not current_day:
        print("Agent: 当前没有待完成的学习日。请输入 'new' 生成下一周计划。")
        return

    raw_feedback = ask("今天学完了吗？请反馈难度：容易 / 适中 / 困难。", lambda value: normalize_feedback(value) is not None)
    feedback = normalize_feedback(raw_feedback)
    assert feedback is not None

    updated_data = register_completed_day(data, current_day, feedback)
    updated_plan, adjustment_message = update_plan_with_feedback(
        updated_data["plan"],
        updated_data["feedback_history"],
        updated_data["current_day_index"],
    )
    updated_data["plan"] = updated_plan
    memory.save(updated_data)

    print(f"Agent: 已记录反馈：{feedback}。")
    print(f"Agent: {adjustment_message}")

    if feedback == "困难":
        print("Agent: 明天会优先补强今天的关键概念，并增加更小粒度练习。")
    elif feedback == "容易":
        print("Agent: 我会加入拓展挑战，帮助你更快接近实战目标。")


def create_new_week(memory: MemoryManager) -> None:
    """基于当前画像和已完成内容生成下一周计划。"""

    data = memory.load()
    completed_topics = [
        topic
        for day in data.get("plan", {}).get("days", [])
        if day.get("completed")
        for topic in day.get("topics", [])
    ]
    data["completed_topics"] = sorted(set(data.get("completed_topics", []) + completed_topics))
    data["plan"] = generate_initial_plan(
        data["profile"]["goal"],
        data["profile"]["foundation"],
        data["profile"]["available_time"],
        completed_topics=data["completed_topics"],
        week_number=data.get("week_number", 1) + 1,
    )
    data["week_number"] = data.get("week_number", 1) + 1
    data["current_day_index"] = 0
    memory.save(data)
    show_plan(data["plan"])


def bootstrap(memory: MemoryManager) -> None:
    """初始化本地记忆，并生成第一周计划。"""

    profile = collect_profile()
    plan = generate_initial_plan(profile["goal"], profile["foundation"], profile["available_time"])
    data = memory.default_data()
    data["profile"] = profile
    data["plan"] = plan
    data["week_number"] = 1
    memory.save(data)
    show_plan(plan)


def main() -> None:
    """启动命令行交互应用。"""

    memory = MemoryManager()
    if not memory.exists():
        bootstrap(memory)
    else:
        data = memory.load()
        print("Agent: 欢迎回来！我已读取你的本地学习记忆。")
        print(f"Agent: 当前目标：{data['profile']['goal']}")
        show_today(memory)

    commands = {
        "today": "查看今天学习任务和到期复习",
        "done": "完成今日学习并记录反馈",
        "plan": "查看完整周计划",
        "new": "基于当前进度生成下一周计划",
        "profile": "查看学习画像",
        "exit": "退出",
    }

    while True:
        print("\nAgent: 请输入命令：" + " / ".join(f"{key}({desc})" for key, desc in commands.items()))
        command = input("User: ").strip().lower()

        if command == "today":
            show_today(memory)
        elif command == "done":
            record_feedback(memory)
        elif command == "plan":
            show_plan(memory.load()["plan"])
        elif command == "new":
            create_new_week(memory)
        elif command == "profile":
            profile = memory.load()["profile"]
            print(f"Agent: 学习目标：{profile['goal']}")
            print(f"Agent: 当前基础：{profile['foundation']}")
            print(f"Agent: 可用时间：{profile['available_time']}")
        elif command == "exit":
            print("Agent: 已退出。下次运行时我会继续读取 learning_memory.json。")
            break
        else:
            print("Agent: 未识别命令。建议输入 today、done、plan、new、profile 或 exit。")


if __name__ == "__main__":
    main()
