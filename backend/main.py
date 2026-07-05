"""Learning Path Architect 的 FastAPI 后端入口。

这个文件只负责 Web API 编排：接收前端请求、调用计划/记忆/AI 模块、
再把完整学习状态返回给前端。真正的业务策略放在 planner.py，
本地存储放在 memory_manager.py，AI 能力放在 ai_service.py。
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_service import (
    analyze_resume_highlight_advice,
    chat_with_learning_coach,
    extract_resume_document_text,
    generate_plan_with_ai_or_fallback,
)
from database_auth_manager import DatabaseAuthManager
from memory_manager import MemoryManager
from planner import (
    build_review_tasks,
    generate_initial_plan,
    get_today_plan,
    normalize_feedback,
    register_completed_day,
    update_plan_with_feedback,
)
from schemas import (
    AgentChatRequest,
    AgentMemoryRequest,
    ApiResponse,
    AuthRequest,
    ChatRequest,
    FeedbackRequest,
    JobMatchRequest,
    NextWeekRequest,
    ProfileRequest,
    ResumeAdviceRequest,
)
from src.agents.learning_agent import LearningAgent
from src.config import load_config
from src.memory.memory_service import MemoryService


app = FastAPI(
    title="Learning Path Architect API",
    description="AI-assisted learning path planner with local memory and Ebbinghaus reviews.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

memory = MemoryManager()
agent_config = load_config(PROJECT_ROOT / "config.yaml")
agent_memory: MemoryService | None = None
autonomous_agent: LearningAgent | None = None
# 登录注册和用户学习状态现在存入 SQLite 数据库 learning_path.db。
# DatabaseAuthManager 保持了和原 AuthManager 一样的方法名，所以接口层无需改业务逻辑。
auth = DatabaseAuthManager()


def _current_username(authorization: str | None = Header(default=None)) -> str:
    """Resolve the signed bearer token sent by the frontend."""

    # 前端会把 token 放在 Authorization 请求头里：
    # Authorization: Bearer xxxxx
    # FastAPI 的 Depends 会在业务接口执行前先调用这个函数。
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录。")

    username = auth.verify_token(authorization.removeprefix("Bearer ").strip())
    if not username:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录。")
    return username


def _user_data(username: str) -> dict[str, Any]:
    # 通过用户名读取这个账号自己的学习状态，避免多个用户共用一份进度。
    return auth.get_learning_data(username, memory.default_data())


def _save_user_data(username: str, data: dict[str, Any]) -> None:
    # 所有学习画像、计划、反馈和复习队列都写回当前登录用户。
    auth.save_learning_data(username, data)


def _get_agent_stack() -> tuple[MemoryService, LearningAgent]:
    global agent_memory, autonomous_agent
    if agent_memory is None:
        agent_memory = MemoryService(agent_config)
    if autonomous_agent is None:
        autonomous_agent = LearningAgent(agent_config, agent_memory)
    return agent_memory, autonomous_agent


def _sync_agent_profile(data: dict[str, Any]) -> None:
    profile = data.get("profile") or {}
    goal = str(profile.get("goal") or "").strip()
    foundation = str(profile.get("foundation") or "").strip()
    available_time = str(profile.get("available_time") or "").strip()
    if goal and foundation and available_time:
        memory_service, _ = _get_agent_stack()
        memory_service.save_profile(goal, foundation, available_time)


def _should_route_to_agent(message: str) -> bool:
    text = message.lower()
    keywords = [
        "免费课程",
        "课程",
        "资源",
        "链接",
        "找个",
        "搜索",
        "日历",
        "时间段",
        "明天",
        "有空",
        "以前",
        "犯过什么错",
        "历史错误",
        "错题",
        "卡点",
        "周复盘",
        "复盘",
        "下周",
    ]
    return any(keyword in text or keyword in message for keyword in keywords)


def _state_payload(username: str, message: str = "ok", source: str | None = None) -> ApiResponse:
    """组装前端需要的一整份状态快照。

    前端每次操作后直接替换 state，不需要自己判断哪些字段变了，
    这样能降低 Vue 页面和后端数据不同步的风险。
    """

    data = _user_data(username)
    today_value = date.today().isoformat()
    due_reviews = memory.get_due_reviews(today_value, data=data)
    today_plan = get_today_plan(data.get("plan", {}), data.get("current_day_index", 0))
    insights = auth.get_learning_insights(username)
    stuck_points = auth.get_stuck_points(username)
    skill_radar = auth.build_skill_gap_report(data, insights, stuck_points)
    mock_interview = auth.build_mock_interview_pack(data, insights, stuck_points, skill_radar)
    resume_highlights = auth.build_resume_highlights(data, insights, skill_radar)
    interview_story_pack = auth.build_interview_story_pack(
        data,
        insights,
        stuck_points,
        skill_radar,
        resume_highlights,
    )
    follow_up_pack = auth.build_follow_up_pack(interview_story_pack, skill_radar, insights)

    payload: dict[str, Any] = {
        "username": username,
        "profile": data.get("profile", {}),
        "plan": data.get("plan", {"week": 1, "days": []}),
        "week_number": data.get("week_number", 1),
        "current_day_index": data.get("current_day_index", 0),
        "feedback_history": data.get("feedback_history", []),
        "review_schedule": data.get("review_schedule", []),
        "due_reviews": due_reviews,
        "review_tasks": build_review_tasks(due_reviews),
        "today_plan": today_plan,
        "insights": insights,
        "stuck_points": stuck_points,
        "skill_radar": skill_radar,
        "mock_interview": mock_interview,
        "resume_highlights": resume_highlights,
        "interview_story_pack": interview_story_pack,
        "follow_up_pack": follow_up_pack,
        "database_driver": auth.driver,
        "has_profile": bool(data.get("profile")),
        "source": source,
    }
    return ApiResponse(ok=True, message=message, data=payload)


@app.post("/api/auth/register", response_model=ApiResponse)
def register(payload: AuthRequest) -> ApiResponse:
    """Create a local account and return its initial learning state."""

    try:
        username, token = auth.register(payload.username, payload.password, memory.default_data())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 注册成功后直接返回 token 和初始 state，前端不需要再额外登录一次。
    state = _state_payload(username, "注册成功。").data
    return ApiResponse(ok=True, message="注册成功。", data={"token": token, "username": username, "state": state})


@app.post("/api/auth/login", response_model=ApiResponse)
def login(payload: AuthRequest) -> ApiResponse:
    """Validate username/password and return a signed bearer token."""

    try:
        username, token = auth.authenticate(payload.username, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    state = _state_payload(username, "登录成功。").data
    return ApiResponse(ok=True, message="登录成功。", data={"token": token, "username": username, "state": state})


@app.get("/api/auth/me", response_model=ApiResponse)
def me(username: str = Depends(_current_username)) -> ApiResponse:
    """Return the current logged-in account and state."""

    # 浏览器刷新后，前端拿本地 token 调这个接口恢复登录态和学习状态。
    state = _state_payload(username, "已恢复登录状态。").data
    return ApiResponse(ok=True, message="已恢复登录状态。", data={"username": username, "state": state})


@app.get("/api/health", response_model=ApiResponse)
def health() -> ApiResponse:
    """健康检查接口，前端或部署平台可用它确认后端是否在线。"""

    return ApiResponse(ok=True, message="Learning Path Architect API is running.", data={})


@app.get("/api/state", response_model=ApiResponse)
def get_state(username: str = Depends(_current_username)) -> ApiResponse:
    """读取当前学习画像、计划、反馈历史和到期复习任务。"""

    # username 来自 token，不来自前端传参，这样用户不能随便指定读取别人数据。
    return _state_payload(username, "已读取本地学习记忆。")


@app.post("/api/profile", response_model=ApiResponse)
def create_profile(payload: ProfileRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """创建学习画像，并生成第一周学习计划。

    这里允许用户临时传入 API Key，但不会写入 learning_memory.json。
    """

    data = memory.default_data()
    data["profile"] = {
        "goal": payload.goal,
        "foundation": payload.foundation,
        "available_time": payload.available_time,
        "created_at": date.today().isoformat(),
    }
    plan, source_message = generate_plan_with_ai_or_fallback(
        payload.goal,
        payload.foundation,
        payload.available_time,
        api_key=payload.api_key,
    )
    data["plan"] = plan
    data["week_number"] = 1
    _save_user_data(username, data)
    return _state_payload(username, source_message, source="ai_or_fallback")


@app.post("/api/feedback", response_model=ApiResponse)
def submit_feedback(payload: FeedbackRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """记录今日反馈，并根据反馈动态调整后续计划。"""

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")

    feedback = normalize_feedback(payload.feedback)
    if feedback is None:
        raise HTTPException(status_code=400, detail="反馈必须是：容易 / 适中 / 困难。")

    current_day = get_today_plan(data["plan"], data["current_day_index"])
    if not current_day:
        raise HTTPException(status_code=400, detail="当前周计划已完成，请生成下一周。")

    updated = register_completed_day(data, current_day, feedback)
    updated_plan, adjustment_message = update_plan_with_feedback(
        updated["plan"],
        updated["feedback_history"],
        updated["current_day_index"],
    )
    updated["plan"] = updated_plan
    _save_user_data(username, updated)
    latest_event = updated["feedback_history"][-1]
    # 学习事件用于统计；卡点库用于把“困难”知识点沉淀成可复盘的清单。
    auth.record_learning_event(username, latest_event)
    auth.record_stuck_points(username, latest_event)
    return _state_payload(username, f"已记录反馈：{feedback}。{adjustment_message}", source="adaptive_planner")


@app.post("/api/stuck-points/{point_id}/resolve", response_model=ApiResponse)
def resolve_stuck_point(point_id: int, username: str = Depends(_current_username)) -> ApiResponse:
    """把一个卡点标记为已掌握。

    point_id 来自 URL，但真正的权限判断在数据库更新语句里：
    UPDATE 同时匹配 point_id 和 username，避免用户改到别人的卡点。
    """

    resolved = auth.resolve_stuck_point(username, point_id)
    if not resolved:
        raise HTTPException(status_code=404, detail="卡点不存在或不属于当前用户。")
    return _state_payload(username, "已把卡点标记为掌握。", source="stuck_point")


@app.post("/api/week/new", response_model=ApiResponse)
def create_next_week(payload: NextWeekRequest | None = None, username: str = Depends(_current_username)) -> ApiResponse:
    """根据已完成知识点和当前画像生成下一周计划。"""

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")

    completed_topics = [
        topic
        for day in data.get("plan", {}).get("days", [])
        if day.get("completed")
        for topic in day.get("topics", [])
    ]
    data["completed_topics"] = sorted(set(data.get("completed_topics", []) + completed_topics))
    next_week = data.get("week_number", 1) + 1
    profile = data["profile"]

    if payload and payload.api_key:
        plan, source_message = generate_plan_with_ai_or_fallback(
            profile["goal"],
            profile["foundation"],
            profile["available_time"],
            api_key=payload.api_key,
            week_number=next_week,
            completed_topics=data["completed_topics"],
        )
    else:
        plan = generate_initial_plan(
            profile["goal"],
            profile["foundation"],
            profile["available_time"],
            completed_topics=data["completed_topics"],
            week_number=next_week,
        )
        source_message = "已使用本地规则引擎生成下一周计划。"

    data["plan"] = plan
    data["week_number"] = next_week
    data["current_day_index"] = 0
    _save_user_data(username, data)
    return _state_payload(username, source_message, source="new_week")


@app.post("/api/reviews/complete", response_model=ApiResponse)
def complete_due_reviews(username: str = Depends(_current_username)) -> ApiResponse:
    """把当前所有到期复习任务标记为完成。"""

    data = _user_data(username)
    updated = memory.mark_due_reviews_complete(data=data) or data
    _save_user_data(username, updated)
    return _state_payload(username, "已标记当前到期复习任务为完成。", source="review")


@app.post("/api/chat", response_model=ApiResponse)
def chat(payload: ChatRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """向 AI 学习教练提问；没有 API Key 时返回本地建议。"""

    data = _user_data(username)
    if _should_route_to_agent(payload.message):
        if not data.get("profile"):
            raise HTTPException(status_code=400, detail="请先创建学习画像。")
        _sync_agent_profile(data)
        _, agent = _get_agent_stack()
        answer = agent.chat(payload.message)
        return ApiResponse(
            ok=True,
            message="AI 学习教练已调用自主 Agent 完成处理。",
            data={"answer": answer, "source": "coach+langgraph_agent"},
        )

    answer, source = chat_with_learning_coach(payload.message, data, payload.api_key)
    return ApiResponse(ok=True, message="已生成学习教练回复。", data={"answer": answer, "source": source})


@app.post("/api/agent/chat", response_model=ApiResponse)
def agent_chat(payload: AgentChatRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """Run the autonomous LangGraph learning agent for natural-language actions."""

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")
    _sync_agent_profile(data)
    memory_service, agent = _get_agent_stack()
    answer = agent.chat(payload.message)
    due_reviews = memory_service.due_reviews()
    return ApiResponse(
        ok=True,
        message="自主 Agent 已完成规划、执行和反思。",
        data={"answer": answer, "source": "langgraph_agent", "due_reviews": due_reviews},
    )


@app.post("/api/agent/weekly-review", response_model=ApiResponse)
def agent_weekly_review(username: str = Depends(_current_username)) -> ApiResponse:
    """Run the LangGraph weekly review now."""

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")
    _sync_agent_profile(data)
    _, agent = _get_agent_stack()
    answer = agent.run_weekly_review()
    return ApiResponse(
        ok=True,
        message="自主 Agent 周复盘已完成。",
        data={"answer": answer, "source": "langgraph_weekly_review"},
    )


@app.post("/api/agent/note", response_model=ApiResponse)
def agent_note(payload: AgentMemoryRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """Persist a learning note into Chroma vector memory."""

    data = _user_data(username)
    _sync_agent_profile(data)
    memory_service, _ = _get_agent_stack()
    doc_id = memory_service.add_note(payload.topic, payload.text, kind="note")
    return ApiResponse(ok=True, message="学习笔记已写入向量记忆。", data={"id": doc_id, "kind": "note"})


@app.post("/api/agent/error", response_model=ApiResponse)
def agent_error(payload: AgentMemoryRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """Persist a mistake or stuck point into Chroma vector memory."""

    data = _user_data(username)
    _sync_agent_profile(data)
    memory_service, _ = _get_agent_stack()
    doc_id = memory_service.add_note(payload.topic, payload.text, kind="error")
    return ApiResponse(ok=True, message="错题/卡点已写入向量记忆。", data={"id": doc_id, "kind": "error"})


@app.post("/api/job-match", response_model=ApiResponse)
def job_match(payload: JobMatchRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """分析岗位 JD 与当前学习状态的匹配度。

    这个接口只返回分析结果，不修改学习进度；因此很适合连续粘贴多个 JD 做对比。
    """

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")

    insights = auth.get_learning_insights(username)
    stuck_points = auth.get_stuck_points(username)
    skill_radar = auth.build_skill_gap_report(data, insights, stuck_points)
    result = auth.analyze_job_match(payload.job_description, data, skill_radar, insights)
    return ApiResponse(ok=True, message="已完成岗位 JD 匹配分析。", data=result)


@app.post("/api/resume-highlights/advice", response_model=ApiResponse)
def resume_highlights_advice(payload: ResumeAdviceRequest, username: str = Depends(_current_username)) -> ApiResponse:
    """解析用户上传的文档，并给出“如何制造简历亮点”的建议。

    这里不会把原文档落库，只做一次性分析，避免把用户简历全文长期保存在项目数据库里。
    """

    data = _user_data(username)
    if not data.get("profile"):
        raise HTTPException(status_code=400, detail="请先创建学习画像。")

    try:
        document_text = extract_resume_document_text(
            payload.file_name,
            payload.mime_type,
            payload.content_base64,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    insights = auth.get_learning_insights(username)
    stuck_points = auth.get_stuck_points(username)
    skill_radar = auth.build_skill_gap_report(data, insights, stuck_points)
    resume_highlights = auth.build_resume_highlights(data, insights, skill_radar)
    advice = analyze_resume_highlight_advice(document_text, data, skill_radar, resume_highlights)
    return ApiResponse(ok=True, message="已完成简历亮点分析。", data=advice)
