"""Шаг 3. Quality gate. Выход: validation.json. Код возврата 0 = выпускать, 1 = заблокировано."""
import argparse

from app.llm import OllamaClient
from pipeline.common import EVAL, RELEASE, WORK, current_version, load_yaml, read_json, releases, write_json
from pipeline.evaluate import compute_metrics, run_cases


def check(metrics: dict, gate: dict, released_f1: float | None = None) -> list[str]:
    """Причины блокировки. Пустой список = версия допущена."""
    reasons = []
    if metrics["macro_f1"] < gate["min_macro_f1"]:
        reasons.append(f"macro-F1 {metrics['macro_f1']:.3f} ниже порога {gate['min_macro_f1']:.2f}")
    if metrics["invalid_rejected"] < gate["min_invalid_rejected"]:
        reasons.append(f"отклонены не все невалидные случаи: {metrics['invalid_rejected']:.0%}")
    if metrics["invalid_answers"] > gate["max_invalid_answers"]:
        reasons.append(f"ответов в неверном формате: {metrics['invalid_answers']}")
    if released_f1 is not None and metrics["macro_f1"] < released_f1 - gate["max_drop_vs_released"] - 1e-9:
        reasons.append(f"macro-F1 {metrics['macro_f1']:.3f} хуже выпущенной версии ({released_f1:.3f})")
    return reasons


def released_f1(version: str, eval_sha256: str) -> float:
    """Качество выпущенной версии на том же eval. Если eval сменился, прогоняем её заново."""
    meta = read_json(RELEASE / version / "metadata.json")
    if meta["eval_sha256"] == eval_sha256:
        return meta["metrics"]["macro_f1"]
    client = OllamaClient(meta["model"], meta["options"], timeout=300)
    prompt = (RELEASE / version / "prompt.txt").read_text(encoding="utf-8")
    return compute_metrics(run_cases(client, prompt, EVAL))["macro_f1"]


def main(name: str) -> int:
    out = WORK / name
    if not (out / "evaluation.json").exists():
        raise SystemExit("Нет evaluation.json: сначала запустите evaluate")
    prepared, evaluation, gate = read_json(out / "prepare.json"), read_json(out / "evaluation.json"), load_yaml("gate")
    # Уже выпущенную версию с теми же входами сверяем только с порогом, не с более новой.
    repeat = any(meta["run_key"] == prepared["run_key"] for meta in releases().values())
    version = None if repeat else current_version()
    f1 = released_f1(version, prepared["eval_sha256"]) if version else None
    reasons = check(evaluation["metrics"], gate, f1)
    if prepared["config"]["compare_only"]:
        reasons.append("версия только для сравнения, выпуск не предусмотрен")
    write_json(out / "validation.json", {
        "passed": not reasons, "reasons": reasons, "run_id": evaluation["run_id"], "gate": gate,
        "metrics": evaluation["metrics"], "repeat_of_released": repeat,
        "compared_with": version, "compared_macro_f1": f1,
    })
    print("validate: PASSED" if not reasons else "validate: BLOCKED: " + "; ".join(reasons))
    return int(bool(reasons))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    raise SystemExit(main(p.parse_args().config))
