FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=300

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY tts_worker/requirements.txt /app/tts_worker/requirements.txt
COPY tts_worker/constraints.txt /app/tts_worker/constraints.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        torch==2.6.0 torchaudio==2.6.0 \
    && pip install --no-cache-dir --default-timeout=300 --retries 5 \
        --constraint /app/tts_worker/constraints.txt \
        -r /app/tts_worker/requirements.txt

COPY backend/app /app/backend/app
COPY scripts/tts_pipeline /app/scripts/tts_pipeline
COPY tts_worker /app/tts_worker

ENV PYTHONPATH=/app/backend:/app
CMD ["python", "-m", "tts_worker.worker"]
