"""Web API 的 Pydantic 数据模型。

这些模型负责约束前端传来的 JSON 结构，避免后端拿到缺字段或类型错误的数据。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProfileRequest(BaseModel):
    """首次进入页面时采集的学习画像。"""

    goal: str = Field(..., min_length=2)
    foundation: str = Field(..., min_length=2)
    available_time: str = Field(..., min_length=2)
    api_key: str | None = Field(default=None, description="Optional per-request OpenAI API key. It is not persisted.")


class FeedbackRequest(BaseModel):
    """每日学习难度反馈。"""

    feedback: str = Field(..., description="容易 / 适中 / 困难")


class ChatRequest(BaseModel):
    """发送给 AI 学习教练的一条消息。"""

    message: str = Field(..., min_length=1)
    api_key: str | None = Field(default=None, description="Optional per-request OpenAI API key. It is not persisted.")


class AgentChatRequest(BaseModel):
    """Message sent to the autonomous LangGraph agent."""

    message: str = Field(..., min_length=1)


class AgentMemoryRequest(BaseModel):
    """Learning note or mistake saved into vector memory."""

    topic: str = Field(..., min_length=1)
    text: str = Field(..., min_length=2)


class JobMatchRequest(BaseModel):
    """岗位 JD 分析请求。

    前端把岗位描述原文直接传给后端，后端再和当前用户的学习状态做对比，
    这样可以避免把“你会什么、缺什么”的分析逻辑分散在前端模板里。
    """

    job_description: str = Field(..., min_length=20, description="Raw job description text pasted by the user.")


class ResumeAdviceRequest(BaseModel):
    """上传给“简历亮点分析”接口的文档内容。"""

    file_name: str = Field(..., min_length=3, description="Original file name selected by the user.")
    mime_type: str = Field(..., min_length=1, description="Browser-reported MIME type for the uploaded document.")
    content_base64: str = Field(..., min_length=20, description="Base64-encoded file content sent by the frontend.")


class NextWeekRequest(BaseModel):
    """生成下一周计划时的可选参数。"""

    api_key: str | None = Field(default=None, description="Optional per-request OpenAI API key. It is not persisted.")


class AuthRequest(BaseModel):
    """登录和注册使用的账号密码结构。"""

    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)


class ApiResponse(BaseModel):
    """统一响应结构，方便前端用同一种方式处理所有接口。"""

    ok: bool
    message: str
    data: dict[str, Any] | None = None
