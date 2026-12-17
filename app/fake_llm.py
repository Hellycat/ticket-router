"""Подменная LLM для тестов и CI. Проверяет код сервиса, но не качество ответов."""
import json


class FakeClient:
    def __init__(self, model: str, digest: str):
        self.model, self.digest = model, digest

    def info(self) -> dict:
        return {"model": self.model, "digest": self.digest}

    def chat(self, prompt: str, text: str) -> dict:
        category = "declined_card_payment" if "declined" in text.lower() else "other"
        return {"raw": json.dumps({"category": category}), "input_tokens": 0, "output_tokens": 0}
