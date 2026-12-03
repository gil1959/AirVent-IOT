# Lab-4 Minggu 6 — Broker Mosquitto 2.0, ESP32 Pub/Sub, QoS 0/1/2, Retained & LWT

Starter kit & implementasi siap pakai untuk **Praktikum Minggu Ke-6 Teknologi IoT** (Prodi S1 Informatika, Fakultas Teknik — Universitas Bengkulu).

## Struktur Direktori

```text
.
├── docker-compose.yml              # Container Eclipse Mosquitto 2.0 (port 1883 TCP & 9001 WS)
├── mosquitto/
│   ├── config/mosquitto.conf       # Konfigurasi listener 0.0.0.0, persistence & logging detail
│   ├── data/                       # Penyimpanan persisten Mosquitto
│   └── log/                        # Direktori log
├── python_tools/
│   ├── requirements.txt            # paho-mqtt>=2.1.0
│   ├── mqtt_monitor_sub.py         # Subscriber wildcard, QoS 0/1/2, deteksi RETAINED & Persistent Session
│   └── mqtt_device_sim.py          # Simulator node sensor dengan QoS 0/1/2, LWT & --crash-after
├── esp32_wokwi/
│   ├── platformio.ini              # Konfigurasi PlatformIO ESP32 + PubSubClient + DHT22
│   ├── wokwi.toml                  # Konfigurasi Wokwi
│   ├── diagram.json                # Rangkaian Wokwi (ESP32, DHT22 GPIO 4, Potentiometer GPIO 34, LED GPIO 26)
│   └── src/main.cpp                # Firmware ESP32 non-blocking + LWT + modifikasi C6 (auto-alert < 30%)
└── docs/
    └── laporan-lab04-minggu-06.md  # Template laporan Tabel 3.1–3.2, analisis C1–C6 & ceklis verifikasi
```

---

## Prasyarat
1. **Docker & Docker Compose** (Docker Desktop / Docker Engine)
2. **Python 3.10+**
3. **MQTT Explorer** (GUI pohon topik) dan opsional **Wireshark** (filter `mqtt`)
4. **Wokwi** (VS Code Extension / Wokwi Web) atau **PlatformIO** untuk menjalankan `esp32_wokwi`

---

## Panduan Menjalankan Eksperimen (Langkah demi Langkah)

### Persiapan Awal
1. Jalankan broker Mosquitto di **Terminal 1**:
   ```powershell
   docker compose up
   ```
2. Install dependensi Python di **Terminal 2**:
   ```powershell
   pip install -r python_tools/requirements.txt
   ```
3. Hubungkan **MQTT Explorer** ke `127.0.0.1` port `1883`.

---

### Eksperimen 1 — Broker Docker & Monitor Wildcard (`+` dan `#`)
Di **Terminal 2**, jalankan subscriber wildcard:
```powershell
python python_tools/mqtt_monitor_sub.py --topic "unib/rejang-lebong/kebun-kopi/#" --qos 2
```
Anda juga dapat menguji wildcard satu level (`+`), misalnya:
```powershell
python python_tools/mqtt_monitor_sub.py --topic "unib/rejang-lebong/kebun-kopi/+/telemetry" --qos 2
```

---

### Eksperimen 2 — Jabat Tangan QoS 0, 1, dan 2
Di **Terminal 3**, jalankan simulator secara bergantian untuk melihat perbedaan paket kontrol (`PUBLISH`, `PUBACK`, `PUBREC`, `PUBREL`, `PUBCOMP`) di **Terminal 1** (log Mosquitto) atau Wireshark:
```powershell
# QoS 0
python python_tools/mqtt_device_sim.py --qos 0 --count 3

# QoS 1
python python_tools/mqtt_device_sim.py --qos 1 --count 3

# QoS 2
python python_tools/mqtt_device_sim.py --qos 2 --count 3
```
Catat hasilnya ke **Tabel 3.1** pada `docs/laporan-lab04-minggu-06.md`.

---

### Eksperimen 3 — Uji Retained Message & Pemutusan Mendadak (LWT)
1. Pastikan `mqtt_monitor_sub.py` berjalan di **Terminal 2**.
2. Di **Terminal 3**, jalankan mode crash-test (`Keep-Alive = 10s`, keluar paksa setelah 15 detik tanpa `DISCONNECT`):
   ```powershell
   python python_tools/mqtt_device_sim.py --qos 1 --keepalive 10 --crash-after 15
   ```
3. Catat waktu `t_crash` di Terminal 3 dan waktu munculnya pesan LWT `offline` (`t_LWT`) di Terminal 2 ($\Delta t \approx 1{,}5 \times T_{\text{KA}} = 15\text{ detik}$).
4. Hentikan (`Ctrl+C`) lalu jalankan ulang `mqtt_monitor_sub.py` di Terminal 2 untuk membuktikan pesan `[RETAINED]` langsung diterima klien baru.

---

### Eksperimen 4 — Persistent Session & Kendali Wokwi ESP32 (+ Modifikasi C6)

#### A. Uji Antrean Offline (*Persistent Session*)
1. Di **Terminal 2**, jalankan subscriber dengan `--persistent` dan `--client-id tim01-sub`:
   ```powershell
   python python_tools/mqtt_monitor_sub.py --persistent --client-id tim01-sub --qos 1
   ```
   Perhatikan nilai `SessionPresent=False` pada koneksi pertama, lalu hentikan subscriber dengan **`Ctrl+C`**.
2. Di **Terminal 3**, kirim 4 pesan **QoS 1** saat subscriber offline:
   ```powershell
   python python_tools/mqtt_device_sim.py --qos 1 --count 4 --interval 1
   ```
3. Nyalakan ulang subscriber yang sama (`--persistent --client-id tim01-sub --qos 1`) dan catat `SessionPresent=True` serta 4 pesan tertunda yang langsung masuk (Tabel 3.2).
4. Ulangi langkah 1–3 dengan `--qos 0` pada simulator untuk membuktikan pesan QoS 0 tidak diantrekan saat offline.

#### B. Simulasi Wokwi ESP32 & Modifikasi C6
1. Buka `esp32_wokwi/src/main.cpp` dan **ubah `GROUP_ID`** (mis. `"kelompok-01"` menjadi ID kelompok Anda) agar topik terisolasi saat memakai `broker.hivemq.com`.
2. Jalankan simulasi di Wokwi (via VS Code Wokwi extension atau salin `main.cpp` & `diagram.json` ke Wokwi Web).
3. Hubungkan **MQTT Explorer** ke `broker.hivemq.com:1883` dan subscribe ke `unib/<GROUP_ID>/#`.
4. **Uji kendali pompa:** Kirim payload `"ON"` atau `"OFF"` ke topik `unib/<GROUP_ID>/kebun-kopi/esp32-kopi-01/cmd/pump` dan amati LED irigasi (GPIO 26) menyala/mati.
5. **Uji modifikasi C6:** Putar potensiometer lengas tanah (GPIO 34) hingga `soil_moisture_pct < 30.0`. ESP32 akan otomatis menyalakan LED pompa secara lokal dan mengirim JSON darurat ke `.../alert` dengan `retain=false`.
