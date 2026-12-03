#!/usr/bin/env python3
"""
MQTT Monitor Subscriber — Lab-4 Minggu 6 (Teknologi IoT FT UNIB)
Mendukung wildcard (+, #), QoS 0/1/2, deteksi flag RETAINED,
dan Persistent Session (clean_session=False).
"""

import argparse
from datetime import datetime
import sys
import paho.mqtt.client as mqtt


def now_str() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Monitor topik MQTT dengan dukungan wildcard, QoS, Retained, dan Persistent Session."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Alamat broker MQTT (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="Port broker MQTT (default: 1883)")
    parser.add_argument(
        "--topic",
        default="unib/rejang-lebong/kebun-kopi/#",
        help="Topik subscribe (mendukung wildcard + dan #)",
    )
    parser.add_argument(
        "--qos",
        type=int,
        default=2,
        choices=[0, 1, 2],
        help="QoS langganan (0, 1, atau 2; default: 2)",
    )
    parser.add_argument(
        "--persistent",
        action="store_true",
        help="Aktifkan Persistent Session (clean_session=False)",
    )
    parser.add_argument(
        "--client-id",
        default="unib-monitor-sub",
        help="Client ID MQTT (wajib konsisten untuk Persistent Session)",
    )
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    args = parse_args()
    clean_session = not args.persistent

    if args.persistent and args.client_id == "unib-monitor-sub":
        print(
            "[PERINGATAN] Mode --persistent aktif dengan client-id default. "
            "Disarankan menentukan --client-id unik (mis. --client-id tim01-sub)."
        )

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            session_present = getattr(flags, "session_present", False)
            print(
                f"[{now_str()}] TERHUBUNG ke {args.host}:{args.port} | "
                f"client_id={args.client_id} | clean_session={clean_session} | "
                f"SessionPresent={session_present}"
            )
            client.subscribe(args.topic, qos=args.qos)
            print(f"[{now_str()}] SUBSCRIBE topik='{args.topic}' qos={args.qos}")
            print("-" * 72)
        else:
            print(f"[{now_str()}] Gagal terhubung, reason_code={reason_code}")

    def on_message(client, userdata, msg):
        retained_tag = " [RETAINED]" if msg.retain else ""
        try:
            payload_text = msg.payload.decode("utf-8", errors="replace")
        except Exception:
            payload_text = repr(msg.payload)
        print(
            f"[{now_str()}]{retained_tag} topic={msg.topic} | qos={msg.qos} | "
            f"retain={msg.retain} | payload={payload_text}"
        )

    def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
        print(f"\n[{now_str()}] TERPUTUS dari broker (reason_code={reason_code})")

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=args.client_id,
        clean_session=clean_session,
        protocol=mqtt.MQTTv311,
    )
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    try:
        client.connect(args.host, args.port, keepalive=60)
        client.loop_forever()
    except KeyboardInterrupt:
        print(f"\n[{now_str()}] Dihentikan oleh pengguna (Ctrl+C). Mengirim DISCONNECT...")
        client.disconnect()
    except Exception as exc:
        print(f"[{now_str()}] Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
