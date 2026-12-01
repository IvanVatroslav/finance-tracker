# One image for every job; the Cloud Run job sets the module to run via CMD/args.
# dbt (optional extra) is included so the transform job can run the models in place.
FROM python:3.12-slim
# Debian security fixes newer than the base image (trivy in CI fails on a HIGH with a fix)
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 PATH="/opt/venv/bin:$PATH" \
    DBT_PROJECT_DIR=/app/dbt DBT_PROFILES_DIR=/app/dbt \
    DBT_TARGET_PATH=/tmp/dbt_target DBT_LOG_PATH=/tmp/dbt_logs FT_EVALS_DIR=/app/evals \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable --extra dbt
COPY dbt ./dbt
COPY evals ./evals
# the example profile reads GCP_PROJECT from the environment and uses ADC (the job's SA)
RUN cp dbt/profiles.example.yml dbt/profiles.yml

USER nobody
CMD ["python", "-m", "finance_tracker.jobs.ingest"]
