# Laporan Praktikum Lab-4 — Minggu Ke-6
**Mata Kuliah:** Teknologi Internet of Things (IoT)  
**Topik:** Broker Mosquitto 2.0, MQTT Pub/Sub, QoS 0/1/2, Retained Message, Persistent Session & LWT  
**Program Studi:** S1 Informatika, Fakultas Teknik — Universitas Bengkulu  

---

## Identitas Kelompok
- **Kelompok / Tim:** Kelompok 15 (`kelompok-15`)
- **Anggota:**
  1. Judika Ebenezer Sianturi — G1A024031
  2. Ragil Kurniawan — G1A024063
  3. Gusti Revalion Putrada — G1A024081

---

## 3.1 Tabel Pengamatan Eksperimen Laboratorium

### Tabel 3.1 — Observasi Paket Kontrol QoS 0/1/2 & Pengukuran Waktu Eksekusi LWT

| Skenario Pengujian | Hasil Terukur | Urutan Paket Kontrol / Bukti Log Mosquitto |
|---|---|---|
| **Publikasi QoS 0** | `......` paket/pesan | `[Contoh: PUBLISH (tanpa balasan ACK)]` |
| **Publikasi QoS 1** | `......` paket/pesan | `[Contoh: PUBLISH -> PUBACK]` |
| **Publikasi QoS 2** | `......` paket/pesan | `[Contoh: PUBLISH -> PUBREC -> PUBREL -> PUBCOMP]` |
| **Crash LWT (Keep-Alive=10s)** | `Δt = ...... detik` | `t_crash = ...... | t_LWT = ......` |

---

### Tabel 3.2 — Observasi Retained Message & Persistent Session (`clean_session=False`)

| Pengujian Mekanisme | Hasil / Flag | Penjelasan Perilaku Broker Mosquitto |
|---|---|---|
| **Subscriber baru gabung setelah LWT** | Flag RETAINED: `......` | `[Jelaskan mengapa klien baru langsung menerima pesan LWT offline]` |
| **Persistent Session (kirim 4 pesan QoS 1)** | SessionPresent: `......` | `[Catat jumlah pesan tertunda yang diterima saat reconnect & alasan teknisnya]` |
| **Persistent Session (kirim 4 pesan QoS 0)** | Pesan diterima: `......` | `[Catat jumlah pesan QoS 0 yang diterima setelah offline & alasan teknisnya]` |

---

## 3.2 Pertanyaan Analisis Laporan Praktikum Lab-4 (Level C1 – C6)

### 1. [C1 – Mengingat]
> Sebutkan keempat paket kontrol pada jabat tangan QoS 2 secara berurutan, serta tuliskan cara menghapus sebuah *Retained Message* yang tersimpan permanen di broker Mosquitto!

**Jawaban:**
1. Keempat paket kontrol pada jabat tangan QoS 2 secara berurutan adalah:
   - `PUBLISH` (dari pengirim ke penerima)
   - `PUBREC` (*Publish Received*, dari penerima ke pengirim)
   - `PUBREL` (*Publish Release*, dari pengirim ke penerima)
   - `PUBCOMP` (*Publish Complete*, dari penerima ke pengirim)
2. Cara menghapus *Retained Message* yang tersimpan permanen di broker Mosquitto adalah dengan memublikasikan pesan ke topik yang sama dengan **payload kosong (`""`, 0 byte)** dan flag **`retain=true`** (misalnya via `mosquitto_pub -t "<topik>" -n -r` atau melalui MQTT Explorer dengan mengirim payload kosong bertanda *Retain*).

---

### 2. [C2 – Memahami]
> Bandingkan log broker Mosquitto ketika simulator dimatikan secara sopan (`Ctrl+C`) dibandingkan mode `--crash-after 15`. Mengapa pada penutupan normal LWT tidak pernah diterbitkan oleh broker?

