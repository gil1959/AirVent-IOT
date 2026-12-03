"""
Runner Eksperimen Terpadu Lab-5 Minggu 7 (Lintas Platform: Windows / macOS / Linux)
Menjalankan seluruh tahapan Ceklis Verifikasi 1 s.d. 4 secara otomatis apabila Docker
belum terpasang pada mesin lokal, menggunakan komponen asli:
  - FastAPI + Uvicorn (http_server.py)
  - Broker MQTT 3.1.1 (mqtt_broker_local.py)
  - Server CoAP aiocoap (coap_server.py)
  - Emulator Jaringan Egress setara tc netem (netem_proxy_local.py)
  - Klien Uji CoAP & Benchmarking (coap_client_demo.py & benchmark_protocols.py)
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import time

import uvicorn

from http_server import app as fastapi_app
from mqtt_broker_local import LocalMQTTBroker
from netem_proxy_local import NetemProfile, TCPNetemRelay, UDPNetemRelay
from coap_server import WaterLevelResource, SirenActuatorResource, BatterySensorResource

import aiocoap
import aiocoap.resource as resource


BASE_DIR = Path(__file__).resolve().parent


async def start_inproc_coap_server(host: str, port: int) -> tuple[aiocoap.Context, asyncio.Task[None]]:
    root = resource.Site()
    water_res = WaterLevelResource()
    siren_res = SirenActuatorResource()
    battery_res = BatterySensorResource()

    root.add_resource(
        [".well-known", "core"],
        resource.WKCResource(root.get_resources_as_linkheader),
    )
    root.add_resource(["sensor", "water"], water_res)
    root.add_resource(["actuator", "siren"], siren_res)
    root.add_resource(["sensor", "battery"], battery_res)

    ctx = await aiocoap.Context.create_server_context(root, bind=(host, port))
    notify_task = asyncio.create_task(water_res.periodic_notify())
    return ctx, notify_task


async def run_cli_cmd(cmd: list[str]) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(BASE_DIR),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    stdout_bytes, _ = await proc.communicate()
    text = stdout_bytes.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Command gagal ({proc.returncode}): {' '.join(cmd)}\n{text}")
    return text


async def stage_exp1_and_c6(coap_port: int = 5683) -> None:
    logs_dir = BASE_DIR / "logs"
    logs_dir.mkdir(exist_ok=True)

    ctx, notify_task = await start_inproc_coap_server("127.0.0.1", coap_port)
    await asyncio.sleep(0.3)

    captured = io.StringIO()

    def log_print(block: str) -> None:
        print(block)
        captured.write(block + "\n")

    try:
        log_print("======================================================================")
        log_print("EKSPERIMEN 1 & SOAL C6 — UJI COAP DISCOVERY, GET, PUT, OBSERVE, BATTERY")
        log_print("======================================================================\n")

        out1 = await run_cli_cmd(
            [sys.executable, "coap_client_demo.py", "--host", "127.0.0.1", "--port", str(coap_port), "--mode", "discover"]
        )
        log_print("--- [1] Uji Resource Discovery (/.well-known/core) ---")
        log_print(out1.strip() + "\n")

        out2 = await run_cli_cmd(
            [sys.executable, "coap_client_demo.py", "--host", "127.0.0.1", "--port", str(coap_port), "--mode", "get", "--path", "/sensor/water"]
        )
        log_print("--- [2] Uji GET CON vs NON pada /sensor/water ---")
        log_print(out2.strip() + "\n")

        out3 = await run_cli_cmd(
            [sys.executable, "coap_client_demo.py", "--host", "127.0.0.1", "--port", str(coap_port), "--mode", "put", "--path", "/actuator/siren", "--payload", "ON"]
        )
        log_print("--- [3] Uji Kendali Aktuator PUT /actuator/siren (ON) ---")
        log_print(out3.strip() + "\n")

        out4 = await run_cli_cmd(
            [sys.executable, "coap_client_demo.py", "--host", "127.0.0.1", "--port", str(coap_port), "--mode", "observe", "--count", "3"]
        )
        log_print("--- [4] Uji Mekanisme CoAP Observe RFC 7641 (3 Push Periodik @ 3 Detik) ---")
        log_print(out4.strip() + "\n")

        out5 = await run_cli_cmd(
            [sys.executable, "coap_client_demo.py", "--host", "127.0.0.1", "--port", str(coap_port), "--mode", "battery", "--payload", "3.85"]
        )
        log_print("--- [5] Verifikasi Soal C6: Resource Baru /sensor/battery (GET & PUT low_batt_v) ---")
        log_print(out5.strip() + "\n")

    finally:
        notify_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await notify_task
        await ctx.shutdown()

    log_file = logs_dir / "exp1_coap_and_c6_battery.log"
    log_file.write_text(captured.getvalue(), encoding="utf-8")
    print(f"[+] Bukti log Eksperimen 1 & Soal C6 disimpan ke: {log_file}")


async def stage_exp2_and_exp3() -> None:
    logs_dir = BASE_DIR / "logs"
    logs_dir.mkdir(exist_ok=True)

    # Port upstream internal (sebelum proxy netem)
    up_http_port = 18000
    up_mqtt_port = 11883
    up_coap_port = 15683

    # Port menghadap bench-client (melalui netem proxy)
    pub_http_port = 8000
    pub_mqtt_port = 1883
    pub_coap_port = 5683

    # 1) Jalankan FastAPI HTTP Server
    uv_cfg = uvicorn.Config(
        fastapi_app, host="127.0.0.1", port=up_http_port, log_level="error", access_log=False
    )
    uv_server = uvicorn.Server(uv_cfg)
    http_task = asyncio.create_task(uv_server.serve())

    # 2) Jalankan Local MQTT 3.1.1 Broker
    mqtt_broker = LocalMQTTBroker()
    mqtt_srv = await asyncio.start_server(mqtt_broker.handle_client, "127.0.0.1", up_mqtt_port)

    # 3) Jalankan CoAP Server (aiocoap)
    coap_ctx, notify_task = await start_inproc_coap_server("127.0.0.1", up_coap_port)

    # 4) Jalankan Netem Proxy (TCP HTTP, TCP MQTT, UDP CoAP) dengan seed tetap agar dapat direproduksi
    profile = NetemProfile(delay_ms=0.0, jitter_ms=0.0, loss_pct=0.0, rng_seed=202607)
    http_relay = TCPNetemRelay("127.0.0.1", pub_http_port, "127.0.0.1", up_http_port, profile)
    mqtt_relay = TCPNetemRelay("127.0.0.1", pub_mqtt_port, "127.0.0.1", up_mqtt_port, profile)
    await http_relay.start()
    await mqtt_relay.start()

    loop = asyncio.get_running_loop()
    udp_relay_proto = UDPNetemRelay("127.0.0.1", up_coap_port, profile)
    udp_transport, _ = await loop.create_datagram_endpoint(
        lambda: udp_relay_proto,
        local_addr=("127.0.0.1", pub_coap_port),
    )

    await asyncio.sleep(0.5)
    bench_log = io.StringIO()

    def record(msg: str) -> None:
        print(msg)
        bench_log.write(msg + "\n")

    try:
        scenarios = [
            ("A_baseline_0loss_0ms", 0.0, 0.0, 0.0, True),
            ("B_cellular_5loss_100ms", 100.0, 20.0, 5.0, False),
            ("C_poor_15loss_200ms", 200.0, 50.0, 15.0, False),
        ]

        for label, delay_ms, jitter_ms, loss_pct, reset_csv in scenarios:
            profile.delay_ms = delay_ms
            profile.jitter_ms = jitter_ms
            profile.loss_pct = loss_pct
            record(
                f"\n[NETEM] Mengatur profil jaringan '{label}': "
                f"delay={delay_ms}ms +- {jitter_ms}ms, loss={loss_pct}%"
            )

            cmd = [
                sys.executable,
                "benchmark_protocols.py",
                "--http-host", "127.0.0.1",
                "--http-port", str(pub_http_port),
                "--mqtt-host", "127.0.0.1",
                "--mqtt-port", str(pub_mqtt_port),
                "--coap-host", "127.0.0.1",
                "--coap-port", str(pub_coap_port),
                "--samples", "30",
                "--label", label,
            ]
            if reset_csv:
                cmd.append("--reset-csv")

            out = await run_cli_cmd(cmd)
            record(out.strip())

        # Wajib reset aturan netem setelah selesai eksperimen!
        profile.reset()
        record(
            f"\n[NETEM RESET] Aturan netem berhasil di-reset -> "
            f"delay={profile.delay_ms}ms, jitter={profile.jitter_ms}ms, loss={profile.loss_pct}%"
        )

        # Eksekusi pembuatan grafik Soal C3
        plot_out = await run_cli_cmd(
            [sys.executable, "plot_benchmarks.py", "--csv", "benchmark_results.csv", "--outdir", "figures"]
        )
        record("\n" + plot_out.strip())

    finally:
        udp_relay_proto.close_all()
        udp_transport.close()
        await http_relay.stop()
        await mqtt_relay.stop()
        notify_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await notify_task
        await coap_ctx.shutdown()
        mqtt_srv.close()
        await mqtt_srv.wait_closed()
        uv_server.should_exit = True
        await http_task

    log_file = logs_dir / "exp2_benchmark_netem.log"
    log_file.write_text(bench_log.getvalue(), encoding="utf-8")
    print(f"[+] Bukti log Eksperimen 2 & 3 disimpan ke: {log_file}")


async def main_async(stage: str) -> None:
    if stage in {"exp1", "all"}:
        await stage_exp1_and_c6()
    if stage in {"exp2", "all"}:
        await stage_exp2_and_exp3()


def main() -> None:
    parser = argparse.ArgumentParser(description="Runner Otomatis Lab-5 Minggu 7")
    parser.add_argument(
        "--stage",
        choices=["exp1", "exp2", "all"],
        default="all",
        help="Tahap eksperimen yang ingin dijalankan",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.stage))


if __name__ == "__main__":
    main()
