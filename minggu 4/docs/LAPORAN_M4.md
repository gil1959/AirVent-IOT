# Laporan Praktikum Minggu 4 — Edge Gateway, Docker & Serialisasi
Kelompok: ______  Anggota: ______  Tanggal: ______

> Hasil pengamatan di bawah berasal dari eksekusi langsung di perangkat praktikan (`benchmark_serialization.py` dan `docker compose logs`). Tanggal uji: `2026-12-02`.

## Tabel 3.1 — Benchmark (N = 10.000), data uji Listing 3
| No | Format | Ukuran (B) | Encode (µs) | Reduksi vs JSON | Skema eksternal |
|----|--------|-----------|-------------|-----------------|-----------------|
| 1 | JSON (RFC 8259) | 143 | 3,37 | 0,0% | Tidak |
| 2 | CBOR (RFC 8949) | 110 | 1,45 | 23,1% | Tidak |
| 3 | Protocol Buffers v3 | 50 | 0,40 | 65,0% | Ya (.proto) |

## Tabel 3.2 — Docker Compose & ketahanan koneksi (hasil `docker compose logs`)
| Skenario | Status kontainer | Catatan log |
|---|---|---|
| Startup awal | `local-broker`, `gateway-bridge`, `simulator` Up | `13:33:06 INFO serial terbuka: socket://simulator:5555`; `13:33:06 INFO MQTT terhubung (rc=Success)`; `13:33:06 INFO rekaman #1 ... proto=43B \| arsip=104B` |
| Sumber serial diputus 10 detik | `gateway-bridge` & `local-broker` tetap Up (`simulator` Exited) | `13:35:32 ERROR galat serial: read failed: socket disconnected -> coba lagi dalam 1s`; `13:35:41 ERROR galat serial: Could not open port socket://simulator:5555: [Errno -2] Name or service not known -> coba lagi dalam 2s` |
| Sumber serial tersambung kembali | Semua 3 kontainer Up (`gateway-bridge` pulih otomatis tanpa restart) | `13:35:43 INFO serial terbuka: socket://simulator:5555`; `13:35:43 INFO rekaman #74 node=ESP32_UNIB_01 seq=1 ... \| proto=43B \| arsip=7787B` |
| *(Tambahan C6)* Broker dimatikan 8 detik lalu dinyalakan lagi | `gateway-bridge` & `simulator` tetap Up | `13:37:03 WARNING MQTT terputus`; `13:37:05..13 WARNING broker offline -> antre SQLite (pending=1..5)`; `13:37:14 INFO MQTT terhubung (rc=Success)` lalu antrean terkuras FIFO |

## Jawaban analisis
**C1.** `/dev/ttyUSB0` adalah *device file* (node di `/dev`) yang dibuat driver USB-serial (CP210x/CH340/FTDI) dan menjadi
antarmuka baca/tulis byte ke UART ESP32 seperti file biasa. Berkasnya berizin `crw-rw---- root:dialout`, sehingga hanya root dan anggota grup
`dialout` yang boleh mengaksesnya. Pengguna biasa ditambahkan ke `dialout` (`sudo usermod -aG dialout $USER`, lalu login ulang) agar tidak perlu `sudo` —
prinsip *least privilege* dan menghindari file hasil skrip dimiliki root.

**C2.** CBOR adalah format biner tetapi *self-describing*: setiap pesan membawa **nama field sebagai string** (`"node_id"`, `"temperature"`, dst.)
dan **header tipe/panjang** untuk tiap kunci dan nilai (map, text string, float, uint). Maka lebih kecil dari JSON (tak ada tanda kutip, kurung, koma, dan angka
dikodekan biner), namun nama field tetap dikirim. Protobuf menyimpan skema di luar pesan (`.proto`): nama field diganti **nomor field + wire type** (±1 byte per field)
sehingga hanya nilai yang dikirim. Hasil: JSON 143 B > CBOR 110 B > Protobuf 50 B. Harga yang dibayar Protobuf: butuh skema yang disepakati kedua sisi dan kompilasi `protoc`.

