FROM python:3.10-slim

WORKDIR /app

# Install system dependencies for PyMuPDF / OCR
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir sentence-transformers

COPY app ./app
COPY evaluation_data ./evaluation_data

RUN mkdir -p /app/data/uploads /app/data/indexes

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