**Jawaban:**
- `[Lampirkan kutipan log Mosquitto saat Ctrl+C vs --crash-after 15 dari hasil praktikum]`
- Pada penutupan normal (`Ctrl+C`), klien mengirimkan paket kontrol **`DISCONNECT`** secara eksplisit ke broker sebelum menutup koneksi TCP. Sesuai spesifikasi protokol MQTT (OASIS), penerimaan paket `DISCONNECT` memberi tahu broker bahwa pemutusan koneksi bersifat disengaja/normal, sehingga broker **membuang pesan LWT** yang terdaftar dan tidak menerbitkannya.
- Sebaliknya, pada mode `--crash-after 15` (`os._exit(1)`), proses berhenti mendadak tanpa mengirim paket `DISCONNECT`. Broker menunggu hingga batas waktu *Keep-Alive* (`1,5 × T_KA`) terlewati tanpa menerima paket kontrol/PINGREQ, lalu menganggap koneksi terputus abnormal dan menerbitkan pesan LWT ke `.../status`.

---

### 3. [C3 – Menerapkan]
> Berdasarkan hasil Tabel 3.1, bandingkan selisih waktu terukur $\Delta t = t_{\text{LWT}} - t_{\text{crash}}$ dengan rumus standar OASIS ($1{,}5 \times \text{Keep-Alive}$), dan tentukan QoS akhir yang diterima apabila publisher mengirim QoS 2 sementara subscriber berlangganan QoS 1!

**Jawaban:**
- Dengan `Keep-Alive = 10` detik, batas teoritis standar OASIS adalah $1{,}5 \times 10 = 15$ detik.
- Selisih waktu terukur dari eksperimen: $\Delta t = t_{\text{LWT}} - t_{\text{crash}} = \text{...... detik}$ (sesuaikan dengan hasil Tabel 3.1; perbedaan kecil bergantung pada kapan paket `PINGREQ`/telemetri terakhir dikirim sebelum *crash*).
- Jika publisher mengirim pesan dengan **QoS 2** sementara subscriber berlangganan dengan **QoS 1**, maka QoS akhir yang diterima subscriber adalah **QoS 1** (aturan *downgrade* MQTT: `QoS_akhir = min(QoS_publish, QoS_subscribe)`).

---

### 4. [C4 – Menganalisis]
> Berdasarkan Tabel 3.2, analisislah mengapa pada mode *Persistent Session* pesan yang dikirim dengan `--qos 0` saat subscriber offline tidak pernah diantrekan oleh broker, sedangkan pesan `--qos 1` seluruhnya terkirim kembali saat subscriber terhubung!

**Jawaban:**
- Pada *Persistent Session* (`clean_session=False`), broker menyimpan daftar langganan (*subscriptions*) dan antrean pesan yang belum terkonfirmasi untuk `client_id` tersebut.
- Spesifikasi MQTT hanya mewajibkan pengantrean pesan offline untuk **QoS 1 dan QoS 2**, karena keduanya memiliki mekanisme jabat tangan (*acknowledgement*) dan keandalan pengiriman.
- Pesan **QoS 0** bersifat *fire-and-forget* tanpa jaminan pengiriman dan tanpa *packet identifier*, sehingga broker Mosquitto tidak menyimpannya ke antrean sesi offline (pesan langsung dibuang bila subscriber sedang tidak terhubung).

---

### 5. [C5 – Mengevaluasi]
> Evaluasilah apakah tepat menetapkan `Keep-Alive = 2` detik untuk seluruh sensor kebun kopi bertenaga baterai 18650 agar LWT mendeteksi kerusakan dalam 3 detik! Analisis kompromi antara kecepatan deteksi LWT, trafik `PINGREQ`/`PINGRESP`, dan umur baterai.

**Jawaban:**
- **Tidak tepat** untuk node sensor kebun kopi bertenaga baterai 18650.
- **Kompromi teknis:**
  1. *Kecepatan deteksi LWT:* Memang LWT menjadi sangat cepat ($\approx 3$ detik), namun untuk pemantauan agrikultur (suhu, kelembapan tanah) latensi deteksi 3 detik tidak kritis.
  2. *Trafik jaringan:* Bila tidak ada data yang dikirim tiap 2 detik, setiap node wajib mengirim `PINGREQ` dan menerima `PINGRESP` setiap 2 detik. Untuk puluhan/ratusan node di kebun, trafik *keep-alive* dan beban *handshake* TCP/WiFi akan membengkak drastis.
  3. *Umur baterai:* Radio WiFi/seluler pada ESP32 tidak bisa masuk ke mode *deep sleep* karena harus terus bangun mempertahankan koneksi TCP dan mengirim `PINGREQ` tiap 2 detik. Konsumsi arus aktif WiFi ($\sim 80\text{–}160\text{ mA}$) akan menguras baterai 18650 ($\sim 2500\text{–}3000\text{ mAh}$) dalam hitungan belasan jam, bukan berminggu-minggu. Nilai yang lebih wajar adalah *Keep-Alive* 60–300 detik atau pola *deep sleep* + *publish* periodik.

