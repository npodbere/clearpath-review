# One image for production: FastAPI serves the API under /api and the built React app for
# everything else, so it's one service and one URL (no CORS).

# --- 1. Build the React app -----------------------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- 2. The API, with the built app ----------------------------------------------------------
FROM python:3.12-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.11.1 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app/backend
# Dependencies first (cached until uv.lock changes), exactly as locked, without test tools.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist

# HOST: 0.0.0.0 so Railway and Docker's bridge network can reach it; the host-network compose
# override sets 127.0.0.1 so it stays on this machine.
ENV PATH="/app/.venv/bin:$PATH" \
    FRONTEND_DIST=/app/frontend/dist \
    HOST=0.0.0.0 \
    PORT=8000

# Run as an unprivileged user; the code is read-only to it.
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000

# Migrate, seed the demo data only if the database is empty (a restart never wipes it), then serve.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed --if-empty && exec uvicorn app.main:app --host \"$HOST\" --port \"$PORT\" --proxy-headers --forwarded-allow-ips='*'"]
