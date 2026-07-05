# 从 0 到 1 搭建学习路径规划师项目

## 1. 01 明确项目目标

目标：从 0 开始，先定义这个系统要解决的问题：学习路径规划、工具调用、长期记忆和主动提醒。

文件：`需求拆解`

```text
核心能力:
1. 用户创建学习画像
2. 系统生成学习计划
3. AI 学习教练统一入口
4. Agent 可搜索课程、读日历、查历史错题
5. SQLite + Chroma 保存长期记忆
6. 后台定时复习提醒
7. Vue 前端可视化操作
```

解释：任何项目先不要急着写代码，先把功能边界拆清楚。这个项目的核心不是聊天，而是让 Agent 能规划、执行、反思，并把结果沉淀到记忆里。

## 2. 02 建立目录结构

目标：先搭好项目骨架，保证每类代码有明确位置。

文件：`项目根目录`

```text
D:/agent项目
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
└─ .env
```

解释：这个结构让 Web 层和 Agent 能力解耦。后端只负责把能力通过 API 暴露出去，src 里才是真正可复用的 Agent 核心。

## 3. 03 写统一配置文件

目标：把模型、搜索、日历和数据库路径集中放进 config.yaml。

文件：`config.yaml`

```text
llm:
  model: deepseek-v4-flash
  api_key: ${OPENAI_API_KEY}
  base_url: ${OPENAI_BASE_URL}

search:
  provider: tavily
  tavily_api_key: ${TAVILY_API_KEY}

memory:
  sqlite_path: ./data/learning_agent.sqlite3
  chroma_path: ./data/chroma
```

解释：配置文件只写变量引用，不写真实密钥。这样代码可以提交，密钥只留在本地 .env。

## 4. 04 读取配置和 .env

目标：写 config.py，把 YAML 和环境变量合并成一个 AppConfig。

文件：`src/config.py`

```text
ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

def _expand(value):
    if value.startswith("${") and value.endswith("}"):
        return os.getenv(value[2:-1], "")

def load_config(path="config.yaml"):
    raw = yaml.safe_load(open(path, encoding="utf-8"))
    return AppConfig(raw=_expand(raw), root_dir=ROOT_DIR)
```

解释：这一层是整个项目的配置入口。后端、命令行、调度器都调用 load_config，避免每个模块自己读环境变量。

## 5. 05 创建命令行入口

目标：先做一个可运行的 CLI，验证 Agent 不依赖前端也能工作。

文件：`main.py`

```text
config = load_config()
memory = MemoryService(config)
agent = LearningAgent(config, memory)

while True:
    user_input = input("you> ").strip()
    if user_input == "/weekly":
        print(agent.run_weekly_review())
    else:
        print(agent.chat(user_input))
```

解释：CLI 是最小闭环。前端还没写时，先用命令行验证 Agent、记忆和工具调用。

## 6. 06 设计 Agent 状态

目标：LangGraph 需要一个状态对象，在节点之间传递用户输入、动作和结果。

文件：`src/agents/graph.py`

```text
class AgentState(TypedDict, total=False):
    user_input: str
    actions: list[str]
    reason: str
    tool_results: dict[str, Any]
    response: str
    weekly_review: bool
```

解释：状态就是 Agent 的工作台。planner 写 actions，executor 写 tool_results，reflector 写最终 response。

## 7. 07 搭建 LangGraph 状态图

目标：用 planner、executor、reflector 三个节点形成闭环。

文件：`src/agents/graph.py`

```text
graph = StateGraph(AgentState)
graph.add_node("planner", self.planner)
graph.add_node("executor", self.executor)
graph.add_node("reflector", self.reflector)

graph.set_entry_point("planner")
graph.add_edge("planner", "executor")
graph.add_edge("executor", "reflector")
graph.add_edge("reflector", END)
```

解释：这一步把普通函数变成 Agent 流程。每次用户输入都会经历规划、执行和反思。

## 8. 08 编写 planner 节点

目标：planner 判断用户意图，决定要不要搜索、查日历、查错题或生成计划。

文件：`src/agents/graph.py`

```text
def planner(self, state):
    text = state["user_input"]
    actions = []

    if "课程" in text or "资源" in text:
        actions.append("search_resources")
    if "明天" in text or "时间段" in text:
        actions.append("recommend_calendar_slots")
    if "以前" in text or "错题" in text:
        actions.append("retrieve_mistakes")

    return {"actions": actions or ["answer_directly"]}
```

解释：这里先用规则规划，速度快且可控。以后也可以把 planner 换成 LLM 决策。

## 9. 09 编写 executor 节点

目标：executor 根据 actions 调用工具，并把结果放回状态。

