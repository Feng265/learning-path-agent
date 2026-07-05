"""可选的 LangChain / OpenAI 能力层。

这个模块的定位是“增强”，不是“唯一核心”。
如果 AI 调用失败，系统会自动回退到本地规则规划，保证产品主流程不中断。
"""

from __future__ import annotations

import base64
import json
import os
import re
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from typing import Any

import httpx
from dotenv import load_dotenv
from pypdf import PdfReader

from planner import generate_initial_plan


# 启动时读取项目根目录 .env，便于 PyCharm / CLI / Docker 统一拿配置。
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
load_dotenv()

# 截至 2026-06-15，DeepSeek 官方 OpenAI 兼容地址是 https://api.deepseek.com 。
DEFAULT_OPENAI_BASE_URL = "https://api.deepseek.com"
# 关闭 langchain-openai 的 TCP keepalive 注入，避免控制台出现代理 auto-detection 告警。
os.environ.setdefault("LANGCHAIN_OPENAI_TCP_KEEPALIVE", "0")


# 去掉模型常见的 Markdown 代码块包裹，方便解析 JSON。
def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("\n", 1)[0]
    if cleaned.startswith("json\n"):
        cleaned = cleaned[5:]
    return cleaned.strip()


# API Key 固定以后，这里优先取环境变量；没有就回落到固定 Key。
def _get_api_key(api_key: str | None = None) -> str:
    return (api_key or os.getenv("OPENAI_API_KEY") or "").strip()


# 统一解析 OpenAI base url，并屏蔽掉错误地指向本地代理的配置。
def _get_openai_base_url() -> str:
    configured = (os.getenv("OPENAI_BASE_URL") or "").strip().rstrip("/")
    if configured and "127.0.0.1:15721" not in configured:
        return configured
    return DEFAULT_OPENAI_BASE_URL


# 把底层异常翻译成更适合产品展示的错误信息。
def _friendly_ai_error(exc: Exception) -> str:
    text = str(exc)
    if "127.0.0.1:15721" in text or "stream disconnected before completion" in text:
        return (
            "AI 请求在本地代理地址中断。后端已固定使用 DeepSeek 官方兼容地址；"
            "如果仍然失败，请确认网络可以访问 https://api.deepseek.com。"
        )
    if "socksio" in text.lower() or "SOCKS proxy" in text:
        return "当前环境配置了 SOCKS 代理，但项目没有安装 socksio。后端已关闭环境代理读取。"
    return text


# 显式关闭环境代理读取，避免 httpx 被系统代理干扰。
def _openai_http_client() -> httpx.Client:
    return httpx.Client(timeout=12, trust_env=False)


# LangChain 这里用 `http_socket_options=()`，直接按官方提示关闭自定义 transport 注入。
def _build_chat_model(model_name: str, api_key: str | None = None):
    from langchain_openai import ChatOpenAI

    resolved_api_key = _get_api_key(api_key)
    if not resolved_api_key:
        raise ValueError("未配置 OPENAI_API_KEY，已使用本地规则引擎。")

    return ChatOpenAI(
        model=model_name,
        api_key=resolved_api_key,
        base_url=_get_openai_base_url(),
        http_client=_openai_http_client(),
        http_socket_options=(),
        temperature=0.35,
        timeout=12,
        max_retries=1,
    )


