"""Записывает проверку оператора: python scripts/feedback.py <request_id> <верная тема>

Верные ответы тоже записываются, иначе доля ошибок будет завышена.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.topics import TOPICS  # noqa: E402


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def save(request_id: str, topic: str, log: Path, feedback: Path) -> str:
    if topic not in TOPICS:
        raise SystemExit(f"Неизвестная тема {topic}. Доступны: {', '.join(TOPICS)}")
    answer = next((r for r in read_jsonl(log) if r["request_id"] == request_id and r.get("category")), None)
    if answer is None:
        raise SystemExit(f"Ответа с request_id {request_id} нет в {log}")
    feedback.parent.mkdir(parents=True, exist_ok=True)
    record = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "request_id": request_id, "correct_category": topic}
    with feedback.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return "ответ верный" if answer["category"] == topic else f"исправлено: {answer['category']} -> {topic}"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("request_id")
    p.add_argument("topic")
    p.add_argument("--log", type=Path, default=ROOT / "logs/requests.jsonl")
    p.add_argument("--feedback", type=Path, default=ROOT / "logs/feedback.jsonl")
    a = p.parse_args()
    print(save(a.request_id, a.topic, a.log, a.feedback))
