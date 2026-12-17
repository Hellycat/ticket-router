#!/usr/bin/env bash
# Запускает версию в контейнере и проверяет её: scripts/deploy.sh [v2]
# Без аргумента берёт текущую версию из release/current.json. Готовый образ не пересобирается.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=${1:-$(grep -o 'v[0-9]\+' release/current.json)}
PORT=${PORT:-8000}
NAME=ticket-router
IMAGE=$NAME:$VERSION

[ -f .env ] || { echo "Нет .env: cp .env.example .env"; exit 1; }
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker build --build-arg VERSION="$VERSION" \
  --label org.opencontainers.image.revision="$(git rev-parse HEAD)" -t "$IMAGE" .
docker rm -f "$NAME" >/dev/null 2>&1 || true
if curl -s -o /dev/null "http://127.0.0.1:$PORT/version"; then
  echo "Порт $PORT занят другой программой. Остановите её или задайте PORT"; exit 1
fi
mkdir -p logs
# --network host: контейнер видит Ollama на 127.0.0.1 (Linux). --user: логи принадлежат вам.
docker run -d --name "$NAME" --network host --user "$(id -u):$(id -g)" --env-file .env \
  -e RELEASE_VERSION="$VERSION" -e LOG_FILE=logs/requests.jsonl -e HOST=127.0.0.1 -e PORT="$PORT" \
  -v "$PWD/logs:/srv/logs" "$IMAGE" >/dev/null
echo "Запущен $IMAGE, порт $PORT"
scripts/smoke_test.sh "http://127.0.0.1:$PORT" "$VERSION" || { docker logs --tail 20 "$NAME"; exit 1; }
