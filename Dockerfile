FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY templates ./templates
COPY static ./static

ENV EYESHARE_FILES_ROOT=/data/files \
    PYTHONUNBUFFERED=1

RUN useradd -u 1000 -m -s /bin/sh app \
    && mkdir -p /data/files \
    && chown -R app:app /data /app

USER app

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
