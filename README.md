# Learning Path Agent

这是一个命令行版“学习路径规划师”Agent。它使用 LangGraph 构建 `planner -> executor -> reflector` 状态图，支持真实网页搜索、本地日历读取、SQLite 结构化记忆、Chroma 向量记忆和后台主动复习提醒。

原来的 `backend/` 和 `front/` 没有删除；本次升级新增独立 Agent 代码在 `src/`，命令行入口是根目录的 `main.py`，后台提醒入口是 `run_scheduler.py`。
现有 Web 端也已接入新 Agent：Agent 能力已经融合进“AI 学习教练”，可以直接触发真实资源搜索、日历空闲时间推荐、历史错题召回、周复盘和向量记忆写入。

## 文件树

```text
.
├── config.yaml
├── main.py
├── run_scheduler.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── src/
│   ├── config.py
│   ├── agents/
│   │   ├── graph.py
│   │   ├── learning_agent.py
│   │   └── prompts.py
│   ├── tools/
│   │   ├── search_tool.py
│   │   └── calendar_tool.py
│   ├── memory/
│   │   ├── sqlite_store.py
│   │   ├── vector_store.py
│   │   └── memory_service.py
│   └── scheduler/
│       ├── notifications.py
│       └── review_scheduler.py
├── backend/
│   ├── main.py              # 新增 /api/agent/* 接口
│   └── schemas.py           # 新增 Agent 请求模型
├── front/
│   └── src/
│       ├── components/LearningApp.vue
│       └── composables/useLearningApp.js
├── scripts/
│   ├── generate_teaching_video.py
│   ├── generate_fullstack_teaching_video.py
│   └── generate_zero_to_one_project_video.py
└── docs/
    ├── TEACHING_VIDEO_SCRIPT.md
    ├── PROJECT_LEARNING_GUIDE.md
    ├── ZERO_TO_ONE_PROJECT_TUTORIAL.md
    ├── learning_agent_tutorial.mp4
    ├── frontend_backend_setup_tutorial.mp4
    ├── frontend_backend_setup_tutorial.srt
    ├── zero_to_one_project_tutorial.mp4
    └── zero_to_one_project_tutorial.srt
```

## 快速启动

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

后台提醒：

```powershell
python run_scheduler.py
```

Docker：

```powershell
docker compose up --build
```

## Web 前端

启动后端：

```powershell
cd backend
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m uvicorn api_app:app --reload --host 127.0.0.1 --port 8000
```

如果你在 PyCharm 里启动后端，建议这样配置：

```text
Module name: uvicorn
Parameters: api_app:app --reload --host 127.0.0.1 --port 8000
Working directory: D:\agent项目\backend
Python interpreter: D:\agent项目\backend\venv\Scripts\python.exe
```

启动前端：

```powershell
cd front
npm install
npm run dev
```

新增接口：

```text
POST /api/agent/chat
POST /api/agent/weekly-review
POST /api/agent/note
POST /api/agent/error
```

## API Key 配置

`config.yaml` 统一读取环境变量，不建议把密钥写死在代码里。

Tavily 搜索：

1. 打开 [Tavily](https://tavily.com/) 注册账号。
2. 在 Dashboard 创建 API Key。
3. Windows PowerShell 设置：

```powershell
$env:TAVILY_API_KEY="你的 Tavily API Key"
```

OpenAI 或兼容模型：

1. 打开 [OpenAI Platform](https://platform.openai.com/api-keys) 创建 API Key，或使用 DeepSeek 等兼容 OpenAI API 的服务商。
2. 设置环境变量：

```powershell
$env:OPENAI_API_KEY="你的 API Key"
$env:OPENAI_BASE_URL="https://api.deepseek.com"  # 使用官方 OpenAI 时可以留空
$env:OPENAI_MODEL="deepseek-v4-flash"
$env:ENABLE_AI_RESUME_ADVICE="1"
```

如果没有 `OPENAI_API_KEY`，Agent 仍可使用本地规则规划、搜索、日历、SQLite 和 Chroma。

## 日历配置

默认读取 `data/calendar.ics`。把你的日历导出为 ICS 文件后放到该路径即可。

也可以在环境变量里配置 CalDAV：

```powershell
$env:CALDAV_URL="https://example.com/caldav"
$env:CALDAV_USERNAME="你的用户名"
$env:CALDAV_PASSWORD="你的密码"
```

当你说“明天帮我找一个学习时间段”时，Agent 会读取日历并返回空闲窗口。

## 常用命令

```text
/profile   创建学习画像并生成计划
/today     查看今天任务
/done      完成今天任务并安排遗忘曲线复习
/note      保存学习笔记到 Chroma
/error     保存错题/卡点到 Chroma
/reviews   查看到期复习
/weekly    立即执行周复盘
```

自然语言示例：

```text
找个免费的 Python 数据分析课程
我以前在 SQL join 这里犯过什么错
明天帮我找一个学习时间段
```

## 教学视频

已提供本地生成脚本：

```powershell
python scripts/generate_teaching_video.py
```

生成文件：

```text
docs/learning_agent_tutorial.mp4
```

这是供个人学习的模块讲解视频，内容覆盖架构、状态图、工具调用、长期记忆和主动提醒。

前后端搭建教学视频：

```powershell
python scripts/generate_fullstack_teaching_video.py
```

生成文件：

```text
docs/frontend_backend_setup_tutorial.mp4
docs/frontend_backend_setup_tutorial.srt
```

这个视频用中文逐步讲解后端 FastAPI、LangGraph Agent、配置管理、Vue 前端、统一请求层、AI 学习教练融合 Agent、打字机效果和联调启动流程。字幕已烧录在视频底部，同时提供独立 `.srt` 字幕文件。

完整项目从 0 到 1 代码讲解视频：

```powershell
python scripts/generate_zero_to_one_project_video.py
```

生成文件：

```text
docs/zero_to_one_project_tutorial.mp4
docs/zero_to_one_project_tutorial.srt
docs/ZERO_TO_ONE_PROJECT_TUTORIAL.md
```

这份教程按“需求拆解 -> 目录结构 -> 配置读取 -> CLI 入口 -> LangGraph 状态图 -> 工具调用 -> SQLite/Chroma 记忆 -> 后台提醒 -> FastAPI 接口 -> Vue 前端 -> 联调验证”的顺序讲解，每一步都配了代码片段和中文解释，适合你自己从零复盘整个项目。
