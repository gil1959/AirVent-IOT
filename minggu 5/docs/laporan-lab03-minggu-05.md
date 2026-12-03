# Laporan Praktikum Lab-3 — Minggu Ke-5
## HTTP/REST (FastAPI), WebSocket Full-Duplex, & Inspeksi Paket Wireshark

- **Mata Kuliah**: Teknologi Internet of Things (IoT) — Prodi S1 Informatika FT UNIB
- **Kode / Bobot / Sub-CPMK**: Lab-3 (2% Nilai Akhir) — Sub-CPMK 3.1 (C3, P4)
- **Kelompok / Proyek**: Tim AirVent-IoT
- **Repositori & Cabang Git**: [`gil1959/AirVent-IOT`](https://github.com/gil1959/AirVent-IOT) — Cabang `main` (folder `minggu 5/`)

---

## 3.1 Tabel Pengamatan Eksperimen Laboratorium

Semua angka di bawah ini diambil langsung dari eksekusi aktual server FastAPI, `simulated_esp32_client.py` (dengan `permessage-deflate` nonaktif seperti firmware ESP32 agar setiap frame adalah *RFC 6455 Text Frame* murni), Dashboard Web, Swagger UI, serta tangkapan lalu lintas loopback `127.0.0.1:8000` pada berkas [lab03_loopback.pcap](../lab_minggu_05_http_websocket/captures/lab03_loopback.pcap).

> [!IMPORTANT]
> **Metode tangkapan & inspeksi paket Wireshark.** Lalu lintas loopback `127.0.0.1:8000` direkam ke berkas standar [lab03_loopback.pcap](../lab_minggu_05_http_websocket/captures/lab03_loopback.pcap) (`LINKTYPE_NULL` = antarmuka Loopback, 201 paket, 0 error checksum), kemudian dibuka dan diinspeksi langsung menggunakan **Wireshark 4.6.10** (`Wireshark.exe` & `tshark.exe`, hasil lengkap tersimpan di [tshark_dissection.txt](../lab_minggu_05_http_websocket/captures/tshark_dissection.txt)). Ukuran *Length* = `4 B` header Loopback + `20 B` IPv4 + `20 B` TCP (tanpa opsi) + data aplikasi (`44 B + App`).

### Tabel 3.1 — Pengukuran Paket Wireshark: HTTP POST (Ganjil) vs WebSocket Frame (Genap)

| Metrik Pengamatan | HTTP POST (`seq #13`, Frame `#149`, Ganjil) | WebSocket Frame (`seq #2`, Frame `#58`, Genap) | Sumber Bukti Wireshark / Capture |
| --- | :---: | :---: | --- |
| **Ukuran Payload JSON Aplikasi (B)** | **112 B** (`111 B` pada `seq #1`) | **112 B** | Detail JSON / *Text item* (`POST /api/v1/telemetry` & *WebSocket Data*) |
| **Ukuran Total Frame di Wireshark (B)** | **368 B** (1 segmen) / **411 B** (2 segmen: `256+155 B`) | **162 B** | Kolom *Length* daftar paket (`4 B Loopback + 20 B IPv4 + 20 B TCP + App`) |
| **Overhead Protokol Aplikasi (B)** | **212 B** (Header teks HTTP) | **6 B** (`2 B` header + `4 B` Masking Key) | Selisih header teks HTTP (`212 B`) vs header + mask RFC 6455 (`6 B`) |
| **Status Bit Masked (Client→Srv)** | Tidak Berlaku | **`True` (`1`)** (`Masking-Key: 0x63e400a5`) | Seksi *WebSocket* di Wireshark (Client→Server wajib masked; Server→Client `False`) |

> **Catatan Tambahan dari Dissection Wireshark (`tshark -V`)**:
> - Paket `HTTP POST #13` (Frame `#149`) membawa total `324 B` data aplikasi (`212 B` header HTTP + `112 B` body JSON) dalam **satu segmen TCP** + `44 B` header Loopback/IPv4/TCP = **`368 B`** (identik ukuran payload `112 B` dengan `WebSocket #2`).
> - **Segmentasi TCP:** dari 9 HTTP POST simulator, 1 terkirim dalam 1 segmen (`368 B`, Frame `#149`) dan **8 terpecah menjadi 2 segmen** (header `256 B` pada Frame `#50` + body `155 B` pada Frame `#51` = **`411 B`** di kabel untuk `seq #1` dengan payload `111 B`), karena `httpx` menulis header dan body secara terpisah. Di Wireshark, Frame `#51` bertanda `[2 Reassembled TCP Segments (323 bytes): #50(212), #51(111)]`. Sebaliknya, setiap frame WebSocket selalu 1 segmen (`160–162 B`).
> - Paket `WebSocket Text Frame #2` (Frame `#58`) membawa total `118 B` frame WebSocket (`2 B` header dasar + `4 B` *Masking-Key* `0x63e400a5` + `112 B` payload JSON) + `44 B` header Loopback/IPv4/TCP = **`162 B`**.
> - Pada arah **Server → Client** (Frame `#72`, `ACTUATOR_CMD` `143 B`), bit `Mask` bernilai **`False` (`0`)** tanpa *Masking-Key* (`4 B` header RFC 6455 karena panjang `143 > 125 B`, total `191 B` pada Loopback). Pada arah **Client → Server** (Frame `#74`, `ACK` `134 B`), bit `Mask` kembali bernilai **`True` (`1`)** dengan *Masking-Key* `0xd76debd1` (`8 B` header, total `186 B`).

---

### Tabel 3.2 — Uji Kode Status HTTP (Swagger UI) & Latensi Push Kendali Aktuator

| Skenario Pengujian | Status / Latensi | Respons Server / Log Klien |
| --- | --- | --- |
| **POST `/api/v1/telemetry` (Data Valid)** | **`201 Created`** | Server: `{"status":"accepted","desired_pump_state":"OFF","alert":false,"auto_flood_guard":false}` |
| **POST `/api/v1/telemetry` (`temp_c = -99`)** | **`422 Unprocessable Content`** (nama di RFC 9110; modul menyebut nama lamanya *Unprocessable Entity*, kodenya sama) | Server (Pydantic): `detail[0].type="greater_than_equal"`, `loc=["body","temp_c"]`, `msg="Input should be greater than or equal to -40"`, `input=-99` |
| **Klik Nyalakan Pompa via WS Push** | **Server→Device: `1.07 ms`** (Browser RTT: `11.00 ms`) | Klien: `[WS-PUSH] Diterima ACTUATOR_CMD pump_state=ON source=DASHBOARD cmd_id=dash-mwxeh9xh -> Mengirim ACK`; Server: `[WS-ACK] ... latency=1.07 ms` |
| **Klik Matikan Pompa via WS Push** | **Server→Device: `1.42 ms`** | Klien: `[WS-PUSH] Diterima ACTUATOR_CMD pump_state=OFF source=DASHBOARD cmd_id=dash-mwxehao9 -> Mengirim ACK`; Server: `[WS-ACK] ... latency=1.42 ms` |
| **Uji C6 *Auto-Flood Guard* (`water_level_cm = 165.5`)** | **`201 Created` + WS Push `1.65 ms`** | Server otomatis memanggil `push_command_to_device("esp32-bengkulu-01", "ON", source="AUTO_FLOOD_GUARD")`; Klien langsung mengirim `ACK` (`cmd_id=f523e00f`) |

---

## 3.2 Pertanyaan Analisis Laporan Praktikum Lab-3 (Level C1 – C6)

### 1. [C1 – Mengingat] Arti Kode Status HTTP 101, 201, 422, dan 503 (IETF RFC 9110) & Aksi Firmware ESP32

| Kode Status | Nama Standar (RFC 9110) | Arti Menurut Standar RFC 9110 | Aksi yang Tepat pada Firmware ESP32 |
| :---: | --- | --- | --- |
| **`101`** | *Switching Protocols* | Server menyetujui permintaan klien (melalui header `Upgrade`) untuk beralih protokol aplikasi pada koneksi TCP yang sama (misalnya dari HTTP/1.1 menjadi WebSocket RFC 6455). | Transisikan soket dari mode handshake HTTP ke *event loop* WebSocket full-duplex (`WStype_CONNECTED`), aktifkan `enableHeartbeat(15000, 3000, 2)`, dan mulai pertukaran frame tanpa menutup TCP. |
| **`201`** | *Created* | Permintaan (umumnya `POST`) berhasil diproses dan menghasilkan satu atau lebih sumber daya baru di server. | Tandai pengiriman telemetri sukses, perbarui `desired_pump_state` dari JSON respons bila perlu, naikkan `seqCounter`, dan panggil `http.end()` agar soket tidak bocor. |
| **`422`** | *Unprocessable Content* | Server memahami *Content-Type* dan sintaks JSON permintaan, tetapi gagal memvalidasi semantik/batasan isi (misalnya validasi skema Pydantic `temp_c = -99.0` di luar rentang `-40.0..85.0`). | **Jangan** lakukan *retry* membabi-buta dengan payload yang sama karena akan selalu ditolak. Catat error di `Serial`, periksa pembacaan sensor (deteksi `isnan()`/outlier), lalu lanjutkan siklus berikutnya setelah `http.end()`. |
| **`503`** | *Service Unavailable* | Server sementara tidak dapat menangani permintaan akibat kelebihan beban atau sedang pemeliharaan. | Terapkan *exponential backoff* non-blocking berbasis `millis()` sebelum mengirim ulang (atau simpan sementara di buffer lokal jika kritis), panggil `http.end()`, dan hindari `delay()` panjang yang memblokir `webSocket.loop()`. |

---

### 2. [C2 – Memahami] Bukti `HTTP/1.1 101 Switching Protocols`, Mekanisme `Sec-WebSocket-Accept`, & Bit `Mask`

#### a. Bukti Tangkapan Paket Handshake WebSocket (`HTTP 101`) di Wireshark
Berikut tangkapan layar asli **Wireshark 4.6.10** ([07_wireshark_gui_101.png](screenshots/07_wireshark_gui_101.png)) saat membuka [lab03_loopback.pcap](../lab_minggu_05_http_websocket/captures/lab03_loopback.pcap) dengan filter `tcp.port == 8000 && (http || websocket)` pada **Frame #45 (`HTTP/1.1 101 Switching Protocols`)**, diikuti diagram perbandingan overhead ([06_wireshark_packet_analysis.png](screenshots/06_wireshark_packet_analysis.png)):

![Tangkapan Layar GUI Wireshark HTTP 101 Switching Protocols](screenshots/07_wireshark_gui_101.png)

**Permintaan Klien (Frame `#44`, `265 B` total frame Loopback):**
```http
GET /ws/device/esp32-bengkulu-01 HTTP/1.1
Host: 127.0.0.1:8000
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: hLTyEofB0AgmyHPpjrZuyQ==
Sec-WebSocket-Version: 13
User-Agent: Python/3.14 websockets/17.4
```

**Respons Server (Frame `#45`, `227 B` total frame Loopback):**
```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: kdhsNCqXxSouiTzXzbYJ16axu2Y=
date: Thu, 26 Nov 2026 10:19:06 GMT
server: uvicorn
```

![Analisis Paket Loopback & Wireshark](screenshots/06_wireshark_packet_analysis.png)

#### b. Mekanisme Pembuatan Header `Sec-WebSocket-Accept` (RFC 6455 §4.2.2)
1. Klien membuat 16-byte angka acak yang di-encode Base64 dan mengirimkannya pada header `Sec-WebSocket-Key` (pada Frame `#44`: `hLTyEofB0AgmyHPpjrZuyQ==`).
2. Server menggabungkan nilai string `Sec-WebSocket-Key` tersebut dengan konstanta *Magic GUID* RFC 6455 `258EAFA5-E914-47DA-95CA-C5AB0DC85B11`:
   ```text
   hLTyEofB0AgmyHPpjrZuyQ==258EAFA5-E914-47DA-95CA-C5AB0DC85B11
   ```
3. Server menghitung hash **SHA-1** (20 byte biner) dari string gabungan tersebut, lalu meng-encode hasilnya ke **Base64** menjadi:
   ```text
   kdhsNCqXxSouiTzXzbYJ16axu2Y=
   ```
4. Nilai ini dikirim balik pada header `Sec-WebSocket-Accept` (Frame `#45`). Klien memverifikasi kecocokannya untuk memastikan bahwa endpoint benar-benar server WebSocket RFC 6455 (bukan server HTTP biasa atau respons *cache* proxy lama).

#### c. Mengapa Bit `Mask = True` (Klien → Server) tetapi `Mask = False` (Server → Klien)?
- **Arah Klien → Server (`Mask = 1 / True`)**: Sesuai RFC 6455 §5.3 dan §10.3, semua frame dari klien ke server wajib di-XOR dengan 4-byte *Masking-Key* acak per frame (pada Frame `#58` `seq #2`: `0x63e400a5`). Tujuannya mencegah serangan **Proxy Cache Poisoning** — jika penyerang dapat mengirim payload mentah yang menyerupai request HTTP/1.1 valid (`GET /evil...`) di dalam stream WebSocket melalui *transparent/intermediary proxy* yang salah mengurai protokol, proxy tidak dapat mengenali pola HTTP tersebut karena seluruh byte payload telah diacak oleh *masking key*.
- **Arah Server → Klien (`Mask = 0 / False`)**: Server berasal dari infrastruktur tepercaya dan risiko *cache poisoning* akibat skrip peramban yang memalsukan request HTTP tidak berlaku pada arah sebaliknya. Karena itu RFC 6455 melarang server me-mask frame agar server menghemat komputasi XOR dan menghemat 4 byte *overhead* per frame.

---

### 3. [C3 – Menerapkan] Perhitungan Rasio Efisiensi Muatan ($\eta$) dan Penghematan *Bandwidth*

Menggunakan angka nyata dari **Tabel 3.1** (dengan ukuran payload JSON identik `112 B`):
- **HTTP POST (`seq #13`, Frame `#149`)**: $\text{Payload}_{\text{HTTP}} = 112\text{ B}$, $\text{Total Frame}_{\text{HTTP}} = 368\text{ B}$ (terdiri dari `44 B` Loopback/IPv4/TCP + `212 B` header HTTP + `112 B` JSON).
- **WebSocket Frame (`seq #2`, Frame `#58`)**: $\text{Payload}_{\text{WS}} = 112\text{ B}$, $\text{Total Frame}_{\text{WS}} = 162\text{ B}$ (terdiri dari `44 B` Loopback/IPv4/TCP + `6 B` header & mask WS + `112 B` JSON).

1. **Rasio Efisiensi Muatan ($\eta = \frac{\text{Payload}}{\text{Total Frame}}$)**:
   $$\eta_{\text{HTTP POST (1 segmen)}} = \frac{112}{368} \approx 0{,}3043 \quad (30{,}43\%)$$
   $$\eta_{\text{WebSocket}} = \frac{112}{162} \approx 0{,}6914 \quad (69{,}14\%)$$
   Efisiensi muatan WebSocket meningkat sebesar **$+38{,}70$ poin persentase** (sekitar **$2{,}27\times$** lebih efisien dibanding HTTP POST).

2. **Persentase Penghematan *Bandwidth***:
   - **Penghematan Total Frame per Paket (1 segmen TCP)**:
     $$\text{Penghematan Total Frame} = \frac{368 - 162}{368} \times 100\% = \frac{206}{368} \times 100\% \approx \mathbf{55{,}98\%}$$
   - **Penghematan Overhead Protokol Aplikasi** (`212 B` header HTTP vs `6 B` header+mask WS):
     $$\text{Penghematan Overhead Aplikasi} = \frac{212 - 6}{212} \times 100\% = \frac{206}{212} \times 100\% \approx \mathbf{97{,}17\%}$$

3. **Kasus HTTP POST terpecah 2 segmen TCP** (8 dari 9 POST, mis. `seq #1` Frame `#50+#51`: `256 B + 155 B = 411 B` untuk payload `111 B`):
   $$\eta_{\text{HTTP, 2 segmen}} = \frac{111}{411} \approx 27{,}01\%, \qquad \text{Penghematan} = \frac{411 - 162}{411} \times 100\% \approx \mathbf{60{,}58\%}$$
   Artinya pada kondisi nyata penghematan WebSocket berada di rentang **55,98 % – 60,58 %** per pesan telemetri.

---

### 4. [C4 – Menganalisis] Penelusuran Alur Pesan Kendali Pompa & Analisis Kecepatan vs *HTTP Short Polling*

#### a. Alur Lengkap Perjalanan Pesan Kendali (`backend/main.py` → Klien → Dashboard)
1. **Klik Tombol di Browser Dashboard (`backend/static/index.html`)**: Pengguna menekan tombol **Nyalakan Pompa** (`#btn-pump-on`). Fungsi `sendPumpCommand("ON")` mengirim JSON `{"type": "ACTUATOR_CMD", "node_id": "esp32-bengkulu-01", "pump_state": "ON", "cmd_id": ...}` melalui koneksi WebSocket persisten **`/ws/dashboard`**.
2. **Penerimaan di Backend (`websocket_dashboard`)**: Pada `backend/main.py`, coroutine `async def websocket_dashboard(websocket: WebSocket)` menerima frame melalui `await websocket.receive_json()`, mengenali `msg.get("type") == "ACTUATOR_CMD"`, lalu memanggil `await push_command_to_device(target_node, pump_state, source="DASHBOARD", ...)`.
3. **Push Instan ke Perangkat (`push_command_to_device`)**: Fungsi `async def push_command_to_device(...)` memperbarui `device_state[node_id]`, mencatat `server_sent_ms` di `pending_commands[cmd_id]`, mengambil soket perangkat dari `device_sockets.get(node_id)`, dan langsung mengirim frame JSON `ACTUATOR_CMD` via `await ws.send_json(cmd_payload)` melalui kanal WebSocket **`/ws/device/{node_id}`**, lalu menyiarkan log `COMMAND_SENT` via `await broadcast_dashboards(...)`.
4. **Eksekusi & Pengiriman `ACK` di Klien (ESP32 / Simulator)**:
   - Pada firmware ESP32 (`esp32_wokwi/src/main.cpp`), `webSocket.loop()` memicu `onWebSocketEvent(WStype_TEXT, ...)` yang memanggil `applyPumpState(...)` untuk menyalakan GPIO 26 secara instan dan mengirim JSON `ACK` via `webSocket.sendTXT(...)`.
   - Pada simulator Python (`simulated_esp32_client.py`), coroutine `receiver()` menerima frame, mencetak `[WS-PUSH] Diterima ACTUATOR_CMD ... -> Mengirim ACK`, dan langsung mengirim JSON `ACK` ke `/ws/device/{node_id}`.
5. **Konfirmasi `ACK` ke Dashboard (`websocket_device` → `broadcast_dashboards`)**: Coroutine `async def websocket_device(websocket: WebSocket, node_id: str)` menerima `ACK`, menghitung selisih waktu `now_ms - pending["server_sent_ms"]`, lalu memanggil `await broadcast_dashboards({"type": "ACK", "data": ack_record})` sehingga Dashboard Web seketika memperbarui kartu status pompa dan menampilkan latensi (`1.07 ms` server→device / `11.00 ms` browser RTT).

#### b. Mengapa Pendekatan Ini Jauh Lebih Cepat Dibanding *HTTP Short Polling* Setiap 5 Detik?
- Pada *HTTP short polling* dengan interval $T = 5\text{ s}$, rata-rata waktu tunggu sebelum perintah terbaca oleh perangkat adalah $\frac{T}{2} = 2{,}5\text{ s}$ (`2500 ms`) dengan batas terburuk mendekati `5000 ms`, ditambah waktu handshake TCP/HTTP baru setiap kali polling.
- Pada WebSocket full-duplex, koneksi TCP sudah terbuka persisten dan kanal **Server → Client** dapat langsung mendorong (*push*) frame `ACTUATOR_CMD` segera setelah tombol diklik. Berdasarkan pengukuran nyata pada Tabel 3.2, total waktu tunggu turun dari rata-rata `~2500 ms` menjadi **`1.07 ms`** (server→device) atau **`11.00 ms`** (end-to-end browser RTT) — sekitar **227× hingga >2300× lebih responsif** sekaligus menghilangkan request HTTP kosong yang boros *bandwidth*.

---

### 5. [C5 – Mengevaluasi] Apakah WebSocket Selalu Lebih Baik dari HTTP/REST? & 2 Contoh Fitur PjBL

**Evaluasi**: **Tidak.** WebSocket unggul untuk aliran telemetri frekuensi tinggi dan kendali aktuator berlatensi rendah (*full-duplex push*), tetapi mempertahankan koneksi TCP persisten + *heartbeat* memakan RAM/soket server, menguras baterai perangkat IoT yang tidur (*deep sleep*), serta tidak memanfaatkan semantik *caching*, *load balancing* stateless, maupun *multipart/range* HTTP secara alami.

**Dua Contoh Fitur Proyek PjBL IoT yang Lebih Tepat Menggunakan HTTP/REST:**
1. **Node Sensor Lahan/Sungai Bertenaga Baterai dengan Siklus *Deep Sleep* (mis. bangun tiap 15 menit)**:
   - *Alasan*: Node ESP32 hanya aktif beberapa detik untuk membaca sensor, mengirim satu paket via `POST /api/v1/telemetry`, lalu masuk *deep sleep*. Memelihara WebSocket persisten tidak mungkin dilakukan saat MCU tidur dan justru menambah langkah handshake WS (`GET Upgrade 101`) yang tidak perlu jika hanya mengirim 1 data per bangun.
2. **Pembaruan Firmware *Over-The-Air* (OTA), Sinkronisasi Konfigurasi Awal, atau Ekspor Riwayat Data CSV/PDF**:
   - *Alasan*: Operasi *request-response* satu kali atau pengunduhan file biner besar sangat diuntungkan oleh HTTP/REST (`GET /api/v1/firmware/latest.bin`, `GET /api/v1/stats`, `PUT /api/v1/config`) karena mendukung `ETag`/`Cache-Control`, kode status semantik (`200`, `304`, `404`, `422`), *Range request* untuk lanjut unduhan, serta mudah di-*scale* di belakang CDN/reverse proxy stateless.

---

### 6. [C6 – Mencipta] Pengembangan `GET /api/v1/stats` & *Auto-Flood Guard*

#### a. Kode Modifikasi pada `lab_minggu_05_http_websocket/backend/main.py`

**1) Endpoint `GET /api/v1/stats` (statistik 50 rekaman terakhir):**
```python
@app.get("/api/v1/stats")
async def get_telemetry_stats() -> dict[str, Any]:
    recent = telemetry_history[-50:]
    levels = [float(item["water_level_cm"]) for item in recent]
    if levels:
        avg_val = round(sum(levels) / len(levels), 2)
        min_val = round(min(levels), 2)
        max_val = round(max(levels), 2)
        alert_count = sum(1 for v in levels if v >= FLOOD_THRESHOLD_CM)
    else:
        avg_val = min_val = max_val = None
        alert_count = 0

    return {
        "window": 50,
        "count": len(recent),
        "water_level_cm": {"avg": avg_val, "min": min_val, "max": max_val},
        "avg_water_level_cm": avg_val,
        "min_water_level_cm": min_val,
        "max_water_level_cm": max_val,
        "alert_count": alert_count,
        "flood_threshold_cm": FLOOD_THRESHOLD_CM,
        "device_state": device_state,
        "connected_devices": sorted(device_sockets.keys()),
    }
```

