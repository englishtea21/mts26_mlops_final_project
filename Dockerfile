FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim@sha256:e5b65587bce7de595f299855d7385fe7fca39b8a74baa261ba1b7147afa78e58
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-build --no-cache
COPY core core
COPY tests tests
COPY dataset.py service.py train.py ui.py ./
CMD ["sh", "-ec", "exec uv run --no-sync python -m uvicorn service:app --host 0.0.0.0 --port \"$API_PORT\""]
