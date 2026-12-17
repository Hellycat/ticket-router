"""Собирает протокол запусков DAG из базы и журналов Airflow в artifacts/airflow/runs.md."""
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / ".airflow/logs/dag_id=ticket_router"
STEPS = ["prepare", "evaluate", "validate", "publish"]


def messages(path: Path) -> list[str]:
    """Строки, которые напечатал сам шаг, и последняя строка ошибки."""
    events = [json.loads(line).get("event", "") for line in path.read_text(encoding="utf-8").splitlines()]
    wanted = re.compile(r"^(prepare|evaluate|validate|publish): |^(httpx\.\w+|\w*Error|SystemExit): ")
    return [e.replace(str(ROOT), ".") for e in events if isinstance(e, str) and wanted.match(e)]


def main() -> None:
    db = sqlite3.connect(f"file:{ROOT / '.airflow/airflow.db'}?mode=ro", uri=True)
    lines = ["# Запуски DAG `ticket_router`", "",
             "Первые четыре запуска сделаны с пустыми Registry и release/, чтобы показать выпуск версий с нуля.",
             "Их run ID есть только в той временной базе. `repeat_*` выполнен на рабочем состоянии проекта.",
             "В `retry_*` адрес Ollama был недоступен на первых попытках `prepare`, затем его включили.", ""]
    for run_id, state, start, end in db.execute(
            "select run_id, state, start_date, end_date from dag_run where dag_id='ticket_router' order by start_date"):
        lines += [f"## `{run_id}`: {state}", "", f"{start[:19]} — {end[:19]} UTC", "",
                  "| Шаг | Попытка | Статус | Что напечатал шаг |", "|---|---|---|---|"]
        rows = db.execute("select task_id, try_number, state from task_instance where run_id=?", (run_id,)).fetchall()
        for task, attempt, status in sorted(rows, key=lambda r: (STEPS.index(r[0]), r[1])):
            log = LOGS / f"run_id={run_id}/task_id={task}/attempt={attempt}.log"
            text = "<br>".join(messages(log)) if log.exists() else "не запускался"
            lines.append(f"| {task} | {attempt or '—'} | {status} | {text} |")
        lines.append("")
    out = ROOT / "artifacts/airflow/runs.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Записан {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
