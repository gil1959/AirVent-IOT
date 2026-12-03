# Praktikum Minggu Ke-7 (Lab-5) — Server/Klien CoAP (`aiocoap`) & Benchmarking Tiga Protokol (`tc netem`)

**Mata Kuliah:** Teknologi Internet of Things (IoT) — Semester 5  
**Program Studi:** S1 Informatika, Fakultas Teknik, Universitas Bengkulu (FT UNIB)  
**Kode / Bobot:** Lab-5 (2% Nilai Akhir) — Sub-CPMK 3.3 (C4, C5)  
**Kelompok:** Kelompok 15 (`Tim AirVent-IoT`) — Judika Ebenezer Sianturi (G1A024031), Ragil Kurniawan (G1A024063), Gusti Revalion Putrada (G1A024081)  
**Repositori GitHub:** [`https://github.com/gil1959/AirVent-IOT`](https://github.com/gil1959/AirVent-IOT) (`minggu 7/`)

---

## Ringkasan Pemenuhan Ceklis Verifikasi Laboratorium (Bagian 3.3)

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status | Bukti & Lokasi Berkas |
|:--:|---|:---:|---|
| 1 | Empat kontainer Lab-5 aktif; uji `/.well-known/core`, `PUT /actuator/siren`, dan **Observe** berjalan tanpa galat. | **[x] Lulus** | `lab_minggu_07_coap_benchmark/docker-compose.yml`, `coap_server.py`, `coap_client_demo.py`, `logs/exp1_coap_and_c6_battery.log` |
| 2 | Eksperimen `tc netem` (Skenario A, B, C) berhasil dijalankan, data tersimpan ke CSV, dan aturan `tc` telah di-reset. | **[x] Lulus** | `lab_minggu_07_coap_benchmark/benchmark_protocols.py`, `benchmark_results.csv`, `logs/exp2_benchmark_netem.log` |
| 3 | Grafik P50/P95 RTT & Delivery Ratio (C3) tersaji lengkap dan interpretasi perbandingan protokol valid secara statistik. | **[x] Lulus** | `lab_minggu_07_coap_benchmark/plot_benchmarks.py`, `figures/grafik_c3a_p50_vs_p95_rtt.png`, `figures/grafik_c3b_delivery_ratio.png` |
| 4 | Resource baru C6 (`/sensor/battery`) terdaftar di `/.well-known/core` dan kode + laporan telah di-*push* ke Git kelompok. | **[x] Lulus** | `BatterySensorResource` pada `coap_server.py`, `docs/laporan-lab05-minggu-07.md`, serta simulasi perangkat keras `wokwi_esp32_coap/` |

---

## Struktur Repositori

```text
Minggu 7/
├── Praktikum_Minggu_07_CoAP_Benchmarking.pdf       # Modul resmi Praktikum Minggu Ke-7
├── README.md                                       # Dokumentasi utama repositori
├── docs/
│   ├── laporan-lab05-minggu-07.md                  # Laporan lengkap Tabel 3.1, Tabel 3.2, & Analisis C1–C6
│   └── figures/
│       ├── grafik_c3a_p50_vs_p95_rtt.png           # Grafik batang C3(a): P50 vs P95 RTT (Skenario A, B, C)
│       └── grafik_c3b_delivery_ratio.png           # Grafik batang C3(b): Delivery Ratio % (Skenario A, B, C)
├── lab_minggu_07_coap_benchmark/                   # Stack utama Lab-5 (Docker Compose + aiocoap + FastAPI + MQTT)
│   ├── Dockerfile                                  # Image python:3.11-slim + iproute2 (tc netem)
│   ├── docker-compose.yml                          # 4 kontainer: http-server, mosquitto, coap-server, bench-client
│   ├── mosquitto/mosquitto.conf                    # Konfigurasi broker MQTT port 1883
│   ├── coap_server.py                              # Server CoAP (Discovery, Water Observe 3s, Siren PUT, C6 Battery)
│   ├── coap_client_demo.py                         # Klien uji CoAP (discover, get, put, observe, battery)
│   ├── http_server.py                              # Server HTTP/1.1 FastAPI port 8000
│   ├── benchmark_protocols.py                      # Skrip benchmarking 6 varian protokol (N=30, payload 60 B)
│   ├── plot_benchmarks.py                          # Skrip visualisasi grafik Matplotlib (Soal C3)
│   ├── run_local_lab5.py                           # Runner lokal lintas OS (Windows tanpa Docker)
│   ├── benchmark_results.csv                       # Data empiris hasil pengukuran Skenario A, B, dan C
│   ├── figures/                                    # Grafik PNG hasil eksekusi plot_benchmarks.py
│   └── logs/                                       # Rekaman log eksekusi pengujian CoAP & benchmarking
└── wokwi_esp32_coap/                               # Simulasi Wokwi ESP32 CoAP Node (HC-SR04 + Potensiometer + Sirene)
    ├── platformio.ini                              # Konfigurasi PlatformIO ESP32
    ├── wokwi.toml                                  # Konfigurasi simulator Wokwi VS Code
    ├── diagram.json                                # Skematik rangkaian ESP32 + HC-SR04 + Potensiometer + LED + Buzzer
    ├── sketch.ino                                  # Salinan sketsa tunggal (siap tempel ke wokwi.com di browser)
    └── src/main.cpp                                # Firmware CoAP UDP (Discovery, Observe 3s, PUT Siren, C6 Battery)
```

---

## Panduan Singkat Menjalankan Proyek

### 1. Stack Utama Lab-5 (Docker Compose — Sesuai Modul)
```bash
cd lab_minggu_07_coap_benchmark
docker compose up -d --build
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode discover
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode put --payload ON
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode battery --payload 3.85
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode observe
```

### 2. Stack Utama Lab-5 (Langsung di Windows Tanpa Docker)
```powershell
python -u lab_minggu_07_coap_benchmark/run_local_lab5.py --stage all
```

### 3. Simulasi Wokwi ESP32 CoAP Node
- **Di VS Code:** Buka `wokwi_esp32_coap/diagram.json` lalu tekan tombol **Play (Start Simulation)** — firmware `.pio/build/esp32dev/firmware.bin` sudah terkompilasi dan siap jalan.
- **Di Web (`wokwi.com`):** Salin isi `wokwi_esp32_coap/sketch.ino` dan `wokwi_esp32_coap/diagram.json` ke proyek ESP32 baru di Wokwi Web.
