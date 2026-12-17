"""Структура DAG. Запускается в окружении Airflow, в окружении проекта пропускается."""
import pytest

pytest.importorskip("airflow.sdk")


def test_dag():
    from dags.ticket_router_dag import dag
    assert dag.dag_id == "ticket_router"
    order = ["prepare", "evaluate", "validate", "publish"]
    assert sorted(dag.task_ids) == sorted(order)
    for task, following in zip(order, order[1:]):
        assert dag.get_task(task).downstream_task_ids == {following}
    assert dag.get_task("validate").retries == 0 and dag.get_task("evaluate").retries > 0
    assert dag.get_task("publish").trigger_rule == "all_success"
