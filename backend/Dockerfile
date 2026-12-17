# LocalMate backend: one small image, no model weights (embeddings come from the Gemini API)
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# README.md is required by pyproject.toml
COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --no-cache-dir .

# Render sets PORT; 8000 is used when running the image yourself
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