**2) Logika *Auto-Flood Guard* (`water_level_cm >= 150.0` pada jalur HTTP POST maupun WebSocket):**
```python
    is_flood = payload.water_level_cm >= FLOOD_THRESHOLD_CM  # 150.0 cm
    ...
    if is_flood:
        await push_command_to_device(payload.node_id, "ON", source="AUTO_FLOOD_GUARD")
```

#### b. Bukti Tangkapan Layar Eksekusi C6 & Checklist 1–3

1. **Ceklis #1 — Swagger UI `POST /api/v1/telemetry` (`201 Created` & `422 Unprocessable Content`)**:
   ![Swagger UI 201 Valid](screenshots/01_swagger_201_valid.png)
   ![Swagger UI 422 Invalid](screenshots/02_swagger_422_invalid.png)

2. **Ceklis #3 — Kendali Tombol Pompa Dashboard Web (`[WS-PUSH]` + `ACK` Instan `1.07 ms` server→device / `11.00 ms` browser RTT)**:
   ![Dashboard WS Push ON](screenshots/03_dashboard_ws_push_on.png)

3. **Ceklis #4a — *Auto-Flood Guard* Terpicu Otomatis Saat `water_level_cm = 165.5 cm` (`>= 150.0`)**:
   ![Auto-Flood Guard Active](screenshots/04_c6_auto_flood_guard.png)

