"""Все шаги подряд без Airflow: python -m pipeline.run --config baseline"""
import argparse

from pipeline import evaluate, prepare, publish, validate


def main(name: str) -> int:
    prepare.main(name)
    evaluate.main(name)
    if code := validate.main(name):
        return code
    publish.main(name)
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    raise SystemExit(main(p.parse_args().config))
