# Praktikum Minggu 5 (Lab-3) — HTTP/REST (FastAPI), WebSocket Full-Duplex, & Wireshark

Proyek implementasi lengkap Lab-3 Teknologi IoT (Prodi S1 Informatika FT UNIB) sesuai [Praktikum_Minggu_05_HTTP_REST_WebSocket.pdf](Praktikum_Minggu_05_HTTP_REST_WebSocket.pdf).

## Struktur Direktori

- `lab_minggu_05_http_websocket/backend/main.py` — Server asinkron FastAPI + Pydantic + WebSocket (`/api/v1/telemetry`, `/api/v1/telemetry/latest`, `/api/v1/stats`, `/ws/device/{node_id}`, `/ws/dashboard`) beserta fitur C6 (*Auto-Flood Guard* & statistik 50 rekaman terakhir).
- `lab_minggu_05_http_websocket/backend/static/index.html` — Dashboard Web real-time dengan tombol kendali pompa instan (`[WS-PUSH]` + `ACK`).
- `lab_minggu_05_http_websocket/simulated_esp32_client.py` — Simulator Python ESP32 (`seq` ganjil via HTTP POST, `seq` genap via WebSocket, respons instan terhadap `ACTUATOR_CMD`).
- `lab_minggu_05_http_websocket/esp32_wokwi/` — Kode firmware ESP32 PlatformIO + Wokwi (`src/main.cpp`, `diagram.json`, `platformio.ini`, `wokwi.toml`).
- `lab_minggu_05_http_websocket/captures/` — Hasil tangkapan paket loopback (`.pcap`) dan log verifikasi terstruktur.
- `docs/laporan-lab03-minggu-05.md` — Laporan praktikum Lab-3 lengkap (Tabel 3.1–3.2, jawaban analisis C1–C6, dan bukti tangkapan layar).

## Cara Menjalankan

### 1. Mode Lokal Python (Utama untuk Inspeksi Wireshark Loopback)
```powershell
cd lab_minggu_05_http_websocket/backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

*(Alternatif Docker Compose dari folder `lab_minggu_05_http_websocket/`)*:
```powershell
cd lab_minggu_05_http_websocket
docker compose up --build
```

Buka browser:
- Dashboard Real-Time: `http://127.0.0.1:8000/`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Simulator Klien Hibrida ESP32 & Tangkapan Paket Wireshark
Buka Wireshark pada antarmuka **Adapter for loopback traffic capture** dengan display filter `tcp.port == 8000 && (http || websocket)`, lalu pada terminal kedua jalankan:
```powershell
cd lab_minggu_05_http_websocket
python simulated_esp32_client.py
```

### 3. Unit Test Backend & Verifikasi End-to-End
```powershell
python -m unittest discover -s lab_minggu_05_http_websocket/tests -v
python lab_minggu_05_http_websocket/scripts/verify_lab03.py              # jalankan ulang semua uji
python lab_minggu_05_http_websocket/scripts/verify_lab03.py --reanalyze  # analisis ulang pcap saja
```

## Ceklis Verifikasi Laboratorium Lab-3 (Bagian 3.3)

- [x] **1.** Server FastAPI berjalan stabil; uji Swagger UI mengembalikan kode `201` (valid) dan `422` (invalid Pydantic).
- [x] **2.** Tangkapan paket Wireshark memperlihatkan `HTTP 101`, `HTTP POST`, dan `WebSocket Text Frame` lengkap dengan data Tabel 3.1 (`lab_minggu_05_http_websocket/captures/lab03_loopback.pcap`).
- [x] **3.** Kendali tombol pompa di Dashboard Web langsung memicu `[WS-PUSH]` + `ACK` secara instan tanpa polling ulang.
- [x] **4.** Fitur tambahan C6 (`GET /api/v1/stats` & *Auto-Flood Guard*) berfungsi dan telah di-*push* ke cabang Git kelompok ([`gil1959/AirVent-IOT`](https://github.com/gil1959/AirVent-IOT) folder `minggu 5/`).
