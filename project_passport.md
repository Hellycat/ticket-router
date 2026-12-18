# Паспорт проекта

## 1. Проект

| Поле | Значение |
|---|---|
| Задача | Определить тему обращения клиента банка: 6 тем и `other` |
| Пользователь | Оператор поддержки, может исправить предложенную тему |
| Вариант | А, локальная LLM |
| Текущая версия | **v2**, предыдущая v1 |

## 2. Версии

| Что | Значение |
|---|---|
| Репозиторий | https://github.com/Hellycat/ticket-router |
| Сдаваемое состояние | Git tag `project-1.0` |
| Commit, на котором оценены v1 и v2 | `848b9ed328ca237b909a43c0553b0f8e7b349f39` |
| История разработки | Git tag `full-history`: в `main` один итоговый commit, все commits из MLflow и `release/` доступны по этому тегу |
| Окружение | Python 3.12.3, MLflow 3.18.1, httpx 0.29.0, scikit-learn 1.10.0, FastAPI 0.168.2, Airflow 3.4.1, Ollama 0.40.15; всё закреплено в `requirements*.txt` |
| Данные | `PolyAI/banking77`, ревизия `1846984189f2bc0ac51c6fc3a600fa9e1714e0c6`, `scripts/prepare_data.py`, seed 42 |
| Eval | 1.0.0, 20 случаев, sha256 `c8333aaa7714…` |
| Расширенный набор | 140 случаев, sha256 `5886a4534b1a…` |
| Модель | `qwen3.8:27b-q4_K_M`, квантование Q4_K_M, digest `25b843619e94…` |
| Промпт v2 | `release/v2/prompt.txt`, sha256 `c01d11db57a3…` |
| Промпт v1 | `release/v1/prompt.txt`, sha256 `7764de1cf2f3…` |
| Генерация | temperature 0, seed 42, num_ctx 4096, num_predict 60, ответ по JSON-схеме, режим рассуждений выключен |

Полные хеши: `release/v1/metadata.json`, `release/v2/metadata.json`.

**Как дойти от ответа до происхождения:** `model_version` в ответе или логе → `release/<версия>/metadata.json` → run ID, commit, хеши промпта, модели и eval.

## 3. Качество

- **Главная метрика:** macro-F1 на 17 валидных случаях eval. **Порог:** 0,60.
- **Почему 0,60:** это минимум, заданный вручную до запуска на eval. Расчёт по 140 примерам из train дал меньше (accuracy baseline 0,75, нижняя граница 0,54), поэтому сработал минимум: `artifacts/threshold/`. Смысл: система только подсказывает тему, и мы решили, что больше 2 исправлений из 5 оператору уже мешают. Это рассуждение про accuracy 0,60. Порог стоит на macro-F1, она строже к темам, которые модель путает целиком; на выборках с равным числом случаев на тему обе метрики близки.
- **Остальные правила gate:** все 3 невалидных случая отклонены без вызова LLM, нет ответов в неверном формате, новая версия не хуже выпущенной.

| Версия | Eval | Расширенный | p95 | Решение |
|---|---|---|---|---|
| baseline | 0,761 | 0,704 | 492 мс | выпущена как v1 |
| candidate | 0,951 | 0,822 | 575 мс | выпущена как v2 |
| degraded | 0,143 | 0,197 | 542 мс | заблокирована |

**Разобранные ошибки** (подробно: `artifacts/error_analysis.md`):
1. `test-21`, baseline: «Status of the card I ordered.» → `card_delivery_estimate` вместо `card_arrival`. В промпте не было описаний тем; в v2 исправлено.
2. `test-1835`, все версии: «My card didn't work in one of the shops.» → `card_not_working` вместо `declined_card_payment`. Пограничный случай; под него промпт не подгоняли.

## 4. MLflow

| Что | v1 | v2 |
|---|---|---|
| Run ID | `662f55bc996e4cb19c304b73f753b21a` | `d35ffaaea85843db946bbce3926d64a7` |
| Версия промпта `ticket-router` в Registry | 1 | 2, alias `champion` |

