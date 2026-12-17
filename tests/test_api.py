"""Сервис с подменной LLM."""
import json

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from app.fake_llm import FakeClient
from app.main import create_app
from app.release import load_release
from app.settings import ROOT, Settings
from scripts.feedback import read_jsonl, save
from scripts.log_summary import summarize

RELEASE = load_release(ROOT / "release")
SECRET = "my secret text 4242"


class StubClient(FakeClient):
    """Считает вызовы, возвращает заданный ответ или бросает ошибку."""

    def __init__(self, raw='{"category": "card_arrival"}', error=None, digest=RELEASE.meta["model_digest"]):
        super().__init__(RELEASE.meta["model"], digest)
        self.raw, self.error, self.calls = raw, error, []

    def info(self):
        if self.error:
            raise self.error
        return super().info()

    def chat(self, prompt, text):
        self.calls.append((prompt, text))
        if self.error:
            raise self.error
        return {"raw": self.raw, "input_tokens": 200, "output_tokens": 14}


@pytest.fixture
def start(tmp_path, monkeypatch):
    for name in ("OLLAMA_MODEL", "LLM_ADAPTER", "RELEASE_VERSION", "RELEASE_DIR", "MAX_TEXT_LENGTH"):
        monkeypatch.delenv(name, raising=False)
    log = tmp_path / "requests.jsonl"

    def make(client=None, **settings):
        app = create_app(Settings(log_file=str(log), **settings), client)
        return TestClient(app, raise_server_exceptions=False), lambda: read_jsonl(log)
    return make


def test_health_and_version(start):
    api, _ = start(StubClient())
    assert api.get("/health").json() == {"status": "ok", "llm": "ok"}
    body = api.get("/version").json()
    assert body["model_version"] == RELEASE.version
    assert body["run_id"] == RELEASE.meta["run_id"] and body["prompt_sha256"] == RELEASE.meta["prompt_sha256"]


def test_health_when_ollama_is_down(start):
    api, _ = start(StubClient(error=httpx.ConnectError("no")))
    response = api.get("/health")
    assert response.status_code == 503 and response.json()["llm"] == "unavailable"


def test_predict(start):
    client = StubClient()
    api, log = start(client)
    response = api.post("/predict", json={"text": f"  {SECRET}  "})
    body = response.json()
    assert response.status_code == 200
    assert body["category"] == "card_arrival" and body["model_version"] == RELEASE.version
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert client.calls == [(RELEASE.prompt, SECRET)]
    record, = log()
    assert record["request_id"] == body["request_id"] and record["version"] == RELEASE.version
    assert record["status"] == 200 and record["input_tokens"] == 200 and record["text_length"] == len(SECRET) + 4


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "   "}, {"text": "a" * 1001}, {"text": None}, {}, [SECRET]])
def test_invalid_input_does_not_reach_llm(start, body):
    client = StubClient()
    api, log = start(client)
    response = api.post("/predict", json=body)
    assert response.status_code == 422 and response.json()["request_id"]
    assert client.calls == [] and log()[0]["status"] == 422


def test_limit_is_inclusive(start):
    api, _ = start(StubClient())
    assert api.post("/predict", json={"text": "a" * 1000}).status_code == 200


@pytest.mark.parametrize("client, status", [
    (StubClient(raw="not json"), 502),
    (StubClient(raw='{"category": "loan"}'), 502),
    (StubClient(error=httpx.ConnectError(SECRET)), 503),
    (StubClient(error=httpx.ReadTimeout(SECRET)), 504),
])
def test_llm_failures(start, client, status):
    api, log = start(client)
    response = api.post("/predict", json={"text": SECRET})
    assert response.status_code == status and log()[0]["status"] == status


def test_text_never_leaks(start):
    """Ни в логе, ни в ответе об ошибке, даже если сбой непредвиденный."""
    client = StubClient()
    api, log = start(client)
    responses = [api.post("/predict", json={"text": SECRET}), api.post("/predict", json={"text": [SECRET]}),
                 api.post("/predict", content=SECRET)]
    client.error = AttributeError(SECRET)
    responses.append(api.post("/predict", json={"text": SECRET}))
    assert [r.status_code for r in responses] == [200, 422, 422, 500]
    assert SECRET not in json.dumps(log()) and not any(SECRET in r.text for r in responses)
    assert responses[-1].json()["request_id"] == log()[-1]["request_id"]


def test_wrong_model_is_refused(start):
    with pytest.raises(RuntimeError):
        start(ollama_model="other:1b")
    with pytest.raises(RuntimeError):
        start(StubClient(digest="other"))
    with pytest.raises(RuntimeError):
        start(llm_adapter="typo")


def test_version_is_selected_by_setting(start):
    api, _ = start(llm_adapter="fake", release_version="v1")
    assert api.get("/version").json()["model_version"] == "v1"
    assert api.post("/predict", json={"text": "payment declined"}).json()["model_version"] == "v1"
    with pytest.raises(RuntimeError):
        start(llm_adapter="fake", release_version="v99")


def test_changed_prompt_is_refused(tmp_path):
    folder = tmp_path / "v1"
    folder.mkdir()
    (folder / "prompt.txt").write_text("changed")
    (folder / "metadata.json").write_text('{"prompt_sha256": "original"}')
    with pytest.raises(RuntimeError):
        load_release(tmp_path, "v1")


def test_feedback_and_summary(start, tmp_path):
    api, log = start(StubClient())
    ids = [api.post("/predict", json={"text": "hi"}).json()["request_id"] for _ in range(4)]
    api.post("/predict", json={"text": ""})
    log_file, feedback = tmp_path / "requests.jsonl", tmp_path / "feedback.jsonl"
    save(ids[0], "card_arrival", log_file, feedback)
    save(ids[1], "card_arrival", log_file, feedback)
    save(ids[1], "other", log_file, feedback)  # оператор передумал: считается последняя проверка
    for bad in [("missing", "other"), (ids[0], "loan")]:
        with pytest.raises(SystemExit):
            save(*bad, log_file, feedback)

    config = yaml.safe_load((ROOT / "configs/monitoring.yaml").read_text())
    data = summarize(log(), read_jsonl(feedback), config)[RELEASE.version]
    assert data["requests"] == 5 and data["rejected_422"] == 1
    assert data["signals"]["corrections"]["value"] == 0.5 and data["signals"]["corrections"]["count"] == 2


@pytest.mark.parametrize("failed, expected", [(2, "норма"), (3, "РАЗОБРАТЬСЯ"), (11, "ОТКАТ, если причина в версии")])
def test_error_thresholds(failed, expected):
    config = yaml.safe_load((ROOT / "configs/monitoring.yaml").read_text())
    rows = [{"request_id": str(i), "version": "v1", "latency_ms": 100, "status": 503 if i < failed else 200}
            for i in range(100)]
    signal = summarize(rows, [], config)["v1"]["signals"]["errors_5xx"]
    assert signal["level"] == expected and signal["full_window"]
