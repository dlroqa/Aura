# syntax=docker/dockerfile:1
# Aura backend image: FastAPI server that also serves the production web client.
# Base images are pinned by digest (recorded 2026-12-09); update deliberately.

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci --workspace apps/web --include-workspace-root=false --ignore-scripts
COPY apps/web apps/web
ARG AURA_COMMIT=unknown
ENV GITHUB_SHA=${AURA_COMMIT}
RUN npm run build --workspace apps/web

FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.14-slim-bookworm@sha256:b295aff0442bf828c71e01c8e6f4eab2076635fd84acc31099132efda6baffb7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server server
RUN uv sync --frozen --no-dev && rm /usr/local/bin/uv
COPY --from=web /src/apps/web/dist /app/web
RUN useradd --system --uid 10001 aura && mkdir /data && chown aura /data && chmod 700 /data
USER aura
# /data holds hashed device tokens (ADR-0007) and the SQLite database (ADR-0013); mount a volume there.
ENV AURA_HOST=0.0.0.0 AURA_PORT=8000 AURA_WEB_DIST=/app/web AURA_TOKENS_FILE=/data/tokens.json \
    AURA_DATABASE_FILE=/data/aura.db \
    PATH=/app/.venv/bin:$PATH
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2).status == 200 else 1)"]
CMD ["python", "-m", "aura_server"]