文件：`src/agents/graph.py`

```text
def executor(self, state):
    results = {}

    if "search_resources" in state["actions"]:
        results["search_resources"] = self.search_tool.search(...)

    if "retrieve_mistakes" in state["actions"]:
        results["mistakes"] = self.memory.search_notes(...)

    return {"tool_results": results}
```

解释：executor 不负责组织语言，只负责把真实工具结果拿回来。这能减少模型编造资源的风险。

## 10. 10 编写 reflector 节点

目标：reflector 把工具结果整理成用户能读懂的中文回复。

文件：`src/agents/graph.py`

```text
def reflector(self, state):
    results = state["tool_results"]
    parts = []

    if "search_resources" in results:
        parts.append("找到这些真实资源：")
        for item in results["search_resources"]:
            parts.append(f"- {item['title']}: {item['url']}")

    return {"response": "\n".join(parts)}
```

解释：这里要避免暴露内部实现，比如不说调用了什么模型，只输出对用户有用的结果。

## 11. 11 封装 LearningAgent

目标：LearningAgent 负责组装配置、工具、记忆和 LangGraph。

文件：`src/agents/learning_agent.py`

```text
class LearningAgent:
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
        return self.graph.invoke(user_input)["response"]
```

解释：外部只需要调用 agent.chat，不需要知道内部有多少节点和工具。

## 12. 12 编写 Tavily 搜索工具

目标：用户要免费课程时，必须拿真实链接，不能凭空编。

文件：`src/tools/search_tool.py`

```text
def search(self, query, max_results=None):
    if self.config.tavily_api_key:
        results = self._search_tavily(query, limit)
        if results:
            return results

    return self._curated_free_resources(query, limit)
```

解释：Tavily 可用时走实时搜索；不可用时回退到真实公开入口，比如 freeCodeCamp、Kaggle、官方文档。

## 13. 13 编写日历工具

目标：读取 ICS 或 CalDAV，计算某一天的空闲学习时间。

文件：`src/tools/calendar_tool.py`

```text
def recommend_slots(self, target_date, duration_minutes=60):
    busy = self._load_busy_blocks(target_date)
    free = self._free_windows(day_start, day_end, busy, duration)
    return [
        {"start": s.strftime(...), "end": e.strftime(...)}
        for s, e in free[:5]
    ]
```

解释：日历工具让 Agent 可以回答“明天几点有空”，不再只做泛泛建议。

## 14. 14 设计 SQLite 表结构

目标：结构化数据用 SQLite：画像、计划、任务、反馈、复习项和事件。

文件：`src/memory/sqlite_store.py`

```text
CREATE TABLE IF NOT EXISTS profiles (...)
CREATE TABLE IF NOT EXISTS plans (...)
CREATE TABLE IF NOT EXISTS tasks (...)
CREATE TABLE IF NOT EXISTS feedback (...)
CREATE TABLE IF NOT EXISTS review_items (...)
CREATE TABLE IF NOT EXISTS agent_events (...)
```

解释：SQLite 适合存确定字段，例如任务日期、完成状态、复习时间。它比 JSON 更适合后续查询和统计。

## 15. 15 编写任务完成与复习安排

目标：用户完成任务后，自动创建 1、3、7、14 天复习项。

文件：`src/memory/sqlite_store.py`

```text
def complete_task(self, task_id, rating, note, actual_minutes):
    UPDATE tasks SET status='completed'
    INSERT INTO feedback(...)

    for interval in (1, 3, 7, 14):
        INSERT INTO review_items(
            topic, review_on, interval_days
        )
```

解释：这就是遗忘曲线复习的核心：完成学习不是终点，系统会自动安排复盘。

## 16. 16 编写 Chroma 向量记忆

目标：学习笔记和错题是非结构化文本，适合存进向量库。

文件：`src/memory/vector_store.py`

```text
class VectorMemory:
    def add(self, topic, text, kind="note"):
        self.collection.add(
            ids=[uuid4()],
            documents=[text],
            metadatas=[{"topic": topic, "kind": kind}],
        )

    def search(self, query, kind=None, limit=5):
        return self.collection.query(query_texts=[query])
```

解释：向量检索让用户可以用自然语言问历史问题，而不是必须记住某个精确标题。

## 17. 17 聚合 MemoryService

目标：把 SQLite 和 Chroma 包装成一个统一记忆服务。

文件：`src/memory/memory_service.py`

```text
class MemoryService:
    def __init__(self, config):
        self.sqlite = SQLiteStore(config.sqlite_path)
        self.vector = VectorMemory(config.chroma_path, config.collection_name)

    def add_note(self, topic, text, kind="note"):
        return self.vector.add(topic, text, kind)
```

