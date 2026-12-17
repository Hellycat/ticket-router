"""Откат на выпущенную версию: python -m pipeline.rollback --to v1"""
import argparse

import mlflow

from pipeline.common import TRACKING_URI, current_version, releases
from pipeline.publish import activate, sync_registry


def main(version: str) -> None:
    available = [f"v{n}" for n in releases()]
    if version not in available:
        raise SystemExit(f"Версии {version} нет. Доступны: {available}")
    old = current_version()
    mlflow.set_tracking_uri(TRACKING_URI)
    sync_registry()
    activate(version)
    print(f"rollback: {old} -> {version}. Перезапустите сервис и выполните smoke-test")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--to", required=True)
    main(p.parse_args().to)
