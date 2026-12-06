# Image used by Render (or any Docker host) to run the app.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt "psycopg[binary]>=3.2"   # + PostgreSQL driver for the server

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .

# Don't run as root inside the container.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# Render passes the port in $PORT; 8000 is the local default.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
