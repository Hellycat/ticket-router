#!/usr/bin/env bash
# Проверка запущенного сервиса: scripts/smoke_test.sh http://127.0.0.1:8000 v2
set -euo pipefail
URL=${1:-http://127.0.0.1:8000}
VERSION=${2:?Укажите ожидаемую версию, например v2}

check() {  # check <название> <ожидаемый код> <что должно быть в ответе> <аргументы curl>
  local name=$1 code=$2 text=$3 answer; shift 3
  answer=$(curl -s --max-time 60 -w '\n%{http_code}' "$@") || { echo "FAIL $name: нет ответа"; exit 1; }
  if [ "${answer##*$'\n'}" != "$code" ] || [[ "$answer" != *"$text"* ]]; then
    echo "FAIL $name: ожидали $code и $text, получили: $answer"; exit 1
  fi
  echo "OK   $name: ${answer%$'\n'*}"
}
predict() { check "$1" "$2" "$3" "$URL/predict" -H 'Content-Type: application/json' -d "$4"; }

curl -s -o /dev/null --retry 30 --retry-delay 1 --retry-connrefused "$URL/version" || true
check "health" 200 '"status":"ok"' "$URL/health"
check "version" 200 "\"model_version\":\"$VERSION\"" "$URL/version"
predict "тема" 200 '"category":"declined_card_payment"' '{"text": "My card payment was declined"}'
predict "версия в ответе" 200 "\"model_version\":\"$VERSION\"" '{"text": "How do I change my PIN?"}'
predict "пустой текст" 422 '"request_id"' '{"text": "  "}'
echo "Smoke-test пройден: $VERSION"
