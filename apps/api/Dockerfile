FROM ghcr.io/astral-sh/uv:0.13.7 AS uv
FROM python:3.12-slim

COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /service
ENV UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH="/service/.venv/bin:$PATH"
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

RUN useradd --system --no-create-home appuser
COPY app ./app
COPY scripts ./scripts
COPY fixtures ./fixtures
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
