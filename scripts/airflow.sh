#!/usr/bin/env bash
# Airflow проекта: scripts/airflow.sh standalone, затем http://127.0.0.1:8080
# Любая другая команда тоже работает: scripts/airflow.sh dags trigger ticket_router --conf '{"config": "degraded"}'
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export AIRFLOW_HOME="$ROOT/.airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$ROOT/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=False
# Только для локального запуска: вход без пароля, сервер слушает один этот компьютер.
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True
export AIRFLOW__API__HOST=127.0.0.1
export PATH="$ROOT/.venv-airflow/bin:$PATH"
exec airflow "$@"
