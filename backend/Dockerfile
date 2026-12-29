FROM python:3.10-slim

WORKDIR /app

# Lightweight system libraries only (no PyTorch/CUDA/sentence-transformers -> fits Render Free 512 MB!)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir psycopg2-binary==2.9.10

COPY app ./app
COPY evaluation_data ./evaluation_data

RUN mkdir -p /app/data/uploads /app/data/indexes

ENV PYTHONUNBUFFERED=1
ENV EMBEDDING_PROVIDER=gemini
ENV GEMINI_EMBEDDING_MODEL=gemini-embedding-001
ENV GEMINI_EMBEDDING_DIM=768
ENV USE_SENTENCE_TRANSFORMERS=false
ENV PUBLIC_SESSION_MODE=true

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
