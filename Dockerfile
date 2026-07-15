FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY auction_monitor ./auction_monitor
COPY config.example.yaml ./config.example.yaml

CMD ["python", "-m", "auction_monitor", "--config", "config.yaml", "daemon"]
