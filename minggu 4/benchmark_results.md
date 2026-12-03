Tabel 3.1 - Hasil Benchmark Serialisasi (N = 10.000 iterasi)

| No | Format | Ukuran (Byte) | Encode (us) | Reduksi vs JSON | Skema Eksternal |
|----|--------|---------------|-------------|-----------------|-----------------|
| 1 | JSON (RFC 8259) | 143 | 3.37 | 0.0% | Tidak (Self-describing) |
| 2 | CBOR (RFC 8949) | 110 | 1.45 | 23.1% | Tidak (Self-describing) |
| 3 | Protocol Buffers v3 | 50 | 0.40 | 65.0% | Ya (.proto dikompilasi) |
