#!/usr/bin/env python3
"""Hitung selisih biaya kuota (jawaban C4)."""
import argparse

ap = argparse.ArgumentParser()
ap.add_argument("--stations", type=int, default=50)
ap.add_argument("--interval", type=int, default=30, help="detik")
ap.add_argument("--json-bytes", type=int, default=130)
ap.add_argument("--proto-bytes", type=int, default=42)
ap.add_argument("--tariff", type=float, default=25, help="Rp per Kilobyte")
ap.add_argument("--kb", type=int, default=1024, choices=[1000, 1024], help="1 KB = ? byte")
ap.add_argument("--days", type=int, default=30)
a = ap.parse_args()

msg_day = 86400 // a.interval
msg_month = a.stations * msg_day * a.days


def cost(b):
    return msg_month * b / a.kb * a.tariff


cj, cp = cost(a.json_bytes), cost(a.proto_bytes)
print(f"Pesan/stasiun/hari = {msg_day:,} | pesan armada/bulan = {msg_month:,}")
print(f"Biaya JSON     ({a.json_bytes} B)  : Rp {cj:>15,.0f} /bulan")
print(f"Biaya Protobuf ({a.proto_bytes} B)  : Rp {cp:>15,.0f} /bulan")
print(f"SELISIH BULANAN (30 hari)   : Rp {cj - cp:>15,.0f}")
print(f"SELISIH TAHUNAN (x12 bulan) : Rp {(cj - cp) * 12:>15,.0f}")
print(f"(asumsi 1 KB = {a.kb} byte; ulangi dengan --kb 1000 untuk definisi desimal)")
