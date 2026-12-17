"""Шаг 1. Проверяет данные и фиксирует все входы. Выход: work/<config>/prepare.json."""
import argparse
import shutil

import pandas as pd

from app.llm import OllamaClient
from app.topics import TOPICS
from pipeline.common import (CODE_FILES, EVAL, EXTENDED, ROOT, WORK, git_commit, load_yaml, prompt_path,
                             run_key, sha256, write_json)


def check_data(evals: pd.DataFrame, extended: pd.DataFrame, dev: pd.DataFrame) -> list[str]:
    errors = []
    valid = evals[evals.expected_behavior == "predict"]
    for name, df in [("eval", valid), ("extended", extended)]:
        if set(df.expected) != set(TOPICS):
            errors.append(f"{name}: набор тем отличается от ожидаемого")
        if not df.id.is_unique:
            errors.append(f"{name}: повторяются id")
    texts = lambda df: set(df.text.str.strip().str.lower())
    if texts(valid) & texts(extended) or (texts(valid) | texts(extended)) & texts(dev):
        errors.append("наборы пересекаются")
    return errors


def main(name: str) -> None:
    commit, config = git_commit(), load_yaml(name)
    read = lambda path: pd.read_csv(ROOT / path, keep_default_na=False)
    dev = pd.concat([read("data/dev_models.csv"), read("data/dev_threshold.csv")])
    if errors := check_data(read(EVAL), read(EXTENDED), dev):
        raise SystemExit("Данные не прошли проверку: " + "; ".join(errors))

    model = OllamaClient(config["model"]).info()
    inputs = {
        "prompt_sha256": sha256(prompt_path(config)),
        "model": model["model"], "model_digest": model["digest"], "options": config["options"],
        "eval_sha256": sha256(ROOT / EVAL), "extended_sha256": sha256(ROOT / EXTENDED),
        "code_sha256": sha256(*(ROOT / f for f in CODE_FILES)),
    }
    shutil.rmtree(WORK / name, ignore_errors=True)  # результаты прошлого запуска в новый не попадут
    write_json(WORK / name / "prepare.json", {
        "config": config, "run_key": run_key(inputs), "git_commit": commit,
        "eval_version": (ROOT / "eval/VERSION").read_text().strip(),
        "quantization": model["quantization"], "ollama_version": model["ollama_version"], **inputs,
    })
    print(f"prepare: {name} run_key={run_key(inputs)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    main(p.parse_args().config)
