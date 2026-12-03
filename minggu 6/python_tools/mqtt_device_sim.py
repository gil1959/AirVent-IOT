#!/usr/bin/env python3
"""
MQTT Device Simulator — Lab-4 Minggu 6 (Teknologi IoT FT UNIB)
Mensimulasikan node sensor kebun kopi dengan dukungan QoS 0/1/2,
Last Will and Testament (LWT), Retained status, dan mode --crash-after
untuk memicu LWT tanpa paket DISCONNECT.
"""

import argparse
from datetime import datetime
import json
import os
import random
import sys
import time
import paho.mqtt.client as mqtt


def now_str() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simulator node sensor MQTT untuk eksperimen QoS 0/1/2, Retained, dan LWT."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Alamat broker MQTT (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="Port broker MQTT (default: 1883)")
    parser.add_argument("--group-id", default="rejang-lebong", help="Group/lokasi ID pada hierarki topik")
    parser.add_argument("--node-id", default="node-01", help="ID node sensor")
    parser.add_argument(
        "--qos",
        type=int,
        default=1,
        choices=[0, 1, 2],
        help="QoS publikasi telemetri (0, 1, atau 2; default: 1)",
    )
    parser.add_argument("--keepalive", type=int, default=10, help="Keep-Alive MQTT dalam detik (default: 10)")
    parser.add_argument(
        "--crash-after",
        type=float,
        default=0.0,
        help="Jika > 0, keluar paksa via os._exit(1) setelah N detik TANPA paket DISCONNECT",
    )
    parser.add_argument("--interval", type=float, default=2.0, help="Interval kirim telemetri dalam detik (default: 2.0)")
    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Jumlah pesan telemetri yang dikirim sebelum berhenti sopan (0 = terus-menerus)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    base_topic = f"unib/{args.group_id}/kebun-kopi/{args.node_id}"
    topic_telemetry = f"{base_topic}/telemetry"
    topic_status = f"{base_topic}/status"
    client_id = f"unib-sim-{args.group_id}-{args.node_id}"

    connected_flag = {"ok": False}

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            connected_flag["ok"] = True
            print(
                f"[{now_str()}] TERHUBUNG ke {args.host}:{args.port} | "
                f"client_id={client_id} | keepalive={args.keepalive}s | qos={args.qos}"
            )
            online_payload = json.dumps(
                {"node_id": args.node_id, "status": "online", "ts": now_str()}
            )
            client.publish(topic_status, payload=online_payload, qos=1, retain=True)
            print(f"[{now_str()}] PUB status ONLINE (retained=True) -> {topic_status}")
        else:
            print(f"[{now_str()}] Gagal terhubung, reason_code={reason_code}")

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=True,
        protocol=mqtt.MQTTv311,
    )
    client.on_connect = on_connect

    # Daftarkan LWT pada paket CONNECT (qos=1, retain=True)
    lwt_payload = json.dumps(
        {"node_id": args.node_id, "status": "offline", "reason": "lwt_unexpected_disconnect"}
    )
    client.will_set(topic_status, payload=lwt_payload, qos=1, retain=True)

    try:
        client.connect(args.host, args.port, keepalive=args.keepalive)
    except Exception as exc:
        print(f"[{now_str()}] Gagal koneksi awal ke broker: {exc}", file=sys.stderr)
        sys.exit(1)

    client.loop_start()

    # Tunggu koneksi siap
    wait_start = time.time()
    while not connected_flag["ok"] and (time.time() - wait_start) < 10.0:
        time.sleep(0.1)

    if not connected_flag["ok"]:
        print(f"[{now_str()}] Timeout: gagal terhubung ke broker {args.host}:{args.port}", file=sys.stderr)
        client.loop_stop()
        sys.exit(1)

    t_start = time.time()
    seq = 0

    try:
        while True:
            # Jika --crash-after N aktif, keluar paksa via os._exit(1) TANPA paket DISCONNECT!
            if args.crash_after > 0 and (time.time() - t_start) >= args.crash_after:
                print(
                    f"\n[{now_str()}] [CRASH SIMULASI] t_crash tercapai setelah "
                    f"{time.time() - t_start:.2f}s. Keluar paksa dengan os._exit(1) TANPA DISCONNECT!"
                )
                sys.stdout.flush()
                os._exit(1)

            seq += 1
            payload = {
                "node_id": args.node_id,
                "seq": seq,
                "temperature_c": round(random.uniform(22.0, 29.5), 2),
                "humidity_pct": round(random.uniform(60.0, 88.0), 2),
                "soil_moisture_pct": round(random.uniform(25.0, 75.0), 2),
                "ts": now_str(),
            }
            payload_str = json.dumps(payload)
            info = client.publish(topic_telemetry, payload=payload_str, qos=args.qos, retain=False)
            info.wait_for_publish(timeout=5.0)
            print(f"[{now_str()}] PUB qos={args.qos} seq={seq} -> {topic_telemetry} | {payload_str}")

            if args.count > 0 and seq >= args.count:
                print(f"[{now_str()}] Selesai mengirim {args.count} pesan. Menutup koneksi secara sopan.")
                break

            # Tidur bertahap agar --crash-after presisi
            sleep_end = time.time() + args.interval
            while time.time() < sleep_end:
                if args.crash_after > 0 and (time.time() - t_start) >= args.crash_after:
                    break
                time.sleep(0.1)

    except KeyboardInterrupt:
        print(f"\n[{now_str()}] Dihentikan secara sopan (Ctrl+C). Mengirim status offline & DISCONNECT...")
        offline_payload = json.dumps(
            {"node_id": args.node_id, "status": "offline", "reason": "graceful_disconnect"}
        )
        info = client.publish(topic_status, payload=offline_payload, qos=1, retain=True)
        info.wait_for_publish(timeout=3.0)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
