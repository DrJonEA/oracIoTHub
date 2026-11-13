FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://github.com/aptible/supercronic/releases/download/v0.2.29/supercronic-linux-amd64 -o /usr/local/bin/supercronic \
    && chmod +x /usr/local/bin/supercronic \
    && mkdir -p /var/log/mqtt-healthcheck

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app/TestMonitor
COPY crontab /etc/crontab

ENV PYTHONPATH=/app
WORKDIR /app

CMD ["supercronic", "/etc/crontab"]
