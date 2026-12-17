"""Учебный поток запросов к запущенному сервису для проверки логов и сводки.

Отправляет 95 обращений из расширенного набора и 5 пустых, затем записывает проверку 50 случайных
ответов. Роль оператора играют метки датасета.
"""
import argparse
import random
import sys
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.feedback import save  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--log", type=Path, default=ROOT / "logs/requests.jsonl")
    p.add_argument("--feedback", type=Path, default=ROOT / "logs/feedback.jsonl")
    a = p.parse_args()
    rng = random.Random(42)
    cases = pd.read_csv(ROOT / "eval/eval_extended.csv").sample(95, random_state=42)
    requests = [*zip(cases.text, cases.expected), *[("", None)] * 5]
    rng.shuffle(requests)
    answered = []
    with httpx.Client(base_url=a.url, timeout=60) as http:
        for text, expected in requests:
            response = http.post("/predict", json={"text": text})
            if response.status_code == 200:
                answered.append((response.json()["request_id"], expected))
    for request_id, expected in rng.sample(answered, min(50, len(answered))):
        save(request_id, expected, a.log, a.feedback)
    print(f"Отправлено {len(requests)}, ответов с темой {len(answered)}")