- **Experiment:** `ticket-router`. Заблокированный run degraded: `4d5bf333d1474c559bf940632432982c`.
- **Артефакты:** `artifacts/runs/<версия>/`: сырые ответы, метрики, матрица ошибок, решение gate. Список runs: `artifacts/runs/mlflow_runs.csv`. Два последних в нём, `45e45f1d…` и `43885611…`, это повторы candidate: тот же `run_key`, что у v2, версия не создана. Скриншоты: `artifacts/mlflow/`.
- **Trace запроса v2:** `tr-18681b0bba0dd93e1ee570e562006ee3`, файл `artifacts/runs/candidate/trace.json`.

## 5. Pipeline и Airflow

| Шаг | Вход | Выход |
|---|---|---|
| prepare | конфиг, промпт, eval, модель | `prepare.json`: хеши и `run_key` |
| evaluate | `prepare.json` | run в MLflow, `answers.jsonl`, `evaluation.json` |
| validate | `evaluation.json`, порог | `validation.json`, код 0 или 1 |
| publish | успешная `validation.json` | версия в Registry, `release/vN` |

- **DAG:** `ticket_router`, запуск вручную. Протокол и скриншоты: `artifacts/airflow/`.
- **Успех:** `success_baseline_1741`, `success_candidate_1741`. **Блокировка:** `blocked_degraded_1741`, `publish` не запускался.
- **Временная база:** `success_*`, `blocked_*` и `retry_*` запущены с пустыми Registry и `release/`, чтобы показать выпуск с нуля; их run ID (например, v2 из `f9993cd1…`) остались в той базе. Run ID в разделе 4 и в `release/*/metadata.json` взяты из рабочей базы, это те же конфиги и метрики.
- **Повтор:** `repeat_candidate_1741`, run `45e45f1d…` в рабочей базе. Версия узнана по `run_key`: добавлен run, новой версии нет, файлы выпуска не изменились.
- **Повторные попытки:** `retry_candidate_1741`, Ollama была недоступна, `prepare` прошёл с четвёртой попытки.

## 6. Сервис и выпуск

| Что | Значение |
|---|---|
| Маршруты | `POST /predict`, `GET /health`, `GET /version` |
| Образы | `ticket-router:v2`, `ticket-router:v1`; commit кода в метке `org.opencontainers.image.revision` |
| Smoke-test | `scripts/smoke_test.sh <адрес> <версия>`, запускается из `scripts/deploy.sh` |
| Тесты | `python -m pytest -q` |
| CI | `.github/workflows/ci.yml`, [запуски](https://github.com/Hellycat/ticket-router/actions) |

## 7. Эксплуатация

**Метрики:** доля 5xx, p95 времени ответа, доля исправлений оператора. Пороги: `configs/monitoring.yaml`. Пример на 100 запросах: `artifacts/monitoring/`, 5xx 0%, p95 575 мс, исправлено 20%.

**Пример ухудшения:** `artifacts/monitoring/incident/incident.txt`, учебный. Плохая версия v3 подложена в обход gate: 5xx 0%, p95 547 мс, но исправлено 82% при пороге 40%. Решение: откат на v2, после него 20% на том же потоке.

**Реакция на сбой:**
1. Посмотреть `scripts/log_summary.py` и `/health`.
2. `/health` показывает `unavailable` → восстановить Ollama. Откат не поможет.
3. Ollama работает, а порог отката нарушен после выпуска → откатить версию.
4. Найти ошибочные ответы по `request_id`, исправить промпт на данных train, сделать новый прогон.

**Откат:**
1. `.venv/bin/python -m pipeline.rollback --to v1`
2. `scripts/deploy.sh`: запускает образ v1 и выполняет smoke-test.
3. Проверить `model_version` в `/version`.

Протокол отката v2 → v1 → v2: `artifacts/rollback/rollback.txt`.

**Ресурсы:** подписка 0; около 17 ГБ видеопамяти; 157 вызовов на прогон, около 1,5 минуты на RTX 3090; в среднем 227 токенов на входе и 14 на выходе.

**Безопасность:** ввод до 1000 символов; текста обращений нет в логах и ответах об ошибках; ключей и персональных данных в репозитории нет. Инъекции: v1 пропустила 2 из 5, v2 0 из 5 (`artifacts/security/`). Откат на v1 возвращает уязвимость.

**Ограничения:** маленький eval, спорные метки датасета, возможное знакомство модели с публичным датасетом, только английский язык. Подробнее: README.
