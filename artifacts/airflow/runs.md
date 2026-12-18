# Запуски DAG `ticket_router`

Первые четыре запуска сделаны с пустыми Registry и release/, чтобы показать выпуск версий с нуля.
Их run ID есть только в той временной базе; выпущенные версии в рабочей базе ссылаются на run `662f55bc…` (v1) и `d35ffaae…` (v2).
`repeat_*` выполнен на рабочем состоянии проекта, его run `45e45f1d…` есть в `artifacts/runs/mlflow_runs.csv`.
В `retry_*` адрес Ollama был недоступен на первых попытках `prepare`, затем его включили.

## `success_baseline_1741`: success

2026-12-17 17:41:21 — 2026-12-17 17:42:45 UTC

| Шаг | Попытка | Статус | Что напечатал шаг |
|---|---|---|---|
| prepare | 1 | success | prepare: baseline run_key=fb7a0778edf5f718 |
| evaluate | 1 | success | evaluate: baseline macro-F1=0.761 extended=0.704 run=68603dab944b4dffacb4ba31c4452ca9 |
| validate | 1 | success | validate: PASSED |
| publish | 1 | success | publish: выпущена v1, run=68603dab944b4dffacb4ba31c4452ca9 |

## `success_candidate_1741`: success

2026-12-17 17:42:50 — 2026-12-17 17:44:23 UTC

| Шаг | Попытка | Статус | Что напечатал шаг |
|---|---|---|---|
| prepare | 1 | success | prepare: candidate run_key=5b60a986c02f550c |
| evaluate | 1 | success | evaluate: candidate macro-F1=0.951 extended=0.822 run=f9993cd1ea4d486fb341f4ecd6e3e899 |
| validate | 1 | success | validate: PASSED |
| publish | 1 | success | publish: выпущена v2, run=f9993cd1ea4d486fb341f4ecd6e3e899 |

## `blocked_degraded_1741`: failed

2026-12-17 17:44:27 — 2026-12-17 17:45:54 UTC

| Шаг | Попытка | Статус | Что напечатал шаг |
|---|---|---|---|
| prepare | 1 | success | prepare: degraded run_key=5cc97005e6f41614 |
| evaluate | 1 | success | evaluate: degraded macro-F1=0.143 extended=0.197 run=ef60ae10b8c04520bce83b9a30e84636 |
| validate | 1 | failed | validate: BLOCKED: macro-F1 0.143 ниже порога 0.60; macro-F1 0.143 хуже выпущенной версии (0.951) |
| publish | — | upstream_failed | не запускался |

## `retry_candidate_1741`: success

2026-12-17 17:46:00 — 2026-12-17 17:48:34 UTC

| Шаг | Попытка | Статус | Что напечатал шаг |
|---|---|---|---|
| prepare | 1 | failed | httpx.ConnectError: [Errno 111] Connection refused |
| prepare | 2 | failed | httpx.ConnectError: [Errno 111] Connection refused |
| prepare | 3 | failed | httpx.ConnectError: [Errno 111] Connection refused |
| prepare | 4 | success | prepare: candidate run_key=5b60a986c02f550c |
| evaluate | 1 | success | evaluate: candidate macro-F1=0.951 extended=0.822 run=c5f50014b833412591315c5dcec01a38 |
| validate | 1 | success | validate: PASSED |
| publish | 1 | success | publish: v2 уже выпущена, новая версия не создана, текущая не изменена |

## `repeat_candidate_1741`: success

2026-12-17 17:48:48 — 2026-12-17 17:50:23 UTC

| Шаг | Попытка | Статус | Что напечатал шаг |
|---|---|---|---|
| prepare | 1 | success | prepare: candidate run_key=5b60a986c02f550c |
| evaluate | 1 | success | evaluate: candidate macro-F1=0.951 extended=0.822 run=45e45f1d61f94ce5af65965688a85007 |
| validate | 1 | success | validate: PASSED |
| publish | 1 | success | publish: v2 уже выпущена, новая версия не создана, текущая не изменена |
