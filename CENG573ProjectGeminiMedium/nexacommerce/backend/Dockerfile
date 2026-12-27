FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x /app/backend/scripts/entrypoint.sh && \
    mkdir -p /app/storage/public/products /app/storage/private/avatars /app/storage/private/support /app/storage/private/returns /app/storage/private/exports

EXPOSE 8000

ENTRYPOINT ["/app/backend/scripts/entrypoint.sh"]
