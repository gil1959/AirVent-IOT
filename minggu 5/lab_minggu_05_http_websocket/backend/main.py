from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Literal
import uuid

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError


app = FastAPI(
    title="IoT Lab-3 Hybrid HTTP/REST & WebSocket API",
    description=(
        "Backend asinkron FastAPI + Pydantic + WebSocket Full-Duplex "
        "(Praktikum Minggu 5 — Teknologi IoT Prodi S1 Informatika FT UNIB)."
    ),
    version="1.0.0",
)

STATIC_DIR = Path(__file__).parent / "static"
MAX_HISTORY = 500
MAX_EVENT_LOGS = 200
FLOOD_THRESHOLD_CM = 150.0


class TelemetryPayload(BaseModel):
    node_id: str = Field(..., min_length=3, max_length=40, examples=["esp32-bengkulu-01"])
    seq: int = Field(..., ge=0, examples=[1])
    temp_c: float = Field(..., ge=-40.0, le=85.0, examples=[29.5])
    hum_pct: float = Field(..., ge=0.0, le=100.0, examples=[78.2])
    water_level_cm: float = Field(..., ge=0.0, le=500.0, examples=[85.4])
    pump_state: Literal["ON", "OFF"] = "OFF"


class ActuatorCommandRequest(BaseModel):
    pump_state: Literal["ON", "OFF"]
    source: str = "API"


telemetry_history: list[dict[str, Any]] = []
device_sockets: dict[str, WebSocket] = {}
dashboard_sockets: set[WebSocket] = set()
device_state: dict[str, str] = {}
pending_commands: dict[str, dict[str, Any]] = {}
event_logs: list[dict[str, Any]] = []


def _append_history(record: dict[str, Any]) -> None:
    telemetry_history.append(record)
    if len(telemetry_history) > MAX_HISTORY:
        del telemetry_history[: len(telemetry_history) - MAX_HISTORY]


def _append_event(entry: dict[str, Any]) -> None:
    event_logs.append(entry)
    if len(event_logs) > MAX_EVENT_LOGS:
        del event_logs[: len(event_logs) - MAX_EVENT_LOGS]


async def broadcast_dashboards(message: dict[str, Any]) -> None:
    """Broadcast JSON message to all connected dashboard WebSocket clients."""
    stale: list[WebSocket] = []
    for ws in list(dashboard_sockets):
        try:
            await ws.send_json(message)
        except Exception:
            stale.append(ws)
    for ws in stale:
        dashboard_sockets.discard(ws)


async def push_command_to_device(
    node_id: str,
    pump_state: Literal["ON", "OFF"],
    source: str = "DASHBOARD",
    cmd_id: str | None = None,
    client_sent_ms: float | None = None,
) -> dict[str, Any]:
    """Push an ACTUATOR_CMD frame immediately to the target device via WebSocket."""
    device_state[node_id] = pump_state
    cmd_id = cmd_id or uuid.uuid4().hex[:8]
    server_sent_ms = time.time() * 1000.0

    cmd_payload: dict[str, Any] = {
        "type": "ACTUATOR_CMD",
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "cmd_id": cmd_id,
        "ts_ms": round(server_sent_ms, 3),
    }

    pending_commands[cmd_id] = {
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "server_sent_ms": server_sent_ms,
        "client_sent_ms": client_sent_ms,
    }

    ws = device_sockets.get(node_id)
    delivered = False
    if ws is not None:
        try:
            await ws.send_json(cmd_payload)
            delivered = True
        except Exception:
            device_sockets.pop(node_id, None)
            delivered = False
    if not delivered:
        # Tidak ada perangkat online -> tidak akan ada ACK; jangan simpan entri pending selamanya.
        pending_commands.pop(cmd_id, None)

    log_entry = {
        "event": "WS_PUSH" if delivered else "STATE_QUEUED",
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "cmd_id": cmd_id,
        "delivered": delivered,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _append_event(log_entry)
    print(
        f"[WS-PUSH] node={node_id} pump_state={pump_state} source={source} "
        f"cmd_id={cmd_id} delivered={delivered}"
    )

    await broadcast_dashboards({"type": "COMMAND_SENT", "data": log_entry})
    return {
        "delivered": delivered,
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "cmd_id": cmd_id,
    }


@app.get("/", include_in_schema=False)
async def serve_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "connected_devices": sorted(device_sockets.keys()),
        "dashboard_clients": len(dashboard_sockets),
        "telemetry_count": len(telemetry_history),
    }


