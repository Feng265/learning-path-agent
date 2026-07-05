# 教学视频脚本

成片路径：`docs/learning_agent_tutorial.mp4`

生成命令：

```powershell
python scripts/generate_teaching_video.py
```

## 分镜

1. 项目总览：从被动学习规划脚本升级为真正 Agent。
2. LangGraph 状态图：`planner -> executor -> reflector`。
3. 工具调用：Tavily/DuckDuckGo 搜索真实课程链接，ICS/CalDAV 读取日历。
4. 长期记忆：SQLite 存结构化进度，Chroma 存笔记和错题。
5. 主动提醒：`schedule` 定时检查遗忘曲线复习任务。
6. 运行方式：CLI、后台守护和 Docker Compose。
