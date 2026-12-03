FROM python:3.11-slim

# Install iproute2 (tc netem) dan utilitas jaringan untuk eksperimen benchmarking
RUN apt-get update && \
    apt-get install -y --no-install-recommends iproute2 iputils-ping && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app/

CMD ["sleep", "infinity"]
