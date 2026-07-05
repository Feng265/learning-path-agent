from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path

import imageio.v3 as iio
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_VIDEO = ROOT / "docs" / "zero_to_one_project_tutorial.mp4"
OUTPUT_SRT = ROOT / "docs" / "zero_to_one_project_tutorial.srt"
OUTPUT_MD = ROOT / "docs" / "ZERO_TO_ONE_PROJECT_TUTORIAL.md"

WIDTH = 1280
HEIGHT = 720
FPS = 24
SECONDS_PER_STEP = 7


@dataclass(frozen=True)
class Step:
    title: str
    goal: str
    file_path: str
    code: str
    explanation: str


STEPS = [
    Step(
        "01 明确项目目标",
        "从 0 开始，先定义这个系统要解决的问题：学习路径规划、工具调用、长期记忆和主动提醒。",
        "需求拆解",
        """核心能力:
1. 用户创建学习画像
2. 系统生成学习计划
3. AI 学习教练统一入口
4. Agent 可搜索课程、读日历、查历史错题
5. SQLite + Chroma 保存长期记忆
6. 后台定时复习提醒
7. Vue 前端可视化操作""",
        "任何项目先不要急着写代码，先把功能边界拆清楚。这个项目的核心不是聊天，而是让 Agent 能规划、执行、反思，并把结果沉淀到记忆里。",
    ),
    Step(
        "02 建立目录结构",
        "先搭好项目骨架，保证每类代码有明确位置。",
        "项目根目录",
        """D:/agent项目
├─ backend/       # FastAPI Web API
├─ front/         # Vue + Vite 前端
├─ src/           # Agent 核心能力
│  ├─ agents/
│  ├─ tools/
│  ├─ memory/
│  └─ scheduler/
├─ data/          # SQLite / Chroma 数据
├─ docs/          # 教学文档和视频
├─ config.yaml
└─ .env""",
        "这个结构让 Web 层和 Agent 能力解耦。后端只负责把能力通过 API 暴露出去，src 里才是真正可复用的 Agent 核心。",
    ),
    Step(
        "03 写统一配置文件",
        "把模型、搜索、日历和数据库路径集中放进 config.yaml。",
        "config.yaml",
        """llm:
  model: deepseek-v4-flash
  api_key: ${OPENAI_API_KEY}
  base_url: ${OPENAI_BASE_URL}

search:
  provider: tavily
  tavily_api_key: ${TAVILY_API_KEY}

memory:
  sqlite_path: ./data/learning_agent.sqlite3
  chroma_path: ./data/chroma""",
        "配置文件只写变量引用，不写真实密钥。这样代码可以提交，密钥只留在本地 .env。",
    ),
    Step(
        "04 读取配置和 .env",
        "写 config.py，把 YAML 和环境变量合并成一个 AppConfig。",
        "src/config.py",
        """ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

def _expand(value):
    if value.startswith("${") and value.endswith("}"):
        return os.getenv(value[2:-1], "")

def load_config(path="config.yaml"):
    raw = yaml.safe_load(open(path, encoding="utf-8"))
    return AppConfig(raw=_expand(raw), root_dir=ROOT_DIR)""",
        "这一层是整个项目的配置入口。后端、命令行、调度器都调用 load_config，避免每个模块自己读环境变量。",
    ),
    Step(
        "05 创建命令行入口",
        "先做一个可运行的 CLI，验证 Agent 不依赖前端也能工作。",
        "main.py",
        """config = load_config()
memory = MemoryService(config)
agent = LearningAgent(config, memory)

while True:
    user_input = input("you> ").strip()
    if user_input == "/weekly":
        print(agent.run_weekly_review())
    else:
        print(agent.chat(user_input))""",
        "CLI 是最小闭环。前端还没写时，先用命令行验证 Agent、记忆和工具调用。",
    ),
    Step(
        "06 设计 Agent 状态",
        "LangGraph 需要一个状态对象，在节点之间传递用户输入、动作和结果。",
        "src/agents/graph.py",
        """class AgentState(TypedDict, total=False):
    user_input: str
    actions: list[str]
    reason: str
    tool_results: dict[str, Any]
    response: str
    weekly_review: bool""",
        "状态就是 Agent 的工作台。planner 写 actions，executor 写 tool_results，reflector 写最终 response。",
    ),
    Step(
        "07 搭建 LangGraph 状态图",
        "用 planner、executor、reflector 三个节点形成闭环。",
        "src/agents/graph.py",
        """graph = StateGraph(AgentState)
graph.add_node("planner", self.planner)
graph.add_node("executor", self.executor)
graph.add_node("reflector", self.reflector)

graph.set_entry_point("planner")
graph.add_edge("planner", "executor")
graph.add_edge("executor", "reflector")
graph.add_edge("reflector", END)""",
        "这一步把普通函数变成 Agent 流程。每次用户输入都会经历规划、执行和反思。",
    ),
    Step(
        "08 编写 planner 节点",
        "planner 判断用户意图，决定要不要搜索、查日历、查错题或生成计划。",
        "src/agents/graph.py",
        """def planner(self, state):
    text = state["user_input"]
    actions = []

    if "课程" in text or "资源" in text:
        actions.append("search_resources")
    if "明天" in text or "时间段" in text:
        actions.append("recommend_calendar_slots")
    if "以前" in text or "错题" in text:
        actions.append("retrieve_mistakes")

    return {"actions": actions or ["answer_directly"]}""",
        "这里先用规则规划，速度快且可控。以后也可以把 planner 换成 LLM 决策。",
    ),
    Step(
        "09 编写 executor 节点",
        "executor 根据 actions 调用工具，并把结果放回状态。",
        "src/agents/graph.py",
        """def executor(self, state):
    results = {}

    if "search_resources" in state["actions"]:
        results["search_resources"] = self.search_tool.search(...)

    if "retrieve_mistakes" in state["actions"]:
        results["mistakes"] = self.memory.search_notes(...)

    return {"tool_results": results}""",
        "executor 不负责组织语言，只负责把真实工具结果拿回来。这能减少模型编造资源的风险。",
    ),
    Step(
        "10 编写 reflector 节点",
        "reflector 把工具结果整理成用户能读懂的中文回复。",
        "src/agents/graph.py",
        """def reflector(self, state):
    results = state["tool_results"]
    parts = []

    if "search_resources" in results:
        parts.append("找到这些真实资源：")
        for item in results["search_resources"]:
            parts.append(f"- {item['title']}: {item['url']}")

    return {"response": "\\n".join(parts)}""",
        "这里要避免暴露内部实现，比如不说调用了什么模型，只输出对用户有用的结果。",
    ),
    Step(
        "11 封装 LearningAgent",
        "LearningAgent 负责组装配置、工具、记忆和 LangGraph。",
        "src/agents/learning_agent.py",
        """class LearningAgent:
    def __init__(self, config, memory):
        self.search_tool = SearchTool(config)
        self.calendar_tool = CalendarTool(config)
        self.graph = LearningAgentGraph(
            memory,
            self.search_tool,
            self.calendar_tool,
            self._build_llm(),
        )

    def chat(self, user_input):
        return self.graph.invoke(user_input)["response"]""",
        "外部只需要调用 agent.chat，不需要知道内部有多少节点和工具。",
    ),
    Step(
        "12 编写 Tavily 搜索工具",
        "用户要免费课程时，必须拿真实链接，不能凭空编。",
        "src/tools/search_tool.py",
        """def search(self, query, max_results=None):
    if self.config.tavily_api_key:
        results = self._search_tavily(query, limit)
        if results:
            return results

    return self._curated_free_resources(query, limit)""",
        "Tavily 可用时走实时搜索；不可用时回退到真实公开入口，比如 freeCodeCamp、Kaggle、官方文档。",
    ),
    Step(
        "13 编写日历工具",
        "读取 ICS 或 CalDAV，计算某一天的空闲学习时间。",
        "src/tools/calendar_tool.py",
        """def recommend_slots(self, target_date, duration_minutes=60):
    busy = self._load_busy_blocks(target_date)
    free = self._free_windows(day_start, day_end, busy, duration)
    return [
        {"start": s.strftime(...), "end": e.strftime(...)}
        for s, e in free[:5]
    ]""",
        "日历工具让 Agent 可以回答“明天几点有空”，不再只做泛泛建议。",
    ),
    Step(
        "14 设计 SQLite 表结构",
        "结构化数据用 SQLite：画像、计划、任务、反馈、复习项和事件。",
        "src/memory/sqlite_store.py",
        """CREATE TABLE IF NOT EXISTS profiles (...)
CREATE TABLE IF NOT EXISTS plans (...)
CREATE TABLE IF NOT EXISTS tasks (...)
CREATE TABLE IF NOT EXISTS feedback (...)
CREATE TABLE IF NOT EXISTS review_items (...)
CREATE TABLE IF NOT EXISTS agent_events (...)""",
        "SQLite 适合存确定字段，例如任务日期、完成状态、复习时间。它比 JSON 更适合后续查询和统计。",
    ),
    Step(
        "15 编写任务完成与复习安排",
        "用户完成任务后，自动创建 1、3、7、14 天复习项。",
        "src/memory/sqlite_store.py",
        """def complete_task(self, task_id, rating, note, actual_minutes):
    UPDATE tasks SET status='completed'
    INSERT INTO feedback(...)

    for interval in (1, 3, 7, 14):
        INSERT INTO review_items(
            topic, review_on, interval_days
        )""",
        "这就是遗忘曲线复习的核心：完成学习不是终点，系统会自动安排复盘。",
    ),
    Step(
        "16 编写 Chroma 向量记忆",
        "学习笔记和错题是非结构化文本，适合存进向量库。",
        "src/memory/vector_store.py",
        """class VectorMemory:
    def add(self, topic, text, kind="note"):
        self.collection.add(
            ids=[uuid4()],
            documents=[text],
            metadatas=[{"topic": topic, "kind": kind}],
        )

    def search(self, query, kind=None, limit=5):
        return self.collection.query(query_texts=[query])""",
        "向量检索让用户可以用自然语言问历史问题，而不是必须记住某个精确标题。",
    ),
    Step(
        "17 聚合 MemoryService",
        "把 SQLite 和 Chroma 包装成一个统一记忆服务。",
        "src/memory/memory_service.py",
        """class MemoryService:
    def __init__(self, config):
        self.sqlite = SQLiteStore(config.sqlite_path)
        self.vector = VectorMemory(config.chroma_path, config.collection_name)

    def add_note(self, topic, text, kind="note"):
        return self.vector.add(topic, text, kind)""",
        "上层 Agent 不关心数据存在哪里，只调用 MemoryService。",
    ),
    Step(
        "18 编写后台提醒",
        "run_scheduler.py 启动守护进程，定期检查到期复习。",
        "src/scheduler/review_scheduler.py",
        """schedule.every(interval).minutes.do(self.check_reviews)
schedule.every().sunday.at("20:00").do(self.run_weekly_review)

def check_reviews(self):
    due = self.memory.due_reviews(date.today())
    if due:
        self.notifier.send("复习提醒！")""",
        "主动提醒让系统不再被动等待用户输入，而是到时间主动推送复习任务。",
    ),
    Step(
        "19 创建 FastAPI 后端",
        "后端负责鉴权、状态快照、学习计划、聊天和 Agent API。",
        "backend/main.py",
        """app = FastAPI(title="Learning Path Architect API")

@app.get("/api/state")
def get_state(username=Depends(_current_username)):
    return _state_payload(username)

@app.post("/api/profile")
def create_profile(payload, username=Depends(...)):
    ...""",
        "后端是前端和 Agent 之间的边界。所有用户操作都先经过 FastAPI。",
    ),
    Step(
        "20 解决 main.py 命名冲突",
        "项目根目录和 backend 都有 main.py，所以增加 api_app.py。",
        "backend/api_app.py",
        """spec = importlib.util.spec_from_file_location(
    "learning_path_backend_main",
    BACKEND_DIR / "main.py",
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

app = module.app""",
        "PyCharm 和 Uvicorn 容易导错 main 模块。api_app.py 用文件路径加载后端入口，彻底避开冲突。",
    ),
    Step(
        "21 融合 Agent 到 AI 学习教练",
        "前端只保留一个聊天框，后端自动判断是否要调用 Agent。",
        "backend/main.py",
        """def chat(payload: ChatRequest, username=Depends(...)):
    data = _user_data(username)

    if _should_route_to_agent(payload.message):
        _sync_agent_profile(data)
        _, agent = _get_agent_stack()
        answer = agent.chat(payload.message)
        return {"answer": answer}

    return chat_with_learning_coach(...)""",
        "用户不需要知道什么是工具调用。问课程、时间、错题时，系统自动进入 Agent 流程。",
    ),
    Step(
        "22 优化计划生成速度",
        "没有 OPENAI_API_KEY 时直接本地生成，不等待外部模型。",
        "backend/ai_service.py",
        """fallback = generate_initial_plan(...)

if not _get_api_key(api_key):
    return fallback, "已使用本地规则引擎快速生成学习计划。"

llm = _build_chat_model(model_name, api_key=api_key)
result = llm.invoke(prompt)""",
        "这解决了首次创建学习画像很慢的问题。模型只是增强能力，不应该阻塞核心流程。",
    ),
    Step(
        "23 简历亮点分析",
        "默认快速本地分析；显式开启时用 DeepSeek 做深度分析。",
        "backend/ai_service.py",
        """if os.getenv("ENABLE_AI_RESUME_ADVICE", "0") != "1":
    return _fallback_resume_advice(...)

llm = _build_chat_model(model_name)
result = llm.invoke(prompt)
parsed = json.loads(_strip_code_fence(result.content))""",
        "这样既能保证速度，也能在有 Key 时启用更强分析。",
    ),
    Step(
        "24 前端 App 入口",
        "App.vue 只挂载 LearningApp，复杂逻辑不放根组件。",
        "front/src/App.vue",
        """<script setup>
import LearningApp from "./components/LearningApp.vue";
</script>

<template>
  <LearningApp />
</template>""",
        "根组件越薄，项目越容易维护。真正的页面布局放在 components，状态逻辑放在 composables。",
    ),
    Step(
        "25 前端状态管理",
        "useLearningApp.js 用 ref、computed、reactive 管理全局状态。",
        "front/src/composables/useLearningApp.js",
        """const state = ref(null)
const busy = ref(false)
const input = ref("")
const messages = ref([...])

const todayPlan = computed(() => state.value?.today_plan)
const reviewTasks = computed(() => state.value?.review_tasks || [])""",
        "这个项目没有引入 Pinia，而是用 Vue Composition API 管理状态，足够轻量。",
    ),
    Step(
        "26 统一前端请求函数",
        "request 函数自动带 token、解析响应、处理 401。",
        "front/src/composables/useLearningApp.js",
        """async function request(path, options = {}) {
    const headers = {"Content-Type": "application/json"}
    if (authToken.value) {
        headers.Authorization = `Bearer ${authToken.value}`
    }

    const response = await fetch(`${API_BASE}${path}`, {
        headers,
        ...options,
    })
}""",
        "这样每个业务函数不用重复写 Authorization 和错误处理。",
    ),
    Step(
        "27 创建学习画像",
        "前端提交目标、基础和可用时间，后端生成第一周计划。",
        "front/src/composables/useLearningApp.js",
        """async function createProfile() {
    const payload = await request("/api/profile", {
        method: "POST",
        body: JSON.stringify({
            goal,
            foundation,
            available_time: availableTime,
        }),
    })
    state.value = payload.data
}""",
        "这一步完成从表单到后端计划生成，再回到前端渲染的完整闭环。",
    ),
    Step(
        "28 AI 学习教练打字机",
        "发送消息后先显示正在思考，再逐字替换内容。",
        "front/src/composables/useLearningApp.js",
        """function updateMessageContent(messageId, content) {
    const index = messages.value.findIndex(item => item.id === messageId)
    messages.value[index] = {...messages.value[index], content}
}

await streamAssistantText(assistantMessage.id, payload.data.answer)""",
        "替换数组项可以确保 Vue 重渲染，比直接改对象字段更稳。",
    ),
    Step(
        "29 前端页面布局",
        "LearningApp.vue 负责展示侧边栏、任务区、教练区、简历区和卡点区。",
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
        "页面只绑定 app 暴露的状态和方法，不直接写复杂业务逻辑。",
    ),
    Step(
        "30 简历亮点复制",
        "复制按钮只复制可放入简历/面试的亮点，不复制整份分析报告。",
        "front/src/composables/useLearningApp.js",
        """const resumeCopyText = computed(() => {
    if (resumeAdviceResult.value) {
        const bullets = [
            ...advice.interviewable_bullets,
            ...advice.current_strengths,
        ].slice(0, 6)
        return bullets.map(item => `- ${item}`).join("\\n")
    }
})""",
        "用户点击复制时，拿到的是可以继续编辑的简历素材，而不是系统分析说明。",
    ),
    Step(
        "31 前端样式",
        "styles.css 定义工作台布局、面板、消息、表单和按钮状态。",
        "front/src/styles.css",
        """.app-shell {
  display: grid;
  grid-template-columns: 264px minmax(0, 1fr);
}

.panel {
  border: 1px solid var(--line-soft);
  border-radius: 12px;
  background: var(--bg-surface);
}

.message.assistant { ... }""",
        "样式目标是工作台，不是营销页。信息密度要适中，按钮和表单要清楚。",
    ),
    Step(
        "32 Docker 部署",
        "Dockerfile 安装 Python 依赖，docker-compose 启动 CLI 和 scheduler。",
        "docker-compose.yml",
        """services:
  learning-agent:
    build: .
    command: python main.py
    env_file: .env
    volumes:
      - ./data:/app/data

  learning-scheduler:
    build: .
    command: python run_scheduler.py""",
        "Docker 主要用于一键部署后台 Agent 和定时器。Web 前后端本地开发仍然用 PyCharm 和 Vite 更方便。",
    ),
    Step(
        "33 本地启动后端",
        "后端用 api_app:app 启动，避免 main.py 冲突。",
        "PyCharm / PowerShell",
        """cd D:/agent项目/backend

venv/Scripts/python.exe -m uvicorn \\
  api_app:app \\
  --reload \\
  --host 127.0.0.1 \\
  --port 8000""",
        "如果 8000 被占用，先停掉旧进程。PyCharm 配置里 Module 填 uvicorn，参数填 api_app:app。",
    ),
    Step(
        "34 本地启动前端",
        "前端用 Vite 开发服务器，默认请求 127.0.0.1:8000。",
        "front/package.json",
        """{
  "scripts": {
    "dev": "vite --host 127.0.0.1 --port 5173",
    "build": "vite build"
  }
}

cd D:/agent项目/front
npm run dev""",
        "浏览器打开 Vite 地址，前端会通过 VITE_API_BASE 访问后端 API。",
    ),
    Step(
        "35 完整联调流程",
        "按用户路径验证：注册、建画像、聊天、搜索课程、保存错题、简历分析。",
        "验收清单",
        """1. 注册 / 登录
2. 创建学习画像
3. 查看今日任务
4. AI 学习教练提问
5. 搜索免费课程
6. 保存错题
7. 问历史错误
8. 上传简历并复制亮点
9. 启动 run_scheduler.py 检查提醒""",
        "这一步不是写代码，而是验证产品闭环。只有用户路径跑通，项目才算真正完成。",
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


TITLE_FONT = _font(39, True)
GOAL_FONT = _font(24)
CODE_FONT = _font(22)
SMALL_FONT = _font(20)
CAPTION_FONT = _font(25, True)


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
    draw.rounded_rectangle((x, y, x + w, y + h), radius=8, fill="#111827", outline="#334155", width=2)
    draw.rectangle((x, y, x + w, y + 42), fill="#1f2937")
    draw.text((x + 16, y + 10), title, fill="#e5e7eb", font=SMALL_FONT)
    line_y = y + 58
    for line in code.splitlines():
        if line_y > y + h - 32:
            draw.text((x + 18, line_y), "...", fill="#93c5fd", font=CODE_FONT)
            break
        color = "#e5e7eb"
        stripped = line.strip()
        if stripped.startswith("#"):
            color = "#86efac"
        elif any(token in line for token in ["def ", "class ", "return", "import", "from "]):
            color = "#93c5fd"
        elif any(token in line for token in ["app", "Agent", "FastAPI", "uvicorn", "Vue", "SQLite", "Chroma"]):
            color = "#fbbf24"
        draw.text((x + 18, line_y), line[:84], fill=color, font=CODE_FONT)
        line_y += 29


def _slide(step: Step, index: int, total: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#f7f9fc")
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, WIDTH, 78), fill="#0f172a")
    draw.text((42, 22), "学习路径规划师：从 0 到 1 搭建完整项目", fill="#ffffff", font=SMALL_FONT)
    draw.text((WIDTH - 150, 22), f"{index}/{total}", fill="#cbd5e1", font=SMALL_FONT)

    draw.text((48, 110), step.title, fill="#111827", font=TITLE_FONT)
    goal_lines = _wrap_by_width(draw, step.goal, GOAL_FONT, 1120)
    y = 164
    for line in goal_lines[:2]:
        draw.text((50, y), line, fill="#475569", font=GOAL_FONT)
        y += 32

    _draw_code_block(draw, 50, 232, 730, 342, step.file_path, step.code)

    draw.rounded_rectangle((810, 232, 1230, 574), radius=8, fill="#ffffff", outline="#dbe3ef", width=2)
    draw.text((834, 258), "代码讲解", fill="#0f172a", font=GOAL_FONT)
    explain_lines = _wrap_by_width(draw, step.explanation, SMALL_FONT, 350)
    line_y = 306
    for line in explain_lines[:8]:
        draw.text((834, line_y), line, fill="#334155", font=SMALL_FONT)
        line_y += 32

    draw.rectangle((0, 616, WIDTH, HEIGHT), fill="#0f172a")
    caption_lines = _wrap_by_width(draw, step.goal, CAPTION_FONT, 1120)
    caption_y = 638
    for line in caption_lines[:2]:
        draw.text((54, caption_y), line, fill="#ffffff", font=CAPTION_FONT)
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
            f"{idx}\n{_format_srt_time(start)} --> {_format_srt_time(end)}\n{step.goal}\n"
        )
    OUTPUT_SRT.write_text("\n".join(blocks), encoding="utf-8")


def _write_markdown() -> None:
    lines = ["# 从 0 到 1 搭建学习路径规划师项目", ""]
    for idx, step in enumerate(STEPS, start=1):
        lines.extend(
            [
                f"## {idx}. {step.title}",
                "",
                f"目标：{step.goal}",
                "",
                f"文件：`{step.file_path}`",
                "",
                "```text",
                step.code,
                "```",
                "",
                f"解释：{step.explanation}",
                "",
            ]
        )
    OUTPUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    for idx, step in enumerate(STEPS, start=1):
        slide = _slide(step, idx, len(STEPS))
        frames.extend([slide] * (FPS * SECONDS_PER_STEP))
    iio.imwrite(OUTPUT_VIDEO, frames, fps=FPS)
    _write_srt()
    _write_markdown()
    print(f"Generated video: {OUTPUT_VIDEO}")
    print(f"Generated subtitles: {OUTPUT_SRT}")
    print(f"Generated guide: {OUTPUT_MD}")


if __name__ == "__main__":
    main()
