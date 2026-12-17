"""Вызов локальной модели через Ollama."""
import json
import os

import httpx

from app.topics import TOPICS

OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 60}
SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": "string", "enum": TOPICS}},
    "required": ["category"],
}


class OllamaClient:
    def __init__(self, model: str, options: dict | None = None,
                 base_url: str | None = None, timeout: float | None = None):
        self.model = model
        self.options = options or OPTIONS
        self._http = httpx.Client(
            base_url=base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            timeout=timeout or float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "30")))

    def info(self) -> dict:
        """Digest и версия Ollama: без них запуск нельзя связать с конкретной моделью."""
        tags = self._http.get("/api/tags").raise_for_status().json()["models"]
        found = next((m for m in tags if m["name"] == self.model), None)
        if found is None:
            raise RuntimeError(f"Модели {self.model} нет в Ollama: ollama pull {self.model}")
        return {"model": self.model, "digest": found["digest"],
                "quantization": found["details"]["quantization_level"],
                "ollama_version": self._http.get("/api/version").raise_for_status().json()["version"]}

    def chat(self, prompt: str, text: str) -> dict:
        body = {"model": self.model, "stream": False, "format": SCHEMA, "options": self.options,
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}]}
        if not self.model.startswith("mistral"):  # у этой модели нет режима рассуждений
            body["think"] = False
        answer = self._http.post("/api/chat", json=body).raise_for_status().json()
        return {"raw": answer["message"]["content"], "input_tokens": answer.get("prompt_eval_count"),
                "output_tokens": answer.get("eval_count")}

    def unload(self) -> None:
        self._http.post("/api/generate", json={"model": self.model, "keep_alive": 0})


def parse_category(raw: str) -> str | None:
    """Тема из ответа модели или None, если формат неверный."""
    try:
        category = json.loads(raw)["category"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    return category if category in TOPICS else None
