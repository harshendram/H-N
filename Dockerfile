FROM node:24-slim AS web
WORKDIR /web
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web .
RUN pnpm build

# The API and the worker. On AWS this is all, because the website is published separately (scripts/site.sh).
FROM python:3.12-slim AS api
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --compile-bytecode
COPY amends amends
COPY worlds worlds
COPY bench bench
COPY data data
RUN useradd --system amends
USER amends
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
CMD ["uvicorn", "amends.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

# The same with the website, for a copy on one machine: docker compose --profile demo up
FROM api
COPY --from=web /web/dist web/dist
