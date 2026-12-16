# One container with both the backend and the frontend, for Render's free plan
# (free web services cannot talk to each other privately, so they share one service).
# Build context: the repository root.

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV BACKEND_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node

WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/alembic.ini .
COPY backend/app ./app
COPY --from=web /web /app/frontend
COPY deploy/render-free/start.sh /app/start.sh

RUN useradd --create-home --uid 10001 sniper && chown -R sniper /app
USER sniper
EXPOSE 10000
CMD ["sh", "/app/start.sh"]
