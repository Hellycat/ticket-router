"""Шаг 4. Выпуск: версия промпта в MLflow Registry и папка release/vN.

Номер версии создаётся только здесь. Сервис, образ и логи его читают.
"""
import argparse
import shutil
from datetime import datetime, timezone

import mlflow

from pipeline.common import (PROMPT_NAME, RELEASE, TRACKING_URI, WORK, prompt_path, read_json, releases, sha256,
                             write_json)


def find_prompt(run_key: str) -> int | None:
    """Версия промпта с этим ключом, если она уже есть в Registry."""
    number = 1
    while prompt := mlflow.genai.load_prompt(f"prompts:/{PROMPT_NAME}/{number}", allow_missing=True):
        if prompt.tags.get("run_key") == run_key:
            return number
        number += 1
    return None


def register(template: str, meta: dict) -> int:
    if number := find_prompt(meta["run_key"]):
        return number
    return mlflow.genai.register_prompt(
        name=PROMPT_NAME, template=template, commit_message=meta["config_name"],
        tags={k: str(meta[k]) for k in ("run_key", "run_id", "git_commit", "model", "model_digest", "prompt_sha256")},
    ).version


def sync_registry() -> None:
    """После чистого клонирования Registry пуст, а release/ лежит в Git: восстанавливаем номера."""
    for number, meta in releases().items():
        restored = register((RELEASE / f"v{number}/prompt.txt").read_text(encoding="utf-8"), meta)
        if restored != number:
            raise SystemExit(f"Registry и release/ расходятся: v{number} получил номер {restored}")


def activate(version: str) -> None:
    """Делает версию текущей в Registry (alias champion) и в release/current.json."""
    folder = RELEASE / version
    if sha256(folder / "prompt.txt") != read_json(folder / "metadata.json")["prompt_sha256"]:
        raise SystemExit(f"Промпт {version} изменён после выпуска: хеш не совпал")
    mlflow.genai.set_prompt_alias(PROMPT_NAME, alias="champion", version=int(version[1:]))
    write_json(RELEASE / "current.json", {"version": version})


def main(name: str) -> None:
    out = WORK / name
    load = lambda file: read_json(out / file) if (out / file).exists() else {}
    prepared, evaluation, validation = load("prepare.json"), load("evaluation.json"), load("validation.json")
    if not validation.get("passed") or validation["run_id"] != evaluation.get("run_id"):
        raise SystemExit("publish: нет успешной валидации этого запуска, выпуск запрещён")

    mlflow.set_tracking_uri(TRACKING_URI)
    sync_registry()
    for number, meta in releases().items():
        if meta["run_key"] == prepared["run_key"]:
            print(f"publish: v{number} уже выпущена, новая версия не создана, текущая не изменена")
            return

    source = prompt_path(prepared["config"])
    if sha256(source) != prepared["prompt_sha256"]:
        raise SystemExit("publish: промпт изменился после оценки, выпуск запрещён")
    meta = {"config_name": name, "run_id": evaluation["run_id"], "trace_id": evaluation["trace_id"],
            "metrics": evaluation["metrics"], **{k: v for k, v in prepared.items() if k != "config"},
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    version = f"v{register(source.read_text(encoding='utf-8'), meta)}"
    tmp = RELEASE / f".{version}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    shutil.copy(source, tmp / "prompt.txt")
    write_json(tmp / "metadata.json", {"version": version, **meta})
    tmp.rename(RELEASE / version)
    activate(version)
    mlflow.MlflowClient().set_tag(evaluation["run_id"], "release_version", version)
    print(f"publish: выпущена {version}, run={evaluation['run_id']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    main(p.parse_args().config)
