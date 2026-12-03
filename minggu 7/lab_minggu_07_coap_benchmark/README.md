# Lab-5 Minggu 7 — Server/Klien CoAP (`aiocoap`) & Benchmarking Tiga Protokol (`tc netem`)

Direktori ini merupakan implementasi lengkap **Starter Kit + Solusi Soal C6** untuk **Praktikum Minggu Ke-7 (Lab-5)** mata kuliah Teknologi Internet of Things (Prodi S1 Informatika FT UNIB).

---

## Daftar Berkas

| Berkas | Fungsi Utama |
|---|---|
| `docker-compose.yml` | Orkestrasi 4 kontainer terisolasi: `http-server` (`:8000`), `mosquitto` (`:1883`), `coap-server` (`:5683/udp`), dan `lab5_bench_client` (`cap_add: [NET_ADMIN]`). |
| `Dockerfile` | Image berbasis `python:3.11-slim` + `iproute2` (`tc netem`) + pustaka `aiocoap`, `fastapi`, `httpx`, `paho-mqtt`, `matplotlib`, `pandas`. |
| `coap_server.py` | Server CoAP RFC 7252 dengan Resource Discovery (`/.well-known/core`), Observable `/sensor/water` (RFC 7641 push tiap 3 detik), aktuator `/actuator/siren` (`PUT ON/OFF`), dan resource baru **Soal C6** `/sensor/battery` (`GET` tegangan & %, `PUT low_batt_v`). |
| `coap_client_demo.py` | Klien uji CoAP (`--mode discover`, `get`, `put`, `observe`, `battery`). |
| `http_server.py` | Server telemetri HTTP/1.1 berbasis FastAPI (`POST /sensor/water` port `8000`). |
| `mosquitto/mosquitto.conf` | Konfigurasi broker Eclipse Mosquitto TCP port `1883`. |
| `benchmark_protocols.py` | Pengukur kuantitatif 6 varian protokol (`N >= 30`, payload seragam `60 B`) yang mengekspor `benchmark_results.csv`. |
| `plot_benchmarks.py` | Pembuat grafik batang Soal C3 (`grafik_c3a_p50_vs_p95_rtt.png` dan `grafik_c3b_delivery_ratio.png`). |
| `run_local_lab5.py` | Runner lintas OS (Windows/macOS/Linux) apabila Docker belum terpasang di laptop lokal, lengkap dengan `mqtt_broker_local.py` dan `netem_proxy_local.py`. |

---

## Cara 1 — Eksekusi via Docker Compose (Sesuai Modul Praktikum)

Jalankan perintah berikut dari dalam folder `lab_minggu_07_coap_benchmark/`:

```bash
# 1. Build & jalankan 4 kontainer
docker compose up -d --build
docker compose ps

# 2. Eksperimen 1: Discovery, PUT Siren, Observe (RFC 7641), & Verifikasi Soal C6 Battery
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode discover
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode put --payload ON
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode battery --payload 3.85
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode observe --count 3

# 3. Eksperimen 2: Benchmarking 3 Skenario Jaringan (tc netem)
# Skenario A: Baseline (0% loss, 0 ms)
docker exec -it lab5_bench_client python3 benchmark_protocols.py \
  --http-host http-server --mqtt-host mosquitto --coap-host coap-server \
  --samples 30 --label "A_baseline_0loss_0ms" --reset-csv

# Skenario B: Seluler Menengah (Delay 100ms +- 20ms, Loss 5%)
docker exec -it lab5_bench_client tc qdisc add dev eth0 root netem delay 100ms 20ms loss 5%
docker exec -it lab5_bench_client python3 benchmark_protocols.py \
  --http-host http-server --mqtt-host mosquitto --coap-host coap-server \
  --samples 30 --label "B_cellular_5loss_100ms"

# Skenario C: Sinyal Buruk (Delay 200ms +- 50ms, Loss 15%)
docker exec -it lab5_bench_client tc qdisc change dev eth0 root netem delay 200ms 50ms loss 15%
docker exec -it lab5_bench_client python3 benchmark_protocols.py \
  --http-host http-server --mqtt-host mosquitto --coap-host coap-server \
  --samples 30 --label "C_poor_15loss_200ms"

# WAJIB: Reset aturan tc netem setelah selesai!
docker exec -it lab5_bench_client tc qdisc del dev eth0 root

# 4. Eksperimen 3: Salin CSV & buat grafik Soal C3
docker cp lab5_bench_client:/app/benchmark_results.csv ./benchmark_results.csv
python plot_benchmarks.py --csv benchmark_results.csv --outdir figures
```

---

## Cara 2 — Eksekusi Langsung di Windows Tanpa Docker

Apabila Docker Desktop belum aktif/terpasang di Windows, seluruh pengujian Ceklis 1–4 tetap dapat dijalankan langsung menggunakan Python lokal:

```powershell
# Jalankan hanya Eksperimen 1 + Verifikasi Soal C6 (/sensor/battery)
python -u run_local_lab5.py --stage exp1

# Jalankan Eksperimen 2 (Benchmarking Skenario A, B, C) + Eksperimen 3 (Plotting Grafik)
python -u run_local_lab5.py --stage exp2

# Atau jalankan semuanya sekaligus
python -u run_local_lab5.py --stage all
```
