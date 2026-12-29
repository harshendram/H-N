FROM node:24-slim AS web
WORKDIR /web
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web .
RUN pnpm build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --compile-bytecode
COPY amends amends
COPY worlds worlds
COPY bench bench
COPY data data
COPY --from=web /web/dist web/dist
RUN useradd --system amends
USER amends
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
CMD ["uvicorn", "amends.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
