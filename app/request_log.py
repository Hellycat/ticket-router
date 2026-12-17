"""JSON-лог запросов: одна строка на запрос, в файл и в stdout. Текста обращения в нём нет."""
import json
import logging
import sys
from pathlib import Path


def open_log(path: str) -> logging.Logger:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("ticket-router.requests")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    return logger


def write(logger: logging.Logger, record: dict) -> None:
    logger.info(json.dumps(record, ensure_ascii=False))
