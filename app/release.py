"""Чтение выпуска. Номер версии создаёт только pipeline/publish.py, сервис его читает."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Release:
    version: str
    prompt: str
    meta: dict


def load_release(folder: Path, version: str = "") -> Release:
    version = version or json.loads((folder / "current.json").read_text(encoding="utf-8"))["version"]
    path = folder / version
    if not (path / "metadata.json").exists():
        raise RuntimeError(f"Выпуска {version} нет в {folder}")
    meta = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
    prompt = (path / "prompt.txt").read_bytes()
    if hashlib.sha256(prompt).hexdigest() != meta["prompt_sha256"]:
        raise RuntimeError(f"Промпт {version} изменён после выпуска: хеш не совпал")
    return Release(version, prompt.decode("utf-8"), meta)
