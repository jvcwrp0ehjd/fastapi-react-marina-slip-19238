# Frontend build stage: React 18 plus Vite, pinned by package-lock.json.
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY workspace/frontend/package.json workspace/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY workspace/frontend/ ./
RUN npm run build

# Application stage: FastAPI serving the API and the built React UI.
# Only the application workspace is copied into this image. The pinned
# lock file installs the PostgreSQL driver pg8000 and the Redis driver
# redis-py alongside FastAPI and Uvicorn, with every transitive
# dependency fixed to an exact version.
FROM python:3.12-slim AS api
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MARINA_DB=/data/marina.db
COPY workspace/backend/requirements.lock.txt ./requirements.lock.txt
RUN pip install --no-cache-dir -r requirements.lock.txt
COPY workspace/__init__.py ./workspace/__init__.py
COPY workspace/backend/ ./workspace/backend/
COPY workspace/db/ ./workspace/db/
COPY --from=frontend /build/dist ./workspace/frontend/dist
# Node runtime so the verify service can run the UI logic tests
# against the same image the api serves from.
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
RUN mkdir -p /data \
    && addgroup --system marina \
    && adduser --system --ingroup marina marina \
    && chown -R marina:marina /app /data
USER marina
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "workspace.backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
