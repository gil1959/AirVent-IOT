"""
Lab-5 Minggu 7 — Skrip Benchmarking Tiga Protokol IoT (HTTP/1.1, MQTT QoS 0/1, CoAP CON/NON)
Prodi S1 Informatika FT UNIB — Teknologi Internet of Things

Contoh eksekusi sesuai panduan praktikum (di dalam lab5_bench_client):
  python3 benchmark_protocols.py \
    --http-host http-server --mqtt-host mosquitto --coap-host coap-server \
    --samples 30 --label "A_baseline_0loss_0ms"
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from pathlib import Path
import statistics
import sys
import threading
import time
from typing import Any
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

import aiocoap
import httpx
import paho.mqtt.client as mqtt

# Kontrol Sampel Uji (Bagian 1.2): Payload seragam tepat 60 byte untuk seluruh protokol
SAMPLE_PAYLOAD = b'{"node":"das-bengkulu-01","water_cm":142.50,"batt_v":3.7800}'
assert len(SAMPLE_PAYLOAD) == 60, f"Payload harus 60 byte, aktual={len(SAMPLE_PAYLOAD)}"

# Topik MQTT 28 karakter -> FixedHdr(2B) + TopicLen(2B) + Topic(28B) = 32B (QoS 0) / 34B (QoS 1)
MQTT_TOPIC = "unib/das-bengkulu/water/data"
assert len(MQTT_TOPIC) == 28


def make_seq_payload(seq: int) -> bytes:
    """Membuat payload JSON valid tepat 60 byte dengan nomor urut korelasi MQTT."""
    body = f'{{"seq":"{seq:03d}","node":"das-bengkulu-01","water":142.5,"v":3.8}}'.encode("ascii")
    assert len(body) == 60, f"Seq payload harus 60 byte, aktual={len(body)}"
    return body


def percentile(values: list[float], pct: float) -> float:
    """Menghitung persentil linier (P50, P95) secara akurat."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    val = ordered[low] * (1.0 - weight) + ordered[high] * weight
    return round(val, 2)


def summarize(
    label: str,
    protocol: str,
    n: int,
    ok: int,
    latencies: list[float],
    app_hdr_bytes: int,
) -> dict[str, Any]:
    mean_ms = round(statistics.mean(latencies), 2) if latencies else 0.0
    return {
        "label": label,
        "protocol": protocol,
        "samples": n,
        "ok": ok,
        "delivery_pct": round((ok / n) * 100.0, 1) if n > 0 else 0.0,
        "mean_ms": mean_ms,
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
        "app_hdr_bytes": app_hdr_bytes,
    }


async def bench_http(
    host: str,
    port: int,
    n: int,
    keep_alive: bool,
    label: str,
) -> dict[str, Any]:
    url = f"http://{host}:{port}/sensor/water"
    latencies: list[float] = []
    ok = 0
    proto_name = "HTTP POST (Keep-Alive)" if keep_alive else "HTTP POST (Close)"

    if keep_alive:
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
        async with httpx.AsyncClient(limits=limits, timeout=4.5) as client:
            # Warm-up koneksi TCP agar pengukuran fokus pada HTTP Keep-Alive
            try:
                await client.get(f"http://{host}:{port}/health")
            except Exception:
                pass

            for _ in range(n):
                t0 = time.perf_counter()
                try:
                    resp = await client.post(
                        url,
                        content=SAMPLE_PAYLOAD,
                        headers={"Content-Type": "application/json"},
                    )
                    if resp.status_code < 400:
                        latencies.append((time.perf_counter() - t0) * 1000.0)
                        ok += 1
                except Exception:
                    pass
    else:
        # Connection: close -> memaksa TCP 3-Way Handshake baru pada setiap sampel
        limits = httpx.Limits(max_keepalive_connections=0, max_connections=1)
        async with httpx.AsyncClient(limits=limits, timeout=4.5) as client:
            for _ in range(n):
                t0 = time.perf_counter()
                try:
                    resp = await client.post(
                        url,
                        content=SAMPLE_PAYLOAD,
                        headers={
                            "Content-Type": "application/json",
                            "Connection": "close",
                        },
                    )
                    if resp.status_code < 400:
                        latencies.append((time.perf_counter() - t0) * 1000.0)
                        ok += 1
                except Exception:
                    pass

    return summarize(label, proto_name, n, ok, latencies, app_hdr_bytes=185)


