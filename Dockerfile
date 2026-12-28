# Frontend build stage: React 18 plus Vite, pinned in package.json.
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY workspace/frontend/package.json workspace/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY workspace/frontend/ ./
RUN npm run build

# Application stage: FastAPI serving the API and the built React UI.
FROM python:3.12-slim
WORKDIR /app
COPY workspace/backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY workspace/ ./workspace/
COPY --from=frontend /build/dist ./workspace/frontend/dist
ENV MARINA_DB=/data/marina.db
RUN mkdir -p /data
EXPOSE 8000
CMD ["uvicorn", "workspace.backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
