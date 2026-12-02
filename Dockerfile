ARG PYTHON_BASE=3.12-slim-trixie
# ── Stage 1: Build frontend ────────────────────────────────────────────────────
FROM node:20-alpine AS frontend-builder
WORKDIR /app
COPY frontend/package.json .
RUN npm install
COPY frontend/ .
# Tests du front : un test cassé arrête la construction de l'image (donc la mise en prod et la CI)
RUN npm test
RUN npm run build

# ── Stage 2: Backend + frontend static files ──────────────────────────────────
FROM python:${PYTHON_BASE}

WORKDIR /backend

# Docker mounts /data on the host. The server needs none of these OS tools.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends gosu \
    && rm -rf /var/lib/apt/lists/* \
    && for tool in /bin/mount /usr/bin/mount /usr/bin/nsenter /usr/bin/infocmp; do \
        printf 'path-exclude=%s\n' "$tool" >> /etc/dpkg/dpkg.cfg.d/cowallet-runtime; \
        rm -f "$tool"; \
    done

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app/ ./app/
COPY backend/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && install -d -o 1000 -g 1000 /data

COPY --from=frontend-builder /app/dist ./frontend_dist

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
