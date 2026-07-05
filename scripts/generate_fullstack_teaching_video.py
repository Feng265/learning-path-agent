from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path

import imageio.v3 as iio
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_VIDEO = ROOT / "docs" / "frontend_backend_setup_tutorial.mp4"
OUTPUT_SRT = ROOT / "docs" / "frontend_backend_setup_tutorial.srt"
WIDTH = 1280
HEIGHT = 720
FPS = 24
SECONDS_PER_STEP = 6


@dataclass(frozen=True)
class Step:
    title: str
    subtitle: str
    code_title: str
    code: str
    explanation: str


STEPS = [
    Step(
        "01 项目结构总览",
        "先把项目拆成前端、后端、Agent 核心和数据存储四层。",
        "项目文件树",
        """D:/agent项目
├─ backend/        # FastAPI 后端
├─ front/          # Vue + Vite 前端
├─ src/            # LangGraph Agent 核心
├─ data/           # SQLite / Chroma 运行数据
├─ config.yaml     # 统一配置
└─ .env            # 本地 API Key""",
        "这一层先建立心智模型：前端只负责交互，后端统一鉴权和 API，src 里放真正的 Agent 能力。",
    ),
    Step(
        "02 后端解释器与启动入口",
        "PyCharm 里不要依赖 python.exe，固定使用 backend/venv 的解释器。",
        "PyCharm / CLI 配置",
        """解释器:
D:/agent项目/backend/venv/Scripts/python.exe

Module:
uvicorn

Parameters:
api_app:app --reload --host 127.0.0.1 --port 8000

Working directory:
D:/agent项目/backend""",
        "这里用 api_app:app 避免根目录 main.py 和 backend/main.py 重名导致 Uvicorn 导错模块。",
    ),
    Step(
        "03 后端 ASGI 包装入口",
        "api_app.py 用文件路径加载 backend/main.py，彻底规避 main 模块名冲突。",
        "backend/api_app.py",
        """BACKEND_DIR = Path(__file__).resolve().parent
MAIN_PATH = BACKEND_DIR / "main.py"

spec = importlib.util.spec_from_file_location(
    "learning_path_backend_main",
    MAIN_PATH,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

app = module.app""",
        "Uvicorn 只看到 api_app:app，不再猜测 main 到底是哪一个文件，后端启动更稳定。",
    ),
    Step(
        "04 FastAPI 应用与路由",
        "后端 main.py 创建 FastAPI app，并注册原有学习接口和新增 Agent 接口。",
        "backend/main.py",
        """app = FastAPI(
    title="Learning Path Architect API",
    version="2.0.0",
)

@app.post("/api/chat")
def chat(payload: ChatRequest, username=Depends(...)):
    ...

@app.post("/api/agent/note")
def agent_note(payload: AgentMemoryRequest, ...):
    ...""",
        "前端所有操作都走后端，后端负责登录态、学习状态、Agent 调用和错误处理。",
    ),
    Step(
        "05 配置与密钥管理",
        "Tavily、DeepSeek、数据库路径都放在 config.yaml 和 .env，不硬编码进业务代码。",
        ".env / config.yaml",
        """# .env
TAVILY_API_KEY=tvly-...
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-v4-flash

# config.yaml
search:
  provider: tavily
  tavily_api_key: ${TAVILY_API_KEY}""",
        "config.py 会读取项目根目录 .env，再把变量注入配置对象，避免 PyCharm 和命令行环境不一致。",
    ),
    Step(
        "06 LangGraph Agent 状态图",
        "真正的 Agent 不是普通聊天，而是 planner、executor、reflector 三节点循环。",
        "src/agents/graph.py",
        """graph = StateGraph(AgentState)
graph.add_node("planner", self.planner)
graph.add_node("executor", self.executor)
graph.add_node("reflector", self.reflector)

graph.set_entry_point("planner")
graph.add_edge("planner", "executor")
graph.add_edge("executor", "reflector")
graph.add_edge("reflector", END)""",
        "planner 判断意图，executor 调工具，reflector 把结果整理成用户可读的学习建议。",
    ),
    Step(
        "07 工具调用：搜索与日历",
        "课程资源走 Tavily，学习时间段走 ICS/CalDAV 日历工具。",
        "src/tools/search_tool.py",
        """def search(self, query, max_results=None):
    if self.config.tavily_api_key:
        results = self._search_tavily(query, limit)
        if results:
            return results

    return self._curated_free_resources(query, limit)""",
        "搜索失败时不会编造资源，而是回退到真实可访问的公开免费入口。",
    ),
    Step(
        "08 长期记忆：SQLite + Chroma",
        "结构化进度进 SQLite，学习笔记和错题进 Chroma 向量库。",
        "src/memory/memory_service.py",
        """class MemoryService:
    def save_profile(...):
        self.sqlite.save_profile(...)

    def add_note(topic, text, kind="note"):
        return self.vector.add(topic, text, kind)

    def search_notes(query, kind="error"):
        return self.vector.search(query, kind)""",
        "所以用户问“我以前这里犯过什么错”，系统可以从向量记忆里召回历史错误。",
    ),
    Step(
        "09 前端入口组件",
        "App.vue 保持很薄，只挂载 LearningApp，把复杂状态放进 composable。",
        "front/src/App.vue",
        """<script setup>
import LearningApp from "./components/LearningApp.vue";
</script>

<template>
  <LearningApp />
</template>""",
        "这样页面结构和业务状态分离，后续维护前端时不会把逻辑都堆在一个组件里。",
    ),
    Step(
        "10 前端统一请求层",
        "useLearningApp.js 封装 request，自动带上登录 token 并统一处理错误。",
        "front/src/composables/useLearningApp.js",
        """async function request(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (authToken.value) {
    headers.Authorization = `Bearer ${authToken.value}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    headers,
    ...options,
  });
}""",
        "前端组件不用关心鉴权细节，只调用 createProfile、sendMessage、analyzeResumeDocument 等动作。",
    ),
    Step(
        "11 AI 学习教练融合 Agent",
        "用户只看到一个 AI 学习教练，后端自动决定是否调用 LangGraph Agent。",
        "backend/main.py",
        """def chat(payload: ChatRequest, username=Depends(...)):
    data = _user_data(username)

    if _should_route_to_agent(payload.message):
        _sync_agent_profile(data)
        _, agent = _get_agent_stack()
        answer = agent.chat(payload.message)
        return {"answer": answer}

    answer, source = chat_with_learning_coach(...)
    return {"answer": answer}""",
        "这样体验更统一：找课程、查日历、问错题、普通学习建议，都从同一个聊天框进入。",
    ),
    Step(
        "12 前端打字机效果",
        "发送后先显示正在思考，返回后按消息 id 逐步替换内容。",
        "front/src/composables/useLearningApp.js",
        """function updateMessageContent(messageId, content) {
  const index = messages.value.findIndex(
    item => item.id === messageId
  );
  messages.value[index] = {
    ...messages.value[index],
    content,
  };
}""",
        "这里替换数组项而不是直接改对象字段，可以确保 Vue 触发重渲染，形成稳定的打字机效果。",
    ),
    Step(
        "13 前端教练面板",
        "LearningApp.vue 展示消息列表、输入框、周复盘和笔记/错题保存。",
        "front/src/components/LearningApp.vue",
        """<section class="chat-panel">
  <div class="message-list">
    <article v-for="message in app.messages">
      <p>{{ message.content }}</p>
    </article>
  </div>

  <form @submit.prevent="app.sendMessage">
    <input v-model="app.input" />
  </form>
</section>""",
        "页面不显示模型名和内部工具名，只展示对用户有用的学习建议与操作入口。",
    ),
    Step(
        "14 简历亮点分析",
        "默认用快速本地分析；需要 DeepSeek 时通过 ENABLE_AI_RESUME_ADVICE 开启。",
        "backend/ai_service.py",
        """if os.getenv("ENABLE_AI_RESUME_ADVICE", "0") != "1":
    return _fallback_resume_advice(...)

llm = _build_chat_model(model_name)
result = llm.invoke(prompt)
parsed = json.loads(_strip_code_fence(result.content))""",
        "这样平时不会卡在外部模型；需要更深度分析时，再显式打开 AI 简历分析。",
    ),
    Step(
        "15 启动与联调",
        "先启动后端，再启动前端；浏览器访问 Vite 地址。",
        "运行命令",
        """# 后端
cd D:/agent项目/backend
venv/Scripts/python.exe -m uvicorn \\
  api_app:app --reload --host 127.0.0.1 --port 8000

# 前端
cd D:/agent项目/front
npm run dev""",
        "后端默认 8000，前端默认 5173。前端通过 VITE_API_BASE 请求后端接口。",
    ),
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


TITLE_FONT = _font(42, True)
SUBTITLE_FONT = _font(25)
CODE_FONT = _font(23)
SMALL_FONT = _font(21)
CAPTION_FONT = _font(26, True)


def _wrap_by_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines() or [""]:
        if not raw_line:
            lines.append("")
            continue
        current = ""
        for char in raw_line:
            candidate = current + char
            if draw.textlength(candidate, font=font) <= width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = char
        if current:
            lines.append(current)
    return lines


def _draw_code_block(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, title: str, code: str) -> None:
    draw.rounded_rectangle((x, y, x + w, y + h), radius=10, fill="#111827", outline="#334155", width=2)
    draw.rectangle((x, y, x + w, y + 44), fill="#1f2937")
    draw.text((x + 18, y + 10), title, fill="#e5e7eb", font=SMALL_FONT)
    line_y = y + 62
    for line in code.splitlines():
        if line_y > y + h - 34:
            draw.text((x + 18, line_y), "...", fill="#93c5fd", font=CODE_FONT)
            break
        color = "#e5e7eb"
        stripped = line.strip()
        if stripped.startswith("#"):
            color = "#86efac"
        elif any(token in line for token in ["def ", "class ", "return", "import", "from "]):
            color = "#93c5fd"
        elif any(token in line for token in ["app", "Agent", "FastAPI", "uvicorn"]):
            color = "#fbbf24"
        draw.text((x + 18, line_y), line[:82], fill=color, font=CODE_FONT)
        line_y += 30


def _slide(step: Step, index: int, total: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#f7f9fc")
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, WIDTH, 84), fill="#0f172a")
    draw.text((48, 24), "学习路径规划师项目：前后端搭建教学", fill="#ffffff", font=SMALL_FONT)
    draw.text((WIDTH - 150, 24), f"{index}/{total}", fill="#cbd5e1", font=SMALL_FONT)

    draw.text((54, 118), step.title, fill="#111827", font=TITLE_FONT)
    subtitle_lines = _wrap_by_width(draw, step.subtitle, SUBTITLE_FONT, 1120)
    y = 176
    for line in subtitle_lines[:2]:
        draw.text((56, y), line, fill="#475569", font=SUBTITLE_FONT)
        y += 34

    _draw_code_block(draw, 56, 240, 710, 330, step.code_title, step.code)

    draw.rounded_rectangle((800, 240, 1224, 570), radius=10, fill="#ffffff", outline="#dbe3ef", width=2)
    draw.text((826, 266), "这一段代码在做什么", fill="#0f172a", font=SUBTITLE_FONT)
    explain_lines = _wrap_by_width(draw, step.explanation, SMALL_FONT, 350)
    line_y = 318
    for line in explain_lines[:8]:
        draw.text((826, line_y), line, fill="#334155", font=SMALL_FONT)
        line_y += 34

    draw.rectangle((0, 616, WIDTH, HEIGHT), fill="#0f172a")
    caption_lines = _wrap_by_width(draw, step.subtitle, CAPTION_FONT, 1120)
    caption_y = 638
    for line in caption_lines[:2]:
        draw.text((58, caption_y), line, fill="#ffffff", font=CAPTION_FONT)
        caption_y += 34

    return image


def _format_srt_time(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hours:02}:{minutes:02}:{secs:02},000"


def _write_srt() -> None:
    blocks = []
    for idx, step in enumerate(STEPS, start=1):
        start = (idx - 1) * SECONDS_PER_STEP
        end = idx * SECONDS_PER_STEP
        blocks.append(
            f"{idx}\n{_format_srt_time(start)} --> {_format_srt_time(end)}\n{step.subtitle}\n"
        )
    OUTPUT_SRT.write_text("\n".join(blocks), encoding="utf-8")


def main() -> None:
    OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    for idx, step in enumerate(STEPS, start=1):
        slide = _slide(step, idx, len(STEPS))
        frames.extend([slide] * (FPS * SECONDS_PER_STEP))
    iio.imwrite(OUTPUT_VIDEO, frames, fps=FPS)
    _write_srt()
    print(f"Generated video: {OUTPUT_VIDEO}")
    print(f"Generated subtitles: {OUTPUT_SRT}")


if __name__ == "__main__":
    main()
