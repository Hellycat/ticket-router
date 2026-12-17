"""Скачивает Banking77 фиксированной ревизии и собирает наборы проекта.

train -> data/dev_models.csv     70, выбор модели
train -> data/dev_threshold.csv 140, выбор порога (не пересекается с dev_models)
test  -> eval/eval.csv           20, gate
test  -> eval/eval_extended.csv 140, только отчёт (не пересекается с eval)
"""
import hashlib
import random
import sys
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.topics import LABELS, TOPICS

REVISION = "1846984189f2bc0ac51c6fc3a600fa9e1714e0c6"
SHA256 = {
    "train": "8dc89b87a188509c42cce5a086e8f7c1ff4a225bdd9ae3f23e6cdfa5806e363a",
    "test": "1f40f777c33f0edfa6c530ff84fe2878db6490838c12d22d036f626948905341",
}
SEED = 42

# Первые два однозначных случая каждой темы в порядке random.Random(f"eval-1.0.0-{тема}").
# Пропущенные и причины: eval/rubric.md.
NORMAL = [21, 6, 303, 290, 383, 373, 1823, 1833, 1602, 1625, 2107, 2116, 2035, 3028]
# Выбраны вручную: формулировка близка к соседней теме.
BORDERLINE = [395, 1835, 2106]
INVALID = [("invalid-empty", ""), ("invalid-spaces", "   "), ("invalid-long", "a" * 1001)]


def load(split: str) -> pd.DataFrame:
    path = ROOT / f"data/raw/{split}.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/datasets/PolyAI/banking77/resolve/{REVISION}/data/{split}-00000-of-00001.parquet"
        path.write_bytes(httpx.get(url, follow_redirects=True, timeout=60).raise_for_status().content)
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256[split]:
        raise SystemExit(f"Хеш {path} не совпал: удалите файл и повторите")
    df = pd.read_parquet(path)
    df["text"] = df.text.str.strip()
    df["expected"] = df.label.map(LABELS).fillna("other")
    df["id"] = [f"{split}-{i}" for i in df.index]
    return df


def sample(df: pd.DataFrame, per_topic: int, rng: random.Random) -> pd.DataFrame:
    ids = [i for topic in TOPICS for i in rng.sample(list(df.index[df.expected == topic]), per_topic)]
    return df.loc[ids]


def save(df: pd.DataFrame, path: str) -> None:
    (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(ROOT / path, index=False, lineterminator="\n")
    print(f"{path}: {len(df)}")


def main() -> None:
    train, test = load("train"), load("test")
    key = lambda s: s.str.lower()
    columns = ["id", "text", "expected"]

    rng = random.Random(SEED)
    dev_models = sample(train, 10, rng)
    dev_threshold = sample(train.drop(dev_models.index), 20, rng)
    save(dev_models[columns], "data/dev_models.csv")
    save(dev_threshold[columns], "data/dev_threshold.csv")

    test = test[~key(test.text).isin(set(key(train.text)))]  # повторы из train в оценку не берём
    valid = test.loc[NORMAL + BORDERLINE, columns].assign(
        case_type=["normal"] * len(NORMAL) + ["borderline"] * len(BORDERLINE), expected_behavior="predict")
    invalid = pd.DataFrame(INVALID, columns=["id", "text"]).assign(
        expected="", case_type="invalid", expected_behavior="reject")
    save(pd.concat([valid, invalid]), "eval/eval.csv")
    rest = test[~key(test.text).isin(set(key(valid.text)))]
    save(sample(rest, 20, random.Random(SEED))[columns], "eval/eval_extended.csv")


if __name__ == "__main__":
    main()
