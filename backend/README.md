# Backend

FastAPI 后端，负责学习画像、计划生成、反馈调整、复习提醒和 AI 教练接口。

## 运行

```powershell
cd D:\agent项目\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

## 核心文件

- `main.py`：API 路由。
- `ai_service.py`：LangChain/OpenAI 调用，失败时自动回退。
- `planner.py`：计划生成、动态调整、复习任务生成。
- `memory_manager.py`：`learning_memory.json` 本地记忆读写。
- `schemas.py`：Pydantic 请求/响应模型。
# 数据库说明

登录注册和每个用户的学习进度现在会保存到 `learning_path.db`。
这是 SQLite 数据库文件，Python 标准库自带支持，不需要额外安装数据库服务或驱动。

后端启动后会自动创建两张表：

- `app_meta`：保存 token 签名密钥。
- `users`：保存用户名、密码哈希、用户独立的学习状态。
- `learning_events`：保存每日反馈事件，用于生成完成天数、难度分布和薄弱主题洞察。
- `stuck_points`：保存“困难”反馈沉淀出的卡点库，支持累计困难次数和标记掌握。

如果目录里已经有旧的 `auth_users.json`，第一次启动时会自动导入到数据库，避免丢失已注册账号。

如果要改成 MySQL，不需要改接口层。安装依赖后，把 `.env` 改成：

```env
LEARNING_DB_DRIVER=mysql
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=root
MYSQL_DATABASE=learning_path
```

MySQL 中需要提前创建 `learning_path` 数据库，后端启动后会自动建表。未配置 MySQL 时仍使用 SQLite，保证项目可以直接运行。
