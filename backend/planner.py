"""学习计划生成和动态调整逻辑。

这个模块是项目的“本地规则引擎”。即使没有 API Key 或 LangChain 不可用，
它也能生成周计划、推荐资源、设计练习、根据反馈调整节奏，并生成复习任务。
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

from memory_manager import MemoryManager


RESOURCE_LIBRARY = {
    "python": [
        {"name": "Python 官方教程", "url": "https://docs.python.org/zh-cn/3/tutorial/"},
        {"name": "廖雪峰 Python 教程", "url": "https://www.liaoxuefeng.com/wiki/1016959663602400"},
    ],
    "data": [
        {"name": "pandas 官方入门教程", "url": "https://pandas.pydata.org/docs/getting_started/intro_tutorials/"},
        {"name": "Kaggle Learn: Pandas", "url": "https://www.kaggle.com/learn/pandas"},
    ],
    "visualization": [
        {"name": "Matplotlib 官方快速入门", "url": "https://matplotlib.org/stable/tutorials/pyplot.html"},
        {"name": "Kaggle Learn: Data Visualization", "url": "https://www.kaggle.com/learn/data-visualization"},
    ],
    "streamlit": [
        {"name": "Streamlit 官方入门文档", "url": "https://docs.streamlit.io/get-started"},
        {"name": "Streamlit 官方 Gallery", "url": "https://streamlit.io/gallery"},
    ],
    "sql": [
        {"name": "SQLBolt 交互式教程", "url": "https://sqlbolt.com/"},
        {"name": "Mode SQL Tutorial", "url": "https://mode.com/sql-tutorial/"},
    ],
    "machine_learning": [
        {"name": "Google Machine Learning Crash Course", "url": "https://developers.google.com/machine-learning/crash-course"},
        {"name": "Kaggle Learn: Intro to Machine Learning", "url": "https://www.kaggle.com/learn/intro-to-machine-learning"},
    ],
    "web": [
        {"name": "MDN Web Docs", "url": "https://developer.mozilla.org/zh-CN/docs/Learn"},
        {"name": "freeCodeCamp Responsive Web Design", "url": "https://www.freecodecamp.org/learn/2022/responsive-web-design/"},
    ],
    "general": [
        {"name": "freeCodeCamp 中文频道", "url": "https://www.freecodecamp.org/chinese/news/"},
        {"name": "B站搜索关键词：目标技能 + 入门 + 实战", "url": "https://search.bilibili.com/all?keyword=编程%20入门%20实战"},
    ],
}


BASE_WEEK_TEMPLATE = [
    {
        "title": "建立学习地图与环境",
        "topics": ["拆解学习目标", "配置开发环境", "建立学习笔记模板"],
        "exercise": "写一个 README，说明你的目标、已会内容和本周产出标准。",
    },
    {
        "title": "核心概念入门",
        "topics": ["关键术语", "最小可运行示例", "常见错误"],
        "exercise": "复现一个官方最小示例，并修改 3 个参数观察输出变化。",
    },
    {
        "title": "基础 API 与常用流程",
        "topics": ["常用 API", "输入输出流程", "调试方法"],
        "exercise": "用今天学到的 API 完成一个 30 行以内的小脚本。",
    },
    {
        "title": "小项目 1：端到端练习",
        "topics": ["需求拆解", "实现主流程", "保存结果"],
        "exercise": "完成一个能从输入到输出闭环运行的小项目，并记录卡点。",
    },
    {
        "title": "质量提升与边界情况",
        "topics": ["异常处理", "代码结构", "结果校验"],
        "exercise": "为昨天的小项目增加 3 个异常输入场景，并处理错误提示。",
    },
    {
        "title": "综合实战与复盘",
        "topics": ["综合练习", "知识回忆", "错题整理"],
        "exercise": "不看教程重做一个相似项目，写下仍需查阅的知识点。",
    },
    {
        "title": "作品化与下周计划",
        "topics": ["整理项目", "补齐文档", "制定下一步"],
        "exercise": "把本周成果整理成可展示版本，并列出下周 3 个重点。",
    },
]


def detect_domain(goal: str) -> list[str]:
    """从用户目标中识别学习领域，例如 Python、数据分析、Streamlit。"""

    text = goal.lower()
    domains: list[str] = []
    keyword_map = {
        "python": ["python", "爬虫", "自动化"],
        "data": ["数据", "pandas", "清洗", "分析", "excel"],
        "visualization": ["可视化", "图表", "matplotlib", "seaborn"],
        "streamlit": ["streamlit", "数据应用", "dashboard", "仪表盘"],
        "sql": ["sql", "数据库"],
        "machine_learning": ["机器学习", "machine learning", "ml", "模型"],
        "web": ["前端", "html", "css", "javascript", "网页", "web"],
    }

    for domain, keywords in keyword_map.items():
        if any(keyword in text for keyword in keywords):
            domains.append(domain)

    return domains or ["general"]


def choose_resources(domains: list[str], day_index: int) -> list[dict[str, str]]:
    """根据学习领域挑选免费资源，并控制每天资源数量。"""

    resources: list[dict[str, str]] = []
    for domain in domains:
        resources.extend(RESOURCE_LIBRARY.get(domain, []))
    resources.extend(RESOURCE_LIBRARY["general"])

    unique: list[dict[str, str]] = []
    seen = set()
    for resource in resources:
        if resource["url"] not in seen:
            unique.append(resource)
            seen.add(resource["url"])

    start = day_index % max(len(unique), 1)
    rotated = unique[start:] + unique[:start]
    return rotated[:3]


def specialize_topics(base_topics: list[str], domains: list[str], goal: str, week_number: int) -> list[str]:
    """把通用学习主题替换成更贴近目标领域的主题。"""

    domain_topic_map = {
        "python": ["Python 语法巩固", "函数与模块", "文件读写"],
        "data": ["pandas DataFrame", "数据清洗", "分组统计"],
        "visualization": ["基础图表", "图表美化", "可视化叙事"],
        "streamlit": ["Streamlit 页面结构", "交互控件", "数据应用部署思路"],
        "sql": ["SELECT 查询", "JOIN 连接", "聚合统计"],
        "machine_learning": ["特征与标签", "模型训练", "模型评估"],
        "web": ["HTML 结构", "CSS 布局", "JavaScript 交互"],
        "general": ["学习路径拆解", "刻意练习", "项目复盘"],
    }

    domain_topics: list[str] = []
    for domain in domains:
        domain_topics.extend(domain_topic_map.get(domain, []))

    selected = domain_topics[:2] + base_topics[:2]
    if week_number > 1:
        selected.append(f"围绕目标继续迭代：{goal[:30]}")
    return selected[:4]


def generate_initial_plan(
    goal: str,
    foundation: str,
    available_time: str,
    completed_topics: list[str] | None = None,
    week_number: int = 1,
) -> dict[str, Any]:
    """根据学习画像生成一份 7 天周计划。"""

    domains = detect_domain(goal)
    completed = set(completed_topics or [])
    days = []

    for index, template in enumerate(BASE_WEEK_TEMPLATE):
        topics = specialize_topics(template["topics"], domains, goal, week_number)
        topics = [topic for topic in topics if topic not in completed] or template["topics"]
        day_number = index + 1
        days.append(
            {
                "day": day_number,
                "title": template["title"],
                "objective": f"结合目标“{goal}”，在可用时间“{available_time}”内完成可验证产出。",
                "foundation_hint": f"当前基础：{foundation}",
                "topics": topics,
                "resources": choose_resources(domains, index),
                "exercises": [
                    template["exercise"],
                    f"用自己的话总结今天最重要的 3 个概念，并写一个小例子验证。",
                ],
                "completed": False,
                "adjustment_note": "",
            }
        )

    return {
        "week": week_number,
        "goal": goal,
        "available_time": available_time,
        "domains": domains,
        "days": days,
    }


def get_today_plan(plan: dict[str, Any], current_day_index: int) -> dict[str, Any] | None:
    """返回当前周计划里下一个未完成的学习日。"""

    days = plan.get("days", [])
    for index in range(current_day_index, len(days)):
        if not days[index].get("completed"):
            return days[index]
    return None


def normalize_feedback(raw_feedback: str) -> str | None:
    """把用户输入的反馈统一成：容易 / 适中 / 困难。"""

    text = raw_feedback.strip().lower()
    mapping = {
        "easy": "容易",
        "normal": "适中",
        "medium": "适中",
        "hard": "困难",
        "容易": "容易",
        "适中": "适中",
        "一般": "适中",
        "困难": "困难",
        "难": "困难",
    }
    return mapping.get(text)


def consecutive_feedback_count(feedback_history: list[dict[str, Any]], feedback: str) -> int:
    """从最新反馈往前数，统计连续相同反馈的次数。"""

    count = 0
    for item in reversed(feedback_history):
        if item.get("feedback") == feedback:
            count += 1
        else:
            break
    return count


def register_completed_day(data: dict[str, Any], current_day: dict[str, Any], feedback: str) -> dict[str, Any]:
    """标记今日学习完成，记录反馈，并安排后续复习。"""

    updated = deepcopy(data)
    today = date.today().isoformat()

    for index, day in enumerate(updated["plan"].get("days", [])):
        if day.get("day") == current_day.get("day"):
            day["completed"] = True
            updated["current_day_index"] = index + 1
            break

    updated["feedback_history"].append(
        {
            "date": today,
            "week": updated.get("week_number", 1),
            "day": current_day.get("day"),
            "title": current_day.get("title"),
            "topics": current_day.get("topics", []),
            "feedback": feedback,
        }
    )

    memory = MemoryManager()
    updated = memory.add_review_items(updated, current_day.get("topics", []), learned_on=today)
    return updated


def update_plan_with_feedback(
    plan: dict[str, Any],
    feedback_history: list[dict[str, Any]],
    current_day_index: int,
) -> tuple[dict[str, Any], str]:
    """根据最近反馈调整剩余计划。

    连续困难会放慢节奏并插入补强练习；容易会加入拓展挑战；
    适中则保持原计划。
    """

    updated_plan = deepcopy(plan)
    if not feedback_history:
        return updated_plan, "暂无反馈，计划保持不变。"

    latest = feedback_history[-1]["feedback"]
    remaining_days = updated_plan.get("days", [])[current_day_index:]

    if latest == "困难" and consecutive_feedback_count(feedback_history, "困难") >= 2:
        if remaining_days:
            first = remaining_days[0]
            first["title"] = "补强日：" + first["title"].replace("补强日：", "")
            first["topics"] = ["回顾最近卡住的概念", "拆解最小例子", "错题重做"] + first["topics"][:2]
            first["exercises"] = [
                "把昨天不会的代码拆成 5 行以内的小片段，逐行写注释解释。",
                "为同一知识点再做 2 个变式练习，直到不看答案能完成。",
            ] + first["exercises"][:1]
            first["adjustment_note"] = "检测到连续困难反馈，已放慢进度并加入补强练习。"
        return updated_plan, "检测到连续困难反馈，后续计划已放慢并插入补强任务。"

    if latest == "容易":
        if remaining_days:
            first = remaining_days[0]
            first["exercises"].append("拓展挑战：把今天内容扩展成一个可复用函数或小组件。")
            first["topics"].append("拓展阅读或挑战题")
            first["adjustment_note"] = "检测到容易反馈，已加入拓展挑战。"
        return updated_plan, "检测到容易反馈，后续计划已加入拓展挑战。"

    return updated_plan, "反馈为适中，计划节奏保持不变。"


def build_review_tasks(due_reviews: list[dict[str, Any]]) -> list[str]:
    """把到期复习记录转换成用户能直接执行的复习测验。"""

    tasks = []
    for review in due_reviews:
        interval = review.get("interval_days")
        topic = review.get("topic")
        tasks.append(
            f"{interval}天复习：不用看资料解释“{topic}”，再写一个最小练习验证自己是否掌握。"
        )
    return tasks
