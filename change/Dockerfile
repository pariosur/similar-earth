# The change search and its page, for Cloud Run. Build it from the repo root: docker build -f change/Dockerfile -t similar-earth-search .
FROM --platform=$BUILDPLATFORM node:22-slim AS page
WORKDIR /page
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts
COPY frontend/ ./
RUN npm run build && mv dist/new.html dist/index.html

FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY change/requirements.txt ./
# Every library must match the hash we locked. The installers are not needed after this, so they leave
RUN pip install --no-cache-dir --require-hashes -r requirements.txt && pip uninstall -y -q setuptools wheel pip
COPY change/*.py change/
COPY change/font/ change/font/
COPY change/data/step.json change/data/countries.json change/data/looks.json change/data/
COPY change/data/geonames/ change/data/geonames/
COPY poc/change-search/judge.py poc/change-search/
COPY poc/change-search/data/aef_index.parquet poc/change-search/data/
COPY --from=page /page/dist page/
RUN useradd app && mkdir /disk && chown app /disk
USER app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MALLOC_ARENA_MAX=2 CHANGE_DISK=/disk CHANGE_PAGE=/app/page
# One process: the limits and what is kept in memory count on it. The access log is off, because it would keep addresses
CMD ["sh", "-c", "exec uvicorn --app-dir change service:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
