"""Пути, хеши и версии, общие для всех шагов."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.getenv("WORK_DIR", ROOT / "work"))
RELEASE = Path(os.getenv("RELEASE_DIR", ROOT / "release"))
TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT / 'mlflow.db'}")
EXPERIMENT = "ticket-router"
PROMPT_NAME = "ticket-router"

EVAL, EXTENDED = "eval/eval.csv", "eval/eval_extended.csv"
# Код, от которого зависят ответы и метрики.
CODE_FILES = ["app/llm.py", "app/topics.py", "app/validation.py", "pipeline/evaluate.py"]


def sha256(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    """Через временный файл: при сбое старый файл остаётся целым."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_yaml(name: str) -> dict:
    return yaml.safe_load((ROOT / "configs" / f"{name}.yaml").read_text(encoding="utf-8"))


def prompt_path(config: dict) -> Path:
    return ROOT / "prompts" / f"{config['prompt']}.txt"


def git_commit() -> str:
    """Commit. Незакоммиченный код запрещён: по такому запуску версию не восстановить."""
    git = lambda *args: subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    # release/ и artifacts/ меняет сам pipeline, на ответы модели они не влияют.
    dirty = git("status", "--porcelain", "--", ".", ":!release", ":!artifacts")
    if dirty and os.getenv("ALLOW_DIRTY") != "1":
        raise SystemExit(f"Есть незакоммиченные изменения, сначала сделайте commit:\n{dirty}")
    return git("rev-parse", "HEAD")


def run_key(inputs: dict) -> str:
    """Одинаковые входы дают одинаковый ключ: по нему узнаём повтор."""
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:16]


def releases() -> dict[int, dict]:
    """Номер -> metadata.json всех выпусков."""
    found = {int(p.parent.name[1:]): read_json(p) for p in RELEASE.glob("v*/metadata.json")}
    return dict(sorted(found.items()))


def current_version() -> str | None:
    path = RELEASE / "current.json"
    return read_json(path)["version"] if path.exists() else None
