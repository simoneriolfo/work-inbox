FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.12-slim-bookworm

WORKDIR /app/backend
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev \
    && groupadd --system work-inbox \
    && useradd --system --gid work-inbox work-inbox \
    && install -d -o work-inbox -g work-inbox -m 0700 /data

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations

USER work-inbox
ENV PATH="/app/backend/.venv/bin:$PATH"
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log"]
