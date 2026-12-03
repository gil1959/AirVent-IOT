# Praktikum Minggu 4 — Edge Gateway, Serial Ingestion, Docker & Serialisasi
Teknologi IoT · Prodi S1 Informatika FT UNIB · Folder: `lab03_minggu_04_edge_gateway/`

```
ESP32 / simulated_sender.py ──UART 115200, JSON+\n──► gateway-bridge (pyserial)
                                                      ├─ arsip CBOR  (telemetry_archive.cbor)   [C3]
                                                      ├─ Protobuf ──► local-broker Mosquitto :1883
                                                      └─ broker putus ► SQLite store-and-forward [C6]
```

## Isi proyek
| Berkas | Fungsi |
|---|---|
| `simulated_sender.py` | Pengirim ESP32 virtual (pty Linux/macOS, atau TCP untuk Windows/macOS/Docker) |
| `gateway_service.py` | Parser serial (readline + JSONDecodeError), auto-reconnect, CBOR archive, Protobuf→MQTT |
| `store_forward.py` | Offline store-and-forward SQLite, tabel `pending_telemetry` (jawaban C6) |
| `telemetry.proto` / `telemetry_pb2.py` | Skema Protobuf v3 (hasil kompilasi sudah disertakan) |
| `benchmark_serialization.py` | Benchmark JSON vs CBOR vs Protobuf → `benchmark_results.md` (Tabel 3.1) |
| `cost_calculator.py` | Hitung biaya kuota JSON vs Protobuf (C4) |
| `tools/read_archive.py`, `tools/mqtt_subscriber.py` | Membaca arsip CBOR; subscriber yang mendekode Protobuf |
| `Dockerfile`, `docker-compose.yml`, `docker-compose.hardware.yml`, `mosquitto/` | Stack gateway-bridge + local-broker (+ simulator) |
| `esp32_sender_wokwi/` | Firmware ESP32 (Listing 1), `platformio.ini`, `diagram.json` untuk Wokwi |
| `tests/` | Unit test store-and-forward |
| `docs/LAPORAN_M4.md` | Draf Tabel 3.1–3.2, jawaban C1–C6, dan ceklis verifikasi |

## 0. Persiapan
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
make proto          # protoc --python_out=. telemetry.proto  (opsional, hasilnya sudah ada)
# Linux + ESP32 fisik: sudo usermod -aG dialout $USER  lalu logout/login (jangan pakai sudo)
```

## Eksperimen 1 — Serial Ingestion (ceklis #1)
Terminal A: `python3 simulated_sender.py` (mencetak `/dev/pts/X`, symlink `/tmp/ttyV0`).
Terminal B: `SERIAL_PORT=/tmp/ttyV0 python3 gateway_service.py --no-mqtt`
ESP32 fisik: `SERIAL_PORT=/dev/ttyUSB0` (Windows: `COM3`). Windows/macOS tanpa pty: `python simulated_sender.py --mode tcp`
lalu `SERIAL_PORT=socket://localhost:5555`. Uji pembuangan paket terpotong: tambahkan `--garbage-first`.

## Eksperimen 2 — Benchmark Serialisasi (ceklis #2)
```bash
protoc --python_out=. telemetry.proto
python3 benchmark_serialization.py      # isi Tabel 3.1 dari output / benchmark_results.md
```

## Eksperimen 3 — Docker Compose (ceklis #3)
```bash
docker compose up -d --build
docker compose ps
docker compose logs -f gateway-bridge
# verifikasi data masuk ke broker (dari host):
python3 tools/mqtt_subscriber.py
# uji ketahanan: putus sumber serial 10 detik lalu sambung lagi
docker compose stop simulator; sleep 10; docker compose start simulator
# uji store-and-forward: matikan broker, tunggu antrean, hidupkan lagi
docker compose stop local-broker; sleep 15; docker compose start local-broker
```
ESP32 fisik di Linux/RPi:
`docker compose -f docker-compose.yml -f docker-compose.hardware.yml up -d --build local-broker gateway-bridge`
(cabut-colok USB: gateway menutup port, retry dengan backoff, lalu pulih sendiri).

## C3 — Arsip CBOR
Otomatis oleh gateway. Ambil 20 rekaman: `python3 gateway_service.py --no-mqtt --max-records 20`
lalu `python3 tools/read_archive.py` (menampilkan jumlah rekaman dan ukuran berkas).
Di Docker: `docker compose exec gateway-bridge ls -l /data`.

## C4 — Biaya kuota: `python3 cost_calculator.py` (`--kb 1000` untuk 1 KB = 1000 B)
## C6 — Store-and-forward: `store_forward.py` + `python3 -m unittest discover -s tests -v`

## Catatan
* Gunakan variabel lingkungan: `SERIAL_PORT, SERIAL_BAUD, MQTT_HOST, MQTT_PORT, MQTT_TOPIC, ARCHIVE_PATH, STORE_DB, LOG_LEVEL`.
* Jalankan skrip jangan dengan `sudo`; gunakan grup `dialout`.
* Broker Mosquitto di sini `allow_anonymous true` hanya untuk lab. Produksi: pakai autentikasi/TLS, SSH kunci ed25519 + `ufw` (22 dan 1883).
