"""Database-backed account, learning-state, and analytics storage.

默认使用 SQLite，配置 `LEARNING_DB_DRIVER=mysql` 后会通过 PyMySQL 连接 MySQL。
接口层仍然使用同一个 DatabaseAuthManager，避免业务代码关心底层数据库差异。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import random
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

try:
    import pymysql
    from pymysql.cursors import DictCursor
except ImportError:  # pragma: no cover - 仅在未安装 PyMySQL 时触发
    pymysql = None
    DictCursor = None

load_dotenv()


class DatabaseAuthManager:
    """Stores accounts, learning state, and learning events in a database."""

    def __init__(self, db_path: str | Path = "learning_path.db", legacy_json_path: str | Path = "auth_users.json") -> None:
        self.driver = os.getenv("LEARNING_DB_DRIVER", "sqlite").strip().lower()
        self.db_path = Path(db_path)
        self.legacy_json_path = Path(legacy_json_path)
        self.placeholder = "%s" if self.driver == "mysql" else "?"
        if self.driver not in {"sqlite", "mysql"}:
            raise ValueError("LEARNING_DB_DRIVER 只能是 sqlite 或 mysql。")
        if self.driver == "mysql" and pymysql is None:
            raise RuntimeError("当前配置为 MySQL，但未安装 PyMySQL。请先执行 pip install pymysql。")
        self._init_db()
        self._migrate_legacy_json_if_needed()

    def _connect(self) -> Any:
        if self.driver == "mysql":
            return pymysql.connect(
                host=os.getenv("MYSQL_HOST", "127.0.0.1"),
                port=int(os.getenv("MYSQL_PORT", "3306")),
                user=os.getenv("MYSQL_USER", "root"),
                password=os.getenv("MYSQL_PASSWORD", "root"),
                database=os.getenv("MYSQL_DATABASE", "learning_path"),
                charset="utf8mb4",
                cursorclass=DictCursor,
                autocommit=False,
            )

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        with self._connection() as connection:
            cursor = connection.cursor()
            try:
                yield cursor
            finally:
                cursor.close()

    def _execute(self, cursor: Any, sql: str, params: tuple[Any, ...] = ()) -> Any:
        return cursor.execute(sql, params)

    def _fetchone(self, cursor: Any) -> dict[str, Any] | sqlite3.Row | None:
        return cursor.fetchone()

    def _fetchall(self, cursor: Any) -> list[dict[str, Any] | sqlite3.Row]:
        return list(cursor.fetchall())

    def _table_sql(self) -> tuple[str, str, str, str]:
        if self.driver == "mysql":
            return (
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    `key` VARCHAR(191) PRIMARY KEY,
                    value TEXT NOT NULL
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS users (
                    username VARCHAR(191) PRIMARY KEY,
                    salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    learning_data LONGTEXT NOT NULL,
                    created_at BIGINT NOT NULL
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS learning_events (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(191) NOT NULL,
                    event_type VARCHAR(64) NOT NULL,
                    event_date DATE NOT NULL,
                    week_number INT NOT NULL,
                    day_number INT,
                    feedback VARCHAR(32),
                    title VARCHAR(255),
                    topics_json TEXT NOT NULL,
                    created_at BIGINT NOT NULL,
                    INDEX idx_learning_events_user_date (username, event_date),
                    CONSTRAINT fk_learning_events_user
                        FOREIGN KEY (username) REFERENCES users(username)
                        ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS stuck_points (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(191) NOT NULL,
                    topic VARCHAR(255) NOT NULL,
                    source_title VARCHAR(255),
                    first_seen_date DATE NOT NULL,
                    last_seen_date DATE NOT NULL,
                    hard_count INT NOT NULL,
                    status VARCHAR(32) NOT NULL,
                    note TEXT NOT NULL,
                    created_at BIGINT NOT NULL,
                    updated_at BIGINT NOT NULL,
                    INDEX idx_stuck_points_user_status (username, status),
                    CONSTRAINT fk_stuck_points_user
                        FOREIGN KEY (username) REFERENCES users(username)
                        ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """,
            )

        return (
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                `key` TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                learning_data TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS learning_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_date TEXT NOT NULL,
                week_number INTEGER NOT NULL,
                day_number INTEGER,
                feedback TEXT,
                title TEXT,
                topics_json TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS stuck_points (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                topic TEXT NOT NULL,
                source_title TEXT,
                first_seen_date TEXT NOT NULL,
                last_seen_date TEXT NOT NULL,
                hard_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
            )
            """,
        )

    def _init_db(self) -> None:
        app_meta_sql, users_sql, events_sql, stuck_points_sql = self._table_sql()
        with self._cursor() as cursor:
            self._execute(cursor, app_meta_sql)
            self._execute(cursor, users_sql)
            self._execute(cursor, events_sql)
            self._execute(cursor, stuck_points_sql)
            if self.driver == "sqlite":
                self._execute(
                    cursor,
                    "CREATE INDEX IF NOT EXISTS idx_learning_events_user_date ON learning_events (username, event_date)",
                )
                self._execute(
                    cursor,
                    "CREATE INDEX IF NOT EXISTS idx_stuck_points_user_status ON stuck_points (username, status)",
                )
            self._execute(cursor, f"SELECT value FROM app_meta WHERE `key` = {self.placeholder}", ("token_secret",))
            secret = self._fetchone(cursor)
            if not secret:
                self._execute(
                    cursor,
                    f"INSERT INTO app_meta (`key`, value) VALUES ('token_secret', {self.placeholder})",
                    (secrets.token_hex(32),),
                )

    def _migrate_legacy_json_if_needed(self) -> None:
        if not self.legacy_json_path.exists():
            return

        with self._cursor() as cursor:
            self._execute(cursor, "SELECT COUNT(*) AS count FROM users")
            user_count = self._fetchone(cursor)["count"]
            if user_count:
                return

            with self.legacy_json_path.open("r", encoding="utf-8") as file:
                legacy_store = json.load(file)

            for username, user in legacy_store.get("users", {}).items():
                self._execute(
                    cursor,
                    f"""
                    INSERT INTO users (username, salt, password_hash, learning_data, created_at)
                    VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
                    """,
                    (
                        username,
                        user["salt"],
                        user["password_hash"],
                        json.dumps(user.get("learning_data", {}), ensure_ascii=False),
                        user.get("created_at", int(time.time())),
                    ),
                )

            if legacy_store.get("secret"):
                self._execute(
                    cursor,
                    f"UPDATE app_meta SET value = {self.placeholder} WHERE `key` = 'token_secret'",
                    (legacy_store["secret"],),
                )

    def _normalize_username(self, username: str) -> str:
        return username.strip().lower()

    def _get_secret(self) -> str:
        with self._cursor() as cursor:
            self._execute(cursor, f"SELECT value FROM app_meta WHERE `key` = {self.placeholder}", ("token_secret",))
            row = self._fetchone(cursor)
        return row["value"]

    def _hash_password(self, password: str, salt: str | None = None) -> tuple[str, str]:
        salt_value = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_value), 200_000)
        return salt_value, digest.hex()

    def _create_token(self, username: str, secret: str) -> str:
        payload = {
            "username": username,
            "exp": int(time.time()) + 7 * 24 * 60 * 60,
        }
        payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        payload_part = base64.urlsafe_b64encode(payload_json).decode("ascii").rstrip("=")
        signature = hmac.new(secret.encode("utf-8"), payload_part.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{payload_part}.{signature}"

    def register(self, username: str, password: str, default_data: dict[str, Any]) -> tuple[str, str]:
        normalized = self._normalize_username(username)
        salt, password_hash = self._hash_password(password)

        try:
            with self._cursor() as cursor:
                self._execute(
                    cursor,
                    f"""
                    INSERT INTO users (username, salt, password_hash, learning_data, created_at)
                    VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
                    """,
                    (
                        normalized,
                        salt,
                        password_hash,
                        json.dumps(default_data, ensure_ascii=False),
                        int(time.time()),
                    ),
                )
        except Exception as exc:
            if self._is_duplicate_error(exc):
                raise ValueError("用户名已存在。") from exc
            raise

        return normalized, self._create_token(normalized, self._get_secret())

    def _is_duplicate_error(self, exc: Exception) -> bool:
        if isinstance(exc, sqlite3.IntegrityError):
            return True
        if self.driver == "mysql" and pymysql and isinstance(exc, pymysql.err.IntegrityError):
            return True
        return False

    def authenticate(self, username: str, password: str) -> tuple[str, str]:
        normalized = self._normalize_username(username)
        with self._cursor() as cursor:
            self._execute(cursor, f"SELECT * FROM users WHERE username = {self.placeholder}", (normalized,))
            user = self._fetchone(cursor)

        if not user:
            raise ValueError("用户名或密码错误。")

        _, password_hash = self._hash_password(password, user["salt"])
        if not hmac.compare_digest(password_hash, user["password_hash"]):
            raise ValueError("用户名或密码错误。")

        return normalized, self._create_token(normalized, self._get_secret())

    def verify_token(self, token: str) -> str | None:
        try:
            payload_part, signature = token.split(".", 1)
        except ValueError:
            return None

        secret = self._get_secret()
        expected = hmac.new(secret.encode("utf-8"), payload_part.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None

        padded = payload_part + "=" * (-len(payload_part) % 4)
        try:
            payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            return None

        username = payload.get("username")
        if not username or payload.get("exp", 0) < int(time.time()):
            return None

        with self._cursor() as cursor:
            self._execute(cursor, f"SELECT username FROM users WHERE username = {self.placeholder}", (username,))
            user = self._fetchone(cursor)
        return username if user else None

    def get_learning_data(self, username: str, default_data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cursor:
            self._execute(cursor, f"SELECT learning_data FROM users WHERE username = {self.placeholder}", (username,))
            user = self._fetchone(cursor)
        if not user:
            return default_data

        data = json.loads(user["learning_data"])
        for key, value in default_data.items():
            data.setdefault(key, value)
        return data

    def save_learning_data(self, username: str, data: dict[str, Any]) -> None:
        with self._cursor() as cursor:
            self._execute(
                cursor,
                f"UPDATE users SET learning_data = {self.placeholder} WHERE username = {self.placeholder}",
                (json.dumps(data, ensure_ascii=False), username),
            )
            rowcount = cursor.rowcount
        if rowcount == 0:
            raise ValueError("用户不存在。")

    def record_learning_event(self, username: str, event: dict[str, Any]) -> None:
        """Persist a completed-day event for analytics."""

        with self._cursor() as cursor:
            self._execute(
                cursor,
                f"""
                INSERT INTO learning_events (
                    username, event_type, event_date, week_number, day_number,
                    feedback, title, topics_json, created_at
                )
                VALUES (
                    {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder},
                    {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}
                )
                """,
                (
                    username,
                    event.get("event_type", "daily_feedback"),
                    event.get("date"),
                    int(event.get("week", 1)),
                    event.get("day"),
                    event.get("feedback"),
                    event.get("title"),
                    json.dumps(event.get("topics", []), ensure_ascii=False),
                    int(time.time()),
                ),
            )

    def record_stuck_points(self, username: str, event: dict[str, Any]) -> None:
        """把“困难”反馈沉淀成卡点库。

        学习事件记录的是“发生了什么”；卡点库记录的是“哪些知识点反复卡住”。
        这里按 topic 聚合：同一个未解决 topic 再次困难时只增加次数，而不是重复建很多卡片。
        """

        if event.get("feedback") != "困难":
            return

        now = int(time.time())
        event_date = event.get("date")
        source_title = event.get("title")
        topics = [topic for topic in event.get("topics", []) if topic]
        with self._cursor() as cursor:
            for topic in topics:
                self._execute(
                    cursor,
                    f"""
                    SELECT id, hard_count
                    FROM stuck_points
                    WHERE username = {self.placeholder}
                        AND topic = {self.placeholder}
                        AND status = 'open'
                    """,
                    (username, topic),
                )
                existing = self._fetchone(cursor)
                if existing:
                    # 已存在未解决卡点时，只更新次数和最近出现时间，前端就能看到它越来越重要。
                    self._execute(
                        cursor,
                        f"""
                        UPDATE stuck_points
                        SET hard_count = {self.placeholder},
                            last_seen_date = {self.placeholder},
                            source_title = {self.placeholder},
                            updated_at = {self.placeholder}
                        WHERE id = {self.placeholder} AND username = {self.placeholder}
                        """,
                        (existing["hard_count"] + 1, event_date, source_title, now, existing["id"], username),
                    )
                    continue

                # 首次出现的困难 topic 会成为一张新的卡点卡片，后续可被标记为“已掌握”。
                self._execute(
                    cursor,
                    f"""
                    INSERT INTO stuck_points (
                        username, topic, source_title, first_seen_date, last_seen_date,
                        hard_count, status, note, created_at, updated_at
                    )
                    VALUES (
                        {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder},
                        {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}
                    )
                    """,
                    (
                        username,
                        topic,
                        source_title,
                        event_date,
                        event_date,
                        1,
                        "open",
                        "由困难反馈自动加入卡点库。",
                        now,
                        now,
                    ),
                )

    def get_stuck_points(self, username: str, limit: int = 8) -> list[dict[str, Any]]:
        """读取卡点库，未解决卡点优先展示。

        这个查询只返回少量卡片，避免 state 过大；完整历史可以后续再做分页接口。
        """

        with self._cursor() as cursor:
            self._execute(
                cursor,
                f"""
                SELECT id, topic, source_title, first_seen_date, last_seen_date,
                    hard_count, status, note
                FROM stuck_points
                WHERE username = {self.placeholder}
                ORDER BY
                    CASE WHEN status = 'open' THEN 0 ELSE 1 END,
                    hard_count DESC,
                    updated_at DESC
                LIMIT {self.placeholder}
                """,
                (username, limit),
            )
            rows = self._fetchall(cursor)

        return [self._normalize_stuck_point_row(row) for row in rows]

    def resolve_stuck_point(self, username: str, point_id: int) -> bool:
        """把一个卡点标记为已掌握。

        SQL 同时带 username 和 id，确保用户只能修改自己的卡点。
        """

        with self._cursor() as cursor:
            self._execute(
                cursor,
                f"""
                UPDATE stuck_points
                SET status = 'resolved', updated_at = {self.placeholder}
                WHERE id = {self.placeholder} AND username = {self.placeholder}
                """,
                (int(time.time()), point_id, username),
            )
            return cursor.rowcount > 0

    def get_learning_insights(self, username: str) -> dict[str, Any]:
        """Return compact analytics used by the frontend insights panel."""

        with self._cursor() as cursor:
            self._execute(
                cursor,
                f"""
                SELECT event_date, week_number, day_number, feedback, title, topics_json
                FROM learning_events
                WHERE username = {self.placeholder}
                ORDER BY event_date DESC, id DESC
                LIMIT 90
                """,
                (username,),
            )
            rows = self._fetchall(cursor)

        events = [self._normalize_event_row(row) for row in rows]
        feedback_counts = {"容易": 0, "适中": 0, "困难": 0}
        topic_difficulty: dict[str, int] = {}
        active_days: set[str] = set()

        for event in events:
            feedback = event.get("feedback")
            if feedback in feedback_counts:
                feedback_counts[feedback] += 1
            active_days.add(str(event.get("date")))
            if feedback == "困难":
                for topic in event.get("topics", []):
                    topic_difficulty[topic] = topic_difficulty.get(topic, 0) + 1

        weak_topics = sorted(topic_difficulty.items(), key=lambda item: (-item[1], item[0]))[:3]
        latest = events[0] if events else None
        return {
            "total_completed_days": len(events),
            "active_days": len(active_days),
            "feedback_counts": feedback_counts,
            "weak_topics": [{"topic": topic, "hard_count": count} for topic, count in weak_topics],
            "latest_event": latest,
            "suggestion": self._build_suggestion(feedback_counts, weak_topics, latest),
        }

    def build_skill_gap_report(
        self,
        learning_data: dict[str, Any],
        insights: dict[str, Any],
        stuck_points: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Build a career-oriented skill radar from the user's learning signals.

        The goal is not to claim a precise hiring score. Instead, this method turns
        the project's existing signals into an actionable "what should I strengthen
        next" report that feels closer to today's job market expectations.
        """

        profile = learning_data.get("profile", {})
        goal = str(profile.get("goal", ""))
        foundation = str(profile.get("foundation", ""))
        available_time = str(profile.get("available_time", ""))
        profile_text = " ".join([goal, foundation, available_time]).lower()
        topic_text = " ".join(self._collect_learning_topics(learning_data)).lower()

        completed_topics = self._collect_learning_topics(learning_data)
        total_completed_days = int(insights.get("total_completed_days", 0) or 0)
        active_days = int(insights.get("active_days", 0) or 0)
        feedback_counts = insights.get("feedback_counts", {}) or {}
        easy_count = int(feedback_counts.get("容易", 0) or 0)
        hard_count = int(feedback_counts.get("困难", 0) or 0)
        weak_topics = insights.get("weak_topics", []) or []
        open_stuck_points = [item for item in stuck_points if item.get("status") != "resolved"]
        week_number = int(learning_data.get("week_number", 1) or 1)

        track = self._infer_career_track(profile_text)
        has_ai_signal = self._text_contains_any(
            profile_text,
            ("ai", "agent", "llm", "openai", "prompt", "自动化", "智能", "工作流"),
        )
        has_data_signal = self._text_contains_any(
            profile_text,
            ("data", "pandas", "sql", "streamlit", "dashboard", "分析", "报表", "数据"),
        )
        has_product_signal = self._text_contains_any(
            profile_text,
            ("project", "product", "demo", "dashboard", "作品", "项目", "交付", "业务"),
        )
        topic_has_modern_tooling = self._text_contains_any(
            topic_text,
            ("api", "streamlit", "sql", "自动化", "debug", "调试", "组件"),
        )

        dimensions = [
            self._skill_dimension(
                key="fundamentals",
                label="核心基础",
                score=26 + min(28, len(completed_topics) * 4) + min(18, total_completed_days * 3) + min(10, easy_count * 2) - min(20, hard_count * 4),
                reason=(
                    f"已进入学习闭环的主题有 {len(completed_topics)} 个；"
                    + ("近期困难反馈偏多，建议先补基础。" if hard_count > easy_count else "基础在稳定累积。")
                ),
            ),
            self._skill_dimension(
                key="delivery",
                label="项目交付",
                score=20 + min(35, total_completed_days * 7) + min(18, week_number * 4) + min(12, len(completed_topics) * 2) - min(16, len(open_stuck_points) * 4),
                reason=(
                    f"已完成 {total_completed_days} 天任务；"
                    + ("还需要更多可展示作品。" if total_completed_days < 4 else "可以开始整理成作品集条目。")
                ),
            ),
            self._skill_dimension(
                key="problem_solving",
                label="问题修复",
                score=30 + min(20, active_days * 3) + min(12, easy_count * 2) - min(24, len(open_stuck_points) * 6) - min(12, len(weak_topics) * 4),
                reason=(
                    f"未解决卡点 {len(open_stuck_points)} 个；"
                    + ("建议用最小案例逐个拆解。" if open_stuck_points else "当前问题闭环较顺。")
                ),
            ),
            self._skill_dimension(
                key="market_application",
                label="场景落地",
                score=32 + (14 if has_data_signal else 6) + (10 if has_product_signal else 0) + (10 if total_completed_days >= 4 else 0) - min(10, hard_count * 2),
                reason=(
                    f"当前目标更偏向“{track['name']}”；"
                    + ("和真实业务场景的贴合度较高。" if has_product_signal or has_data_signal else "建议补业务题和真实场景题。")
                ),
            ),
            self._skill_dimension(
                key="ai_automation",
                label="AI与自动化",
                score=18 + (22 if has_ai_signal else 6) + (12 if topic_has_modern_tooling else 0) + min(10, total_completed_days * 2),
                reason=(
                    "目标里已出现 AI / 自动化 信号。"
                    if has_ai_signal
                    else "建议补 AI 协作、API 调用或自动化工作流能力。"
                ),
            ),
        ]

        readiness_score = round(sum(item["score"] for item in dimensions) / len(dimensions)) if dimensions else 0
        return {
            "track": track,
            "readiness_score": readiness_score,
            "market_signals": self._build_market_signals(track["name"], has_ai_signal, has_data_signal, has_product_signal),
            "dimensions": dimensions,
            "recommended_focus": self._build_skill_focus(dimensions, weak_topics, open_stuck_points),
        }

    def build_mock_interview_pack(
        self,
        learning_data: dict[str, Any],
        insights: dict[str, Any],
        stuck_points: list[dict[str, Any]],
        skill_radar: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate tailored mock interview questions from the current learning state.

        This keeps the project aligned with real-world hiring needs: learners do not
        only need a plan, they also need to explain their work, defend tradeoffs,
        and describe how they solved concrete problems.
        """

        topics = self._collect_learning_topics(learning_data)
        completed_topics = topics
        total_completed_days = int(insights.get("total_completed_days", 0) or 0)
        active_days = int(insights.get("active_days", 0) or 0)
        weak_topics = insights.get("weak_topics", []) or []
        open_stuck_points = [item for item in stuck_points if item.get("status") != "resolved"]
        track = skill_radar.get("track", {}) or {}
        focus_items = skill_radar.get("recommended_focus", []) or []
        track_name = str(track.get("name", "通用数字化交付"))

        strongest_topics = topics[:3] if topics else ["基础概念", "最小可运行示例", "项目交付"]
        first_weak_topic = weak_topics[0]["topic"] if weak_topics else (open_stuck_points[0]["topic"] if open_stuck_points else strongest_topics[0])
        first_focus = focus_items[0] if focus_items else "把学习内容做成可展示作品"

        question_pool = [
            self._build_interview_question(
                question=f"如果让你做一个面向“{track_name}”的小项目，你会怎么拆解需求并落地？",
                why_asked="面试官想判断你是否具备从目标到交付的完整思路，而不只是会跟着教程操作。",
                talking_points=[
                    "先定义用户场景、输入输出和验收标准。",
                    f"优先选你已经接触过的主题，比如：{', '.join(strongest_topics[:2])}。",
                    "说明你会如何做最小可用版本、如何验证结果，以及后续如何迭代。",
                ],
                practice_task="尝试把当前学习目标写成一个 3 步交付方案：需求、实现、验证。",
            ),
            self._build_interview_question(
                question=f"你最近在哪个知识点上最容易卡住？如果再遇到一次，你会如何排查并修复？",
                why_asked="真实工作里，定位问题和修复问题的能力通常比一次写对更重要。",
                talking_points=[
                    f"可以直接举例：{first_weak_topic}。",
                    "说明你会先复现问题，再缩小范围，最后用最小案例验证修复是否生效。",
                    "补一句你如何把这次问题沉淀成笔记、脚本或复盘，体现成长闭环。",
                ],
                practice_task=f"围绕“{first_weak_topic}”写一段 60 秒口头回答，重点讲排查过程而不是只讲结果。",
            ),
            self._build_interview_question(
                question="如果你把这段学习经历写进简历，最值得展示的能力点是什么？",
                why_asked="面试官在意你是否知道自己的竞争力，并能把学习过程转成岗位价值。",
                talking_points=[
                    "优先讲一个具体项目或一段完整交付经历，而不是泛泛讲学了什么。",
                    f"可以把重点放在：{first_focus}。",
                    "结尾补充你下一步准备继续增强的能力，体现清晰的成长路线。",
                ],
                practice_task="把当前学习成果压缩成 3 句话：做了什么、解决了什么问题、结果是什么。",
            ),
            self._build_interview_question(
                question=f"如果让你把“{track_name}”方向的能力做成一页作品展示，你会怎么安排结构？",
                why_asked="面试官想确认你是否知道如何把学习结果转成可展示、可评估的作品。",
                talking_points=[
                    "先说目标用户、核心场景和你要解决的问题。",
                    f"中间展示 1 到 2 个最强证据，例如：{', '.join(strongest_topics[:2])}。",
                    "最后补结果验证和后续迭代，避免作品停留在截图层面。",
                ],
                practice_task="把你现在的项目拆成“场景、方案、结果”三段标题。",
            ),
            self._build_interview_question(
                question="如果面试官质疑你的项目还不够复杂，你会怎么回应？",
                why_asked="很多候选人会被追问项目深度，面试官想看你如何解释边界、取舍和成长路线。",
                talking_points=[
                    "先承认当前版本的边界，不要硬撑复杂度。",
                    "说明你做了哪些取舍，以及为什么先保证最小闭环可运行。",
                    f"最后补一句下一步要继续增强的点，例如：{first_focus}。",
                ],
                practice_task="写一段 45 秒回答，重点讲取舍而不是辩解。",
            ),
            self._build_interview_question(
                question="你如何证明自己不仅会学习，还能稳定推进长期目标？",
                why_asked="面试官在判断你的持续性、执行力和自驱力，而不只是某一次突击学习。",
                talking_points=[
                    f"可以直接引用当前学习记录：{total_completed_days} 次完成、{active_days} 个活跃日。",
                    "讲清楚你如何用反馈、复习、卡点管理保持节奏。",
                    "最后说明这些机制如何帮助你把学习转成交付。",
                ],
                practice_task="把你的持续推进方式压缩成 3 个动作词。",
            ),
        ]
        questions = self._pick_rotating_items(question_pool, 3, track_name, len(completed_topics), total_completed_days)

        return {
            "role_title": f"{track_name} 模拟面试",
            "summary": "这些问题不是通用八股，而是基于你的当前学习信号动态生成，适合边学边练表达与复盘。",
            "questions": questions,
            "question_pool": question_pool,
        }

    def build_resume_highlights(
        self,
        learning_data: dict[str, Any],
        insights: dict[str, Any],
        skill_radar: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate resume-ready bullet points from the current learning progress.

        The output is intentionally concise: it should be easy to paste into a resume
        or portfolio, while still reflecting concrete evidence from the user's data.
        """

        profile = learning_data.get("profile", {})
        completed_topics = self._collect_learning_topics(learning_data)
        total_completed_days = int(insights.get("total_completed_days", 0) or 0)
        active_days = int(insights.get("active_days", 0) or 0)
        feedback_counts = insights.get("feedback_counts", {}) or {}
        weak_topics = insights.get("weak_topics", []) or []
        track = skill_radar.get("track", {}) or {}
        focus_items = skill_radar.get("recommended_focus", []) or []
        track_name = str(track.get("name", "通用数字化交付"))
        goal = str(profile.get("goal", ""))

        quantified_value = self._build_quantified_value(total_completed_days, active_days, len(completed_topics))
        bullets = [
            f"围绕“{track_name}”目标，独立搭建学习路径并持续迭代 {total_completed_days} 天，完成 {active_days} 天有效学习记录。",
            f"基于 {len(completed_topics)} 个已覆盖主题沉淀学习闭环，能够把知识点转成可执行任务与复盘结论。",
            quantified_value,
        ]

        projects = [
            {
                "title": f"{track_name} 学习路径规划器",
                "summary": f"根据目标“{goal or '学习提升'}”生成周计划、当日任务、复习调度和反馈闭环。",
                "keywords": self._resume_keywords(track_name, completed_topics, focus_items),
            },
            {
                "title": "AI 复盘与自适应调度系统",
                "summary": "将困难反馈、卡点和完成情况转成可追踪的行动建议，突出问题定位与迭代能力。",
                "keywords": self._resume_keywords("自适应学习", weak_topics, focus_items),
            },
        ]

        return {
            "headline": f"{track_name} / 学习型项目交付",
            "bullets": bullets,
            "projects": projects,
            "keywords": self._resume_keywords(track_name, completed_topics, focus_items),
            "next_up": self._build_resume_next_steps(skill_radar, weak_topics, feedback_counts),
        }

    def build_interview_story_pack(
        self,
        learning_data: dict[str, Any],
        insights: dict[str, Any],
        stuck_points: list[dict[str, Any]],
        skill_radar: dict[str, Any],
        resume_highlights: dict[str, Any],
    ) -> dict[str, Any]:
        """Convert learning signals into STAR-style interview stories."""

        profile = learning_data.get("profile", {})
        completed_topics = self._collect_learning_topics(learning_data)
        total_completed_days = int(insights.get("total_completed_days", 0) or 0)
        active_days = int(insights.get("active_days", 0) or 0)
        weak_topics = insights.get("weak_topics", []) or []
        latest_event = insights.get("latest_event") or {}
        open_stuck_points = [item for item in stuck_points if item.get("status") != "resolved"]
        review_schedule = learning_data.get("review_schedule", []) or []
        completed_reviews = sum(1 for item in review_schedule if item.get("completed"))
        readiness_score = int(skill_radar.get("readiness_score", 0) or 0)
        track_name = str(skill_radar.get("track", {}).get("name", "通用数字化交付"))
        headline = str(resume_highlights.get("headline", f"{track_name} / 学习型项目交付"))
        goal = str(profile.get("goal", "持续提升"))
        first_focus = (skill_radar.get("recommended_focus") or ["把学习内容转成可演示作品"])[0]
        first_topic = completed_topics[0] if completed_topics else "最小可运行示例"
        latest_title = latest_event.get("title") or "当前学习任务"
        weak_topic = weak_topics[0]["topic"] if weak_topics else (open_stuck_points[0]["topic"] if open_stuck_points else first_topic)
        weak_count = int(weak_topics[0]["hard_count"] if weak_topics else (open_stuck_points[0]["hard_count"] if open_stuck_points else 1))

        story_pool = [
            {
                "id": "delivery-loop",
                "title": "把学习目标拆成可交付闭环",
                "question_hint": "适合回答：你如何主动推进一个项目或学习任务？",
                "situation": f"当时我希望围绕“{goal}”持续推进，但可用时间有限，零散学习很难形成能让面试官看到的成果。",
                "task": "我给自己的任务不是“多学一点”，而是把目标拆成周计划、日任务、反馈和复习闭环，让每一周都有可展示证据。",
                "action": "我把主题按 7 天节奏拆解，持续记录完成情况、难度反馈和复习安排，并把已经覆盖的主题整理成简历亮点和面试素材。",
                "result": f"目前已经累计 {total_completed_days} 次完成记录、{active_days} 个活跃学习日，覆盖 {len(completed_topics)} 个主题，岗位准备度达到 {readiness_score} 分。",
                "interviewer_signal": "这能体现我不是被动跟教程走，而是会自己设计节奏、管理交付和沉淀结果。",
                "metrics": [f"{len(completed_topics)} 个主题", f"{active_days} 个活跃日", f"准备度 {readiness_score}"],
            },
            {
                "id": "problem-solving",
                "title": "把卡点拆成可排查的问题",
                "question_hint": "适合回答：说一个你如何解决困难或修复问题的例子",
                "situation": f"在推进 {latest_title} 过程中，我发现自己对“{weak_topic}”这类主题会反复卡住，如果不拆解它，后面的计划就会一直累积风险。",
                "task": "我的任务不是只记录“很难”，而是把困难转成可复现、可排查、可回顾的卡点清单。",
                "action": "我会先缩小问题范围，把知识点拆成最小示例逐个验证，再把高频困难主题沉淀成卡片，方便后续定向复盘和标记掌握。",
                "result": f"目前这类问题已经累计了 {weak_count} 次困难记录，系统会自动推出高频卡点和复盘优先级，当前未解决卡点数是 {len(open_stuck_points)} 个。",
                "interviewer_signal": "这能体现我在遇到问题时不是靠碰过去，而是会用结构化方式做定位和复盘。",
                "metrics": [f"卡点 {len(open_stuck_points)} 个", f"困难 {weak_count} 次", weak_topic],
            },
            {
                "id": "market-story",
                "title": "把学习过程翻译成岗位价值",
                "question_hint": "适合回答：你如何让自己的学习和项目经历更吸引面试官？",
                "situation": "很多学习经历的问题不是做得不够多，而是无法用面试官关心的语言把价值讲出来。",
                "task": "我的目标是把学习进度、项目结果、问题复盘和岗位匹配度组合成一段可口述、可写进简历的故事。",
                "action": f"我会用技能雷达看当前主线能力，用简历亮点提炼核心成果，再把“{first_focus}”这类下一步优先级放到面试叙事里。",
                "result": f"这样我已经能把当前经历压到“{headline}”这种更像岗位语言的表述，同时可以直接补充 {completed_reviews} 条已完成复习证据和后续成长计划。",
                "interviewer_signal": "这能体现我不会只罗列技术名词，而是会把能力、过程和业务价值连接起来。",
                "metrics": [headline, f"已完成复习 {completed_reviews}", first_focus],
            },
            {
                "id": "consistency-story",
                "title": "把零散学习变成稳定推进机制",
                "question_hint": "适合回答：你如何保证一个长期目标不会半途而废？",
                "situation": "长期学习最容易失败的地方，不是不会学，而是节奏容易断、复习容易积压、结果也不容易沉淀出来。",
                "task": "我希望不仅完成当天任务，还要建立一个能持续推进的节奏，让学习过程可追踪、可复盘、可交付。",
                "action": "我用周计划、日任务、反馈、复习和卡点记录形成固定闭环，完成后再把成果整理成简历亮点和可口述案例。",
                "result": f"现在我已经累计 {total_completed_days} 次完成记录、{completed_reviews} 次已完成复习，也能把学习过程稳定转成可展示结果。",
                "interviewer_signal": "这能体现我有执行力和节奏管理能力，而不只是短期冲刺。",
                "metrics": [f"完成 {total_completed_days} 次", f"复习 {completed_reviews} 次", "长期推进"],
            },
            {
                "id": "iteration-story",
                "title": "先做最小闭环，再逐步迭代增强",
                "question_hint": "适合回答：你是怎么做取舍和迭代的？",
                "situation": f"围绕“{goal}”推进时，如果一开始就追求完整复杂版本，往往会导致交付周期过长，也很难快速验证方向是否正确。",
                "task": "我的目标是先做出最小可运行版本，再基于反馈决定下一步要补哪些能力和功能。",
                "action": f"我会优先落地核心链路，把“{first_topic}”这类当前主线能力做成能运行、能展示、能解释的小成果，再用反馈和岗位分析决定后续增强点。",
                "result": f"这样我能更快形成面试可展示内容，并把下一阶段重点聚焦到“{first_focus}”，减少无效扩展。",
                "interviewer_signal": "这能体现我理解工程中的 MVP 思维和迭代节奏，不会一开始就把问题做重。",
                "metrics": [first_topic, first_focus, "最小闭环"],
            },
        ]

        stories = self._pick_rotating_items(story_pool, 3, track_name, total_completed_days, readiness_score)

        # 前端除了展示结构化卡片，也可以直接使用 answer 字段做口语化练习。
        for story in story_pool:
            story["answer"] = self._compose_star_answer(story)
        story_lookup = {story["id"]: story for story in story_pool}
        stories = [story_lookup[item["id"]] for item in stories]

        return {
            "headline": "STAR 面试故事库",
            "summary": "把当前学习证据、卡点复盘和岗位导向信息，转成 3 张可直接口述的 STAR 故事卡。",
            "usage_tip": "建议先用 10 秒说明场景，再用 20 秒讲任务和做法，最后 20 到 30 秒落到结果和反思。",
            "stories": stories,
            "story_pool": story_pool,
        }

    def build_follow_up_pack(
        self,
        interview_story_pack: dict[str, Any],
        skill_radar: dict[str, Any],
        insights: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate interviewer-style follow-up questions from story cards.

        The first answer often sounds polished. What differentiates candidates is
        whether they can survive deeper questioning about tradeoffs, evidence, and
        verification. This pack turns each STAR story into a small follow-up drill.
        """

        stories = interview_story_pack.get("stories", []) or []
        focus_items = skill_radar.get("recommended_focus", []) or []
        weak_topics = insights.get("weak_topics", []) or []
        top_focus = focus_items[0] if focus_items else "把结论落到可验证结果"
        weak_topic = weak_topics[0]["topic"] if weak_topics else "当前高频卡点"

        follow_up_groups = [self._follow_up_variants_for_story(story, top_focus, weak_topic) for story in stories]
        follow_up_pool = [item for group in follow_up_groups for item in group]

        follow_ups: list[dict[str, Any]] = []
        for index, group in enumerate(follow_up_groups):
            selected = self._pick_rotating_items(group, 1, top_focus, weak_topic, len(stories), index)
            follow_ups.extend(selected)

        remaining = [item for item in follow_up_pool if item not in follow_ups]
        if remaining and len(follow_ups) < 4:
            follow_ups.extend(self._pick_rotating_items(remaining, 4 - len(follow_ups), top_focus, weak_topic, "extra"))

        return {
            "headline": "面试官追问训练",
            "summary": "模拟真实面试中最常见的二次追问，训练你把‘会做’讲成‘会解释、会验证、会取舍’。",
            "follow_ups": follow_ups,
            "follow_up_pool": follow_up_pool,
        }

    def analyze_job_match(
        self,
        job_description: str,
        learning_data: dict[str, Any],
        skill_radar: dict[str, Any],
        insights: dict[str, Any],
    ) -> dict[str, Any]:
        """Compare a pasted JD with the learner's current capability signals.

        This is a rule-based matcher, not a hiring decision engine. Its purpose is
        educational: help the learner understand which requirements are already
        covered by current study progress, and which items should be prioritized next.
        """

        jd_text = job_description.strip()
        jd_lower = jd_text.lower()
        topics = self._collect_learning_topics(learning_data)
        profile = learning_data.get("profile", {})
        profile_text = " ".join(
            [
                str(profile.get("goal", "")),
                str(profile.get("foundation", "")),
                " ".join(topics),
            ]
        ).lower()

        skill_catalog = [
            self._job_skill("Python", ("python", "脚本", "自动化")),
            self._job_skill("SQL", ("sql", "mysql", "sqlite", "数据库")),
            self._job_skill("数据分析", ("pandas", "分析", "报表", "data analysis", "data")),
            self._job_skill("可视化 / Dashboard", ("streamlit", "dashboard", "图表", "可视化")),
            self._job_skill("Web 开发", ("vue", "react", "javascript", "html", "css", "web", "前端")),
            self._job_skill("API 集成", ("api", "接口", "integration", "rest")),
            self._job_skill("AI / LLM", ("ai", "llm", "openai", "prompt", "agent")),
            self._job_skill("问题排查", ("debug", "troubleshoot", "排查", "调试", "问题定位")),
            self._job_skill("项目交付", ("project", "delivery", "项目", "交付", "上线")),
        ]

        jd_skills = [item for item in skill_catalog if self._text_contains_any(jd_lower, item["keywords"])]
        if not jd_skills:
            # 当 JD 文本很泛时，至少保留一组通用能力，避免结果为空。
            jd_skills = [
                self._job_skill("项目交付", ("project", "delivery", "项目", "交付")),
                self._job_skill("问题排查", ("debug", "排查", "调试", "问题定位")),
            ]

        covered: list[dict[str, str]] = []
        gaps: list[dict[str, str]] = []
        for item in jd_skills:
            if self._text_contains_any(profile_text, item["keywords"]):
                covered.append(
                    {
                        "skill": item["name"],
                        "evidence": self._build_skill_evidence(item["name"], topics, skill_radar),
                    }
                )
            else:
                gaps.append(
                    {
                        "skill": item["name"],
                        "action": self._build_gap_action(item["name"]),
                    }
                )

        readiness_score = int(skill_radar.get("readiness_score", 0) or 0)
        coverage_ratio = round((len(covered) / max(len(jd_skills), 1)) * 100)
        match_score = round((coverage_ratio * 0.65) + (readiness_score * 0.35))
        feedback_counts = insights.get("feedback_counts", {}) or {}

        return {
            "job_title_hint": self._extract_job_title_hint(jd_text),
            "match_score": max(18, min(96, match_score)),
            "coverage_ratio": coverage_ratio,
            "matched_skills": covered,
            "missing_skills": gaps,
            "summary": self._build_job_match_summary(coverage_ratio, len(gaps), feedback_counts),
            "next_steps": self._build_job_match_next_steps(gaps, skill_radar),
        }

    def _normalize_event_row(self, row: dict[str, Any] | sqlite3.Row) -> dict[str, Any]:
        event_date = row["event_date"]
        if hasattr(event_date, "isoformat"):
            event_date = event_date.isoformat()
        return {
            "date": str(event_date),
            "week": row["week_number"],
            "day": row["day_number"],
            "feedback": row["feedback"],
            "title": row["title"],
            "topics": json.loads(row["topics_json"] or "[]"),
        }

    def _normalize_stuck_point_row(self, row: dict[str, Any] | sqlite3.Row) -> dict[str, Any]:
        first_seen = row["first_seen_date"]
        last_seen = row["last_seen_date"]
        if hasattr(first_seen, "isoformat"):
            first_seen = first_seen.isoformat()
        if hasattr(last_seen, "isoformat"):
            last_seen = last_seen.isoformat()
        return {
            "id": row["id"],
            "topic": row["topic"],
            "source_title": row["source_title"],
            "first_seen_date": str(first_seen),
            "last_seen_date": str(last_seen),
            "hard_count": row["hard_count"],
            "status": row["status"],
            "note": row["note"],
        }

    def _build_suggestion(
        self,
        feedback_counts: dict[str, int],
        weak_topics: list[tuple[str, int]],
        latest: dict[str, Any] | None,
    ) -> str:
        if not latest:
            return "完成一次今日任务后，这里会根据数据库里的反馈记录生成学习建议。"
        if weak_topics:
            topics = "、".join(topic for topic, _ in weak_topics)
            return f"最近这些主题多次标记为困难：{topics}。建议下一次先做最小例子，再进入新内容。"
        if feedback_counts["容易"] >= max(2, feedback_counts["适中"] + feedback_counts["困难"]):
            return "近期反馈偏容易，可以把每日练习升级为小作品或加入限时挑战。"
        return "当前节奏较稳定，继续按计划推进，并保持复习队列清空。"

    def _collect_learning_topics(self, learning_data: dict[str, Any]) -> list[str]:
        """Merge historical and current-plan topics into one de-duplicated signal set."""

        collected: list[str] = []
        seen: set[str] = set()

        for topic in learning_data.get("completed_topics", []):
            topic_text = str(topic).strip()
            if topic_text and topic_text not in seen:
                seen.add(topic_text)
                collected.append(topic_text)

        for day in learning_data.get("plan", {}).get("days", []):
            for topic in day.get("topics", []):
                topic_text = str(topic).strip()
                if topic_text and topic_text not in seen:
                    seen.add(topic_text)
                    collected.append(topic_text)

        return collected

    def _infer_career_track(self, profile_text: str) -> dict[str, str]:
        """Map the learning goal to a market-facing track label used by the radar."""

        if self._text_contains_any(profile_text, ("streamlit", "dashboard", "sql", "pandas", "报表", "数据")):
            return {
                "name": "数据应用开发",
                "reason": "当前社会普遍需要能把数据处理、分析和界面交付串起来的人才。",
            }
        if self._text_contains_any(profile_text, ("ai", "agent", "openai", "llm", "prompt", "自动化", "智能")):
            return {
                "name": "AI自动化应用",
                "reason": "企业越来越重视 AI 协作、自动化流程和面向业务的智能应用能力。",
            }
        if self._text_contains_any(profile_text, ("vue", "react", "frontend", "fullstack", "web", "前端", "网页")):
            return {
                "name": "全栈产品开发",
                "reason": "现代团队更看重能把界面、逻辑和交付闭环打通的复合型开发者。",
            }
        return {
            "name": "通用数字化交付",
            "reason": "通用的项目交付、自动化和问题修复能力仍然是多数岗位的基础要求。",
        }

    def _skill_dimension(self, key: str, label: str, score: int, reason: str) -> dict[str, Any]:
        """Normalize a skill dimension so the frontend can render it directly."""

        clamped_score = self._clamp_score(score)
        return {
            "key": key,
            "label": label,
            "score": clamped_score,
            "status": self._dimension_status(clamped_score),
            "reason": reason,
        }

    def _build_market_signals(
        self,
        track_name: str,
        has_ai_signal: bool,
        has_data_signal: bool,
        has_product_signal: bool,
    ) -> list[str]:
        """Return short chips that explain why this track matters right now."""

        signals = [track_name]
        if has_ai_signal:
            signals.append("AI协作开发")
        if has_data_signal:
            signals.append("数据到应用闭环")
        if has_product_signal:
            signals.append("项目作品交付")
        if "项目作品交付" not in signals:
            signals.append("真实场景落地")
        return signals[:4]

    def _build_skill_focus(
        self,
        dimensions: list[dict[str, Any]],
        weak_topics: list[dict[str, Any]],
        open_stuck_points: list[dict[str, Any]],
    ) -> list[str]:
        """Turn the weakest signals into concrete next-step recommendations."""

        focus: list[str] = []
        if open_stuck_points:
            focus.append(f"优先清掉高频卡点：{open_stuck_points[0]['topic']}")
        if weak_topics:
            focus.append(f"安排一次针对性复盘：{weak_topics[0]['topic']}")

        dimension_map = {item["key"]: item for item in dimensions}
        if dimension_map.get("delivery", {}).get("score", 0) < 60:
            focus.append("把本周内容收敛成一个可演示的小作品，补齐交付闭环。")
        if dimension_map.get("ai_automation", {}).get("score", 0) < 60:
            focus.append("补一项 AI 自动化能力：提示词结构、API 调用或工作流编排。")
        if dimension_map.get("market_application", {}).get("score", 0) < 60:
            focus.append("加入业务场景题，例如报表、仪表盘、数据问答或自动化脚本。")

        for item in sorted(dimensions, key=lambda dimension: dimension["score"]):
            suggestion = f"下一阶段重点提升：{item['label']}"
            if suggestion not in focus:
                focus.append(suggestion)
            if len(focus) >= 3:
                break

        return focus[:3]

    def _compose_star_answer(self, story: dict[str, Any]) -> str:
        """Flatten one structured STAR card into a speakable interview answer."""

        return " ".join(
            [
                f"Situation: {story['situation']}",
                f"Task: {story['task']}",
                f"Action: {story['action']}",
                f"Result: {story['result']}",
            ]
        )

    def _build_interview_question(
        self,
        question: str,
        why_asked: str,
        talking_points: list[str],
        practice_task: str,
    ) -> dict[str, Any]:
        """Shape one mock-interview question for direct frontend rendering."""

        return {
            "question": question,
            "why_asked": why_asked,
            "talking_points": talking_points[:3],
            "practice_task": practice_task,
        }

    def _pick_rotating_items(self, items: list[Any], count: int, *seed_parts: Any) -> list[Any]:
        """Pick a stable-but-rotating subset so cards feel dynamic without becoming random noise."""

        if len(items) <= count:
            return items
        seed_text = "|".join(str(part) for part in seed_parts)
        seed = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:12], 16)
        randomizer = random.Random(seed)
        shuffled = list(items)
        randomizer.shuffle(shuffled)
        return shuffled[:count]

    def _follow_up_variants_for_story(self, story: dict[str, Any], top_focus: str, weak_topic: str) -> list[dict[str, Any]]:
        """Generate multiple follow-up variants for one STAR story so the frontend can rotate content."""

        story_id = story.get("id")
        if story_id == "delivery-loop":
            return [
                {
                    "story_id": story_id,
                    "title": "交付类追问",
                    "question": "如果时间再砍掉一半，你会删掉哪些内容，保留哪些内容？",
                    "what_to_cover": [
                        "先说你如何定义最小可交付版本，而不是泛泛说加班完成。",
                        "说明你保留的核心链路、验收方式，以及为什么这些最能证明价值。",
                        f"最后补一句你后续如何继续迭代，例如：{top_focus}。",
                    ],
                    "trap": "不要把回答讲成任务清单，面试官更想听你的取舍依据。",
                },
                {
                    "story_id": story_id,
                    "title": "验证类追问",
                    "question": "这个项目里你最关键的验收标准是什么？为什么这样定义？",
                    "what_to_cover": [
                        "先说你如何判断这个版本已经具备可展示价值。",
                        "说明验收标准为什么和用户场景、岗位能力有关。",
                        "补一句如果验收没过，你会先改哪一层。",
                    ],
                    "trap": "不要只说“能跑起来就行”，要把标准讲清楚。",
                },
                {
                    "story_id": story_id,
                    "title": "架构类追问",
                    "question": "如果这个项目后续要扩成正式产品，你会先重构哪一层？",
                    "what_to_cover": [
                        "先说当前版本最容易成为瓶颈的层，例如数据、接口、前端状态或部署方式。",
                        "说明为什么先改这一层，而不是泛泛说全部重写。",
                        "最后补一句重构后的收益：稳定性、可维护性或扩展性。",
                    ],
                    "trap": "不要把答案讲成大而全的技术蓝图，要先抓最痛点。",
                },
            ]

        if story_id == "problem-solving":
            return [
                {
                    "story_id": story_id,
                    "title": "排障类追问",
                    "question": "你怎么证明问题真的被解决了，而不是碰巧暂时不报错？",
                    "what_to_cover": [
                        "说清楚你如何复现问题、缩小范围、设计最小验证。",
                        "补充修复后你如何回归验证边界场景。",
                        f"如果合适，可以拿“{weak_topic}”举例，说明你如何避免同类问题再次出现。",
                    ],
                    "trap": "不要只说‘我查资料解决了’，这会让过程显得不可复制。",
                },
                {
                    "story_id": story_id,
                    "title": "技术类追问",
                    "question": "如果这次修复失败，你的下一步排查策略会是什么？",
                    "what_to_cover": [
                        "说明你会怎么继续缩小范围，而不是盲目试错。",
                        "讲清楚你如何区分数据问题、逻辑问题和环境问题。",
                        "最后补一句你如何沉淀这次排障结论。",
                    ],
                    "trap": "不要把回答讲成“继续百度”，要体现策略。",
                },
                {
                    "story_id": story_id,
                    "title": "验证类追问",
                    "question": "你会加什么检查或保护，避免这个问题再次进入线上或演示环境？",
                    "what_to_cover": [
                        "先说你会加哪类保护，例如日志、断言、边界校验、测试或回滚开关。",
                        "说明这些保护如何覆盖这次暴露出的风险点。",
                        "最后补一句如何验证这些保护真的有效。",
                    ],
                    "trap": "不要只说“以后注意一点”，要给出工程化措施。",
                },
            ]

        return [
            {
                "story_id": story_id,
                "title": "价值表达类追问",
                "question": "如果让你只保留一句话向面试官证明这个经历有价值，你会怎么说？",
                "what_to_cover": [
                    "把技术动作翻译成岗位价值，不要只列技术名词。",
                    "优先保留有结果感的表达，例如效率、闭环、验证、交付。",
                    "最后补一句你下一步会如何把这个点继续做深。",
                ],
                "trap": "不要把一句话说成口号，最好带一个结果或证据。",
            },
            {
                "story_id": story_id,
                "title": "表达类追问",
                "question": "如果面试官说这段经历听起来像学习笔记，你会怎么把它讲得更像项目？",
                "what_to_cover": [
                    "先把场景、动作和结果重新组织，而不是重复学过什么。",
                    "补充一个验证动作，证明它不是停留在概念层面。",
                    "最后落到岗位相关价值，而不是个人感受。",
                ],
                "trap": "不要再回到“我学到了很多”，那样会继续像课程总结。",
            },
            {
                "story_id": story_id,
                "title": "技术类追问",
                "question": "如果让你补一句更有技术含量的描述，你会强调哪一部分实现？",
                "what_to_cover": [
                    "挑一块最能体现技术判断的实现，例如接口、数据流、状态管理、异常处理或自动化环节。",
                    "说明这块实现为什么不是表面功能，而是体现能力的关键。",
                    "最后补一句你如何验证这块实现的质量。",
                ],
                "trap": "不要只报技术栈名字，要说你具体做了什么。",
            },
        ]

    def _build_quantified_value(self, total_completed_days: int, active_days: int, topic_count: int) -> str:
        """Create one quantifiable resume bullet using current learning metrics."""

        return (
            f"在当前学习周期中累计覆盖 {topic_count} 个主题，形成面向交付的任务拆解、问题复盘与复习安排能力，"
            f"累计 {active_days} 天活跃学习、{total_completed_days} 天已完成记录。"
        )

    def _resume_keywords(self, track_name: str, items: list[Any], focus_items: list[str]) -> list[str]:
        """Generate short skill keywords that are safe to paste into a resume."""

        keywords: list[str] = [track_name]
        for item in items:
            if isinstance(item, dict):
                value = item.get("topic") or item.get("label") or item.get("title")
            else:
                value = item
            text = str(value).strip()
            if text and text not in keywords:
                keywords.append(text)
            if len(keywords) >= 5:
                break

        for item in focus_items:
            text = str(item).strip()
            if text and text not in keywords:
                keywords.append(text)
            if len(keywords) >= 5:
                break

        return keywords[:5]

    def _build_resume_next_steps(
        self,
        skill_radar: dict[str, Any],
        weak_topics: list[dict[str, Any]],
        feedback_counts: dict[str, int],
    ) -> list[str]:
        """Add a small list of next actions for turning learning into resume evidence."""

        next_steps: list[str] = []
        if weak_topics:
            next_steps.append(f"优先补强“{weak_topics[0]['topic']}”并记录一次完整复盘。")
        if feedback_counts.get("困难", 0):
            next_steps.append("把一次困难反馈整理成“问题-分析-解决-结果”四段式案例。")
        if skill_radar.get("recommended_focus"):
            next_steps.append(f"把重点能力沉淀成简历关键词：{skill_radar['recommended_focus'][0]}")
        return next_steps[:3]

    def _job_skill(self, name: str, keywords: tuple[str, ...]) -> dict[str, Any]:
        """Wrap one JD skill cluster so the matcher stays readable."""

        return {"name": name, "keywords": keywords}

    def _build_skill_evidence(self, skill_name: str, topics: list[str], skill_radar: dict[str, Any]) -> str:
        """Generate a short explanation for why the system thinks a skill is covered."""

        track_name = skill_radar.get("track", {}).get("name", "当前学习方向")
        sample_topics = "、".join(topics[:2]) if topics else "当前计划主题"
        return f"已在 {track_name} 学习路径中接触到 {sample_topics}，具备继续深化 {skill_name} 的基础。"

    def _build_gap_action(self, skill_name: str) -> str:
        """Translate one missing JD requirement into a concrete next action."""

        action_map = {
            "Python": "补一个脚本自动化或数据处理小练习，并整理输入输出流程。",
            "SQL": "补一组查询、关联和聚合练习，并做一个最小数据库案例。",
            "数据分析": "补 pandas 清洗、统计和结果解释，输出一页结论。",
            "可视化 / Dashboard": "做一个可展示的仪表盘页面，至少包含筛选和图表。",
            "Web 开发": "补一个前端交互页面，练习组件拆分和状态管理。",
            "API 集成": "接一次真实接口，完成请求、错误处理和结果展示。",
            "AI / LLM": "补一项提示词工程或 LLM API 调用案例。",
            "问题排查": "整理一次完整的报错排查记录，形成复盘模板。",
            "项目交付": "把当前学习内容收敛成一个可演示作品，并补齐说明文档。",
        }
        return action_map.get(skill_name, "围绕该能力补一个最小可运行案例。")

    def _extract_job_title_hint(self, jd_text: str) -> str:
        """Try to infer a short role hint from the pasted JD title or first line."""

        first_line = next((line.strip() for line in jd_text.splitlines() if line.strip()), "")
        return first_line[:36] if first_line else "目标岗位"

    def _build_job_match_summary(
        self,
        coverage_ratio: int,
        gap_count: int,
        feedback_counts: dict[str, int],
    ) -> str:
        """Summarize the JD match result in one sentence for the UI."""

        if coverage_ratio >= 75 and gap_count <= 2:
            return "当前学习路径与该岗位已经较接近，下一步重点是把能力做成作品和表达出来。"
        if feedback_counts.get("困难", 0):
            return "岗位要求与当前学习方向基本相关，但还需要先补齐若干能力缺口并降低高频卡点。"
        return "岗位方向匹配，但还需要补若干关键技能，建议先做最小项目验证再继续投递。"

    def _build_job_match_next_steps(
        self,
        gaps: list[dict[str, str]],
        skill_radar: dict[str, Any],
    ) -> list[str]:
        """Create a short action list after the JD analysis."""

        next_steps: list[str] = []
        for item in gaps[:2]:
            next_steps.append(f"优先补齐 {item['skill']}：{item['action']}")

        recommended_focus = skill_radar.get("recommended_focus", []) or []
        if recommended_focus:
            next_steps.append(f"同步推进当前主线能力：{recommended_focus[0]}")

        return next_steps[:3]

    def _dimension_status(self, score: int) -> str:
        if score >= 75:
            return "strong"
        if score >= 55:
            return "growing"
        return "urgent"

    def _clamp_score(self, score: int) -> int:
        return max(18, min(96, int(score)))

    def _text_contains_any(self, text: str, keywords: tuple[str, ...]) -> bool:
        return any(keyword in text for keyword in keywords)