解释：上层 Agent 不关心数据存在哪里，只调用 MemoryService。

## 18. 18 编写后台提醒

目标：run_scheduler.py 启动守护进程，定期检查到期复习。

文件：`src/scheduler/review_scheduler.py`

```text
schedule.every(interval).minutes.do(self.check_reviews)
schedule.every().sunday.at("20:00").do(self.run_weekly_review)

def check_reviews(self):
    due = self.memory.due_reviews(date.today())
    if due:
        self.notifier.send("复习提醒！")
```

解释：主动提醒让系统不再被动等待用户输入，而是到时间主动推送复习任务。

## 19. 19 创建 FastAPI 后端

目标：后端负责鉴权、状态快照、学习计划、聊天和 Agent API。

文件：`backend/main.py`

```text
app = FastAPI(title="Learning Path Architect API")

@app.get("/api/state")
def get_state(username=Depends(_current_username)):
    return _state_payload(username)

@app.post("/api/profile")
def create_profile(payload, username=Depends(...)):
    ...
```

解释：后端是前端和 Agent 之间的边界。所有用户操作都先经过 FastAPI。

## 20. 20 解决 main.py 命名冲突

目标：项目根目录和 backend 都有 main.py，所以增加 api_app.py。

文件：`backend/api_app.py`

```text
spec = importlib.util.spec_from_file_location(
    "learning_path_backend_main",
    BACKEND_DIR / "main.py",
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

app = module.app
```

解释：PyCharm 和 Uvicorn 容易导错 main 模块。api_app.py 用文件路径加载后端入口，彻底避开冲突。

## 21. 21 融合 Agent 到 AI 学习教练

目标：前端只保留一个聊天框，后端自动判断是否要调用 Agent。

文件：`backend/main.py`

```text
def chat(payload: ChatRequest, username=Depends(...)):
    data = _user_data(username)

    if _should_route_to_agent(payload.message):
        _sync_agent_profile(data)
        _, agent = _get_agent_stack()
        answer = agent.chat(payload.message)
        return {"answer": answer}

    return chat_with_learning_coach(...)
```

解释：用户不需要知道什么是工具调用。问课程、时间、错题时，系统自动进入 Agent 流程。

## 22. 22 优化计划生成速度

目标：没有 OPENAI_API_KEY 时直接本地生成，不等待外部模型。

文件：`backend/ai_service.py`

```text
fallback = generate_initial_plan(...)

if not _get_api_key(api_key):
    return fallback, "已使用本地规则引擎快速生成学习计划。"

llm = _build_chat_model(model_name, api_key=api_key)
result = llm.invoke(prompt)
```

解释：这解决了首次创建学习画像很慢的问题。模型只是增强能力，不应该阻塞核心流程。

## 23. 23 简历亮点分析

目标：默认快速本地分析；显式开启时用 DeepSeek 做深度分析。

文件：`backend/ai_service.py`

```text
if os.getenv("ENABLE_AI_RESUME_ADVICE", "0") != "1":
    return _fallback_resume_advice(...)

llm = _build_chat_model(model_name)
result = llm.invoke(prompt)
parsed = json.loads(_strip_code_fence(result.content))
```

解释：这样既能保证速度，也能在有 Key 时启用更强分析。

## 24. 24 前端 App 入口

目标：App.vue 只挂载 LearningApp，复杂逻辑不放根组件。

文件：`front/src/App.vue`

```text
<script setup>
import LearningApp from "./components/LearningApp.vue";
</script>

<template>
  <LearningApp />
</template>
```

解释：根组件越薄，项目越容易维护。真正的页面布局放在 components，状态逻辑放在 composables。

## 25. 25 前端状态管理

目标：useLearningApp.js 用 ref、computed、reactive 管理全局状态。

文件：`front/src/composables/useLearningApp.js`

```text
const state = ref(null)
const busy = ref(false)
const input = ref("")
const messages = ref([...])

const todayPlan = computed(() => state.value?.today_plan)
const reviewTasks = computed(() => state.value?.review_tasks || [])
```

解释：这个项目没有引入 Pinia，而是用 Vue Composition API 管理状态，足够轻量。

## 26. 26 统一前端请求函数

目标：request 函数自动带 token、解析响应、处理 401。

文件：`front/src/composables/useLearningApp.js`

```text
async function request(path, options = {}) {
    const headers = {"Content-Type": "application/json"}
    if (authToken.value) {
        headers.Authorization = `Bearer ${authToken.value}`
    }

    const response = await fetch(`${API_BASE}${path}`, {
        headers,
        ...options,
    })
}
```

