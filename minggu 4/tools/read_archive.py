#!/usr/bin/env python3
"""Baca telemetry_archive.cbor (CBOR sequence) dan tampilkan jumlah + ukuran berkas."""
import os
import sys

import cbor2

path = sys.argv[1] if len(sys.argv) > 1 else "telemetry_archive.cbor"
n = 0
with open(path, "rb") as f:
    while True:
        try:
            rec = cbor2.load(f)
        except (EOFError, cbor2.CBORDecodeEOF):
            break
        n += 1
        print(n, rec)
print(f"\n{n} rekaman | ukuran berkas = {os.path.getsize(path)} byte")