**C3.** `gateway_service.py` → fungsi `archive_cbor()` dipanggil di `handle()` untuk setiap rekaman valid:
```python
def archive_cbor(path, rec):
    with open(path, "ab") as f:
        f.write(cbor2.dumps(rec))
    return os.path.getsize(path)
```
Hasil uji 20 rekaman (`--max-records 20`, simulator): **2076 byte** (±104 B/rekaman, termasuk `node_id`, `seq`, `lux`, `status`). Verifikasi: `python3 tools/read_archive.py`.

**C4.** 50 pos × (86.400/30 = 2.880 pesan/hari) × 30 hari = **4.320.000 pesan/bulan**.
- JSON 130 B: 561,6 MB → 548.437,5 KB × Rp 25 = Rp 13.710.938/bulan
- Protobuf 42 B: 181,44 MB → 177.187,5 KB × Rp 25 = Rp 4.429.688/bulan
- **Selisih: Rp 9.281.250 /bulan; Rp 111.375.000 /tahun** (1 KB = 1024 B).
  Bila 1 KB = 1000 B: Rp 9.504.000/bulan dan Rp 114.048.000/tahun. (`python3 cost_calculator.py`)

**C5.** Saat USB dicabut, `readline()` melempar `SerialException`; gateway menutup port dan **retry loop dengan exponential backoff (1→30 s)** membuka ulang begitu perangkat kembali.
Proses tidak mati, sehingga kontainer tidak restart dan koneksi MQTT serta antrean SQLite tetap utuh. Kebijakan `restart: unless-stopped` hanya bekerja bila proses **keluar/crash**
(pemulihan kasar: seluruh proses di-boot ulang, ada jeda, koneksi MQTT diulang, buffer memori hilang); selain itu pada Docker device node `/dev/ttyUSB0` yang dicabut bisa
menghilang dari kontainer dan setelah dicolok kembali sering bernomor lain atau tidak muncul lagi sampai kontainer dibuat ulang.
Retry loop **lebih unggul** bila: (1) gangguan bersifat sementara dan sering (kabel longgar, reset ESP32), (2) state di memori/koneksi lain harus dipertahankan, (3) butuh backoff & log berpresisi per galat,
(4) tidak ingin loop crash-restart. Restart Docker tetap berguna sebagai **jaring pengaman** untuk crash tak terduga/deadlock/kebocoran memori; keduanya dipakai bersamaan (defense in depth).
Kelemahan retry loop: tidak menangani proses yang hang, dan pada Docker mungkin perlu `devices` untuk path stabil (mis. `/dev/serial/by-id/...`).

**C6.** Lihat `store_forward.py` (kelas `StoreForward`): tabel `pending_telemetry(id INTEGER PRIMARY KEY AUTOINCREMENT, payload_proto BLOB, created_at TEXT)`;
`enqueue()` menyimpan payload saat broker putus (dengan batas baris sebagai ring buffer); `flush(publish)` membaca `ORDER BY id ASC` (FIFO), memanggil `publish`,
dan **menghapus baris hanya setelah publish sukses**, berhenti pada kegagalan pertama agar urutan terjaga. Dihubungkan ke gateway pada `handle()`; diuji dengan `tests/test_store_forward.py`
dan uji integrasi (broker dimatikan → antrean → broker hidup → terkuras FIFO).
Catatan desain: QoS 1 berarti kemungkinan duplikat setelah pemulihan (at-least-once); beri `seq` untuk deduplikasi di sisi penerima.
Sinkronisasi ke Proposal M1: tuliskan lapisan edge = `ESP32 → UART → gateway (pyserial) → Protobuf → Mosquitto lokal → broker pusat`, dengan SQLite sebagai buffer offline.

## Ceklis verifikasi (3.3)
| No | Unjuk kerja | Cara menunjukkan ke asisten | Status |
|----|-------------|-----------------------------|--------|
| 1 | Serial stabil tanpa galat framing | `simulated_sender.py` + `gateway_service.py --no-mqtt` | ☑ |
| 2 | `telemetry.proto` terkompilasi & Tabel 3.1 | `protoc ...` + `python3 benchmark_serialization.py` | ☑ |
| 3 | Docker Compose stabil & uji pemulihan | `docker compose ps`, `logs -f gateway-bridge`, stop/start simulator | ☑ |
| 4 | Rancangan C6 SQLite selaras dengan Proposal M1 | `store_forward.py` + bagian C6 laporan (tinggal sinkronkan ke Proposal M1 & paraf asisten) | ☑ |