---

### 6. [C6 – Mencipta]
> Modifikasilah `esp32_wokwi/src/main.cpp` dengan menambahkan logika peringatan kering otomatis: jika `soil_moisture_pct < 30.0`, ESP32 otomatis memublikasikan pesan darurat berformat JSON ke topik baru `.../alert` (disertai bendera `retain=false`) dan menyalakan pompa secara lokal meskipun server pusat sedang tidak mengirim perintah. Lampirkan kode, bukti MQTT Explorer, serta **Dokumen Desain Topik MQTT** proyek PjBL kelompok Anda!

**Jawaban:**
- Implementasi telah ditambahkan pada [`esp32_wokwi/src/main.cpp`](../esp32_wokwi/src/main.cpp) dengan ambang batas `SOIL_DRY_THRESHOLD_PCT = 30.0f`:
  - Ketika `soil_moisture_pct < 30.0`, LED pompa irigasi (GPIO 26) langsung dinyalakan secara lokal (`AUTO_DRY_PROTECTION`).
  - ESP32 memublikasikan payload JSON darurat ke `unib/<GROUP_ID>/kebun-kopi/<NODE_ID>/alert` dengan `retain=false`.
- **Bukti Screenshot MQTT Explorer & Wokwi:**  
  `[Lampirkan tangkapan layar MQTT Explorer yang menampilkan topik .../alert dan Wokwi saat LED menyala otomatis]`

#### Dokumen Desain Topik MQTT Proyek PjBL Kelompok
*(Sesuaikan nama proyek PjBL kelompok Anda pada tabel di bawah ini)*

| No | Topik MQTT | Arah | QoS | Retain | Format Payload (JSON) | Keterangan |
|---|---|---|---|---|---|---|
| 1 | `unib/<GROUP_ID>/kebun-kopi/<NODE_ID>/telemetry` | Node → Broker | 0 / 1 | `false` | `{"node_id":"...","temperature_c":26.5,"humidity_pct":78.0,"soil_moisture_pct":45.2,"pump":"OFF"}` | Data sensor periodik |
| 2 | `unib/<GROUP_ID>/kebun-kopi/<NODE_ID>/status` | Node → Broker | 1 | `true` | `{"node_id":"...","status":"online"}` / `{"node_id":"...","status":"offline","reason":"lwt"}` | Status hidup node & LWT |
| 3 | `unib/<GROUP_ID>/kebun-kopi/<NODE_ID>/cmd/pump` | Server/UI → Node | 1 | `false` | `"ON"` atau `"OFF"` | Perintah aktuator pompa irigasi |
| 4 | `unib/<GROUP_ID>/kebun-kopi/<NODE_ID>/alert` | Node → Broker | 1 | `false` | `{"node_id":"...","alert":"SOIL_TOO_DRY","soil_moisture_pct":24.5,"pump":"ON"}` | Peringatan darurat kering otomatis (C6) |

---

## 3.3 Ceklis Verifikasi Laboratorium

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status | Paraf Asisten |
|---|---|---|---|
| 1 | Broker Mosquitto Docker aktif dan mahasiswa berhasil membuktikan pencocokan wildcard `+` dan `#` pada MQTT Explorer/CLI. | [ ] Lulus | |
| 2 | Log transaksi QoS 0/1/2 dan pembuktian *Persistent Session* terekam lengkap sesuai Tabel 3.1–3.2. | [ ] Lulus | |
| 3 | Eksperimen `--crash-after` berhasil memicu LWT `offline` berstatus `RETAINED` tepat setelah $\approx 1{,}5 \times T_{\text{KA}}$. | [ ] Lulus | |
| 4 | Kendali LED irigasi ESP32 Wokwi dari MQTT Explorer + modifikasi C6 berfungsi dan telah di-*push* ke Git kelompok. | [ ] Lulus | |
