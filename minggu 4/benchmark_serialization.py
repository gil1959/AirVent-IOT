#!/usr/bin/env python3
"""Benchmark serialisasi JSON vs CBOR (RFC 8949) vs Protocol Buffers v3 (Tabel 3.1)."""
import json
import time

import cbor2

try:
    import telemetry_pb2
except ImportError:
    raise SystemExit("telemetry_pb2.py belum ada. Jalankan: protoc --python_out=. telemetry.proto")

data = {"node_id": "ESP32_UNIB_01", "timestamp": 1794212500, "seq": 1024,
        "temp": 29.85, "hum": 78.4, "lux": 650, "battery": 3.95, "status": "ONLINE"}
N = 10000

t0 = time.perf_counter()
for _ in range(N):
    jb = json.dumps(data).encode("utf-8")
t_json = (time.perf_counter() - t0) / N * 1e6

t0 = time.perf_counter()
for _ in range(N):
    cb = cbor2.dumps(data)
t_cbor = (time.perf_counter() - t0) / N * 1e6

pkt = telemetry_pb2.TelemetryPacket(**data)
t0 = time.perf_counter()
for _ in range(N):
    pb = pkt.SerializeToString()
t_proto = (time.perf_counter() - t0) / N * 1e6

print(f"JSON={len(jb)}B ({t_json:.2f}us) | CBOR={len(cb)}B ({t_cbor:.2f}us) | Proto={len(pb)}B ({t_proto:.2f}us)")


def red(n):
    return (1 - n / len(jb)) * 100


rows = [("JSON (RFC 8259)", len(jb), t_json, 0.0, "Tidak (Self-describing)"),
        ("CBOR (RFC 8949)", len(cb), t_cbor, red(len(cb)), "Tidak (Self-describing)"),
        ("Protocol Buffers v3", len(pb), t_proto, red(len(pb)), "Ya (.proto dikompilasi)")]
md = ["Tabel 3.1 - Hasil Benchmark Serialisasi (N = 10.000 iterasi)", "",
      "| No | Format | Ukuran (Byte) | Encode (us) | Reduksi vs JSON | Skema Eksternal |",
      "|----|--------|---------------|-------------|-----------------|-----------------|"]
for i, (f, s, t, r, sk) in enumerate(rows, 1):
    md.append(f"| {i} | {f} | {s} | {t:.2f} | {r:.1f}% | {sk} |")
print("\n" + "\n".join(md))
with open("benchmark_results.md", "w", encoding="utf-8") as fh:
    fh.write("\n".join(md) + "\n")
print("\nTersimpan ke benchmark_results.md")
