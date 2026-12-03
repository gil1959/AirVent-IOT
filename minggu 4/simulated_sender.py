#!/usr/bin/env python3
"""Simulator pengirim data ESP32 (tanpa hardware).

Mode pty (Linux/macOS): membuat port serial virtual /dev/pts/X (+ symlink /tmp/ttyV0).
Mode tcp (semua OS, dan untuk Docker): server TCP; gateway memakai socket://HOST:PORT.

Format keluaran identik firmware ESP32: satu objek JSON per baris, diakhiri '\n'.
"""
import argparse
import json
import math
import os
import random
import socket
import sys
import time

NODE_ID = "ESP32_UNIB_01"


def make_record(seq: int, t_start: float) -> dict:
    # potensiometer virtual: gelombang sinus lambat -> raw ADC 0..4095
    raw = int((math.sin(seq / 8.0) + 1) / 2 * 4095)
    v = raw / 4095.0 * 3.3
    return {
        "node_id": NODE_ID,
        "timestamp": int(time.time() - t_start),
        "seq": seq,
        "temp": round(25.0 + v * 4.0 + random.uniform(-0.05, 0.05), 2),
        "hum": round(60.0 + ((4095 - raw) / 4095.0) * 30.0, 1),
        "lux": random.randint(0, 1000),
        "battery": round(3.6 + (v / 3.3) * 0.6, 2),
        "status": "ONLINE",
    }


def line(rec: dict) -> bytes:
    return (json.dumps(rec, separators=(",", ":")) + "\n").encode()


def run_pty(interval: float, garbage: bool):
    import pty
    master, slave = pty.openpty()
    name = os.ttyname(slave)
    link = "/tmp/ttyV0"
    try:
        if os.path.islink(link) or os.path.exists(link):
            os.remove(link)
        os.symlink(name, link)
    except OSError:
        link = name
    print(f"[sim] port serial virtual: {name}  (symlink: {link})", flush=True)
    print(f"[sim] jalankan: SERIAL_PORT={link} python3 gateway_service.py", flush=True)
    t0, seq = time.time(), 0
    first = True
    while True:
        seq += 1
        data = line(make_record(seq, t0))
        if first and garbage:  # simulasi potongan paket awal
            data = data[len(data) // 2:]
        first = False
        try:
            os.write(master, data)
        except OSError:
            pass
        print(f"[sim] kirim #{seq}", flush=True)
        time.sleep(interval)


def run_tcp(host: str, port: int, interval: float, garbage: bool):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(1)
    print(f"[sim] TCP loopback aktif di {host}:{port} -> SERIAL_PORT=socket://localhost:{port}", flush=True)
    t0, seq = time.time(), 0
    while True:
        conn, addr = srv.accept()
        print(f"[sim] gateway tersambung dari {addr}", flush=True)
        first = True
        try:
            while True:
                seq += 1
                data = line(make_record(seq, t0))
                if first and garbage:
                    data = data[len(data) // 2:]
                first = False
                conn.sendall(data)
                print(f"[sim] kirim #{seq}", flush=True)
                time.sleep(interval)
        except (BrokenPipeError, ConnectionResetError, OSError):
            print("[sim] klien terputus, menunggu sambungan baru...", flush=True)
        finally:
            conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["pty", "tcp"], default="pty" if os.name == "posix" else "tcp")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5555)
    ap.add_argument("--interval", type=float, default=float(os.getenv("SIM_INTERVAL", "2")))
    ap.add_argument("--garbage-first", action="store_true",
                    help="kirim paket pertama terpotong (uji penanganan JSONDecodeError)")
    a = ap.parse_args()
    try:
        if a.mode == "pty":
            run_pty(a.interval, a.garbage_first)
        else:
            run_tcp(a.host, a.port, a.interval, a.garbage_first)
    except KeyboardInterrupt:
        sys.exit(0)
