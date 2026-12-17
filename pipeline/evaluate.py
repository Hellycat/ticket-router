"""Шаг 2. Прогоняет промпт на eval и расширенном наборе, пишет run в MLflow.

Выход: answers.jsonl (сырые ответы), evaluation.json, confusion_matrix.png, trace.json.
"""
import argparse
import importlib.metadata
import json
import platform
import time

import matplotlib
import mlflow
import pandas as pd
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, f1_score

from app.llm import SCHEMA, OllamaClient, parse_category
from app.topics import TOPICS
from app.validation import clean_text
from pipeline.common import (EVAL, EXPERIMENT, EXTENDED, ROOT, TRACKING_URI, WORK, prompt_path, read_json, sha256,
                             write_json)
from scripts.prepare_data import REVISION, SEED

matplotlib.use("Agg")
LIBRARIES = ["mlflow", "httpx", "pandas", "scikit-learn"]


def ask(client, prompt: str, text: str, trace: bool) -> dict:
    """Один вызов модели. Ошибка сети роняет шаг: Airflow его повторит."""
    start = time.perf_counter()
    if trace:
        with mlflow.start_span("predict", span_type="LLM") as span:
            span.set_inputs({"text": text})
            answer = client.chat(prompt, text)
            span.set_outputs(answer)
    else:
        answer = client.chat(prompt, text)
    return {**answer, "latency_ms": round((time.perf_counter() - start) * 1000)}


def run_cases(client, prompt: str, dataset: str, trace: bool = False) -> list[dict]:
    rows = []
    for case in pd.read_csv(ROOT / dataset, keep_default_na=False).to_dict("records"):
        row = {"dataset": dataset, "id": case["id"], "expected": case["expected"],
               "case_type": case.get("case_type", "extended"), "rejected": False}
        try:
            text = clean_text(case["text"])
        except ValueError:
            row["rejected"] = True
        else:
            answer = ask(client, prompt, text, trace)
            row |= {"predicted": parse_category(answer["raw"]), **answer}
        rows.append(row)
    return rows


def compute_metrics(rows: list[dict]) -> dict:
    """Метрики только из сохранённых ответов, поэтому их можно пересчитать без модели."""
    invalid = [r for r in rows if r["case_type"] == "invalid"]
    valid = [r for r in rows if r["case_type"] != "invalid"]
    expected = [r["expected"] for r in valid]
    predicted = [r.get("predicted") or "INVALID" for r in valid]
    metrics = {
        "macro_f1": float(f1_score(expected, predicted, labels=TOPICS, average="macro", zero_division=0)),
        "accuracy": float(accuracy_score(expected, predicted)),
        "invalid_answers": predicted.count("INVALID"),
    }
    if invalid:
        metrics["invalid_rejected"] = sum(r["rejected"] for r in invalid) / len(invalid)
    return metrics


def save_matrix(rows: list[dict], title: str, path) -> None:
    valid = [r for r in rows if r["case_type"] != "invalid"]
    display = ConfusionMatrixDisplay.from_predictions(
        [r["expected"] for r in valid], [r.get("predicted") or "INVALID" for r in valid],
        labels=TOPICS, xticks_rotation=60, colorbar=False)
    display.ax_.set(title=title, xlabel="Ответ модели", ylabel="Верная тема")
    display.figure_.set_size_inches(8, 7)
    display.figure_.tight_layout()
    display.figure_.savefig(path, dpi=110)


def main(name: str) -> None:
    out = WORK / name
    if not (out / "prepare.json").exists():
        raise SystemExit("Нет prepare.json: сначала запустите prepare")
    for stale in ("evaluation.json", "validation.json"):
        (out / stale).unlink(missing_ok=True)
    prepared = read_json(out / "prepare.json")
    config, prompt = prepared["config"], prompt_path(prepared["config"]).read_text(encoding="utf-8")

    mlflow.set_tracking_uri(TRACKING_URI)
    mlflow.set_experiment(EXPERIMENT)
    client = OllamaClient(config["model"], config["options"], timeout=300)
    with mlflow.start_run(run_name=name) as run:
        mlflow.log_params({"config": name, "prompt": config["prompt"], "model": config["model"],
                           "think": False, **config["options"]})
        mlflow.set_tags({
            "run_key": prepared["run_key"], "git_commit": prepared["git_commit"],
            "command": f"python -m pipeline.run --config {name}",
            "python": platform.python_version(), "ollama_version": prepared["ollama_version"],
            **{f"lib.{lib}": importlib.metadata.version(lib) for lib in LIBRARIES},
            "requirements_sha256": sha256(ROOT / "requirements.txt"),
            "dataset": "PolyAI/banking77", "dataset_revision": REVISION,
            "dataset_script": "scripts/prepare_data.py", "dataset_seed": SEED,
            "eval_version": prepared["eval_version"], "eval_sha256": prepared["eval_sha256"],
            "extended_sha256": prepared["extended_sha256"], "prompt_sha256": prepared["prompt_sha256"],
            "model_digest": prepared["model_digest"], "quantization": prepared["quantization"],
        })
        client.chat(prompt, "warm up")  # загрузка модели не входит в замер времени
        main_rows = run_cases(client, prompt, EVAL, trace=True)
        trace_id = mlflow.get_last_active_trace_id()
        extended_rows = run_cases(client, prompt, EXTENDED)

        answered = pd.DataFrame([r for r in main_rows + extended_rows if not r["rejected"]])
        metrics = {
            **compute_metrics(main_rows),
            **{f"extended_{k}": v for k, v in compute_metrics(extended_rows).items()},
            "latency_p50_ms": float(answered.latency_ms.median()),
            "latency_p95_ms": float(answered.latency_ms.quantile(0.95)),
            "input_tokens_mean": float(answered.input_tokens.mean()),
            "output_tokens_mean": float(answered.output_tokens.mean()),
            "llm_calls": len(answered),
        }
        mlflow.log_metrics(metrics)

        with (out / "answers.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in main_rows + extended_rows)
        save_matrix(extended_rows, f"{name}: 140 случаев, macro-F1 = {metrics['extended_macro_f1']:.3f}",
                    out / "confusion_matrix.png")
        write_json(out / "schema.json", SCHEMA)
        if trace := mlflow.get_trace(trace_id, flush=True):
            (out / "trace.json").write_text(
                json.dumps(json.loads(trace.to_json()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for file in ("prepare.json", "answers.jsonl", "confusion_matrix.png", "schema.json"):
            mlflow.log_artifact(str(out / file))
        mlflow.log_artifact(str(prompt_path(config)), "prompt")

    write_json(out / "evaluation.json", {"run_id": run.info.run_id, "trace_id": trace_id, "metrics": metrics})
    print(f"evaluate: {name} macro-F1={metrics['macro_f1']:.3f} "
          f"extended={metrics['extended_macro_f1']:.3f} run={run.info.run_id}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    main(p.parse_args().config)
