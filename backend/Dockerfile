FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install backend dependencies first for better layer caching.
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Application code, plus the model artifacts and dataset the API loads.
COPY backend ./backend
COPY models ./models
COPY data ./data

WORKDIR /app/backend

EXPOSE 8000

# Production: gunicorn with Uvicorn workers for concurrency.
# Workers = 2 * CPU + 1 is the rule of thumb; we use 2 for memory-safe defaults.
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "2", "-b", "0.0.0.0:8000", "--timeout", "120"]
