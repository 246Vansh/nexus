# Build context: backend/. One image for the API, the worker, beat and migrations.
FROM python:3.14.11-slim-trixie AS build
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.14.0
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

FROM python:3.14.11-slim-trixie
RUN useradd --system --uid 10001 --no-create-home nexus
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY src src
USER nexus
CMD ["uvicorn", "--factory", "nexus.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
