"""Quality gate для CI: проверяет выпуск по сохранённым ответам модели, без LLM и GPU.

Падает, если:
- промпт, модель, параметры, eval или код оценки изменили, а новый прогон не сохранили;
- метрики из отчёта не получаются из сохранённых ответов;
- решение gate отличается от записанного или выпущенная версия его не проходит.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.llm import parse_category
from app.release import load_release
from pipeline import common
from pipeline.evaluate import compute_metrics
from pipeline.validate import check


def current_key(name: str, digest: str) -> str:
    """run_key для файлов, которые сейчас лежат в репозитории. Digest модели берём из прогона."""
    config, root = common.load_yaml(name), common.ROOT
    return common.run_key({
        "prompt_sha256": common.sha256(common.prompt_path(config)),
        "model": config["model"], "model_digest": digest, "options": config["options"],
        "eval_sha256": common.sha256(root / common.EVAL), "extended_sha256": common.sha256(root / common.EXTENDED),
        "code_sha256": common.sha256(*(root / f for f in common.CODE_FILES)),
    })


def recompute(folder: Path) -> dict:
    """Метрики из сырых ответов. Верные темы берём из eval, а не из файла с ответами."""
    saved = [json.loads(line) for line in (folder / "answers.jsonl").read_text(encoding="utf-8").splitlines()]
    metrics = {}
    for dataset, prefix in ((common.EVAL, ""), (common.EXTENDED, "extended_")):
        cases = pd.read_csv(common.ROOT / dataset, keep_default_na=False).to_dict("records")
        answers = {a["id"]: a for a in saved if a["dataset"] == dataset}
        if set(answers) != {c["id"] for c in cases}:
            raise ValueError(f"ответы не совпадают со случаями из {dataset}")
        rows = [{"expected": c["expected"], "case_type": c.get("case_type", "extended"),
                 "rejected": answers[c["id"]]["rejected"],
                 "predicted": parse_category(answers[c["id"]].get("raw", ""))} for c in cases]
        metrics |= {prefix + k: v for k, v in compute_metrics(rows).items()}
    return metrics


def check_run(name: str) -> tuple[list[str], dict]:
    """Ошибки сохранённого прогона и его пересчитанные метрики."""
    folder = common.ROOT / "artifacts/runs" / name
    prepared = common.read_json(folder / "prepare.json")
    if current_key(name, prepared["model_digest"]) != prepared["run_key"]:
        return [f"{name}: входы изменились после прогона, запустите pipeline заново"], {}
    try:
        metrics = recompute(folder)
    except ValueError as error:
        return [f"{name}: {error}"], {}
    errors = []
    reported = common.read_json(folder / "evaluation.json")["metrics"]
    errors += [f"{name}: {k} в отчёте {reported[k]}, по ответам {v}"
               for k, v in metrics.items() if abs(reported[k] - v) > 1e-9]
    validation = common.read_json(folder / "validation.json")
    blocked = bool(check(metrics, common.load_yaml("gate"), validation["compared_macro_f1"])
                   or common.load_yaml(name)["compare_only"])
    if blocked == validation["passed"]:
        errors.append(f"{name}: решение gate не совпадает с записанным")
    print(f"{name}: macro-F1 {metrics['macro_f1']:.3f}, {'заблокирована' if blocked else 'допущена'}")
    return errors, metrics


def main() -> int:
    errors, runs = [], {}
    for folder in sorted((common.ROOT / "artifacts/runs").glob("*/")):
        problems, runs[folder.name] = check_run(folder.name)
        errors += problems
    for number, meta in common.releases().items():
        try:
            load_release(common.RELEASE, f"v{number}")
        except RuntimeError as error:
            errors.append(str(error))
        metrics = runs.get(meta["config_name"])
        if not metrics:
            errors.append(f"v{number}: нет годного сохранённого прогона {meta['config_name']}")
            continue
        saved = common.read_json(common.ROOT / "artifacts/runs" / meta["config_name"] / "prepare.json")
        if saved["run_key"] != meta["run_key"]:
            errors.append(f"v{number}: сохранённый прогон сделан с другими входами")
        errors += [f"v{number}: {reason}" for reason in check(metrics, common.load_yaml("gate"))]
    if common.current_version() not in [f"v{n}" for n in common.releases()]:
        errors.append("release/current.json указывает на несуществующую версию")
    print("\n".join(f"ОШИБКА {e}" for e in errors) or f"Выпуск {common.current_version()} проверен")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
