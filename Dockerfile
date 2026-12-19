FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    KX_DB_PATH=/data/kausalyx.db KX_STATIC_DIR=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/kausalyx ./kausalyx
COPY docs/results /app/docs/results
COPY --from=web /web/dist /app/frontend/dist
RUN useradd --system --uid 10001 kx && mkdir /data && chown kx /data
USER kx
VOLUME /data
EXPOSE 8000
STOPSIGNAL SIGTERM
CMD ["uvicorn", "--factory", "kausalyx.api:create_app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "15"]
