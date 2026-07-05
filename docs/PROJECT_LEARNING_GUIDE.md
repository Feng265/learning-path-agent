了；；# Learning Path Architect 项目学习文档

这份文档用于帮助你从工程角度理解 Learning Path Architect：它不是只演示一个页面，而是包含前端交互、后端 API、AI 能力接入、本地记忆和学习策略的完整小型 Agent 项目。

## 1. 项目目标

项目要解决的问题是：用户通常知道自己想学什么，但不知道如何拆成每天可执行的学习路径，也很难根据反馈动态调整。

Learning Path Architect 的核心设计是：

- 先采集学习目标、当前基础和可用时间。
- 生成一周学习计划。
- 每天记录反馈：容易、适中、困难。
- 根据反馈调整后续计划。
- 把当天知识点安排到 1 天、3 天、7 天后复习。
- 有 API Key 时使用 LangChain/OpenAI 增强计划和对话，没有 Key 时使用本地规则引擎。

## 2. 总体架构

```text
浏览器 Vue 3 前端
        |
        | HTTP JSON
        v
FastAPI 后端
        |
        | 调用
        v
AI Service  ------- LangChain/OpenAI
        |
        | 失败回退
        v
Planner 规则引擎
        |
        v
MemoryManager 写入 learning_memory.json
```

这个架构的关键点是：AI 不是唯一核心，AI 是增强层。真正保证产品可运行的是 `planner.py` 和 `memory_manager.py`。

## 3. 前端如何工作

前端入口是：

```text
front/src/main.js
front/src/App.vue
```

`main.js` 只做一件事：创建 Vue 应用并挂载到页面。

`App.vue` 负责主要交互：

- `state`：保存后端返回的完整学习状态。
- `apiKey`：保存当前浏览器会话里输入的 API Key，不写入本地 JSON。
- `profileForm`：首次创建学习画像时填写的表单。
- `messages`：AI 教练对话消息。
- `busy`：按钮加载状态。
- `error`：错误提示。

前端请求都通过统一的 `request()` 函数发送：

```js
async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.detail || payload?.message || "请求失败");
  }
  return payload;
}
```

这样做的好处是：错误处理集中，业务函数只关心接口路径和请求数据。

## 4. 后端 API 如何设计

后端入口是：

```text
backend/main.py
```

主要接口：

```text
GET  /api/state              获取当前学习状态
POST /api/profile            创建学习画像并生成计划
POST /api/feedback           提交今日反馈并调整计划
POST /api/week/new           生成下一周计划
POST /api/reviews/complete   标记到期复习完成
POST /api/chat               AI 学习教练对话
```

后端每次修改数据后都会返回完整 state：

```python
return _state_payload("已记录反馈", source="adaptive_planner")
```

这种设计让前端更简单。前端不需要自己拼接“哪个字段变了”，只要把返回的 `data` 赋给 `state`。

## 5. LangChain 接入方式

AI 能力在：

```text
backend/ai_service.py
```

关键函数：

```python
generate_plan_with_ai_or_fallback()
chat_with_learning_coach()
```

它们的共同策略是：

1. 先读取 API Key。
2. 有 Key 时尝试调用 LangChain 的 `ChatOpenAI`。
3. 对计划结果做 JSON 解析和结构校验。
4. 失败时回退到本地规则引擎。

这是一种实战中更稳的做法。因为 LLM 输出、网络、依赖版本、API Key 都可能出问题，Agent 项目不能把所有可靠性都押在一次模型调用上。

## 6. 本地规则引擎如何生成计划

规则引擎在：

```text
backend/planner.py
```

核心流程：

1. `detect_domain()` 从目标文本里识别学习领域，例如 Python、数据分析、Streamlit、SQL。
2. `generate_initial_plan()` 使用一周模板生成 7 天学习计划。
3. `choose_resources()` 按领域推荐免费资源。
4. `update_plan_with_feedback()` 根据反馈调整后续计划。
5. `build_review_tasks()` 生成复习测验文案。

动态调整逻辑：

- 连续两次“困难”：下一天变成补强日，加入更小粒度练习。
- “容易”：下一天加入拓展挑战。
- “适中”：保持节奏。

## 7. 记忆机制如何实现

记忆模块在：

```text
backend/memory_manager.py
```

它用 `learning_memory.json` 保存：

```json
{
  "profile": {},
  "plan": {},
  "week_number": 1,
  "current_day_index": 0,
  "completed_topics": [],
  "feedback_history": [],
  "review_schedule": []
}
```

完成一天学习后，后端会调用：

```python
memory.add_review_items(updated, current_day.get("topics", []), learned_on=today)
```

这会为每个 topic 生成 1 天、3 天、7 天后的复习项。

## 8. 一次完整用户流程

1. 用户打开网页。
2. 前端请求 `/api/state`。
3. 如果没有学习画像，显示 onboarding 表单。
4. 用户填写目标、基础、时间，可选输入 API Key。
5. 前端调用 `/api/profile`。
6. 后端生成计划并写入 `learning_memory.json`。
7. 前端显示今日任务、复习任务、周计划。
8. 用户完成学习后点击“容易/适中/困难”。
9. 前端调用 `/api/feedback`。
10. 后端记录反馈、安排复习、调整后续计划。
11. 前端替换 state，页面自动更新。

## 9. 适合继续扩展的方向

### 用户系统

当前版本只有一个本地 JSON。可以扩展为多用户：

- SQLite 保存用户和计划。
- 每个用户有自己的 memory。
- API 增加登录鉴权。

### 更强的资源推荐

当前资源库是静态规则。可以扩展为：

- 接入搜索 API。
- 对资源做评分。
- 记录用户偏好，例如视频、文档、项目实战。

### 更细的掌握度模型

当前反馈只有三档。可以扩展为：

- 0-5 分掌握度。
- 每个知识点单独记录熟练度。
- 根据熟练度安排更精确的复习。

### 部署

可以拆成：

- 前端部署到 Vercel、Netlify 或静态服务器。
- 后端部署到 Render、Railway、Fly.io 或云服务器。
- JSON 记忆替换为数据库。

## 10. 建议学习顺序

如果你想通过这个项目学习全栈和 AI Agent，建议按这个顺序读代码：

1. `backend/planner.py`：先理解不依赖 AI 的核心学习策略。
2. `backend/memory_manager.py`：理解本地记忆和复习时间。
3. `backend/main.py`：理解 API 如何把功能暴露给前端。
4. `front/src/App.vue`：理解页面如何调用 API 和更新状态。
5. `backend/ai_service.py`：最后看 LangChain 如何作为增强层接入。

这个顺序能避免一开始就陷入前端样式或 LangChain 细节，先抓住项目真正的业务闭环。