4. **Ceklis #4b — Eksekusi `GET /api/v1/stats` di Swagger UI (`200 OK`, `count: 19`, `avg: 89.92`, `min: 64.4`, `max: 165.5`)**:
   ![Swagger UI GET /api/v1/stats](screenshots/05_c6_stats_swagger.png)

---

## 3.3 Ceklis Verifikasi Laboratorium & Komponen Penilaian Laporan Lab-3 (Bobot 2% NA)

- [x] **1.** Server FastAPI berjalan stabil; uji Swagger UI mengembalikan kode `201` (valid) dan `422` (invalid Pydantic).
- [x] **2.** Tangkapan paket Wireshark memperlihatkan `HTTP 101`, `HTTP POST`, dan `WebSocket Text Frame` lengkap dengan data Tabel 3.1.
- [x] **3.** Kendali tombol pompa di Dashboard Web langsung memicu `[WS-PUSH]` + `ACK` secara instan tanpa polling ulang.
- [x] **4.** Fitur tambahan C6 (`GET /api/v1/stats` & *Auto-Flood Guard*) berfungsi dan telah di-*push* ke cabang Git kelompok.

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status | Paraf Asisten | Bukti Artefak |
| :---: | --- | :---: | :---: | --- |
| **1** | Server FastAPI berjalan stabil; uji Swagger UI mengembalikan kode `201` (valid) dan `422` (invalid Pydantic). | ☑ **Lulus** | &nbsp; | [01_swagger_201_valid.png](screenshots/01_swagger_201_valid.png), [02_swagger_422_invalid.png](screenshots/02_swagger_422_invalid.png) |
| **2** | Tangkapan paket Wireshark memperlihatkan `HTTP 101`, `HTTP POST`, dan `WebSocket Text Frame` lengkap dengan data Tabel 3.1. | ☑ **Lulus** | &nbsp; | [lab03_loopback.pcap](../lab_minggu_05_http_websocket/captures/lab03_loopback.pcap), [tshark_dissection.txt](../lab_minggu_05_http_websocket/captures/tshark_dissection.txt), [07_wireshark_gui_101.png](screenshots/07_wireshark_gui_101.png), [06_wireshark_packet_analysis.png](screenshots/06_wireshark_packet_analysis.png) |
| **3** | Kendali tombol pompa di Dashboard Web langsung memicu `[WS-PUSH]` + `ACK` secara instan tanpa polling ulang. | ☑ **Lulus** | &nbsp; | [03_dashboard_ws_push_on.png](screenshots/03_dashboard_ws_push_on.png), [verification_results.json](../lab_minggu_05_http_websocket/captures/verification_results.json) |
| **4** | Fitur tambahan C6 (`GET /api/v1/stats` & *Auto-Flood Guard*) berfungsi dan telah di-*push* ke cabang Git kelompok. | ☑ **Lulus** | &nbsp; | [04_c6_auto_flood_guard.png](screenshots/04_c6_auto_flood_guard.png), [05_c6_stats_swagger.png](screenshots/05_c6_stats_swagger.png) |

