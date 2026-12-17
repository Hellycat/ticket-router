"""Выгружает runs из MLflow в artifacts/: mlflow.db в Git не хранится."""
import shutil
import sys
from pathlib import Path

import mlflow

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.common import EXPERIMENT, ROOT, TRACKING_URI, WORK

FILES = ["prepare.json", "answers.jsonl", "evaluation.json", "validation.json", "confusion_matrix.png", "trace.json"]
OUT = ROOT / "artifacts/runs"

mlflow.set_tracking_uri(TRACKING_URI)
runs = mlflow.search_runs(experiment_names=[EXPERIMENT], order_by=["start_time ASC"])
columns = ["run_id", "status", "start_time"] + sorted(
    c for c in runs.columns if c.startswith(("params.", "metrics.", "tags.")) and not c.startswith("tags.mlflow."))
OUT.mkdir(parents=True, exist_ok=True)
runs[columns].to_csv(OUT / "mlflow_runs.csv", index=False, lineterminator="\n")
for folder in sorted(p for p in WORK.iterdir() if (p / "validation.json").exists()):
    (OUT / folder.name).mkdir(exist_ok=True)
    for file in FILES:
        shutil.copy(folder / file, OUT / folder.name / file)
    print(f"artifacts/runs/{folder.name}")
