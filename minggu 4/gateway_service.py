#!/usr/bin/env python3
"""Edge Gateway: Serial (UART) -> parser JSON -> CBOR archive + Protobuf -> MQTT lokal.

Fitur:
  * Pembacaan per baris (readline) + penanganan JSONDecodeError (buang potongan paket awal).
  * Auto-reconnect serial dengan exponential backoff (retry loop di dalam Python).
  * C3: setiap rekaman dikonversi ke CBOR dan ditambahkan ke telemetry_archive.cbor.
  * C6: bila broker terputus, payload Protobuf masuk SQLite (store-and-forward) lalu dikirim FIFO.
  * SERIAL_PORT dapat berupa /dev/ttyUSB0, COM3, /dev/pts/X, atau socket://host:port (simulator TCP).
"""
import argparse
import json
import logging
import os
import signal
import sys
import time

import cbor2
import serial

import telemetry_pb2
from store_forward import StoreForward

log = logging.getLogger("gateway")
RUNNING = True


def _stop(*_):
    global RUNNING
    RUNNING = False


def env(name, default):
    return os.getenv(name, default)


# ---------------------------------------------------------------- normalisasi
def normalize(raw: dict) -> dict:
    """Validasi + lengkapi field sesuai skema telemetry.proto."""
    if "node_id" not in raw or "temp" not in raw:
        raise ValueError("field wajib (node_id/temp) tidak ada")
    return {
        "node_id": str(raw["node_id"]),
        "timestamp": int(raw.get("timestamp", int(time.time()))),
        "seq": int(raw.get("seq", 0)),
        "temp": float(raw["temp"]),
        "hum": float(raw.get("hum", 0.0)),
        "lux": int(raw.get("lux", 0)),
        "battery": float(raw.get("battery", 0.0)),
        "status": str(raw.get("status", "ONLINE")),
    }


def to_protobuf(rec: dict) -> bytes:
    return telemetry_pb2.TelemetryPacket(**rec).SerializeToString()


def archive_cbor(path: str, rec: dict) -> int:
    """Tambahkan satu rekaman ke berkas CBOR sequence; return ukuran berkas (byte)."""
    with open(path, "ab") as f:
        f.write(cbor2.dumps(rec))
    return os.path.getsize(path)


# ---------------------------------------------------------------- MQTT
class MqttLink:
    """Pembungkus paho-mqtt yang tidak pernah melempar galat ke loop utama."""

    def __init__(self, host, port, topic, enabled=True):
        self.host, self.port, self.topic, self.enabled = host, port, topic, enabled
        self.client = None
        if enabled:
            import paho.mqtt.client as mqtt
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                      client_id=f"gateway-bridge-{os.getpid()}")
            self.client.reconnect_delay_set(min_delay=1, max_delay=30)
            self.client.on_connect = lambda c, u, f, rc, p=None: log.info("MQTT terhubung (rc=%s)", rc)
            self.client.on_disconnect = lambda c, u, f, rc, p=None: log.warning("MQTT terputus (rc=%s)", rc)
            try:
                self.client.connect_async(host, port, keepalive=30)
                self.client.loop_start()
            except Exception as e:  # pragma: no cover
                log.warning("MQTT init gagal: %s", e)

    def connected(self) -> bool:
        return bool(self.client and self.client.is_connected())

    def publish(self, payload: bytes) -> bool:
        if not self.connected():
            return False
        try:
            info = self.client.publish(self.topic, payload, qos=1)
            info.wait_for_publish(timeout=3)
            return info.is_published()
        except Exception as e:
            log.warning("publish gagal: %s", e)
            return False

    def close(self):
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()


# ---------------------------------------------------------------- serial loop
def open_serial(port, baud):
    return serial.serial_for_url(port, baudrate=baud, timeout=3)


def read_loop(ser, handle, max_records):
    """Baca per baris sampai galat serial atau max_records tercapai. Return jumlah rekaman valid."""
    n = 0
    while RUNNING:
        raw = ser.readline()
        if not raw:
            continue  # timeout, tidak ada data
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
            rec = normalize(obj)
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            log.warning("baris dibuang (%s): %r", e, text[:80])
            continue
        handle(rec)
        n += 1
        if max_records and n >= max_records:
            return n
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=env("SERIAL_PORT", "/tmp/ttyV0"))
    ap.add_argument("--baud", type=int, default=int(env("SERIAL_BAUD", "115200")))
    ap.add_argument("--mqtt-host", default=env("MQTT_HOST", "localhost"))
    ap.add_argument("--mqtt-port", type=int, default=int(env("MQTT_PORT", "1883")))
    ap.add_argument("--topic", default=env("MQTT_TOPIC", "unib/iot/telemetry/proto"))
    ap.add_argument("--archive", default=env("ARCHIVE_PATH", "telemetry_archive.cbor"))
    ap.add_argument("--store-db", default=env("STORE_DB", "store_forward.db"))
    ap.add_argument("--no-mqtt", action="store_true", help="tanpa broker (hanya arsip + antrean SQLite)")
    ap.add_argument("--max-records", type=int, default=0, help="berhenti setelah N rekaman (0=tanpa batas)")
    a = ap.parse_args()

    logging.basicConfig(level=env("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    store = StoreForward(a.store_db)
    mq = MqttLink(a.mqtt_host, a.mqtt_port, a.topic, enabled=not a.no_mqtt)
    stats = {"count": 0}

    def handle(rec):
        stats["count"] += 1
        size = archive_cbor(a.archive, rec)                       # C3
        payload = to_protobuf(rec)
        if mq.connected():
            store.flush(mq.publish)                               # kuras antrean lama dulu (FIFO)
            if not mq.publish(payload):
                store.enqueue(payload)
                log.warning("publish gagal -> antre SQLite (pending=%d)", store.pending_count())
        else:
            store.enqueue(payload)                                # C6
            log.warning("broker offline -> antre SQLite (pending=%d)", store.pending_count())
        log.info("rekaman #%d node=%s seq=%d temp=%.2f hum=%.1f bat=%.2f | proto=%dB | arsip=%dB",
                 stats["count"], rec["node_id"], rec["seq"], rec["temp"], rec["hum"],
                 rec["battery"], len(payload), size)

    log.info("gateway start: port=%s baud=%d mqtt=%s:%d topic=%s",
             a.port, a.baud, a.mqtt_host, a.mqtt_port, a.topic)
    backoff = 1
    while RUNNING:
        ser = None
        try:
            ser = open_serial(a.port, a.baud)
            log.info("serial terbuka: %s", a.port)
            backoff = 1
            read_loop(ser, handle, a.max_records)
            if a.max_records and stats["count"] >= a.max_records:
                break
            # read_loop selesai tanpa galat bila RUNNING False
        except (serial.SerialException, OSError) as e:
            log.error("galat serial: %s -> coba lagi dalam %ds", e, backoff)
            for _ in range(backoff * 10):
                if not RUNNING:
                    break
                time.sleep(0.1)
            backoff = min(backoff * 2, 30)
        finally:
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass
    # coba kuras sisa antrean sebelum keluar
    if mq.connected():
        store.flush(mq.publish)
    log.info("gateway berhenti. total=%d pending=%d", stats["count"], store.pending_count())
    mq.close()
    store.close()


if __name__ == "__main__":
    sys.exit(main())