@app.post("/api/v1/telemetry", status_code=201)
async def ingest_telemetry_http(payload: TelemetryPayload) -> dict[str, Any]:
    record = payload.model_dump()
    is_flood = payload.water_level_cm >= FLOOD_THRESHOLD_CM
    record["transport"] = "HTTP_POST"
    record["alert"] = is_flood
    record["received_at"] = datetime.now(timezone.utc).isoformat()
    _append_history(record)

    if payload.node_id not in device_state:
        device_state[payload.node_id] = payload.pump_state

    auto_flood_triggered = False
    if is_flood:
        await push_command_to_device(payload.node_id, "ON", source="AUTO_FLOOD_GUARD")
        auto_flood_triggered = True

    await broadcast_dashboards({"type": "TELEMETRY", "data": record})
    return {
        "status": "accepted",
        "desired_pump_state": device_state.get(payload.node_id, "OFF"),
        "alert": is_flood,
        "auto_flood_guard": auto_flood_triggered,
    }


@app.get("/api/v1/telemetry/latest")
@app.get("/latest")
async def get_latest_telemetry() -> dict[str, Any]:
    latest = telemetry_history[-1] if telemetry_history else None
    return {
        "latest": latest,
        "history": telemetry_history[-20:],
        "count": len(telemetry_history),
        "device_state": device_state,
        "connected_devices": sorted(device_sockets.keys()),
    }


@app.get("/api/v1/stats")
async def get_telemetry_stats() -> dict[str, Any]:
    recent = telemetry_history[-50:]
    levels = [float(item["water_level_cm"]) for item in recent]
    if levels:
        avg_val = round(sum(levels) / len(levels), 2)
        min_val = round(min(levels), 2)
        max_val = round(max(levels), 2)
        alert_count = sum(1 for v in levels if v >= FLOOD_THRESHOLD_CM)
    else:
        avg_val = None
        min_val = None
        max_val = None
        alert_count = 0

    return {
        "window": 50,
        "count": len(recent),
        "water_level_cm": {
            "avg": avg_val,
            "min": min_val,
            "max": max_val,
        },
        "avg_water_level_cm": avg_val,
        "min_water_level_cm": min_val,
        "max_water_level_cm": max_val,
        "alert_count": alert_count,
        "flood_threshold_cm": FLOOD_THRESHOLD_CM,
        "device_state": device_state,
        "connected_devices": sorted(device_sockets.keys()),
    }


@app.post("/api/v1/devices/{node_id}/command")
async def send_device_command(node_id: str, req: ActuatorCommandRequest) -> dict[str, Any]:
    return await push_command_to_device(node_id, req.pump_state, source=req.source)


