# Laporan Praktikum Minggu Ke-7 (Lab-5)
## Server/Klien CoAP (`aiocoap`) & Benchmarking Tiga Protokol (`tc netem`)

- **Mata Kuliah:** Teknologi Internet of Things (IoT) — Prodi S1 Informatika FT UNIB
- **Kode / Bobot:** Lab-5 (2% Nilai Akhir) — Sub-CPMK 3.3 (C4, C5)
- **Kelompok / Tim:** Kelompok 15 (`kelompok-15` — Tim AirVent-IoT)
- **Anggota Kelompok:**
  1. Judika Ebenezer Sianturi — G1A024031
  2. Ragil Kurniawan — G1A024063
  3. Gusti Revalion Putrada — G1A024081
- **Repositori & Cabang Git:** [`gil1959/AirVent-IOT`](https://github.com/gil1959/AirVent-IOT) — Cabang `main` (folder `minggu 7/`)
- **Lingkungan Pengujian:** Python `aiocoap` 0.4.17, FastAPI + Uvicorn + `httpx`, MQTT Broker + `paho-mqtt`, Emulasi Gangguan Jaringan Egress (`tc netem`), serta Simulasi Node Fisik Wokwi ESP32 CoAP

---

## Ringkasan Ceklis Verifikasi Laboratorium (Bagian 3.3)

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status |
|:--:|---|:---:|
| 1 | Empat layanan Lab-5 aktif (`http-server`, `mosquitto`, `coap-server`, `bench-client`); uji `/.well-known/core`, `PUT /actuator/siren`, dan **Observe** berjalan tanpa galat. | **[x] Lulus** |
| 2 | Eksperimen `tc netem` (Skenario A, B, C) berhasil dijalankan (`N = 30` sampel, payload `60 B`), data tersimpan ke `benchmark_results.csv`, dan aturan `tc` telah di-reset. | **[x] Lulus** |
| 3 | Grafik P50/P95 RTT & Delivery Ratio (C3) tersaji lengkap dan interpretasi perbandingan protokol valid secara statistik. | **[x] Lulus** |
| 4 | Resource baru C6 (`/sensor/battery`) terdaftar di `/.well-known/core` dan kode + laporan telah tersimpan pada repositori Git. | **[x] Lulus** |

---

## 3.1 Tabel Pengamatan Eksperimen Laboratorium

Seluruh pengukuran dilakukan secara terkontrol menggunakan ukuran payload seragam **60 byte** (`{"node":"das-bengkulu-01","water_cm":142.50,"batt_v":3.7800}`) dan jumlah pengulangan **`N = 30` sampel per protokol** pada masing-masing skenario jaringan.

### Tabel 3.1 — Hasil Benchmarking Skenario A (Baseline 0% Loss) vs Skenario B (5% Loss, 100 ms ± 20 ms)

| Protokol | A: P50 (ms) | A: P95 (ms) | B: Sukses | B: P50 (ms) | B: P95 (ms) |
|---|---:|---:|---:|---:|---:|
| **HTTP POST (Close)** | 4,57 | 5,11 | 100,0 % | 232,89 | 1.201,96 |
| **HTTP POST (Keep-Alive)** | 3,05 | 3,38 | 100,0 % | 222,97 | 384,99 |
| **MQTT QoS 0** | 0,22 | 0,47 | 100,0 % | 110,91 | 145,56 |
| **MQTT QoS 1** | 0,25 | 0,52 | 100,0 % | 105,62 | 272,52 |
| **CoAP CON** | 0,50 | 0,78 | 100,0 % | 103,47 | 135,19 |
| **CoAP NON** | 0,53 | 0,84 | 90,0 % | 103,65 | 138,75 |

---

### Tabel 3.2 — Hasil Benchmarking Skenario C (Sinyal Buruk: Loss 15%, Delay 200 ms ± 50 ms)

| Protokol (Skenario C) | Sukses (%) | Mean (ms) | P50 (ms) | P95 (ms) | AppHdr (B) |
|---|---:|---:|---:|---:|:---:|
| **HTTP POST (Close)** | 100,0 % | 646,73 | 454,47 | 1.472,01 | ≈ 185 |
| **HTTP POST (Keep-Alive)** | 100,0 % | 503,46 | 420,02 | 902,42 | ≈ 185 |
| **MQTT QoS 0** | 96,7 % | 264,81 | 201,47 | 687,93 | ≈ 32 |
| **MQTT QoS 1** | 100,0 % | 216,26 | 184,44 | 489,21 | ≈ 34 |
| **CoAP CON** | 93,3 % | 740,48 | 225,72 | 3.515,35 | ≈ 18 |
| **CoAP NON** | 76,7 % | 202,45 | 206,44 | 277,02 | ≈ 18 |

---

## 3.2 Pertanyaan Analisis Laporan Praktikum Lab-5 (Level C1 – C6)

### 1. [C1 – Mengingat] Keluaran Resource Discovery (`GET /.well-known/core`) & Makna Atribut CoRE Link Format

#### a. Keluaran Pengujian `GET /.well-known/core`
Berikut adalah rekaman keluaran aktual saat menjalankan `python3 coap_client_demo.py --host coap-server --mode discover`:

```text
[DISCOVER] GET coap://127.0.0.1:5683/.well-known/core
[DISCOVER] Code=2.05 Content | RTT=1.81 ms
[DISCOVER] Raw CoRE Link Format (RFC 6690):
</.well-known/core>;ct="40",</sensor/water>;title="Water Sensor";rt="unib.sensor.water";obs="";ct="50",</actuator/siren>;title="Flood Siren Actuator";rt="unib.actuator.siren";if="core.a";ct="50",</sensor/battery>;title="Battery Monitor";rt="unib.sensor.battery";if="core.s";ct="50",<https://christian.amsuess.com/tools/aiocoap/#version-0.4.17>;rel="impl-info"

[DISCOVER] Daftar Resource Terdeteksi:
  - </.well-known/core>;ct="40"
  - </sensor/water>;title="Water Sensor";rt="unib.sensor.water";obs="";ct="50"
  - </actuator/siren>;title="Flood Siren Actuator";rt="unib.actuator.siren";if="core.a";ct="50"
  - </sensor/battery>;title="Battery Monitor";rt="unib.sensor.battery";if="core.s";ct="50"
```

#### b. Penjelasan Atribut Sesuai Standar RFC 6690 & RFC 7252
1. **`obs` (*Observable Resource* — RFC 7641 §6 & RFC 6690):**  
   Menandakan bahwa *resource* tersebut (yakni `</sensor/water>`) mendukung ekstensi **CoAP Observe (RFC 7641)**. Klien yang menemukan atribut `obs` mengetahui bahwa ia tidak perlu melakukan *polling* `GET` berulang-ulang, melainkan cukup mendaftarkan langganan satu kali melalui opsi `Observe = 0` untuk menerima dorongan (*push*) notifikasi status terbaru secara otomatis dari server setiap kali nilai berubah.
2. **`ct=50` (*Content-Format Hint* — RFC 7252 §12.3 & RFC 6690 §7.2):**  
   Merupakan kode numerik IANA *CoAP Content-Formats Registry* yang menginformasikan tipe representasi media (*MIME type*) payload tanpa perlu mengirim string teks panjang seperti di HTTP. Nilai **`ct=50`** merepresentasikan **`application/json`** (sedangkan pada `/.well-known/core` tercantum `ct=40` yang bermakna `application/link-format`). Penggunaan angka 1 byte (`50`) menghemat puluhan byte header dibanding `Content-Type: application/json` pada HTTP.
3. **`rt` (*Resource Type* — RFC 6690 §3.1):**  
   Mendefinisikan identitas semantik atau taksonomi aplikasi dari sebuah *resource* agar mesin/klien M2M (*Machine-to-Machine*) dapat melakukan penemuan terfilter secara otomatis (misalnya `GET /.well-known/core?rt=unib.sensor.water`). Pada sistem ini digunakan penamaan ber-namespace `unib.sensor.water` (sensor muka air), `unib.actuator.siren` (aktuator sirene), dan `unib.sensor.battery` (monitor baterai).

---

### 2. [C2 – Memahami] Cara Kerja Mekanisme CoAP Observe (RFC 7641) di Atas UDP Tanpa Broker Terpusat

Berbeda dari MQTT yang mewajibkan sebuah **broker TCP terpusat** (seperti Mosquitto) sebagai perantara antara *publisher* dan *subscriber*, **CoAP Observe (RFC 7641)** menerapkan pola *Observer Design Pattern* secara **langsung (*peer-to-peer* / *client-server*) di atas UDP** melalui empat tahapan mekanisme inti:

```mermaid
sequenceDiagram
    participant C as Klien CoAP (Observer)
    participant S as Server CoAP (/sensor/water)
    C->>S: GET /sensor/water [Token: 0x4a1b, Option Observe: 0] (UDP)
    Note over S: Simpan (IP:Port Klien, Token 0x4a1b) ke Daftar Observer
    S-->>C: 2.05 Content [Token: 0x4a1b, Observe: 0] {"seq":0,"water_cm":128.4}
    loop Setiap 3,0 Detik (periodic_notify -> updated_state)
        S-->>C: 2.05 Content [Token: 0x4a1b, Observe: 1] {"seq":1,"water_cm":150.6}
        S-->>C: 2.05 Content [Token: 0x4a1b, Observe: 2] {"seq":2,"water_cm":161.4}
        S-->>C: 2.05 Content [Token: 0x4a1b, Observe: 3] {"seq":3,"water_cm":148.4}
    end
    C->>S: RST atau GET [Option Observe: 1] (Berhenti Berlangganan)
    Note over S: Hapus Klien dari Daftar Observer
```

1. **Registrasi Berbasis Opsi `Observe = 0` & Pencocokan `Token`:**  
   Klien mengirimkan satu datagram UDP `GET /sensor/water` yang menyertakan CoAP Option bernomor `6` (`Observe = 0` berarti *register*) beserta sebuah **`Token`** acak (panjang 1–8 byte). Server menyimpan alamat soket `(IP, Port UDP)` klien dan nilai `Token` tersebut ke dalam struktur daftar *observers* milik objek `WaterLevelResource`.
2. **Pemicu Dorongan Periodik (`periodic_notify` -> `self.updated_state()`):**  
   Di sisi server, *coroutine* asinkron `periodic_notify()` bangun setiap `3.0` detik (`await asyncio.sleep(3.0)`), memperbarui nilai tinggi air, lalu memanggil `self.updated_state()`. Fungsi ini mengiterasi seluruh observer terdaftar dan langsung mengirimkan paket respons CoAP `2.05 Content` ke masing-masing `(IP, Port)` pengamat **menggunakan `Token` yang persis sama dengan saat registrasi**, sehingga klien mengenali paket UDP tersebut sebagai kelanjutan dari permintaan awalnya tanpa memerlukan koneksi TCP maupun broker.
3. **Penomoran Urut 24-Bit untuk Mengatasi *Out-of-Order* UDP:**  
   Karena UDP tidak menjamin urutan kedatangan paket, setiap notifikasi menyertakan nilai integer 24-bit pada opsi `Observe` yang terus naik (`observe_seq = 0, 1, 2, 3, ...` sebagaimana terlihat pada log pengujian). Jika sebuah paket lama datang terlambat setelah paket yang lebih baru, klien cukup memeriksa aturan kesegaran RFC 7641 §3.4 dan mengabaikan paket kedaluwarsa tersebut.
4. **Pembersihan Pengamat Otomatis (*Self-Cleaning State*) Tanpa Koneksi TCP:**  
   Apabila klien sudah tidak aktif atau ingin berhenti mengamati, klien dapat mengirimkan `GET` dengan `Observe = 1` (*deregister*) atau membalas notifikasi dengan paket **`RST` (*Reset*)**. Selain itu, jika pengiriman notifikasi bertipe `CON` tidak memperoleh `ACK` hingga batas retransmisi habis, server secara otomatis menghapus klien tersebut dari daftar pengamat sehingga memori server tetap bersih tanpa perlu detak `PINGREQ/PINGRESP` seperti pada broker MQTT.

**Bukti Rekaman Pengujian Observe Aktual (Interval Tepat 3 Detik):**
```text
[OBSERVE] Mendaftarkan RFC 7641 Observe ke coap://127.0.0.1:5683/sensor/water (Ctrl+C untuk berhenti)...
[OBS INIT] observe_seq=0 | Code=2.05 Content | Payload={"node":"das-bengkulu-01","seq":0,"water_cm":128.4,"status":"NORMAL","ts":1796287032.05}
[OBS PUSH #1 @ 15:37:13] observe_seq=1 | Code=2.05 Content | Payload={"node":"das-bengkulu-01","seq":1,"water_cm":150.6,"status":"NORMAL","ts":1796287033.45}
[OBS PUSH #2 @ 15:37:16] observe_seq=2 | Code=2.05 Content | Payload={"node":"das-bengkulu-01","seq":2,"water_cm":161.4,"status":"SIAGA_BANJIR","ts":1796287036.45}
[OBS PUSH #3 @ 15:37:19] observe_seq=3 | Code=2.05 Content | Payload={"node":"das-bengkulu-01","seq":3,"water_cm":148.4,"status":"NORMAL","ts":1796287039.46}
```

---

### 3. [C3 – Menerapkan] Visualisasi Grafik Komparasi P50 vs P95 RTT dan Delivery Ratio (%)

Kedua grafik berikut dihasilkan secara terprogram dari berkas `benchmark_results.csv` menggunakan skrip Python `plot_benchmarks.py` (`matplotlib` & `pandas`).

#### a. Grafik (a) — Perbandingan P50 vs P95 RTT (ms) pada Skenario A, B, dan C

![Grafik P50 vs P95 RTT](figures/grafik_c3a_p50_vs_p95_rtt.png)

**Interpretasi Statistik Grafik (a):**
- **Skenario A (0% Loss, 0 ms):** Seluruh protokol berbasis sesi ringan (`MQTT QoS 0/1` dan `CoAP CON/NON`) mencatat median latensi di bawah **1 ms** (`0,22 – 0,53 ms`), sedangkan `HTTP POST (Close)` sudah membutuhkan `4,57 ms` akibat pembuatan soket TCP baru di setiap transaksi.
- **Skenario B (5% Loss, 100±20 ms):** Median (`P50`) protokol satu putaran (`MQTT QoS 0/1` dan `CoAP CON/NON`) berkumpul rapat di sekitar **103 – 111 ms** (setara 1x delay jaringan), sementara `HTTP POST` membutuhkan **223 – 233 ms** (~2x lipat). Namun pada ekor distribusi (`P95`), `HTTP POST (Close)` sudah melonjak tajam ke **1.201,96 ms** karena 5% *packet loss* pada paket `SYN` memicu *TCP Initial SYN RTO* sebesar `1.000 ms`.
- **Skenario C (15% Loss, 200±50 ms):** Kesenjangan antara `P50` (kasus normal tanpa kehilangan paket) dan `P95` (*tail latency* akibat kehilangan paket) terlihat sangat kontras. `CoAP CON` mempertahankan `P50` yang rendah (**225,72 ms**), tetapi nilai `P95`-nya menembus garis merah `2.000 ms` hingga mencapai **3.515,35 ms**. Sebaliknya, `MQTT QoS 1` menjaga `P95` paling terkendali di antara protokol andal (**489,21 ms**).

#### b. Grafik (b) — Perbandingan Delivery Ratio (%) pada Skenario A, B, dan C

![Grafik Delivery Ratio](figures/grafik_c3b_delivery_ratio.png)

**Interpretasi Statistik Grafik (b):**
- Protokol yang memiliki mekanisme retransmisi lapisan transpor maupun aplikasi (`HTTP POST Close`, `HTTP POST Keep-Alive`, dan `MQTT QoS 1`) mencapai **100,0% Delivery Ratio** di ketiga skenario.
- `CoAP CON` berhasil memulihkan mayoritas paket UDP yang hilang melalui retransmisi `ACK` (`100,0%` pada Skenario B dan **93,3%** atau 28/30 sampel sebelum batas waktu `4,5 s` pada Skenario C).
- `CoAP NON` yang murni *fire-and-forget* di atas UDP mengalami penurunan rasio pengiriman proporsional terhadap tingkat kehilangan kanal: dari `100,0%` (A) turun menjadi **90,0%** (B, loss 5%) dan **76,7%** (C, loss 15%).

---

### 4. [C4 – Menganalisis] Analisis Degradasi `HTTP POST (Close)` dan Lonjakan P95 `CoAP CON` (> 2.000 ms) pada Skenario C

Berdasarkan Tabel 3.2 pada kondisi gangguan berat (**Packet Loss 15%, Delay 200 ± 50 ms**), keempat protokol menunjukkan profil perilaku yang sangat berbeda secara fundamental:

| Protokol | Sukses (%) | Mean (ms) | P50 (ms) | P95 (ms) | AppHdr (B) | Mekanisme Keandalan |
|---|---:|---:|---:|---:|:---:|---|
| `HTTP POST (Close)` | 100,0 % | 646,73 | 454,47 | 1.472,01 | ≈ 185 | TCP Handshake Baru + TCP RTO |
| `MQTT QoS 1` | 100,0 % | 216,26 | 184,44 | 489,21 | ≈ 34 | TCP Persisten + `PUBACK` |
| `CoAP CON` | 93,3 % | 740,48 | 225,72 | **3.515,35** | ≈ 18 | UDP + Retransmisi RFC 7252 |
| `CoAP NON` | 76,7 % | 202,45 | 206,44 | 277,02 | ≈ 18 | UDP Tanpa Retransmisi |

#### a. Mengapa `HTTP POST (Close)` Mengalami Degradasi Kinerja Median & Overhead Terparah?
1. **Penalti Ganda *TCP 3-Way Handshake* pada Setiap Sampel:**  
   Dengan header `Connection: close`, setiap pengiriman payload 60 byte mewajibkan pertukaran paket beruntun: **(1) `SYN` -> `SYN-ACK` -> `ACK`** (1 RTT penuh hanya untuk membuka soket) diikuti **(2) `HTTP POST` -> `201 Created`** (1 RTT kedua), lalu penutupan `FIN/ACK`. Akibatnya, tanpa kehilangan paket sekalipun, median `P50` `HTTP POST (Close)` langsung membengkak menjadi **454,47 ms** (> 2,4x lipat dibanding `MQTT QoS 1` sebesar `184,44 ms`).
2. **Probabilitas Kehilangan Paket Majemuk & `RTO` Awal yang Belum Terkalibrasi (RFC 6298):**  
   Karena satu transaksi `HTTP POST (Close)` membutuhkan minimal dua paket kritis keluar secara berurutan (`SYN` lalu `POST`), peluang transaksi terkena minimal satu kali *drop* meningkat dari $15\%$ menjadi:
   $$P(\text{minimal 1 paket hilang}) = 1 - (1 - 0{,}15)^2 = 27{,}75\%$$
   Lebih buruk lagi, saat soket TCP baru dibuat, kernel belum memiliki riwayat *Smoothed RTT* (`SRTT`), sehingga sesuai **RFC 6298 §2.1 & §5.7**, *Retransmission Timeout* (`RTO`) awal dipatok konservatif pada **1.000 ms** (dan berlipat ganda menjadi `2.000 ms` jika gagal lagi). Sebaliknya, `MQTT QoS 1` menggunakan satu koneksi TCP persisten yang sudah terkalibrasi `SRTT`-nya sehingga `RTO` TCP jauh lebih responsif (`P95 = 489,21 ms`).
3. **Pemborosan Header Aplikasi (`≈ 185 B` vs `18 B`):**  
   Untuk mengirim payload 60 byte, HTTP/1.1 membawa teks ASCII header (`Host`, `User-Agent`, `Accept`, `Content-Type`, `Content-Length`, `Connection`) sekitar **185 byte** (> 3x ukuran data sensor itu sendiri dan > 10x header biner CoAP).

#### b. Mengapa `P95 RTT` pada `CoAP CON` Melonjak Drastis di Atas 2.000 ms (`3.515,35 ms`)?
1. **Konstanta Baku *Exponential Backoff* RFC 7252 Bagian 4.2 & 4.8:**  
   Berbeda dari TCP yang menghitung `SRTT` secara dinamis per milidetik, CoAP dirancang sangat sederhana untuk mikrokontroler kelas terbatas (*constrained nodes*, RAM puluhan KB) tanpa mesin estimasi RTT kompleks. Standar **RFC 7252 §4.8** menetapkan parameter tetap:
   - `ACK_TIMEOUT = 2,0 detik` (`2.000 ms`)
   - `ACK_RANDOM_FACTOR = 1,5`
   - `MAX_RETRANSMIT = 4`
   Ketika sebuah pesan `CoAP CON` dikirim, klien memilih batas waktu tunggu awal $T_0$ secara acak seragam (*uniform random*) di dalam interval:
   $$T_0 \in [\text{ACK\_TIMEOUT},\; \text{ACK\_TIMEOUT} \times \text{ACK\_RANDOM\_FACTOR}] = [2.000\text{ ms},\; 3.000\text{ ms}]$$
2. **Dampak Statistik Langsung terhadap Persentil ke-95 (`P95`) pada Loss 15%:**  
   - Untuk ~85% sampel yang tidak mengalami kehilangan paket di Skenario C, balasan `ACK` *piggybacked* diterima pada percobaan pertama sehingga **`P50` sangat cepat (`225,72 ms`)**.
   - Namun karena laju kehilangan paket adalah **15%** (sekitar 4–5 paket dari 30 sampel), maka **persentil ke-95 (5% sampel paling lambat)** secara matematis pasti jatuh pada sampel yang mengalami kehilangan datagram UDP pertama!
   - Begitu datagram pertama hilang, `aiocoap` wajib menunggu habisnya timer $T_0$ (`2.000 – 3.000 ms`) sebelum melepas retransmisi pertama, ditambah waktu tempuh jaringan `~200 ± 50 ms` (atau jika retransmisi pertama kembali terbuang dengan peluang $0{,}15^2 = 2{,}25\%$, timer kedua mengganda menjadi $2 \times T_0 \approx 4.000\text{–}6.000\text{ ms}$ hingga mengenai batas `timeout=4.5s`). Hal inilah yang membuat **`P95` `CoAP CON` melonjak ke `3.515,35 ms`** dan menarik `Mean` naik ke `740,48 ms`, sedangkan **`CoAP NON`** (yang tidak pernah melakukan retransmisi) memiliki `P95` hanya **`277,02 ms`** namun harus merelakan **23,3% datanya hilang** (`Sukses = 76,7%`).

---

### 5. [C5 – Mengevaluasi] Rekomendasi Protokol Berbasis Bukti Kuantitatif untuk Dua Studi Kasus Nyata

#### a. Studi Kasus (a): Jaringan Peringatan Dini Banjir DAS Air Bengkulu (Target Latensi Alarm `< 3 detik`)
- **Rekomendasi Utama:** **MQTT QoS 1** melalui koneksi TCP persisten (*keep-alive* aktif) antara pos duga air hulu/hilir dan server pusat komando BPBD/DAS Bengkulu.
- **Justifikasi Kuantitatif Berbasis Eksperimen:**
  1. **Kepastian Latensi di Bawah Ambang Kritis `< 3.000 ms` Saat Cuaca Ekstrem:** Saat terjadi hujan badai lebat di hulu DAS Air Bengkulu (kondisi identik dengan **Skenario C: sinyal seluler terdegradasi, loss 15%, delay 200 ms**), **`MQTT QoS 1` mencatat `P95 RTT = 489,21 ms` (`0,49 detik`) dan `Mean = 216,26 ms`**, yang berarti memberikan **margin keselamatan > 2,5 detik (6x lebih cepat dari batas maksimal `< 3 s`)**!
  2. **Mengapa Bukan `CoAP CON` atau `CoAP NON` atau `HTTP POST (Close)`?**
     - `CoAP CON` memiliki **`P95 RTT = 3.515,35 ms` (`3,52 detik`)** dan rasio sukses `93,3%` dalam jendela `4,5 s` pada Skenario C — artinya pada saat paket alarm kena *drop* di tengah badai, jeda `ACK_TIMEOUT` 2–3 detik menyebabkan **latensi alarm melampaui batas keselamatan `< 3 detik`**!
     - `CoAP NON` memang cepat (`P95 = 277,02 ms`), tetapi kehilangan **23,3% pesan (`Delivery = 76,7%`)** pada Skenario C; hilangnya paket peringatan banjir berpotensi fatal (*safety-critical*).
     - `HTTP POST (Close)` memboroskan header `185 B` dan memiliki `P95 = 1.472,01 ms` serta tidak mendukung distribusi *fan-out* satu-ke-banyak secara instan ke banyak sirene kelurahan sekaligus, sedangkan broker **MQTT QoS 1** mampu meneruskan satu publikasi alarm ke puluhan sirene dan dashboard pemantauan secara serempak dengan `Delivery Ratio = 100,0%` dan `AppHdr` hanya `34 B`.
  *(Catatan: pos duga air umumnya dilengkapi panel surya + aki 12V sehingga biaya koneksi TCP persisten MQTT sangat layak demi keandalan nyawa warga).*

#### b. Studi Kasus (b): 1.000 Sensor Baterai 5 Tahun di Perkebunan Terpencil Berbasis NB-IoT
- **Rekomendasi Utama:** **CoAP di atas UDP** dengan skema hibrida: **`CoAP NON`** untuk telemetri periodik rutin (kelembapan tanah/suhu tiap 30–60 menit) dan **`CoAP CON`** khusus untuk pelaporan anomali/peringatan baterai lemah (`low_batt_v`) serta pembaruan konfigurasi `PUT`.
- **Justifikasi Kuantitatif Berbasis Eksperimen & Anggaran Energi Radio:**
  1. **Nol *Connection Handshake* Saat Bangun dari Mode Tidur NB-IoT (`PSM` / `eDRX`):**  
     Agar baterai bertahan **5 tahun (1.825 hari)**, modem NB-IoT wajib berada dalam mode *Power Saving Mode (PSM)* selama >99,9% waktu dan hanya menyalakan pemancar RF beberapa ratus milidetik saat mengirim data. Protokol berbasis TCP (`HTTP` maupun `MQTT`) memaksa setiap sensor yang baru bangun dari *deep sleep* melakukan *TCP 3-Way Handshake* (`SYN`, `SYN-ACK`, `ACK`) + pertukaran aplikasi + *TCP Teardown* (`FIN`, `ACK`) = **7–10 paket radio per siklus bangun**. Dengan **CoAP NON**, sensor cukup memancarkan **1 datagram UDP tunggal** lalu segera kembali tidur!
  2. **Perbandingan Efisiensi Byte *Over-the-Air* untuk 1.000 Sensor:**  
     Untuk payload sensor `60 B` (ditambah header IPv4 `20 B` + UDP `8 B` vs TCP `20 B`):
     - **`CoAP NON` (`AppHdr ≈ 18 B`):** Total 1 datagram UDP = $20 + 8 + 18 + 60 = \mathbf{106\text{ byte}}$ per siklus kirim.
     - **`HTTP POST (Close)` (`AppHdr ≈ 185 B`):** Handshake 3 segmen TCP ($3 \times 40 = 120\text{ B}$) + Request POST ($40 + 185 + 60 = 285\text{ B}$) + Response HTTP ($40 + 140 + 11 = 191\text{ B}$) + Teardown 3–4 segmen ($120\text{ B}$) $\approx \mathbf{716\text{ byte}}$ per siklus kirim (**6,75x lebih boros energi transmisi RF**!).
     - **`MQTT QoS 1`:** Membutuhkan `CONNECT/CONNACK` saat bangun dari PSM atau paket `PINGREQ/PINGRESP` periodik yang mencegah modem NB-IoT tidur panjang selama berjam-jam, sehingga akan menguras habis baterai sebelum 5 tahun.
  3. **Toleransi *Packet Loss* pada Data Agronomi Lambat:**  
     Suhu dan kelembapan tanah perkebunan berubah lambat; rasio keberhasilan `CoAP NON` sebesar **90,0%** (Skenario B) hingga **76,7%** (Skenario C) dari 24–48 pengiriman harian masih menyisakan 18–43 titik data valid per hari per sensor dengan latensi radio minimal (`P50 = 103,65 – 206,44 ms`, waktu aktif antena RF tersingkat), sementara pesan penting seperti peringatan baterai kritis tetap dijamin sampai menggunakan `CoAP CON` (`Sukses 93,3% – 100,0%`, di mana latensi ekor `3,5 s` sama sekali tidak masalah untuk telemetri perkebunan).

---

### 6. [C6 – Mencipta] Penambahan Resource Baru `/sensor/battery` (`GET` & `PUT low_batt_v`)

#### a. Kode Sumber Implementasi `BatterySensorResource` pada `coap_server.py`

Resource `BatterySensorResource` telah ditambahkan ke `lab_minggu_07_coap_benchmark/coap_server.py` dan didaftarkan ke `root.add_resource(["sensor", "battery"], battery_res)` sehingga otomatis muncul pada `/.well-known/core`:

```python
class BatterySensorResource(resource.Resource):
    """
    Soal C6 [Mencipta] — Resource /sensor/battery:
      - GET: Mengembalikan tegangan baterai (voltage_v), persentase daya (percentage),
             ambang peringatan (low_batt_v), serta status peringatan (low_batt_alert).
      - PUT: Mengubah ambang batas peringatan baterai lemah (low_batt_v).
    """

    MIN_V = 3.00
    MAX_V = 4.20

    def __init__(self) -> None:
        super().__init__()
        self.voltage_v: float = 3.76
        self.low_batt_v: float = 3.30
        self.updated_at: float = time.time()

    def get_link_description(self) -> dict[str, str]:
        return {
            "title": "Battery Monitor",
            "rt": "unib.sensor.battery",
            "if": "core.s",
            "ct": "50",
        }

    def _calc_percentage(self, voltage: float) -> float:
        pct = (voltage - self.MIN_V) / (self.MAX_V - self.MIN_V) * 100.0
        return round(max(0.0, min(100.0, pct)), 1)

    def _build_status(self) -> dict[str, object]:
        current_v = round(self.voltage_v + random.uniform(-0.01, 0.01), 2)
        pct = self._calc_percentage(current_v)
        return {
            "node": "das-bengkulu-01",
            "voltage_v": current_v,
            "percentage": pct,
            "low_batt_v": self.low_batt_v,
            "low_batt_alert": current_v <= self.low_batt_v,
            "ts": round(time.time(), 2),
        }

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        payload = json.dumps(self._build_status(), separators=(",", ":")).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CONTENT, payload=payload, content_format=50)

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        raw = request.payload.decode("utf-8", errors="replace").strip()
        try:
            if raw.startswith("{"):
                body = json.loads(raw)
                if "low_batt_v" not in body:
                    raise ValueError("Field 'low_batt_v' wajib disertakan")
                new_threshold = float(body["low_batt_v"])
            else:
                new_threshold = float(raw)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            err = json.dumps({"ok": False, "error": f"Invalid payload: {exc}"}).encode("utf-8")
            return aiocoap.Message(code=aiocoap.BAD_REQUEST, payload=err, content_format=50)

        if not (2.50 <= new_threshold <= 4.20):
            err = json.dumps(
                {"ok": False, "error": "low_batt_v harus berada pada rentang 2.50 - 4.20 V"}
            ).encode("utf-8")
            return aiocoap.Message(code=aiocoap.BAD_REQUEST, payload=err, content_format=50)

        self.low_batt_v = round(new_threshold, 2)
        self.updated_at = time.time()
        LOGGER.info("Ambang baterai lemah (low_batt_v) diperbarui menjadi %.2f V", self.low_batt_v)

        status = self._build_status()
        status["ok"] = True
        payload = json.dumps(status, separators=(",", ":")).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CHANGED, payload=payload, content_format=50)
```

#### b. Bukti Verifikasi Kemunculan pada `/.well-known/core` serta Pengujian `GET` & `PUT`

Hasil eksekusi perintah `python3 coap_client_demo.py --host 127.0.0.1 --mode battery --payload 3.85` (terekam pada `lab_minggu_07_coap_benchmark/logs/exp1_coap_and_c6_battery.log`):

```text
=== VERIFIKASI SOAL C6: RESOURCE BARU /sensor/battery ===
[DISCOVER] GET coap://127.0.0.1:5683/.well-known/core
[DISCOVER] Code=2.05 Content | RTT=1.67 ms
[DISCOVER] Raw CoRE Link Format (RFC 6690):
</.well-known/core>;ct="40",</sensor/water>;title="Water Sensor";rt="unib.sensor.water";obs="";ct="50",</actuator/siren>;title="Flood Siren Actuator";rt="unib.actuator.siren";if="core.a";ct="50",</sensor/battery>;title="Battery Monitor";rt="unib.sensor.battery";if="core.s";ct="50",<https://christian.amsuess.com/tools/aiocoap/#version-0.4.17>;rel="impl-info"

1) Uji GET /sensor/battery (Kondisi Awal):
[GET CON (Confirmable)] URI=coap://127.0.0.1:5683/sensor/battery | Code=2.05 Content | RTT=0.89 ms | Payload={"node":"das-bengkulu-01","voltage_v":3.76,"percentage":63.3,"low_batt_v":3.3,"low_batt_alert":false,"ts":1796287039.82}
[GET NON (Non-Confirmable)] URI=coap://127.0.0.1:5683/sensor/battery | Code=2.05 Content | RTT=0.57 ms | Payload={"node":"das-bengkulu-01","voltage_v":3.76,"percentage":63.3,"low_batt_v":3.3,"low_batt_alert":false,"ts":1796287039.82}

2) Uji PUT /sensor/battery (Ubah low_batt_v -> 3.85):
[PUT] URI=coap://127.0.0.1:5683/sensor/battery | Sent='{"low_batt_v":3.85}' | Code=2.04 Changed | RTT=0.85 ms | Response={"node":"das-bengkulu-01","voltage_v":3.76,"percentage":63.3,"low_batt_v":3.85,"low_batt_alert":true,"ts":1796287039.82,"ok":true}

3) Uji GET /sensor/battery (Setelah Perubahan Ambang):
[GET CON (Confirmable)] URI=coap://127.0.0.1:5683/sensor/battery | Code=2.05 Content | RTT=0.61 ms | Payload={"node":"das-bengkulu-01","voltage_v":3.76,"percentage":63.3,"low_batt_v":3.85,"low_batt_alert":true,"ts":1796287039.82}
[GET NON (Non-Confirmable)] URI=coap://127.0.0.1:5683/sensor/battery | Code=2.05 Content | RTT=0.67 ms | Payload={"node":"das-bengkulu-01","voltage_v":3.76,"percentage":63.3,"low_batt_v":3.85,"low_batt_alert":true,"ts":1796287039.83}
```

Pengujian membuktikan bahwa:
1. Resource `</sensor/battery>;title="Battery Monitor";rt="unib.sensor.battery";if="core.s";ct="50"` tampil valid pada `/.well-known/core`.
2. Permintaan `GET` awal mengembalikan `voltage_v = 3.76 V` (`percentage = 63.3%`), ambang awal `low_batt_v = 3.3 V`, dan `low_batt_alert = false` (`2.05 Content`).
3. Permintaan `PUT` dengan payload `{"low_batt_v":3.85}` berhasil memperbarui ambang batas (`2.04 Changed`) dan segera mengaktifkan indikator peringatan `low_batt_alert = true` karena tegangan aktual `3.76 V <= 3.85 V`, yang tetap konsisten saat diverifikasi kembali dengan `GET` berikutnya.
