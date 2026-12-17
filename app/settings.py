"""Настройки сервиса из переменных окружения."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from app.validation import MAX_TEXT_LENGTH

ROOT = Path(__file__).resolve().parents[1]


def env(name: str, default: str = ""):
    """Пустая переменная равна незаданной: в .env.example часть значений пустая."""
    return field(default_factory=lambda: os.getenv(name) or default)


@dataclass
class Settings:
    ollama_base_url: str = env("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    ollama_model: str = env("OLLAMA_MODEL")  # пусто = модель из выпуска
    ollama_timeout: str = env("OLLAMA_TIMEOUT_SECONDS", "30")
    llm_adapter: str = env("LLM_ADAPTER", "ollama")
    release_version: str = env("RELEASE_VERSION")  # пусто = текущая из release/current.json
    release_dir: str = env("RELEASE_DIR", str(ROOT / "release"))
    max_text_length: str = env("MAX_TEXT_LENGTH", str(MAX_TEXT_LENGTH))
    log_file: str = env("LOG_FILE", str(ROOT / "logs/requests.jsonl"))
