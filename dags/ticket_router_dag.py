"""DAG ticket_router: prepare -> evaluate -> validate -> publish.

Каждый шаг - команда в окружении проекта: зависимости Airflow и проекта не смешиваются.
Если gate не пройден, validate завершается с кодом 1 и publish не запускается.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

ROOT = Path(__file__).resolve().parents[1]
PYTHON = os.getenv("PROJECT_PYTHON", str(ROOT / ".venv/bin/python"))


def step(name: str, retries: int) -> BashOperator:
    return BashOperator(
        task_id=name,
        bash_command=f'"{PYTHON}" -m pipeline.{name} --config "$CONFIG"',
        env={"CONFIG": "{{ params.config }}"}, append_env=True, cwd=str(ROOT),
        retries=retries, retry_delay=timedelta(seconds=int(os.getenv("RETRY_DELAY_SECONDS", "30"))),
        execution_timeout=timedelta(minutes=15))


with DAG(
    dag_id="ticket_router",
    description="Оценка и выпуск версии классификатора обращений",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,  # запуски одной версии пишут в одну папку work/<config>
    params={"config": Param("candidate", enum=["baseline", "candidate", "degraded", "light"],
                            description="Какую версию оценить")},
    tags=["llm"],
) as dag:
    # prepare и evaluate обращаются к Ollama, поэтому повторяются при сбое.
    # Отказ gate - это решение, а не сбой: повтор его не изменит.
    step("prepare", 3) >> step("evaluate", 3) >> step("validate", 0) >> step("publish", 1)
