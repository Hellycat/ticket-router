#!/usr/bin/env bash
# Учебный инцидент на настоящей модели: плохая версия попала в работу, сводка это показала, сделан откат.
# v3 = промпт degraded. В проекте gate её блокирует, поэтому здесь она подложена в обход gate.
# Всё происходит в work/incident: release/, mlflow.db и logs/ проекта не меняются.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${PORT:-8020}
PY=.venv/bin/python
DIR=$PWD/work/incident
OUT=artifacts/monitoring/incident
if curl -s -o /dev/null "http://127.0.0.1:$PORT/version"; then echo "Порт $PORT занят, задайте PORT"; exit 1; fi
rm -rf "$DIR" "$OUT"; mkdir -p "$DIR" "$OUT"
cp -r release "$DIR/release"
export RELEASE_DIR="$DIR/release" MLFLOW_TRACKING_URI="sqlite:///$DIR/mlflow.db" LOG_FILE="$OUT/requests.jsonl"
export MLFLOW_DISABLE_AGENT_HINT=1 RELEASE_VERSION=
SERVER=
trap '[ -z "$SERVER" ] || kill "$SERVER"' EXIT

$PY - <<'P'
import os, shutil
from pathlib import Path
from pipeline.common import ROOT, read_json, write_json
run, v3 = ROOT / "artifacts/runs/degraded", Path(os.environ["RELEASE_DIR"]) / "v3"
v3.mkdir()
shutil.copy(ROOT / "prompts/degraded.txt", v3 / "prompt.txt")
prepared, evaluation = read_json(run / "prepare.json"), read_json(run / "evaluation.json")
write_json(v3 / "metadata.json", {"version": "v3", "config_name": "degraded", **evaluation,
                                  **{k: v for k, v in prepared.items() if k != "config"}})
write_json(v3.parent / "current.json", {"version": "v3"})
P

serve() {  # запускает текущую версию и отправляет 100 запросов
  .venv/bin/uvicorn app.main:create_app --factory --port "$PORT" --no-access-log >/dev/null 2>"$DIR/server.log" &
  SERVER=$!
  curl -s --retry 60 --retry-delay 1 --retry-connrefused "http://127.0.0.1:$PORT/version" | grep -o '"model_version":"[^"]*"'
  $PY scripts/demo_traffic.py --url "http://127.0.0.1:$PORT" --log "$LOG_FILE" --feedback "$OUT/feedback.jsonl"
  kill "$SERVER"; wait "$SERVER" || true; SERVER=
}
summary() { $PY scripts/log_summary.py --log "$LOG_FILE" --feedback "$OUT/feedback.jsonl"; }

{
  echo "# 1. В работе плохая версия"; serve
  echo; echo "# 2. Сводка"; summary
  echo; echo "# 3. Откат на v2"; $PY -m pipeline.rollback --to v2 2>/dev/null
  echo; echo "# 4. Тот же поток после отката"; serve
  echo; echo "# 5. Сводка после отката"; summary
} | tee "$OUT/incident.txt"
