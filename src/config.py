from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        if value.startswith("${") and value.endswith("}"):
            return os.getenv(value[2:-1], "")
        return os.path.expandvars(value)
    if isinstance(value, dict):
        return {key: _expand(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand(item) for item in value]
    return value


def _resolve_path(path_value: str) -> Path:
    path = Path(path_value)
    if not path.is_absolute():
        path = ROOT_DIR / path
    return path


@dataclass(frozen=True)
class AppConfig:
    raw: dict[str, Any]
    root_dir: Path

    @property
    def timezone(self) -> str:
        return self.raw.get("app", {}).get("timezone", "Asia/Shanghai")

    @property
    def sqlite_path(self) -> Path:
        return _resolve_path(self.raw["memory"]["sqlite_path"])

    @property
    def chroma_path(self) -> Path:
        return _resolve_path(self.raw["memory"]["chroma_path"])

    @property
    def collection_name(self) -> str:
        return self.raw["memory"].get("collection_name", "learning_notes")

    @property
    def tavily_api_key(self) -> str:
        return self.raw.get("search", {}).get("tavily_api_key", "").strip()

    @property
    def search_max_results(self) -> int:
        return int(self.raw.get("search", {}).get("max_results", 5))

    @property
    def calendar_ics_path(self) -> Path:
        return _resolve_path(self.raw.get("calendar", {}).get("ics_path", "./data/calendar.ics"))

    @property
    def llm_api_key(self) -> str:
        return self.raw.get("llm", {}).get("api_key", "").strip()

    @property
    def llm_base_url(self) -> str:
        return self.raw.get("llm", {}).get("base_url", "").strip()

    @property
    def llm_model(self) -> str:
        return self.raw.get("llm", {}).get("model", "gpt-4o-mini")

    @property
    def llm_temperature(self) -> float:
        return float(self.raw.get("llm", {}).get("temperature", 0.2))


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = ROOT_DIR / config_path
    with config_path.open("r", encoding="utf-8") as file:
        raw = yaml.safe_load(file) or {}
    expanded = _expand(raw)
    return AppConfig(raw=expanded, root_dir=ROOT_DIR)
