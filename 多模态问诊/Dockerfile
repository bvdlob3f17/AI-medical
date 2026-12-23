FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.10.8 /uv /usr/local/bin/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_NO_CACHE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 app && mkdir var && chown app var
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY scripts/prepare_asr.py scripts/sft_worker.py scripts/
RUN python scripts/prepare_asr.py && rm models/asr.tar.bz2
COPY backend/ backend/
COPY knowledge/ knowledge/
COPY --from=web /web/dist frontend/dist
USER app
RUN /app/.venv/bin/python -c "from backend.media import speech_model,ocr_model; speech_model(); ocr_model()"
EXPOSE 8017
CMD ["/app/.venv/bin/python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8017","--no-access-log"]
