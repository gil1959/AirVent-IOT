from __future__ import annotations

import argparse
import asyncio
import json
import math
import time

import httpx
import websockets


async def run_simulator(
    host: str,
    port: int,
    node_id: str,
    duration: float,
    interval: float,
    flood_seq: int,
) -> None:
    ws_url = f"ws://{host}:{port}/ws/device/{node_id}"
    http_url = f"http://{host}:{port}/api/v1/telemetry"
    current_pump_state = "OFF"
    stop_event = asyncio.Event()

    async with websockets.connect(
        ws_url, ping_interval=15, ping_timeout=5, compression=None
    ) as ws:
        print(f"[WS CONNECT] Terhubung ke {ws_url}")

        async def receiver() -> None:
            nonlocal current_pump_state
            try:
                async for raw_msg in ws:
                    msg = json.loads(raw_msg)
                    if msg.get("type") == "ACTUATOR_CMD":
                        current_pump_state = msg.get("pump_state", current_pump_state)
                        source = msg.get("source", "UNKNOWN")
                        cmd_id = msg.get("cmd_id", "")
                        print(
                            f"[WS-PUSH] Diterima ACTUATOR_CMD pump_state={current_pump_state} "
                            f"source={source} cmd_id={cmd_id} -> Mengirim ACK"
                        )
                        ack_payload = json.dumps(
                            {
                                "type": "ACK",
                                "node_id": node_id,
                                "pump_state": current_pump_state,
                                "source": source,
                                "cmd_id": cmd_id,
                                "ts_ms": msg.get("ts_ms"),
                            },
                            separators=(",", ":"),
                        )
                        await ws.send(ack_payload)
            except websockets.ConnectionClosed:
                stop_event.set()

        async def sender() -> None:
            seq = 1
            start_time = time.monotonic()
            async with httpx.AsyncClient(timeout=3.0) as http_client:
                while not stop_event.is_set() and (time.monotonic() - start_time) < duration:
                    temp_c = round(28.5 + 2.2 * math.sin(seq * 0.4), 2)
                    hum_pct = round(74.0 + 4.5 * math.cos(seq * 0.3), 2)
                    if flood_seq > 0 and seq == flood_seq:
                        water_level_cm = 165.5
                    else:
                        water_level_cm = round(82.0 + 18.0 * math.sin(seq * 0.5), 2)

                    payload_dict = {
                        "node_id": node_id,
                        "seq": seq,
                        "temp_c": temp_c,
                        "hum_pct": hum_pct,
                        "water_level_cm": water_level_cm,
                        "pump_state": current_pump_state,
                    }
                    payload_str = json.dumps(payload_dict, separators=(",", ":"))
                    payload_bytes = payload_str.encode("utf-8")

                    if seq % 2 == 1:
                        resp = await http_client.post(
                            http_url,
                            content=payload_bytes,
                            headers={"Content-Type": "application/json"},
                        )
                        print(
                            f"[HTTP POST #{seq}] Kode={resp.status_code} "
                            f"Payload={len(payload_bytes)} B"
                        )
                    else:
                        await ws.send(payload_str)
                        print(f"[WS SEND #{seq}] Payload={len(payload_bytes)} B")

                    seq += 1
                    await asyncio.sleep(interval)

            stop_event.set()

        recv_task = asyncio.create_task(receiver())
        send_task = asyncio.create_task(sender())
        await send_task
        recv_task.cancel()
        try:
            await recv_task
        except asyncio.CancelledError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Simulator Klien Hibrida ESP32 (HTTP POST ganjil / WebSocket genap)"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--node-id", default="esp32-bengkulu-01")
    parser.add_argument("--duration", type=float, default=30.0)
    parser.add_argument("--interval", type=float, default=1.5)
    parser.add_argument("--flood-seq", type=int, default=0)
    args = parser.parse_args()

    asyncio.run(
        run_simulator(
            host=args.host,
            port=args.port,
            node_id=args.node_id,
            duration=args.duration,
            interval=args.interval,
            flood_seq=args.flood_seq,
        )
    )


if __name__ == "__main__":
    main()
