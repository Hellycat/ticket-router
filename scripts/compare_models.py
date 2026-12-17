"""Сравнивает локальные модели на data/dev_models.csv (train). Сырые ответы: artifacts/model_comparison/."""
import json
import subprocess

from measure import ROOT, OllamaClient, measure

MODELS = ["granite4.2:8b", "mistral-small3.2:24b", "qwen3.8:27b-q4_K_M", "gemma4:26b", "gemma4:31b", "qwen3.6:35b"]
OUT = ROOT / "artifacts/model_comparison"


def gpu_memory_mib() -> int | None:
    try:
        return int(subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0])
    except (OSError, subprocess.CalledProcessError):
        return None


summary = []
for model in MODELS:
    client = OllamaClient(model, timeout=300)
    client.chat("Reply with JSON.", "warm up")  # загрузка модели не входит в замер времени
    memory = gpu_memory_mib()
    for prompt in ["baseline", "candidate"]:
        name = f"{model.replace(':', '_')}_{prompt}.jsonl"
        result = measure(client, prompt, "data/dev_models.csv", OUT / name) | {"gpu_memory_total_mib": memory}
        summary.append(result)
        print(f"{model:24} {prompt:10} F1={result['macro_f1']:.3f} bad={result['invalid_answers']} "
              f"p50={result['latency_p50_ms']} p95={result['latency_p95_ms']} мс, GPU={memory} МиБ", flush=True)
    client.unload()
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
