"""Local JSON-backed account and session token management."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Any


class AuthManager:
    """Stores users locally and issues signed bearer tokens without extra deps."""

    def __init__(self, file_path: str | Path = "auth_users.json") -> None:
        self.file_path = Path(file_path)

    def _default_store(self) -> dict[str, Any]:
        # secret 用来签名 token；users 保存所有注册用户。
        # 第一次运行时会自动生成 secret，并一起写入 auth_users.json。
        return {"secret": secrets.token_hex(32), "users": {}}

    def _load_store(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return self._default_store()

        with self.file_path.open("r", encoding="utf-8") as file:
            store = json.load(file)

        store.setdefault("secret", secrets.token_hex(32))
        store.setdefault("users", {})
        return store

    def _save_store(self, store: dict[str, Any]) -> None:
        with self.file_path.open("w", encoding="utf-8") as file:
            json.dump(store, file, ensure_ascii=False, indent=2)

    def _normalize_username(self, username: str) -> str:
        return username.strip().lower()

    def _hash_password(self, password: str, salt: str | None = None) -> tuple[str, str]:
        # 不能把明文密码写入文件，所以这里使用 PBKDF2 做不可逆哈希。
        # salt 每个用户不同，可以避免相同密码得到相同哈希。
        salt_value = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_value), 200_000)
        return salt_value, digest.hex()

    def _create_token(self, username: str, secret: str) -> str:
        # token 由 payload + 签名组成。payload 里放用户名和过期时间，
        # 签名用于防止前端或用户自己篡改 token 内容。
        payload = {
            "username": username,
            "exp": int(time.time()) + 7 * 24 * 60 * 60,
        }
        payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        payload_part = base64.urlsafe_b64encode(payload_json).decode("ascii").rstrip("=")
        signature = hmac.new(secret.encode("utf-8"), payload_part.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{payload_part}.{signature}"

    def register(self, username: str, password: str, default_data: dict[str, Any]) -> tuple[str, str]:
        store = self._load_store()
        normalized = self._normalize_username(username)
        if normalized in store["users"]:
            raise ValueError("用户名已存在。")

        # 注册时就给这个账号创建独立 learning_data，后续学习计划、反馈和复习
        # 都只会写到这个用户自己的数据里。
        salt, password_hash = self._hash_password(password)
        store["users"][normalized] = {
            "username": normalized,
            "salt": salt,
            "password_hash": password_hash,
            "learning_data": default_data,
            "created_at": int(time.time()),
        }
        token = self._create_token(normalized, store["secret"])
        self._save_store(store)
        return normalized, token

    def authenticate(self, username: str, password: str) -> tuple[str, str]:
        store = self._load_store()
        normalized = self._normalize_username(username)
        user = store["users"].get(normalized)
        if not user:
            raise ValueError("用户名或密码错误。")

        # 登录时不解密密码，而是把用户输入的密码用原 salt 再哈希一次，
        # 然后和注册时保存的 password_hash 做安全比较。
        _, password_hash = self._hash_password(password, user["salt"])
        if not hmac.compare_digest(password_hash, user["password_hash"]):
            raise ValueError("用户名或密码错误。")

        return normalized, self._create_token(normalized, store["secret"])

    def verify_token(self, token: str) -> str | None:
        store = self._load_store()
        try:
            payload_part, signature = token.split(".", 1)
        except ValueError:
            return None

        # 先验证签名，再读取 payload。顺序不能反过来，否则篡改的 token
        # 也可能被当作可信数据读取。
        expected = hmac.new(store["secret"].encode("utf-8"), payload_part.encode("ascii"), hashlib.sha256).hexdigest()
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

        return username if username in store["users"] else None

    def get_learning_data(self, username: str, default_data: dict[str, Any]) -> dict[str, Any]:
        store = self._load_store()
        user = store["users"].get(username)
        if not user:
            return default_data

        # 兼容老数据：如果以后 default_data 增加字段，老账号读取时会自动补齐。
        data = user.setdefault("learning_data", default_data)
        for key, value in default_data.items():
            data.setdefault(key, value)
        return data

    def save_learning_data(self, username: str, data: dict[str, Any]) -> None:
        store = self._load_store()
        if username not in store["users"]:
            raise ValueError("用户不存在。")
        store["users"][username]["learning_data"] = data
        self._save_store(store)