解释：这样每个业务函数不用重复写 Authorization 和错误处理。

## 27. 27 创建学习画像

目标：前端提交目标、基础和可用时间，后端生成第一周计划。

文件：`front/src/composables/useLearningApp.js`

```text
async function createProfile() {
    const payload = await request("/api/profile", {
        method: "POST",
        body: JSON.stringify({
            goal,
            foundation,
            available_time: availableTime,
        }),
    })
    state.value = payload.data
}
```

解释：这一步完成从表单到后端计划生成，再回到前端渲染的完整闭环。

## 28. 28 AI 学习教练打字机

目标：发送消息后先显示正在思考，再逐字替换内容。

文件：`front/src/composables/useLearningApp.js`

```text
function updateMessageContent(messageId, content) {
    const index = messages.value.findIndex(item => item.id === messageId)
    messages.value[index] = {...messages.value[index], content}
}

await streamAssistantText(assistantMessage.id, payload.data.answer)
```

解释：替换数组项可以确保 Vue 重渲染，比直接改对象字段更稳。

## 29. 29 前端页面布局

目标：LearningApp.vue 负责展示侧边栏、任务区、教练区、简历区和卡点区。

文件：`front/src/components/LearningApp.vue`

```text
<section class="chat-panel">
  <div class="message-list">
    <article v-for="message in app.messages">
      <p>{{ message.content }}</p>
    </article>
  </div>

  <form @submit.prevent="app.sendMessage">
    <input v-model="app.input" />
  </form>
</section>
```

解释：页面只绑定 app 暴露的状态和方法，不直接写复杂业务逻辑。

## 30. 30 简历亮点复制

目标：复制按钮只复制可放入简历/面试的亮点，不复制整份分析报告。

文件：`front/src/composables/useLearningApp.js`

```text
const resumeCopyText = computed(() => {
    if (resumeAdviceResult.value) {
        const bullets = [
            ...advice.interviewable_bullets,
            ...advice.current_strengths,
        ].slice(0, 6)
        return bullets.map(item => `- ${item}`).join("\n")
    }
})
```

解释：用户点击复制时，拿到的是可以继续编辑的简历素材，而不是系统分析说明。

## 31. 31 前端样式

目标：styles.css 定义工作台布局、面板、消息、表单和按钮状态。

文件：`front/src/styles.css`

```text
.app-shell {
  display: grid;
  grid-template-columns: 264px minmax(0, 1fr);
}

.panel {
  border: 1px solid var(--line-soft);
  border-radius: 12px;
  background: var(--bg-surface);
}

.message.assistant { ... }
```

解释：样式目标是工作台，不是营销页。信息密度要适中，按钮和表单要清楚。

## 32. 32 Docker 部署

目标：Dockerfile 安装 Python 依赖，docker-compose 启动 CLI 和 scheduler。

文件：`docker-compose.yml`

```text
services:
  learning-agent:
    build: .
    command: python main.py
    env_file: .env
    volumes:
      - ./data:/app/data

  learning-scheduler:
    build: .
    command: python run_scheduler.py
```

解释：Docker 主要用于一键部署后台 Agent 和定时器。Web 前后端本地开发仍然用 PyCharm 和 Vite 更方便。

## 33. 33 本地启动后端

目标：后端用 api_app:app 启动，避免 main.py 冲突。

文件：`PyCharm / PowerShell`

```text
cd D:/agent项目/backend

venv/Scripts/python.exe -m uvicorn \
  api_app:app \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

解释：如果 8000 被占用，先停掉旧进程。PyCharm 配置里 Module 填 uvicorn，参数填 api_app:app。

## 34. 34 本地启动前端

目标：前端用 Vite 开发服务器，默认请求 127.0.0.1:8000。

文件：`front/package.json`

```text
{
  "scripts": {
    "dev": "vite --host 127.0.0.1 --port 5173",
    "build": "vite build"
  }
}

cd D:/agent项目/front
npm run dev
```

解释：浏览器打开 Vite 地址，前端会通过 VITE_API_BASE 访问后端 API。

## 35. 35 完整联调流程

目标：按用户路径验证：注册、建画像、聊天、搜索课程、保存错题、简历分析。

文件：`验收清单`

```text
1. 注册 / 登录
2. 创建学习画像
3. 查看今日任务
4. AI 学习教练提问
5. 搜索免费课程
6. 保存错题
7. 问历史错误
8. 上传简历并复制亮点
9. 启动 run_scheduler.py 检查提醒
```

解释：这一步不是写代码，而是验证产品闭环。只有用户路径跑通，项目才算真正完成。
