"""
Lab-5 Minggu 7 — Klien Uji CoAP (Discovery, GET CON/NON, PUT Actuator, Observe RFC 7641, & C6 Battery)
Contoh penggunaan sesuai modul praktikum:
  python3 coap_client_demo.py --host coap-server --mode discover
  python3 coap_client_demo.py --host coap-server --mode get
  python3 coap_client_demo.py --host coap-server --mode put --payload ON
  python3 coap_client_demo.py --host coap-server --mode observe
  python3 coap_client_demo.py --host coap-server --mode battery
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

import aiocoap


async def mode_discover(ctx: aiocoap.Context, host: str, port: int) -> None:
    uri = f"coap://{host}:{port}/.well-known/core"
    print(f"[DISCOVER] GET {uri}")
    t0 = time.perf_counter()
    req = aiocoap.Message(code=aiocoap.GET, uri=uri, mtype=aiocoap.CON)
    resp = await asyncio.wait_for(ctx.request(req).response, timeout=5.0)
    rtt_ms = (time.perf_counter() - t0) * 1000.0
    body = resp.payload.decode("utf-8", errors="replace")
    print(f"[DISCOVER] Code={resp.code} | RTT={rtt_ms:.2f} ms")
    print(f"[DISCOVER] Raw CoRE Link Format (RFC 6690):\n{body}\n")
    print("[DISCOVER] Daftar Resource Terdeteksi:")
    for entry in body.split(","):
        print(f"  - {entry.strip()}")


async def mode_get(ctx: aiocoap.Context, host: str, port: int, path: str) -> None:
    clean_path = path if path.startswith("/") else f"/{path}"
    uri = f"coap://{host}:{port}{clean_path}"

    for label, mtype in [("CON (Confirmable)", aiocoap.CON), ("NON (Non-Confirmable)", aiocoap.NON)]:
        t0 = time.perf_counter()
        req = aiocoap.Message(code=aiocoap.GET, uri=uri, mtype=mtype)
        resp = await asyncio.wait_for(ctx.request(req).response, timeout=5.0)
        rtt_ms = (time.perf_counter() - t0) * 1000.0
        print(
            f"[GET {label}] URI={uri} | Code={resp.code} | RTT={rtt_ms:.2f} ms | "
            f"Payload={resp.payload.decode('utf-8', errors='replace')}"
        )


async def mode_put(ctx: aiocoap.Context, host: str, port: int, path: str, payload: str) -> None:
    clean_path = path if path.startswith("/") else f"/{path}"
    uri = f"coap://{host}:{port}{clean_path}"
    t0 = time.perf_counter()
    req = aiocoap.Message(
        code=aiocoap.PUT,
        uri=uri,
        mtype=aiocoap.CON,
        payload=payload.encode("utf-8"),
        content_format=50 if payload.strip().startswith("{") else 0,
    )
    resp = await asyncio.wait_for(ctx.request(req).response, timeout=5.0)
    rtt_ms = (time.perf_counter() - t0) * 1000.0
    print(
        f"[PUT] URI={uri} | Sent={payload!r} | Code={resp.code} | RTT={rtt_ms:.2f} ms | "
        f"Response={resp.payload.decode('utf-8', errors='replace')}"
    )


async def mode_observe(
    ctx: aiocoap.Context, host: str, port: int, path: str, max_updates: int
) -> None:
    clean_path = path if path.startswith("/") else f"/{path}"
    uri = f"coap://{host}:{port}{clean_path}"
    print(f"[OBSERVE] Mendaftarkan RFC 7641 Observe ke {uri} (Ctrl+C untuk berhenti)...")

    req = aiocoap.Message(code=aiocoap.GET, uri=uri, observe=0)
    pr = ctx.request(req)

    first = await asyncio.wait_for(pr.response, timeout=5.0)
    obs_seq = first.opt.observe
    print(
        f"[OBS INIT] observe_seq={obs_seq} | Code={first.code} | "
        f"Payload={first.payload.decode('utf-8', errors='replace')}"
    )

    count = 0
    try:
        async for notification in pr.observation:
            count += 1
            ts_str = time.strftime("%H:%M:%S")
            print(
                f"[OBS PUSH #{count} @ {ts_str}] observe_seq={notification.opt.observe} | "
                f"Code={notification.code} | "
                f"Payload={notification.payload.decode('utf-8', errors='replace')}"
            )
            if max_updates > 0 and count >= max_updates:
                pr.observation.cancel()
                break
    except asyncio.CancelledError:
        pass


async def mode_battery_c6(ctx: aiocoap.Context, host: str, port: int, threshold: str) -> None:
    print("=== VERIFIKASI SOAL C6: RESOURCE BARU /sensor/battery ===")
    await mode_discover(ctx, host, port)
    print("\n1) Uji GET /sensor/battery (Kondisi Awal):")
    await mode_get(ctx, host, port, "/sensor/battery")
    print(f"\n2) Uji PUT /sensor/battery (Ubah low_batt_v -> {threshold}):")
    put_body = threshold if threshold.strip().startswith("{") else f'{{"low_batt_v":{threshold}}}'
    await mode_put(ctx, host, port, "/sensor/battery", put_body)
    print("\n3) Uji GET /sensor/battery (Setelah Perubahan Ambang):")
    await mode_get(ctx, host, port, "/sensor/battery")


async def run_client(args: argparse.Namespace) -> None:
    ctx = await aiocoap.Context.create_client_context()
    try:
        if args.mode == "discover":
            await mode_discover(ctx, args.host, args.port)
        elif args.mode == "get":
            await mode_get(ctx, args.host, args.port, args.path)
        elif args.mode == "put":
            await mode_put(ctx, args.host, args.port, args.path, args.payload)
        elif args.mode == "observe":
            await mode_observe(ctx, args.host, args.port, args.obs_path, args.count)
        elif args.mode == "battery":
            await mode_battery_c6(ctx, args.host, args.port, args.payload)
    finally:
        await ctx.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab-5 CoAP Client Demo")
    default_host = "127.0.0.1" if sys.platform == "win32" else "coap-server"
    parser.add_argument("--host", default=default_host, help="CoAP server hostname/IP")
    parser.add_argument("--port", type=int, default=5683, help="CoAP UDP port")
    parser.add_argument(
        "--mode",
        choices=["discover", "get", "put", "observe", "battery"],
        required=True,
        help="Mode pengujian CoAP",
    )
    parser.add_argument("--path", default="/actuator/siren", help="URI path untuk mode get/put")
    parser.add_argument("--obs-path", default="/sensor/water", help="URI path untuk mode observe")
    parser.add_argument("--payload", default="ON", help="Payload untuk mode put / battery")
    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Batas jumlah notifikasi observe (0 = tak terbatas sampai Ctrl+C)",
    )
    args = parser.parse_args()

    try:
        asyncio.run(run_client(args))
    except KeyboardInterrupt:
        print("\n[INFO] Klien CoAP dihentikan oleh pengguna.")


if __name__ == "__main__":
    main()