def bench_mqtt_sync(
    host: str,
    port: int,
    n: int,
    qos: int,
    label: str,
) -> dict[str, Any]:
    proto_name = f"MQTT QoS {qos}"
    app_hdr = 32 if qos == 0 else 34
    topic = f"{MQTT_TOPIC}"

    latencies: list[float] = []
    ok = 0

    if qos == 1:
        # Pada QoS 1, RTT diukur dari PUBLISH hingga paket PUBACK diterima dari broker
        pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"lab5-pub-q1-{int(time.time()*1000)%100000}")
        pub.connect(host, port, keepalive=60)
        pub.loop_start()
        time.sleep(0.15)
        try:
            for i in range(n):
                payload = make_seq_payload(i)
                t0 = time.perf_counter()
                try:
                    info = pub.publish(topic, payload=payload, qos=1)
                    info.wait_for_publish(timeout=4.5)
                    if info.is_published():
                        latencies.append((time.perf_counter() - t0) * 1000.0)
                        ok += 1
                except Exception:
                    pass
        finally:
            pub.loop_stop()
            pub.disconnect()
    else:
        # Pada QoS 0 (tanpa PUBACK), RTT end-to-end diukur via loopback subscriber lokal
        recv_events: dict[int, float] = {}
        cond = threading.Condition()
        sub_ready = threading.Event()

        def on_subscribe(_client: Any, _userdata: Any, _mid: Any, _reason_codes: Any, _props: Any = None) -> None:
            sub_ready.set()

        def on_message(_client: Any, _userdata: Any, msg: mqtt.MQTTMessage) -> None:
            t_arr = time.perf_counter()
            try:
                parsed = json.loads(msg.payload.decode("utf-8"))
                seq_num = int(parsed["seq"])
                with cond:
                    recv_events[seq_num] = t_arr
                    cond.notify_all()
            except Exception:
                pass

        sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"lab5-sub-q0-{int(time.time()*1000)%100000}")
        sub.on_subscribe = on_subscribe
        sub.on_message = on_message
        sub.connect(host, port, keepalive=60)
        sub.loop_start()
        sub.subscribe(topic, qos=0)
        sub_ready.wait(timeout=3.0)

        pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"lab5-pub-q0-{int(time.time()*1000)%100000}")
        pub.connect(host, port, keepalive=60)
        pub.loop_start()
        time.sleep(0.15)

        try:
            # Batas kesegaran telemetri QoS 0 (tanpa jaminan aplikasi): 1.2 detik
            for i in range(n):
                payload = make_seq_payload(i)
                t0 = time.perf_counter()
                pub.publish(topic, payload=payload, qos=0)
                deadline = t0 + 1.2
                arrived_at = None
                with cond:
                    while i not in recv_events:
                        rem = deadline - time.perf_counter()
                        if rem <= 0:
                            break
                        cond.wait(timeout=rem)
                    arrived_at = recv_events.get(i)
                if arrived_at is not None:
                    latencies.append((arrived_at - t0) * 1000.0)
                    ok += 1
        finally:
            pub.loop_stop()
            pub.disconnect()
            sub.loop_stop()
            sub.disconnect()

    return summarize(label, proto_name, n, ok, latencies, app_hdr_bytes=app_hdr)


async def bench_coap(
    host: str,
    port: int,
    n: int,
    confirmable: bool,
    label: str = "",
) -> dict[str, Any]:
    """Listing 2: Inti Pengukur CoAP CON vs NON sesuai Modul Minggu 7."""
    ctx = await aiocoap.Context.create_client_context()
    mtype = aiocoap.CON if confirmable else aiocoap.NON
    proto_name = "CoAP CON" if confirmable else "CoAP NON"
    latencies: list[float] = []
    ok = 0

    for _ in range(n):
        req = aiocoap.Message(
            code=aiocoap.POST,
            uri=f"coap://{host}:{port}/sensor/water",
            mtype=mtype,
            payload=SAMPLE_PAYLOAD,
            content_format=50,
        )
        t0 = time.perf_counter()
        try:
            resp = await asyncio.wait_for(ctx.request(req).response, timeout=4.5)
            if resp.code.is_successful():
                latencies.append((time.perf_counter() - t0) * 1000.0)
                ok += 1
        except Exception:
            pass

    await ctx.shutdown()
    return summarize(label, proto_name, n, ok, latencies, app_hdr_bytes=18)