@app.websocket("/ws/device/{node_id}")
async def websocket_device(websocket: WebSocket, node_id: str) -> None:
    await websocket.accept()
    device_sockets[node_id] = websocket
    device_state.setdefault(node_id, "OFF")
    await broadcast_dashboards(
        {
            "type": "DEVICE_STATUS",
            "data": {
                "node_id": node_id,
                "online": True,
                "pump_state": device_state.get(node_id, "OFF"),
            },
        }
    )

    try:
        while True:
            try:
                msg = await websocket.receive_json()
            except (json.JSONDecodeError, UnicodeDecodeError, KeyError):
                # Frame bukan JSON teks yang valid: tolak tanpa memutus koneksi perangkat.
                await websocket.send_json({"type": "ERROR", "detail": "Frame harus berupa JSON teks"})
                continue
            if not isinstance(msg, dict):
                await websocket.send_json({"type": "ERROR", "detail": "Payload JSON harus berupa object"})
                continue
            if msg.get("type") == "ACK":
                now_ms = time.time() * 1000.0
                cmd_id = str(msg.get("cmd_id") or "")
                pending = pending_commands.pop(cmd_id, None)
                latency_ms = (
                    round(max(0.0, now_ms - pending["server_sent_ms"]), 2)
                    if pending is not None
                    else None
                )
                pump_state = msg.get("pump_state", device_state.get(node_id, "OFF"))
                device_state[node_id] = pump_state
                ack_record = {
                    "event": "WS_ACK",
                    "node_id": node_id,
                    "pump_state": pump_state,
                    "source": msg.get("source") or (pending["source"] if pending else "DEVICE"),
                    "cmd_id": cmd_id,
                    "latency_ms": latency_ms,
                    "ts_ms": msg.get("ts_ms"),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                _append_event(ack_record)
                print(
                    f"[WS-ACK] node={node_id} pump_state={pump_state} "
                    f"source={ack_record['source']} cmd_id={cmd_id} latency={latency_ms} ms"
                )
                await broadcast_dashboards({"type": "ACK", "data": ack_record})
            else:
                try:
                    validated = TelemetryPayload.model_validate(msg)
                except ValidationError as exc:
                    # Setara HTTP 422: laporkan error validasi Pydantic, koneksi tetap hidup.
                    await websocket.send_json(
                        {
                            "type": "ERROR",
                            "status": 422,
                            "detail": exc.errors(include_url=False, include_context=False),
                        }
                    )
                    continue
                record = validated.model_dump()
                is_flood = validated.water_level_cm >= FLOOD_THRESHOLD_CM
                record["transport"] = "WEBSOCKET"
                record["alert"] = is_flood
                record["received_at"] = datetime.now(timezone.utc).isoformat()
                _append_history(record)

                if is_flood:
                    await push_command_to_device(
                        validated.node_id, "ON", source="AUTO_FLOOD_GUARD"
                    )

                await broadcast_dashboards({"type": "TELEMETRY", "data": record})
    except WebSocketDisconnect:
        pass
    finally:
        # Selalu bersihkan registri soket (juga saat error tak terduga) agar tidak ada soket "hantu".
        if device_sockets.get(node_id) is websocket:
            device_sockets.pop(node_id, None)
        await broadcast_dashboards(
            {
                "type": "DEVICE_STATUS",
                "data": {
                    "node_id": node_id,
                    "online": False,
                    "pump_state": device_state.get(node_id, "OFF"),
                },
            }
        )


@app.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket) -> None:
    await websocket.accept()
    dashboard_sockets.add(websocket)
    await websocket.send_json(
        {
            "type": "INIT",
            "data": {
                "history": telemetry_history[-20:],
                "device_state": device_state,
                "connected_devices": sorted(device_sockets.keys()),
                "event_logs": event_logs[-20:],
            },
        }
    )

    try:
        while True:
            try:
                msg = await websocket.receive_json()
            except (json.JSONDecodeError, UnicodeDecodeError, KeyError):
                continue
            if isinstance(msg, dict) and msg.get("type") == "ACTUATOR_CMD":
                target_node = str(msg.get("node_id") or "esp32-bengkulu-01")
                pump_state: Literal["ON", "OFF"] = (
                    "ON" if msg.get("pump_state") == "ON" else "OFF"
                )
                cmd_id = msg.get("cmd_id")
                client_sent_ms = msg.get("client_sent_ms")
                await push_command_to_device(
                    target_node,
                    pump_state,
                    source="DASHBOARD",
                    cmd_id=cmd_id,
                    client_sent_ms=client_sent_ms,
                )
    except WebSocketDisconnect:
        pass
    finally:
        dashboard_sockets.discard(websocket)
