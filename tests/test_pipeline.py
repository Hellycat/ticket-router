"""Полный цикл с подменной LLM во временных папках."""
import json

import pandas as pd
import pytest

from app.llm import parse_category
from pipeline import common, evaluate, prepare, publish, rollback, run, validate

GATE = common.load_yaml("gate")
GOOD = {"macro_f1": 0.9, "invalid_rejected": 1.0, "invalid_answers": 0}


class FakeOllama:
    """Отвечает верно, но ошибается на доле случаев, которая зависит от промпта."""
    calls: list[str] = []

    def __init__(self, model, options=None, **kwargs):
        self.model = model
        frames = [pd.read_csv(common.ROOT / p, keep_default_na=False) for p in (common.EVAL, common.EXTENDED)]
        self.answers = {t.strip(): e for df in frames for t, e in zip(df.text, df.expected)}

    def info(self):
        return {"model": self.model, "digest": "fake", "quantization": "none", "ollama_version": "fake"}

    def chat(self, prompt, text):
        self.calls.append(text)
        period = 1 if "card_arrival: a card payment" in prompt else 8 if "only" not in prompt and len(prompt) < 400 else 0
        category = self.answers.get(text, "other")
        if period and len(self.calls) % period == 0:
            category = "card_arrival" if category == "other" else "other"
        return {"raw": json.dumps({"category": category}), "input_tokens": 10, "output_tokens": 5}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_DIRTY", "1")
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    for module in (common, prepare, evaluate, validate, publish, rollback):
        for name, value in [("WORK", tmp_path / "work"), ("RELEASE", tmp_path / "release"), ("TRACKING_URI", uri)]:
            if hasattr(module, name):
                monkeypatch.setattr(module, name, value)
        if hasattr(module, "OllamaClient"):
            monkeypatch.setattr(module, "OllamaClient", FakeOllama)
    FakeOllama.calls = []
    return tmp_path


@pytest.mark.parametrize("metrics, released", [
    ({**GOOD, "macro_f1": GATE["min_macro_f1"] - 0.01}, None),
    ({**GOOD, "invalid_rejected": 0.5}, None),
    ({**GOOD, "invalid_answers": 1}, None),
    (GOOD, 0.95),
])
def test_gate_blocks(metrics, released):
    assert validate.check(metrics, GATE, released)


def test_gate_passes():
    assert validate.check(GOOD, GATE, 0.9) == []
    assert validate.check({**GOOD, "macro_f1": GATE["min_macro_f1"]}, GATE) == []


@pytest.mark.parametrize("raw", ["", "card_arrival", "[]", "{}", '{"category": "loan"}', '{"category": null}'])
def test_bad_answer_is_not_a_category(raw):
    assert parse_category(raw) is None


def test_lifecycle(project):
    with pytest.raises(SystemExit):
        publish.main("baseline")  # без валидации нельзя

    assert run.main("baseline") == 0 and common.read_json(project / "release/current.json") == {"version": "v1"}
    assert run.main("candidate") == 0 and common.read_json(project / "release/current.json") == {"version": "v2"}
    assert not [t for t in FakeOllama.calls if not t.strip() or len(t) > 1000]  # невалидные до LLM не дошли

    # Плохая версия заблокирована, прямой вызов publish тоже не проходит.
    assert run.main("degraded") == 1
    with pytest.raises(SystemExit):
        publish.main("degraded")
    assert run.main("light") == 1

    # Повтор старой версии проходит, но не создаёт дубль и не меняет текущую.
    before = (project / "release/v1/metadata.json").read_bytes()
    assert run.main("baseline") == 0
    assert (project / "release/v1/metadata.json").read_bytes() == before
    assert sorted(p.name for p in (project / "release").iterdir()) == ["current.json", "v1", "v2"]
    assert common.read_json(project / "release/current.json") == {"version": "v2"}

    rollback.main("v1")
    assert common.read_json(project / "release/current.json") == {"version": "v1"}
    with pytest.raises(SystemExit):
        rollback.main("v7")


def test_registry_is_restored_after_clone(project, monkeypatch):
    run.main("baseline"), run.main("candidate")
    monkeypatch.setattr(rollback, "TRACKING_URI", f"sqlite:///{project}/fresh.db")
    rollback.main("v1")
    assert publish.find_prompt(common.read_json(project / "release/v2/metadata.json")["run_key"]) == 2


def test_changed_prompt_is_not_published(project):
    prepare.main("baseline"), evaluate.main("baseline"), validate.main("baseline")
    path = project / "work/baseline/prepare.json"
    common.write_json(path, common.read_json(path) | {"prompt_sha256": "other"})
    with pytest.raises(SystemExit):
        publish.main("baseline")