def append_csv(csv_path: Path, rows: list[dict[str, Any]], reset: bool = False) -> None:
    fieldnames = [
        "label",
        "protocol",
        "samples",
        "ok",
        "delivery_pct",
        "mean_ms",
        "p50_ms",
        "p95_ms",
        "app_hdr_bytes",
    ]
    write_header = reset or (not csv_path.exists()) or csv_path.stat().st_size == 0
    mode = "w" if reset else "a"
    with csv_path.open(mode, newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def print_summary_table(label: str, rows: list[dict[str, Any]]) -> None:
    print(f"\n=== HASIL BENCHMARK SKENARIO: {label} (Payload={len(SAMPLE_PAYLOAD)} B) ===")
    header = (
        f"{'Protokol':<24} | {'Sukses (%)':>10} | {'Mean (ms)':>10} | "
        f"{'P50 (ms)':>9} | {'P95 (ms)':>9} | {'AppHdr (B)':>10}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['protocol']:<24} | {r['delivery_pct']:>9.1f}% | {r['mean_ms']:>10.2f} | "
            f"{r['p50_ms']:>9.2f} | {r['p95_ms']:>9.2f} | {r['app_hdr_bytes']:>10d}"
        )


async def run_all(args: argparse.Namespace) -> None:
    if args.samples < 30:
        print(
            f"[PERINGATAN] Modul mewajibkan N >= 30 sampel (diberikan {args.samples}).",
            file=sys.stderr,
        )

    print(f"[*] Menjalankan skenario '{args.label}' dengan N={args.samples} sampel/protokol...")

    rows: list[dict[str, Any]] = []
    rows.append(
        await bench_http(args.http_host, args.http_port, args.samples, keep_alive=False, label=args.label)
    )
    rows.append(
        await bench_http(args.http_host, args.http_port, args.samples, keep_alive=True, label=args.label)
    )
    rows.append(
        await asyncio.to_thread(
            bench_mqtt_sync, args.mqtt_host, args.mqtt_port, args.samples, 0, args.label
        )
    )
    rows.append(
        await asyncio.to_thread(
            bench_mqtt_sync, args.mqtt_host, args.mqtt_port, args.samples, 1, args.label
        )
    )
    rows.append(
        await bench_coap(args.coap_host, args.coap_port, args.samples, confirmable=True, label=args.label)
    )
    rows.append(
        await bench_coap(args.coap_host, args.coap_port, args.samples, confirmable=False, label=args.label)
    )

    csv_path = Path(args.csv)
    append_csv(csv_path, rows, reset=args.reset_csv)
    print_summary_table(args.label, rows)
    print(f"[+] Data tersimpan ke: {csv_path.resolve()}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab-5 Protocol Benchmarking (HTTP, MQTT, CoAP)")
    default_http = "127.0.0.1" if sys.platform == "win32" else "http-server"
    default_mqtt = "127.0.0.1" if sys.platform == "win32" else "mosquitto"
    default_coap = "127.0.0.1" if sys.platform == "win32" else "coap-server"

    parser.add_argument("--http-host", default=default_http, help="Hostname server HTTP FastAPI")
    parser.add_argument("--http-port", type=int, default=8000, help="Port TCP HTTP")
    parser.add_argument("--mqtt-host", default=default_mqtt, help="Hostname broker MQTT Mosquitto")
    parser.add_argument("--mqtt-port", type=int, default=1883, help="Port TCP MQTT")
    parser.add_argument("--coap-host", default=default_coap, help="Hostname server CoAP aiocoap")
    parser.add_argument("--coap-port", type=int, default=5683, help="Port UDP CoAP")
    parser.add_argument("--samples", type=int, default=30, help="Jumlah sampel per protokol (wajib >= 30)")
    parser.add_argument("--label", default="A_baseline_0loss_0ms", help="Label skenario uji")
    parser.add_argument("--csv", default="benchmark_results.csv", help="Lokasi berkas CSV keluaran")
    parser.add_argument("--reset-csv", action="store_true", help="Timpa berkas CSV dari awal")
    args = parser.parse_args()

    asyncio.run(run_all(args))


if __name__ == "__main__":
    main()
