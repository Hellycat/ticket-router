# Образ одной версии: docker build --build-arg VERSION=v2 -t ticket-router:v2 .
# Модели внутри нет, она работает в Ollama на компьютере.
FROM python:3.12-slim
WORKDIR /srv
COPY requirements-service.txt .
RUN pip install --no-cache-dir -r requirements-service.txt
COPY app app
ARG VERSION
COPY release/${VERSION} release/${VERSION}
RUN test -n "$VERSION" && echo "{\"version\": \"$VERSION\"}" > release/current.json \
    && mkdir logs && chown nobody logs
LABEL org.opencontainers.image.version=$VERSION
ENV PORT=8000 PYTHONUNBUFFERED=1
USER nobody
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import os, urllib.request as r; r.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host ${HOST:-0.0.0.0} --port $PORT --no-access-log"]
