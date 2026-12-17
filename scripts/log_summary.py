"""Сводка логов по версиям и сравнение с порогами из configs/monitoring.yaml."""
import argparse
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.feedback import read_jsonl  # noqa: E402


def level(value: float, limits: dict) -> str:
    if value > limits["rollback"]:
        return "ОТКАТ, если причина в версии"
    return "РАЗОБРАТЬСЯ" if value > limits["investigate"] else "норма"


def summarize(requests: list[dict], feedback: list[dict], config: dict) -> dict[str, dict]:
    """Показатели по каждой версии. Повторная проверка одного ответа заменяет прежнюю."""
    correct = {}
    for item in feedback:
        correct.pop(item["request_id"], None)  # последняя проверка встаёт в конец окна
        correct[item["request_id"]] = item["correct_category"]
    answers = {r["request_id"]: r for r in requests if r.get("category")}

    result = {}
    for version in sorted({r["version"] for r in requests}):
        window = [r for r in requests if r["version"] == version][-config["requests_window"]:]
        reached_llm = [r["latency_ms"] for r in window if r["status"] != 422]
        checked = [answers[i]["category"] != topic for i, topic in correct.items()
                   if i in answers and answers[i]["version"] == version][-config["feedback_window"]:]
        signals = {"errors_5xx": (sum(r["status"] >= 500 for r in window) / len(window), len(window),
                                  config["requests_window"])}
        if reached_llm:
            signals["latency_p95_ms"] = (float(np.percentile(reached_llm, 95)), len(window),
                                         config["requests_window"])
        if checked:
            signals["corrections"] = (sum(checked) / len(checked), len(checked), config["feedback_window"])
        result[version] = {
            "requests": len(window), "rejected_422": sum(r["status"] == 422 for r in window),
            "tokens": sum((r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in window),
            "signals": {name: {"value": value, "count": count, "full_window": count >= size,
                               "level": level(value, config[name])}
                        for name, (value, count, size) in signals.items()}}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--log", type=Path, default=ROOT / "logs/requests.jsonl")
    p.add_argument("--feedback", type=Path, default=ROOT / "logs/feedback.jsonl")
    a = p.parse_args()
    config = yaml.safe_load((ROOT / "configs/monitoring.yaml").read_text(encoding="utf-8"))
    for version, data in summarize(read_jsonl(a.log), read_jsonl(a.feedback), config).items():
        print(f"{version}: запросов {data['requests']}, отклонено 422: {data['rejected_422']}, "
              f"токенов {data['tokens']}")
        for name, s in data["signals"].items():
            value = f"{s['value']:.0f} мс" if name == "latency_p95_ms" else f"{s['value']:.1%}"
            note = "" if s["full_window"] else f" (окно не заполнено: {s['count']})"
            print(f"  {name}: {value} — {s['level']}{note}")
