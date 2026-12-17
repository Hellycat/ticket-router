"""Gate для CI должен замечать изменения, сделанные без нового прогона."""
import json
import shutil

import pytest

from pipeline import common
from scripts import check_release


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for folder in ("app", "pipeline", "configs", "prompts", "eval", "release", "artifacts/runs"):
        shutil.copytree(common.ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(common, "RELEASE", tmp_path / "release")
    return tmp_path


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_repository_is_valid(repo):
    assert check_release.main() == 0


@pytest.mark.parametrize("file, old, new", [
    ("prompts/candidate.txt", "Reply with JSON", "Answer with JSON"),
    ("configs/candidate.yaml", "qwen3.8:27b-q4_K_M", "other:1b"),
    ("eval/eval.csv", "card_arrival", "other"),
    ("release/v2/prompt.txt", "Reply with JSON", "Answer with JSON"),
    ("release/current.json", "v2", "v9"),
    ("configs/gate.yaml", "min_macro_f1: 0.60", "min_macro_f1: 0.99"),
    ("artifacts/runs/candidate/evaluation.json", '"macro_f1": 0.95', '"macro_f1": 0.99'),
])
def test_change_without_new_run_fails(repo, file, old, new):
    replace(repo / file, old, new)
    assert check_release.main() == 1


def test_edited_answer_fails(repo):
    path = repo / "artifacts/runs/candidate/answers.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[0]["raw"] = '{"category": "other"}'
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert check_release.main() == 1
