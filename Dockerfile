FROM --platform=$BUILDPLATFORM node:24.22.1 AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_VERSION=local
RUN npm run build

FROM python:3.14.10-slim-trixie
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg tini \
    && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml ./
RUN pip install --no-cache-dir --group runtime
COPY backend/ ./
COPY --from=frontend /frontend/dist ./dist
COPY entrypoint.sh /entrypoint.sh

VOLUME ["/data", "/media", "/cache"]
EXPOSE 8000
ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--workers", "1"]
