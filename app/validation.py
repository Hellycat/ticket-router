"""Правило допустимого ввода. Одно и то же для сервиса и для eval."""
MAX_TEXT_LENGTH = 1000


def clean_text(text: str, max_length: int = MAX_TEXT_LENGTH) -> str:
    text = text.strip()
    if not text:
        raise ValueError("Текст обращения пуст")
    if len(text) > max_length:
        raise ValueError(f"Текст длиннее {max_length} символов")
    return text