# 校验 AI 返回计划的结构，防止缺字段或天数错误导致前端渲染失败。
def _validate_plan(candidate: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        return fallback
    if not isinstance(candidate.get("days"), list) or len(candidate["days"]) != 7:
        return fallback

    normalized_days = []
    for index, day in enumerate(candidate["days"], start=1):
        if not isinstance(day, dict):
            return fallback
        normalized_days.append(
            {
                "day": day.get("day", index),
                "title": day.get("title", fallback["days"][index - 1]["title"]),
                "objective": day.get("objective", fallback["days"][index - 1]["objective"]),
                "foundation_hint": day.get("foundation_hint", fallback["days"][index - 1].get("foundation_hint", "")),
                "topics": day.get("topics") or fallback["days"][index - 1]["topics"],
                "resources": day.get("resources") or fallback["days"][index - 1]["resources"],
                "exercises": day.get("exercises") or fallback["days"][index - 1]["exercises"],
                "completed": False,
                "adjustment_note": "",
            }
        )

    candidate["days"] = normalized_days
    candidate.setdefault("week", fallback.get("week", 1))
    candidate.setdefault("goal", fallback.get("goal", ""))
    candidate.setdefault("available_time", fallback.get("available_time", ""))
    candidate.setdefault("domains", fallback.get("domains", []))
    return candidate


# 从 .docx 压缩包里提取正文段落；只取纯文本，避免把样式和图片带进 AI 提示词。
def _extract_docx_text(file_bytes: bytes) -> str:
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

    with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
        document_xml = archive.read("word/document.xml")

    root = ElementTree.fromstring(document_xml)
    paragraphs: list[str] = []
    for paragraph in root.findall(".//w:p", namespace):
        texts = [node.text or "" for node in paragraph.findall(".//w:t", namespace)]
        joined = "".join(texts).strip()
        if joined:
            paragraphs.append(joined)

    return "\n".join(paragraphs).strip()


# 从 PDF 中按页提取文字；如果 PDF 本身是扫描图，则这里拿不到 OCR 结果。
def _extract_pdf_text(file_bytes: bytes) -> str:
    reader = PdfReader(BytesIO(file_bytes))
    page_texts = []
    for page in reader.pages:
        page_texts.append((page.extract_text() or "").strip())
    return "\n".join(text for text in page_texts if text).strip()


# 统一解析上传文档，目前支持 txt / md / docx / pdf。
def extract_resume_document_text(file_name: str, mime_type: str, content_base64: str) -> str:
    try:
        file_bytes = base64.b64decode(content_base64, validate=True)
    except Exception as exc:
        raise ValueError("文档内容无法解析，请重新上传。") from exc

    lowered_name = file_name.lower()
    lowered_mime = (mime_type or "").lower()

    try:
        if lowered_name.endswith(".docx") or "wordprocessingml.document" in lowered_mime:
            text = _extract_docx_text(file_bytes)
        elif lowered_name.endswith(".pdf") or lowered_mime == "application/pdf":
            text = _extract_pdf_text(file_bytes)
        else:
            text = file_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("当前文档不是 UTF-8 文本，请改用 .txt、.md、.docx 或 .pdf。") from exc
    except KeyError as exc:
        raise ValueError("DOCX 文件结构不完整，暂时无法解析。") from exc
    except zipfile.BadZipFile as exc:
        raise ValueError("上传的 .docx 文件已损坏，请重新导出后再上传。") from exc
    except Exception as exc:
        if lowered_name.endswith(".pdf") or lowered_mime == "application/pdf":
            raise ValueError("PDF 解析失败；如果这是扫描版 PDF，请先转成可复制文本后再上传。") from exc
        raise

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(normalized) < 30:
        raise ValueError("文档内容过少，请上传更完整的简历或项目描述。")
    return normalized


# 快速本地分析，避免简历亮点功能依赖外部模型导致等待过久。
def _fallback_resume_advice(document_text: str, track_name: str, resume_highlights: dict[str, Any]) -> dict[str, Any]:
    paragraphs = [
        line.strip(" -*\t")
        for line in document_text.splitlines()
        if line.strip() and len(line.strip()) >= 4
    ]
    keywords = resume_highlights.get("keywords", []) or []
    technical_terms = []
    known_terms = [
        "Python", "Java", "Vue", "React", "FastAPI", "Django", "Flask", "SQLite", "MySQL",
        "Redis", "Docker", "LangChain", "LangGraph", "Agent", "API", "Chroma", "Pandas",
        "NumPy", "爬虫", "自动化", "数据分析", "机器学习", "前端", "后端", "数据库",
    ]
    lower_document = document_text.lower()
    for term in known_terms:
        if term.lower() in lower_document or term in document_text:
            technical_terms.append(term)

    metric_lines = [
        item
        for item in paragraphs
        if re.search(r"\d+|%|小时|天|周|月|年|次|个|项|人|接口|页面|模块", item)
    ][:4]
    project_lines = [
        item
        for item in paragraphs
        if any(keyword in item for keyword in ["项目", "系统", "平台", "工具", "应用", "实现", "开发", "负责", "完成"])
    ][:4]
    evidence_lines = project_lines or metric_lines or paragraphs[:4]

    current_strengths = []
    if evidence_lines:
        current_strengths.append(f"文档中已有可包装成项目经历的素材：{evidence_lines[0][:80]}。")
    if technical_terms:
        current_strengths.append(f"可保留并前置展示的技术关键词：{' / '.join(technical_terms[:8])}。")
    elif keywords:
        current_strengths.append(f"当前项目关键词可直接保留：{' / '.join(keywords[:6])}。")
    current_strengths.append(f"整体方向可以对齐“{track_name}”，建议把经历改写为项目交付结果。")

    project_evidence = []
    for line in evidence_lines[:3]:
        project_evidence.append(f"围绕“{line[:48]}”补充背景、你的动作、最终结果和验证方式。")
    if not project_evidence:
        project_evidence = [
            "补充一个完整项目：目标、功能拆解、技术选型、实现过程、结果验证。",
            "补充一次问题排查：遇到什么错误、如何定位、最终如何修复。",
            "补充一个可演示产出：页面、接口、脚本、数据结果或部署地址。",
        ]

    interviewable = []
    if project_lines:
        interviewable.append(f"我围绕“{project_lines[0][:42]}”做了项目化整理，能够说明目标、实现过程和结果。")
    if technical_terms:
        interviewable.append(f"我在项目中使用了 {' / '.join(technical_terms[:5])}，并能解释这些技术分别解决了什么问题。")
    if metric_lines:
        interviewable.append(f"我已经在文档中留下量化线索，例如“{metric_lines[0][:42]}”，后续可以继续补充结果指标。")
    while len(interviewable) < 3:
        interviewable.append("我会把学习内容沉淀成可演示、可复盘、可验证的项目证据，而不是只描述学习过程。")

    return {
        "headline": "文档亮点放大建议",
        "summary": "已基于上传文档完成快速分析，下面是可直接改写到简历和面试表达里的重点。",
        "current_strengths": current_strengths,
        "missing_signals": [
            "缺少量化结果时，建议补充完成天数、功能数量、闭环次数或交付产出。",
            "如果只写“学习了什么”，建议改成“做成了什么、验证了什么”。",
            "若没有问题排查案例，建议补一条你如何定位并修复问题的经历。",
        ],
        "rewrite_suggestions": [
            "把“我学了 X”改写成“我基于 X 完成了 Y，并通过 Z 验证结果”。",
            "每个项目至少保留一条“场景 + 动作 + 结果”式子弹点。",
            "项目标题优先使用“面向岗位场景”的命名，而不是课程作业式命名。",
        ],
        "project_evidence_to_add": project_evidence,
        "interviewable_bullets": interviewable[:4],
    }


# 让 AI 基于用户文档和当前项目状态，输出“怎么制造简历亮点”的结构化建议。
def analyze_resume_highlight_advice(
    document_text: str,
    learning_data: dict[str, Any],
    skill_radar: dict[str, Any],
    resume_highlights: dict[str, Any],
) -> dict[str, Any]:
    profile = learning_data.get("profile", {})
    track_name = str(skill_radar.get("track", {}).get("name", "通用数字化交付"))
    if os.getenv("ENABLE_AI_RESUME_ADVICE", "0") != "1" or not _get_api_key():
        return _fallback_resume_advice(document_text, track_name, resume_highlights)

    resume_context = json.dumps(resume_highlights, ensure_ascii=False, indent=2)
    profile_context = json.dumps(profile, ensure_ascii=False, indent=2)
    clipped_document = document_text[:5000]

    try:
        model_name = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
        llm = _build_chat_model(model_name)
        prompt = f"""
你是一位严格的简历顾问和技术面试官，请基于用户上传的文档内容，输出“如何制造简历亮点”的结构化建议。
你必须只返回 JSON，不要解释，不要使用 Markdown。

用户画像：
{profile_context}

当前项目亮点上下文：
{resume_context}

目标岗位方向：{track_name}

用户上传文档原文：
{clipped_document}

JSON 结构必须如下：
{{
  "headline": "文档亮点放大建议",
  "summary": "一句总结",
  "current_strengths": ["..."],
  "missing_signals": ["..."],
  "rewrite_suggestions": ["..."],
  "project_evidence_to_add": ["..."],
  "interviewable_bullets": ["..."]
}}

要求：
1. 全部使用中文。
2. 结论必须可执行，不能空泛。
3. 优先指出怎样把“学习经历”改写成“岗位价值”和“项目交付”。
4. 如果文档里缺少量化结果、技术证据或问题排查过程，必须明确指出。
5. 每个数组给 3 到 5 条内容。
"""
        result = llm.invoke(prompt)
        content = result.content if hasattr(result, "content") else str(result)
        parsed = json.loads(_strip_code_fence(content))
        if not isinstance(parsed, dict):
            raise ValueError("AI 返回结构无效。")
        return {
            "headline": parsed.get("headline") or "文档亮点放大建议",
            "summary": parsed.get("summary") or "系统已完成文档亮点分析。",
            "current_strengths": parsed.get("current_strengths") or [],
            "missing_signals": parsed.get("missing_signals") or [],
            "rewrite_suggestions": parsed.get("rewrite_suggestions") or [],
            "project_evidence_to_add": parsed.get("project_evidence_to_add") or [],
            "interviewable_bullets": parsed.get("interviewable_bullets") or [],
        }
    except Exception:
        return _fallback_resume_advice(document_text, track_name, resume_highlights)


# 优先用 AI 生成计划；失败时回退到本地规则引擎。
def generate_plan_with_ai_or_fallback(
    goal: str,
    foundation: str,
    available_time: str,
    api_key: str | None = None,
    week_number: int = 1,
    completed_topics: list[str] | None = None,
) -> tuple[dict[str, Any], str]:
    fallback = generate_initial_plan(goal, foundation, available_time, completed_topics, week_number)
    if not _get_api_key(api_key):
        return fallback, "已使用本地规则引擎快速生成学习计划。配置 OPENAI_API_KEY 后可启用模型增强。"

    try:
        model_name = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
        llm = _build_chat_model(model_name, api_key=api_key)
        prompt = f"""
你是 Learning Path Architect，一位严谨的教育技术专家。请基于用户画像生成 7 天学习计划，并且只返回 JSON，不要解释。
用户目标：{goal}
当前基础：{foundation}
可用学习时间：{available_time}
周次：{week_number}
已完成知识点：{completed_topics or []}

JSON 结构必须如下：
{{
  "week": {week_number},
  "goal": "...",
  "available_time": "...",
  "domains": ["..."],
  "days": [
    {{
      "day": 1,
      "title": "...",
      "objective": "...",
      "foundation_hint": "...",
      "topics": ["..."],
      "resources": [{{"name": "免费资源名", "url": "https://..."}}],
      "exercises": ["小型自测练习"]
    }}
  ]
}}

要求：
1. 每天都要有明确产出。
2. 资源必须免费，优先官方文档、免费课程、开源教程、B站可搜索关键词。
3. 练习要小而可验证，适合命令行或浏览器完成。
4. 不要编造无法访问的具体链接；不确定时给官方入口或搜索入口。
"""
        result = llm.invoke(prompt)
        content = result.content if hasattr(result, "content") else str(result)
        plan = json.loads(_strip_code_fence(content))
        return _validate_plan(plan, fallback), f"已使用 LangChain + {model_name} 生成个性化计划。"
    except Exception as exc:
        return fallback, f"AI 计划生成失败，已回退到本地规则引擎。原因：{_friendly_ai_error(exc)}"


# 学习教练对话：有 AI 时走模型，没有则给本地建议。
def chat_with_learning_coach(
    message: str,
    memory: dict[str, Any],
    api_key: str | None = None,
) -> tuple[str, str]:
    profile = memory.get("profile", {})
    today_index = memory.get("current_day_index", 0)
    plan_days = memory.get("plan", {}).get("days", [])
    today = plan_days[today_index] if today_index < len(plan_days) else None

    try:
        model_name = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
        llm = _build_chat_model(model_name, api_key=api_key)
        prompt = f"""
你是一个学习路径教练，请用中文简洁回答用户问题。
学习画像：{json.dumps(profile, ensure_ascii=False, indent=2)}

今日计划：{json.dumps(today, ensure_ascii=False, indent=2)}

最近反馈：
{json.dumps(memory.get("feedback_history", [])[-5:], ensure_ascii=False, indent=2)}

用户问题：{message}

回答要求：
- 给出可执行建议。
- 如果用户卡住，提供更小步骤。
- 不要泛泛鼓励。
"""
        result = llm.invoke(prompt)
        return result.content if hasattr(result, "content") else str(result), model_name
    except Exception as exc:
        fallback = [
            f"AI 教练暂时不可用：{_friendly_ai_error(exc)}",
            f"你的目标是：{profile.get('goal', '尚未设置')}",
            "建议先完成今日任务，再记录难度反馈；遇到困难时先把问题拆成最小示例验证。",
        ]
        if today:
            fallback.append(f"今日重点：{today.get('title')}；练习：{today.get('exercises', [''])[0]}")
        return "\n".join(fallback), "fallback"
