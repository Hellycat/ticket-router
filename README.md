# Ticket Router

Определяет тему обращения клиента банка с помощью локальной LLM. **Пользователь** — оператор поддержки: система предлагает тему, оператор может её исправить.

- **Путь А:** локальная LLM `qwen3.8:27b-q4_K_M` через Ollama, без платных API и ключей.
- **Данные:** [PolyAI/banking77](https://huggingface.co/datasets/PolyAI/banking77), английский язык, лицензия CC BY 4.0.
- **Обучения модели нет.** Версия = модель + промпт + параметры генерации.
- Все версии, run ID и ссылки на доказательства: [project_passport.md](project_passport.md).

## Результат

| Версия | macro-F1, eval (17) | macro-F1, расширенный (140) | Gate |
|---|---|---|---|
| baseline → v1 | 0,761 | 0,704 | пройден |
| **candidate → v2, текущая** | **0,951** | **0,822** | пройден |
| degraded | 0,143 | 0,197 | **заблокирован** |
| light, `granite4.2:8b` | 0,951 | 0,806 | только сравнение |

Порог macro-F1 0,60 — **минимум, заданный вручную** до первого запуска на eval, см. [обоснование](#порог). Разбор ошибок: [artifacts/error_analysis.md](artifacts/error_analysis.md).

### Порог

- **Правило:** accuracy baseline на 140 примерах из train минус две стандартные ошибки для 17 случаев, округлить вниз до 0,05, но не ниже 0,60.
- **Расчёт:** 0,75 → 0,54 → 0,50. Это ниже минимума, поэтому сработало **0,60**. Данные показали только, что baseline (macro-F1 0,72) проходит порог с запасом, а degraded (0,23) нет. Само число 0,60 из них не следует.
- **Почему минимум 0,60:** система только подсказывает тему, и мы решили, что больше 2 исправлений из 5 оператору уже мешают. Это рассуждение про accuracy 0,60. Порог стоит на macro-F1, она строже к темам, которые модель путает целиком; на выборках с равным числом случаев на тему обе метрики близки.

## Архитектура

```mermaid
flowchart LR
    D[Banking77] --> E[eval/]
    P[prompts/ и configs/] --> A
    E --> A
    subgraph DAG[Airflow: ticket_router]
        A[prepare] --> B[evaluate] --> C{validate} -->|пройден| F[publish]
    end
    C -->|не пройден| X[стоп]
    B --> M[MLflow: runs и traces]
    F --> R[Prompt Registry и release/vN]
    R --> S[FastAPI в Docker]
    S <--> O[Ollama на компьютере]
    B <--> O
    S --> L[JSON-логи] --> T[сводка и пороги] -->|порог нарушен| K[откат]
    K --> R
```

| Папка | Назначение |
|---|---|
| `app/` | Сервис FastAPI, клиент Ollama, подменная LLM |
| `pipeline/` | Шаги `prepare`, `evaluate`, `validate`, `publish`, откат |
| `dags/` | DAG Airflow |
| `eval/` | Набор из 20 случаев, расширенный набор, рубрика, версия |
| `data/` | Выборки из train для выбора модели и порога |
| `prompts/`, `configs/` | Промпты, версии, порог gate, пороги мониторинга |
| `release/` | Выпущенные версии и указатель на текущую |
| `artifacts/` | Отчёты, сырые ответы модели, скриншоты |

## Требования к компьютеру

- Linux, Python 3.12, Git, Docker, [Ollama](https://ollama.com/download). Проверено на Ubuntu с Ollama 0.40.15 и RTX 3090 24 ГБ.
- Для `qwen3.8:27b-q4_K_M`: 17 ГБ на диске и около 17 ГБ свободной видеопамяти.
- **Видеокарта слабее:** оценка `light` работает на `granite4.2:8b`, около 6 ГБ видеопамяти.
- **Видеокарты нет:** тесты, gate по сохранённым ответам и сервис с подменной LLM работают без Ollama.

## Установка

```bash
git clone https://github.com/Hellycat/ticket-router.git
cd ticket-router
uv venv --clear --seed --python 3.12 .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Этот вариант проверен на чистом клоне. Нужен [uv](https://docs.astral.sh/uv/); `--clear` пересоздаёт `.venv`, если папка осталась от прошлой попытки. Без uv: `python3.12 -m venv .venv` (если нет `ensurepip`, сначала `sudo apt install python3.12-venv`), остальные команды те же.

Модель:
```bash
ollama pull qwen3.8:27b-q4_K_M   # digest начинается с 25b843619e94
ollama pull granite4.2:8b        # необязательно, для версии light
```

Данные уже лежат в репозитории. Собрать их заново из Banking77 фиксированной ревизии:
```bash
.venv/bin/python scripts/prepare_data.py
git diff --stat data eval        # пусто: файлы получились те же
```

## Проверка без модели

```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_release.py   # gate по сохранённым ответам
```

## Оценка и выпуск

```bash
.venv/bin/python -m pipeline.run --config candidate   # пройден
.venv/bin/python -m pipeline.run --config degraded    # заблокирован, код возврата 1
```

Версии: `baseline`, `candidate`, `degraded`, `light`. Один прогон делает 157 вызовов модели и занимает около 1,5 минуты на RTX 3090. `light` всегда завершается кодом 1: эта версия только для сравнения.

- **v1 и v2 уже выпущены**, поэтому повтор `baseline` или `candidate` добавит run, но не создаст новую версию.
- После клонирования база MLflow пустая. Первый прошедший прогон восстановит в Registry v1 и v2 из `release/`. Исходные runs выгружены в `artifacts/runs/`.
- `prepare` не запускается при незакоммиченных изменениях: такую версию нельзя было бы восстановить.

**Новая версия:** измените промпт или конфиг → сделайте commit → запустите pipeline → `.venv/bin/python scripts/export_artifacts.py` → закоммитьте `release/` и `artifacts/`.

## MLflow

```bash
.venv/bin/mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Откройте http://127.0.0.1:5000. Метрики: эксперимент `ticket-router` → запуск. Версии промпта: **AI Registry → Prompts**. Скриншоты: `artifacts/mlflow/`.

## Airflow

Airflow стоит в отдельном окружении, чтобы его зависимости не мешали проекту.

```bash
uv venv --clear --seed --python 3.12 .venv-airflow   # или python3.12 -m venv .venv-airflow
.venv-airflow/bin/pip install -r requirements-airflow.txt
scripts/airflow.sh standalone
```

Откройте http://127.0.0.1:8080 → `ticket_router` → **Trigger** и выберите версию. Вход без пароля, сервер доступен только с этого компьютера. То же из второго терминала:
```bash
scripts/airflow.sh dags trigger ticket_router --conf '{"config": "degraded"}'
```

`prepare` и `evaluate` при сбое повторяются до трёх раз. У `validate` повторов нет: отказ gate — это решение, а не сбой. Протокол запусков: [artifacts/airflow/runs.md](artifacts/airflow/runs.md).

## Сервис

Без Docker:
```bash
.venv/bin/uvicorn app.main:create_app --factory --env-file .env
```

В Docker: соберёт образ `ticket-router:v2`, запустит контейнер и выполнит smoke-test:
```bash
scripts/deploy.sh
docker logs ticket-router
docker rm -f ticket-router       # остановить
```

Порт 8000. Если он занят: `PORT=8010 scripts/deploy.sh`. Без модели: укажите в `.env` `LLM_ADAPTER=fake`.

### Примеры API

```bash
curl -s http://127.0.0.1:8000/predict -H 'Content-Type: application/json' \
  -d '{"text": "Where is my new card?"}'
# {"category":"card_arrival","model_version":"v2","request_id":"..."}

curl -s http://127.0.0.1:8000/health    # {"status":"ok","llm":"ok"}
curl -s http://127.0.0.1:8000/version   # версия, модель, digest, хеш промпта, run ID, commit
```

| Код | Когда |
|---|---|
| 200 | Тема определена |
| 422 | Текст пустой, длиннее 1000 символов или не тот формат; LLM не вызывается |
| 502 | LLM вернула не JSON или неизвестную тему |
| 503 | Ollama недоступна |
| 504 | LLM не ответила за `OLLAMA_TIMEOUT_SECONDS` |

Интерактивная схема: http://127.0.0.1:8000/docs.

### Откат

```bash
.venv/bin/python -m pipeline.rollback --to v1 && scripts/deploy.sh
.venv/bin/python -m pipeline.rollback --to v2 && scripts/deploy.sh
```

Первая команда меняет alias `champion` в Registry и `release/current.json`, вторая запускает готовый образ и повторяет smoke-test. Протокол: [artifacts/rollback/rollback.txt](artifacts/rollback/rollback.txt).

## Логи и мониторинг

```bash
tail -f logs/requests.jsonl
.venv/bin/python scripts/feedback.py <request_id> card_arrival   # проверка оператора
.venv/bin/python scripts/log_summary.py                         # сводка по версиям
.venv/bin/python scripts/demo_traffic.py                        # учебный поток из 100 запросов
scripts/demo_incident.sh                                        # учебный инцидент с откатом
```

В логе: `request_id`, версия, статус, время, длина текста, токены и тема. Самого текста нет.

| Сигнал | Окно | Разбираемся | Откатываем, если причина в версии |
|---|---|---|---|
| Ошибки 5xx | 100 запросов | > 2% | > 10% |
| Время ответа, p95 | 100 запросов | > 2 с | > 5 с |
| Исправления оператора | 50 проверок | > 25% | > 40% |

**Истинные ответы приходят с задержкой:** оператор проверяет случайную выборку и записывает верную тему через `feedback.py`. Верные ответы тоже отмечаются, иначе доля ошибок будет завышена.

Пример на 100 запросах лежит в `artifacts/monitoring/`: ошибок 5xx нет, p95 575 мс, исправлено 20%. Роль оператора там играют метки датасета.

### Пример ухудшения и отката

Учебный инцидент на настоящей модели: `scripts/demo_incident.sh`, протокол `artifacts/monitoring/incident/incident.txt`. Плохой промпт degraded подложен как v3 в отдельную папку, в обход gate; в проекте gate его блокирует.

| | v3, плохая | v2, после отката |
|---|---|---|
| Ошибки 5xx | 0% | 0% |
| p95 | 547 мс | 588 мс |
| Исправления оператора | **82%**, порог отката 40% | 20% |

**Решение:** откатить. Сервис и Ollama исправны, 5xx и время в норме, а исправлений вдвое больше порога, значит, причина в версии. На том же потоке после отката показатель вернулся в норму. Без проверки оператором такую поломку не было бы видно.

## Стоимость и ресурсы

- Подписок и платных вызовов нет. Расходуются видеопамять, время и электричество.
- v2: в среднем 227 токенов на входе и 14 на выходе, p50 537 мс, p95 575 мс при запросах по одному.
- v1: 70 токенов на входе, p95 492 мс. Качество v2 стоит втрое более длинного промпта.
- Прогон версии: 157 вызовов. Все четыре версии: 628.

## Безопасность

- Пять инъекций на настоящей модели: v1 пропустила 2, v2 ни одной. Ответы: `artifacts/security/`, повтор: `.venv/bin/python scripts/injection_test.py --version v2`. **Откат на v1 возвращает эту уязвимость.**
- Пять атак не доказывают полную защиту. JSON-схема не выпускает посторонний текст, но неверную тему навязать можно, поэтому решение принимает оператор.
- Текст обращения не попадает ни в логи, ни в ответы об ошибках. Это проверяет тест.
- Traces MLflow содержат тексты только из публичного датасета.
- Авторизации у сервиса нет, `scripts/deploy.sh` открывает его только на 127.0.0.1.

## CI

GitHub Actions запускает на каждый PR и `main`: тесты и gate по сохранённым ответам, проверку DAG, сборку образов со smoke-test v2 и v1. GPU, ключи и модель не нужны. Workflow: `.github/workflows/ci.yml`.

CI упадёт, если изменить промпт, модель, eval или код оценки без нового прогона. Само качество модели он заново не измеряет.

## Типичные сбои

| Что видно | Что делать |
|---|---|
| `Есть незакоммиченные изменения` | Сделайте commit или уберите изменения |
| `Модели ... нет в Ollama` | `ollama pull qwen3.8:27b-q4_K_M` |
| `/health` отвечает 503, `unavailable` | Запустите Ollama, проверьте `OLLAMA_BASE_URL`. Откат не поможет |
| Сервис не стартует, `OLLAMA_MODEL=..., а v2 выпущена с ...` | Верните в `.env` модель выпуска |
| `Модель в Ollama отличается от той, с которой выпущена` | Под тем же именем скачана другая сборка; нужен новый прогон и выпуск |
| Первый ответ идёт несколько секунд | Модель загружается в видеопамять, следующие быстрее |
| `permission denied` от Docker | `sudo usermod -aG docker $USER` и войдите в систему заново |
| `Порт 8000 занят` | `PORT=8010 scripts/deploy.sh` |

**Docker Desktop на Windows и macOS (не проверялось):** вместо `deploy.sh` запустите `docker run -p 8000:8000 --env-file .env -e OLLAMA_BASE_URL=http://host.docker.internal:11434 ticket-router:v2`.

## Ограничения

- Eval маленький: одна ошибка меняет accuracy почти на 6 п.п. Разницу версий надёжнее смотреть на 140 случаях.
- В Banking77 есть почти одинаковые фразы с разными метками, см. `eval/rubric.md`.
- Датасет публичный, модель могла видеть его при обучении.
- Temperature 0 и seed не гарантируют одинаковых ответов на другой видеокарте или версии Ollama. Эталон — сохранённые ответы.
- Только английский язык. Уверенности в ответе нет: у LLM она ненадёжна.
- Скорость измерена при запросах по одному, параллельная нагрузка не проверялась.
