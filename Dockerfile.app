# The app: SvelteKit static build + FastAPI in one image (SPEC D10).
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python:3.12-slim
# Debian security fixes newer than the base image (same as the jobs image)
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 PATH="/opt/venv/bin:$PATH" \
    STATIC_DIR=/app/static PORT=8080
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable
COPY --from=web /web/build ./static
USER nobody
EXPOSE 8080
CMD ["sh", "-c", "uvicorn finance_tracker.app.main:app --host 0.0.0.0 --port ${PORT}"]
