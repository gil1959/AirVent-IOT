# ---- tahap 1: kompilasi telemetry.proto ----
FROM python:3.12-slim AS proto
WORKDIR /build
RUN pip install --no-cache-dir grpcio-tools
COPY telemetry.proto .
RUN python -m grpc_tools.protoc -I. --python_out=. telemetry.proto

# ---- tahap 2: image runtime ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=proto /build/telemetry_pb2.py .
COPY gateway_service.py store_forward.py simulated_sender.py ./
RUN mkdir -p /data
ENV ARCHIVE_PATH=/data/telemetry_archive.cbor \
    STORE_DB=/data/store_forward.db
CMD ["python", "gateway_service.py"]
