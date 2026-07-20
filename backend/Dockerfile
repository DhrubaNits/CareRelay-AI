FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    CARERELAY_DATABASE_PATH=/tmp/carerelay.db

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
