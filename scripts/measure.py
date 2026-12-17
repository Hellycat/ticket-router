"""Прогон промпта на размеченном наборе: общая часть для выбора модели и порога."""
import hashlib
import json
import sys
import time
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.llm import OPTIONS, OllamaClient, parse_category
from app.topics import TOPICS


def measure(client: OllamaClient, prompt_name: str, dataset: str, out: Path) -> dict:
    prompt_file, data_file = ROOT / f"prompts/{prompt_name}.txt", ROOT / dataset
    prompt, rows = prompt_file.read_text(encoding="utf-8"), []
    for case in pd.read_csv(data_file).itertuples():
        start = time.perf_counter()
        answer = client.chat(prompt, case.text)
        rows.append({"id": case.id, "expected": case.expected, "predicted": parse_category(answer["raw"]),
                     "latency_ms": round((time.perf_counter() - start) * 1000), **answer})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    df = pd.DataFrame(rows)
    predicted = df.predicted.fillna("INVALID")
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    return {**client.info(), "prompt": prompt_name, "prompt_sha256": digest(prompt_file),
            "dataset": dataset, "dataset_sha256": digest(data_file), "cases": len(df), "options": OPTIONS,
            "macro_f1": round(f1_score(df.expected, predicted, labels=TOPICS, average="macro", zero_division=0), 4),
            "accuracy": round(accuracy_score(df.expected, predicted), 4),
            "invalid_answers": int(df.predicted.isna().sum()),
            "latency_p50_ms": int(df.latency_ms.median()), "latency_p95_ms": int(df.latency_ms.quantile(0.95)),
            "input_tokens_mean": round(df.input_tokens.mean()), "raw_answers": out.name}