*Komposisi Nilai Lab-3 (Sesuai RPS Bagian 5.5): Fungsionalitas & bukti uji (40%) · Analisis data Tabel 3.1–3.2 & jawaban C1–C6 (30%) · Kualitas kode & Git (20%) · Format laporan & ketepatan waktu (10%).*

> **Panduan Demonstrasi di GUI Wireshark (untuk Asisten Lab)**:
> 1. Buka langsung berkas [lab03_loopback.pcap](../lab_minggu_05_http_websocket/captures/lab03_loopback.pcap) di Wireshark, lalu masukkan *display filter* `tcp.port == 8000 && (http || websocket)` untuk meninjau paket `HTTP/1.1 101`, `POST /api/v1/telemetry`, dan `WebSocket Text` lengkap dengan bit `Mask`.
> 2. Atau untuk *live capture*: pilih antarmuka **Adapter for loopback traffic capture** (Npcap Loopback) dengan filter yang sama, jalankan `uvicorn main:app --host 0.0.0.0 --port 8000` dan `python simulated_esp32_client.py`.

---

## 3.4 Verifikasi Tambahan (Kualitas Kode)

| Pemeriksaan | Hasil |
| --- | --- |
| Unit test backend (`python -m unittest discover -s lab_minggu_05_http_websocket/tests -v`) | **13/13 lulus**: 201/422 (termasuk batas `node_id`, `seq`, `hum_pct`, `water_level_cm`, `pump_state`), `/latest`, push + ACK dari dashboard, telemetri via WS, frame WS invalid tidak memutus koneksi, *Auto-Flood Guard* via HTTP & WS (ambang tepat `150.0`, tidak terpicu di `149.99`), `/api/v1/stats` kosong & jendela tepat 50 dari 60 rekaman (`min 10`, `max 59`, `avg 34.5`) |
| Kompilasi firmware `esp32_wokwi` (`pio run`) | **SUCCESS** tanpa warning pada `main.cpp` — RAM 15,1 % (49 360 B), Flash 84,9 % (1 112 575 B) |
| Validasi berkas `lab03_loopback.pcap` | 201 paket, header IPv4 & checksum TCP **0 error** |
| Verifikasi end-to-end (`scripts/verify_lab03.py`) | Swagger 201/422, Dashboard WS-PUSH ON/OFF + ACK, *Auto-Flood Guard*, `GET /api/v1/stats` 200 — semua lulus |

**Perbaikan setelah pemeriksaan ulang:** (1) `websocket_device` kini menolak frame JSON rusak / gagal validasi Pydantic dengan pesan `ERROR` (setara 422) tanpa memutus koneksi, dan selalu membersihkan registri soket di blok `finally`; (2) entri `pending_commands` dihapus bila perangkat offline (tidak ada ACK); (3) firmware menyalin `ts_ms` apa adanya (sebelumnya terpotong menjadi `int`).
