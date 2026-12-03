"""
Lab-5 Minggu 7 — HTTP/1.1 Telemetry Endpoint (FastAPI)
Prodi S1 Informatika FT UNIB — Teknologi Internet of Things
"""

from __future__ import annotations

import argparse
import time
from typing import Any

from fastapi import FastAPI, Request, Response
import uvicorn

app = FastAPI(title="UNIB IoT Lab-5 HTTP Telemetry Server", version="1.0.0")

STATE: dict[str, Any] = {
    "last_payload_bytes": 0,
    "requests_total": 0,
    "water_cm": 132.5,
    "updated_at": time.time(),
}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "http-server",
        "requests_total": STATE["requests_total"],
    }


@app.get("/sensor/water")
async def get_water() -> dict[str, Any]:
    return {
        "node": "das-bengkulu-01",
        "water_cm": STATE["water_cm"],
        "updated_at": round(STATE["updated_at"], 3),
    }


@app.post("/sensor/water")
async def post_water(request: Request) -> Response:
    body = await request.body()
    STATE["last_payload_bytes"] = len(body)
    STATE["requests_total"] += 1
    STATE["updated_at"] = time.time()
    return Response(
        content=b'{"ok":true}',
        status_code=201,
        media_type="application/json",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab-5 FastAPI HTTP Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address")
    parser.add_argument("--port", type=int, default=8000, help="TCP port")
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
