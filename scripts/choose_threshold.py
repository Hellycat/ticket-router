"""Порог gate по data/dev_threshold.csv (train). Eval не используется.

Правило записано до замера: берём accuracy baseline минус две стандартные ошибки для 17 случаев eval,
округляем вниз до 0,05, но не опускаемся ниже 0,60.
"""
import json
import math

from measure import ROOT, OllamaClient, measure

MODEL, MINIMUM, EVAL_CASES = "qwen3.8:27b-q4_K_M", 0.60, 17
OUT = ROOT / "artifacts/threshold"

client = OllamaClient(MODEL, timeout=300)
client.chat("Reply with JSON.", "warm up")
results = {p: measure(client, p, "data/dev_threshold.csv", OUT / f"{p}.jsonl")
           for p in ["baseline", "candidate", "degraded"]}
for name, r in results.items():
    print(f"{name:10} F1={r['macro_f1']:.3f} accuracy={r['accuracy']:.3f} p95={r['latency_p95_ms']} мс")
p = results["baseline"]["accuracy"]
lower = p - 2 * math.sqrt(p * (1 - p) / EVAL_CASES)
threshold = max(MINIMUM, math.floor(lower * 20) / 20)
print(f"нижняя граница baseline = {lower:.3f}, порог = {threshold:.2f}")
(OUT / "summary.json").write_text(json.dumps(
    {"threshold": threshold, "baseline_lower_bound": round(lower, 4), "results": results},
    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
