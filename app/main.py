"""Сервис: POST /predict, GET /health, GET /version."""
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.fake_llm import FakeClient
from app.llm import OllamaClient, parse_category
from app.release import Release, load_release
from app.request_log import open_log, write
from app.settings import Settings
from app.validation import clean_text


class PredictRequest(BaseModel):
    text: str


class PredictResponse(BaseModel):
    category: str
    model_version: str
    request_id: str


def make_client(settings: Settings, release: Release):
    """Клиент LLM. Чужая модель запрещена: номер версии в ответе был бы неверным."""
    model, digest = release.meta["model"], release.meta["model_digest"]
    if settings.ollama_model and settings.ollama_model != model:
        raise RuntimeError(f"OLLAMA_MODEL={settings.ollama_model}, а {release.version} выпущена с {model}")
    if settings.llm_adapter == "fake":
        return FakeClient(model, digest)
    if settings.llm_adapter != "ollama":
        raise RuntimeError(f"Неизвестный LLM_ADAPTER: {settings.llm_adapter}")
    return OllamaClient(model, release.meta["options"], settings.ollama_base_url, float(settings.ollama_timeout))


def ollama_status(client, release: Release) -> str:
    try:
        info = client.info()
    except httpx.HTTPError:
        return "unavailable"
    except RuntimeError:
        return "model_not_found"
    return "ok" if info["digest"] == release.meta["model_digest"] else "wrong_model_digest"


def create_app(settings: Settings | None = None, client=None) -> FastAPI:
    settings = settings or Settings()
    release = load_release(Path(settings.release_dir), settings.release_version)
    client = client or make_client(settings, release)
    # Выключенная Ollama запуску не мешает: сервис поднимется, а /health покажет причину.
    if ollama_status(client, release) == "wrong_model_digest":
        raise RuntimeError(f"Модель в Ollama отличается от той, с которой выпущена {release.version}")
    log = open_log(settings.log_file)
    max_length = int(settings.max_text_length)
    app = FastAPI(title="Ticket Router", version=release.version)

    @app.middleware("http")
    async def track(request: Request, call_next):
        """request_id для каждого ответа и строка лога для каждого /predict."""
        start = time.perf_counter()
        request.state.request_id = request_id = uuid.uuid4().hex
        request.state.log = {}
        try:
            response = await call_next(request)
        except Exception as error:  # только тип: в сообщении ошибки может оказаться текст клиента
            request.state.log["error"] = type(error).__name__
            response = JSONResponse({"detail": "Внутренняя ошибка", "request_id": request_id}, 500)
        response.headers["X-Request-ID"] = request_id
        if request.url.path == "/predict":
            write(log, {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                        "request_id": request_id, "version": release.version, "status": response.status_code,
                        "latency_ms": round((time.perf_counter() - start) * 1000), **request.state.log})
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        request.state.log["error"] = error.detail
        return JSONResponse({"detail": error.detail, "request_id": request.state.request_id}, error.status_code)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, error: RequestValidationError):
        """Стандартный ответ FastAPI возвращает присланные данные, поэтому он заменён."""
        return await http_error(request, HTTPException(422, "Нужен JSON вида {\"text\": \"...\"}"))

    @app.post("/predict", response_model=PredictResponse)
    def predict(body: PredictRequest, request: Request):
        request.state.log["text_length"] = len(body.text)
        try:
            text = clean_text(body.text, max_length)
        except ValueError as error:
            raise HTTPException(422, str(error))
        try:
            answer = client.chat(release.prompt, text)
        except httpx.TimeoutException:
            raise HTTPException(504, "LLM не ответила вовремя")
        except httpx.HTTPError:
            raise HTTPException(503, "LLM недоступна")
        except (KeyError, ValueError):
            raise HTTPException(502, "LLM вернула ответ в неверном формате")
        request.state.log |= {k: answer[k] for k in ("input_tokens", "output_tokens")}
        category = parse_category(answer["raw"])
        if category is None:
            raise HTTPException(502, "LLM вернула ответ в неверном формате")
        request.state.log["category"] = category
        return PredictResponse(category=category, model_version=release.version,
                               request_id=request.state.request_id)

    @app.get("/health")
    def health():
        """200, если сервис может отвечать на запросы, иначе 503 с причиной."""
        status = ollama_status(client, release)
        return JSONResponse({"status": "ok" if status == "ok" else "degraded", "llm": status},
                            200 if status == "ok" else 503)

    @app.get("/version")
    def version():
        keys = ("model", "model_digest", "prompt_sha256", "run_id", "git_commit", "eval_version")
        return {"model_version": release.version, **{k: release.meta[k] for k in keys},
                "llm_adapter": settings.llm_adapter}

    return app
