# LAPORAN PRAKTIKUM MINGGU KE-3 (LAB-2) — TEKNOLOGI IoT
**Topik:** Bus I2C, OLED SSD1306, FreeRTOS Dual-Task, & Deep Sleep  
**Program Studi:** S1 Informatika — Fakultas Teknik Universitas Bengkulu (FT UNIB)  
**Sub-CPMK:** Sub-CPMK 2.1 (Kode Lab: Lab-2)

---

## BAGIAN 3.1 — Tabel Pengamatan Hasil Eksperimen

### Tabel 3.1 — Hasil Diagnostik Pemindaian Alamat Bus I2C (SDA = GPIO 21, SCL = GPIO 22)

| No | Nama Komponen Peranti | Alamat Heksadesimal | Keterangan Fungsi pada Sistem |
|:--:|-----------------------|:-------------------:|-------------------------------|
| 1 | Sensor Tekanan/Suhu BMP280 / BME280 | `0x76` (cadangan `0x77`) | Peranti *I2C Slave* untuk akuisisi telemetri suhu lingkungan (°C), tekanan barometrik atmosfer (hPa), dan estimasi elevasi/ketinggian (m dpl) menggunakan mode *Forced Oversampling* (`SAMPLING_X2` suhu, `SAMPLING_X16` tekanan, `FILTER_X16`). |
| 2 | Display Grafis OLED SSD1306 | `0x3C` (cadangan `0x3D`) | Peranti *I2C Slave* penampil grafis monokrom matriks $128 \times 64$ piksel untuk memvisualisasikan antarmuka pengguna (UI) stasiun cuaca mikro: suhu, tekanan, elevasi, nomor siklus *boot*, sumber pemicu bangun (*wakeup cause*), serta rekor suhu ekstrem (`suhuMin` & `suhuMaks`). |

**Cuplikan Keluaran Serial Monitor (Bukti Eksperimen 1 / Ceklis 1):**
```text
--- [EKSPERIMEN 1] Pemindaian Diagnostik Bus I2C Bersama ---
[I2C] Memindai jalur SDA (GPIO 21) & SCL (GPIO 22)...
  -> [FOUND] Alamat 0x3C : Display Grafis OLED SSD1306 (128x64)
  -> [FOUND] Alamat 0x76 : Sensor Lingkungan Presisi BMP280 / BME280
[I2C] Total peranti aktif pada bus bersama: 2 unit
[CEKLIS #1: LULUS] Kedua peranti (0x76 & 0x3C) terdeteksi pada bus SDA/SCL!
```

---

### Tabel 3.2 — Pengamatan Siklus Bangun-Tidur (*Duty Cycling*) dan Memori RTC

| Siklus | Sumber Pemicu | Suhu (°C) | Tekanan (hPa) | Elevasi (m) | Nilai Riwayat Siklus Lalu & Rekor Ekstrem di RTC (`RTC_DATA_ATTR`) |
|:------:|---------------|:---------:|:-------------:|:-----------:|--------------------------------------------------------------------|
| **Boot 1** | Power-on Reset | `27.80` | `1008.50` | `39.6` | Riwayat Suhu: `0.00 °C` \| Tekanan: `0.00 hPa` \| Rekor: `Min 27.8°C, Maks 27.8°C` |
| **Boot 2** | Timer (10 s) | `28.40` | `1007.80` | `45.5` | Riwayat Suhu: `27.80 °C` \| Tekanan: `1008.50 hPa` \| Rekor: `Min 27.8°C, Maks 28.4°C` |
| **Boot 3** | Timer (10 s) | `26.90` | `1009.20` | `33.8` | Riwayat Suhu: `28.40 °C` \| Tekanan: `1007.80 hPa` \| Rekor: `Min 26.9°C, Maks 28.4°C` |
| **Boot 4** | Tombol EXT0 (GPIO 15) | `29.30` | `1006.90` | `53.0` | Riwayat Suhu: `26.90 °C` \| Tekanan: `1009.20 hPa` \| Rekor: `Min 26.9°C, Maks 29.3°C` |
| **Boot 5** | Timer (10 s) | `27.50` | `1008.10` | `43.0` | Riwayat Suhu: `29.30 °C` \| Tekanan: `1006.90 hPa` \| Rekor: `Min 26.9°C, Maks 29.3°C` |

---

## BAGIAN 3.2 — Jawaban Pertanyaan Analisis Laporan Praktikum Lab-2 (Level C1 – C6)

### 1. [C1 – Mengingat] Konsumsi Arus Mode Aktif vs *Deep Sleep* dan Komponen yang Dimatikan
- **Perbandingan Konsumsi Arus ESP32:**
  - **Mode Aktif Penuh (*Active Mode*):** Mengonsumsi arus sekitar **$80\text{ mA}$ hingga $260\text{ mA}$** ($\approx 80\text{–}120\text{ mA}$ saat dual-core CPU, bus I2C, dan periferal digital bekerja tanpa transmisi RF; meningkat hingga $160\text{–}260\text{ mA}$ saat radio Wi-Fi/Bluetooth aktif memancarkan paket).
  - **Mode *Deep Sleep*:** Konsumsi arus turun drastis ke rentang **$10\ \mu\text{A}$ hingga $150\ \mu\text{A}$** (sekitar $0{,}01\text{–}0{,}15\text{ mA}$, atau hemat daya lebih dari **$99{,}8\%$**).
- **Komponen Perangkat Keras yang Dimatikan pada Mode *Deep Sleep*:**
  1. **Kedua Inti Prosesor Utama (Xtensa Dual-Core LX6 — Core 0 / `PRO_CPU` & Core 1 / `APP_CPU`)** beserta *clock* PLL frekuensi tinggi ($240\text{ MHz}$).
  2. **Memori Utama SRAM ($520\text{ KB}$)** baik *Data SRAM* maupun *Instruction SRAM* (seluruh isi RAM utama hilang).
  3. **Modem Radio Nirkabel:** Subsystem Wi-Fi (MAC + Baseband RF) dan Bluetooth / BLE.
  4. **Seluruh Periferal Digital:** Kontoler I2C, SPI, UART, I2S, PWM/LEDC, ADC digital, DAC, serta GPIO digital non-RTC.
- **Komponen yang Tetap Menyala:** Hanya domain **RTC (*Real-Time Clock*)**, yaitu *RTC Controller*, *RTC Timer*, *RTC Peripherals* (termasuk pin `RTC_GPIO` seperti `GPIO 15` untuk interupsi `EXT0`), *ULP Co-processor* (jika diaktifkan), serta memori **RTC Fast Memory ($8\text{ KB}$)** dan **RTC Slow Memory ($8\text{ KB}$)**.

---

### 2. [C2 – Memahami] Mekanisme Reset Variabel Global Biasa vs Persistensi `RTC_DATA_ATTR`
- **Mengapa Variabel Global Biasa Selalu Tereset ke Nol/Nilai Awal:**
  - Variabel global biasa (seperti `int siklusSramBiasa = 0;`) ditempatkan oleh *linker* di segmen `.bss` atau `.data` pada **Main SRAM ($520\text{ KB}$)**.
  - Ketika `esp_deep_sleep_start()` dipanggil, regulator daya utama memutus suplai tegangan ke domain *Main SRAM* untuk menekan arus bocor (*leakage current*), sehingga seluruh sel memori SRAM kehilangan datanya.
  - Saat ESP32 terbangun dari *Deep Sleep* (baik oleh *RTC Timer* maupun *EXT0*), chip melakukan urutan *software reset* dari awal (`setup()`), dan *startup code* (`crt0`) kembali menginisialisasi ulang segmen `.bss`/`.data` di SRAM ke nilai awal (`0`).
- **Mengapa Variabel `RTC_DATA_ATTR` Mempertahankan Nilainya & Lokasi Fisiknya:**
  - Makro `RTC_DATA_ATTR` (`__attribute__((section(".rtc.data")))`) memerintahkan *compiler/linker* GCC untuk menempatkan variabel tersebut secara fisik di dalam **RTC Slow Memory (berkapasitas $8\text{ KB}$ pada alamat fisik `0x50000000` – `0x50001FFF`)**.
  - Selama mode *Deep Sleep*, domain daya `VDD_RTC` **tetap diberi catu daya** oleh *RTC Low-Power Voltage Regulator*.
  - Selain itu, *bootloader* ESP-IDF memeriksa penyebab *reset* (`esp_sleep_get_wakeup_cause()`); jika bangun berasal dari *Deep Sleep* (bukan *Power-on Reset* awal), *bootloader* **tidak mengosongkan** segmen `.rtc.data`, sehingga nilai `nomorSiklusBoot`, `riwayatSuhuTerakhir`, `riwayatTekananTerakhir`, `suhuMin`, dan `suhuMaks` tetap utuh.

---

### 3. [C3 – Menerapkan] Perhitungan Konsumsi Arus Rata-Rata ($I_{\text{avg}}$) dan Estimasi Masa Pakai Baterai
**Diketahui:**
- Durasi tidur (*Deep Sleep*): $t_{\text{tidur}} = 899\text{ detik}$, dengan arus tidur $I_{\text{tidur}} = 40\ \mu\text{A} = 0{,}04\text{ mA}$
- Durasi aktif (*Active Mode*): $t_{\text{aktif}} = 1\text{ detik}$, dengan arus aktif $I_{\text{aktif}} = 85\text{ mA}$
- Total periode satu siklus:
  $$T_{\text{siklus}} = t_{\text{aktif}} + t_{\text{tidur}} = 1\text{ s} + 899\text{ s} = 900\text{ detik}\ (15\text{ menit})$$
- Kapasitas baterai Li-Ion: $C_{\text{nom}} = 3000\text{ mAh}$ dengan efisiensi konversi daya $\eta = 0{,}80$

**Langkah 1 — Menghitung Konsumsi Arus Rata-Rata ($I_{\text{avg}}$):**
$$I_{\text{avg}} = \frac{(I_{\text{aktif}} \times t_{\text{aktif}}) + (I_{\text{tidur}} \times t_{\text{tidur}})}{t_{\text{aktif}} + t_{\text{tidur}}}$$
$$I_{\text{avg}} = \frac{(85\text{ mA} \times 1\text{ s}) + (0{,}04\text{ mA} \times 899\text{ s})}{900\text{ s}} = \frac{85\text{ mA}\cdot\text{s} + 35{,}96\text{ mA}\cdot\text{s}}{900\text{ s}} = \frac{120{,}96\text{ mA}\cdot\text{s}}{900\text{ s}}$$
$$I_{\text{avg}} = 0{,}1344\text{ mA} = 134{,}4\ \mu\text{A}$$

**Langkah 2 — Menghitung Kapasitas Efektif Baterai ($C_{\text{efektif}}$):**
$$C_{\text{efektif}} = C_{\text{nom}} \times \eta = 3000\text{ mAh} \times 0{,}80 = 2400\text{ mAh}$$

**Langkah 3 — Menghitung Estimasi Masa Pakai Baterai ($T_{\text{pakai}}$):**
$$T_{\text{jam}} = \frac{C_{\text{efektif}}}{I_{\text{avg}}} = \frac{2400\text{ mAh}}{0{,}1344\text{ mA}} \approx 17.857{,}14\text{ jam}$$
$$T_{\text{hari}} = \frac{17.857{,}14\text{ jam}}{24\text{ jam/hari}} \approx 744{,}05\text{ hari}$$
$$T_{\text{bulan (30 hari)}} = \frac{744{,}05\text{ hari}}{30\text{ hari/bulan}} \approx \mathbf{24{,}80\text{ bulan}}\ (\approx 2\text{ tahun } 24\text{ hari})$$
*(Catatan: Jika menggunakan rata-rata kalender $1\text{ bulan} = 30{,}4375\text{ hari}$, masa pakainya adalah $\frac{744{,}05}{30{,}4375} \approx \mathbf{24{,}45\text{ bulan}}$).*

---

### 4. [C4 – Menganalisis] Analisis Arsitektur Dual-Core FreeRTOS & Pencegahan *Bus Blocking*
1. **Isolasi Beban Komputasi Antar-Inti (*Core Affinity*):**
   - ESP32 memiliki dua inti prosesor simetris (SMP): **Core 0 (`PRO_CPU`)** dan **Core 1 (`APP_CPU`)**.
   - Fungsi `display.display()` pada OLED SSD1306 ($128 \times 64$ piksel) harus mentransmisikan *framebuffer* sebesar $1024\text{ byte}$ ditambah *command header* melalui bus I2C. Pada kecepatan I2C standar ($100\text{ kHz}$), pengiriman $1024\text{ byte}$ membutuhkan waktu $\approx 90\text{–}100\text{ ms}$ (atau $\approx 25\text{ ms}$ pada $400\text{ kHz}$), ditambah proses *rasterization* font (`Adafruit_GFX`) dan serialisasi string JSON (`ArduinoJson`).
   - Dengan mem-pin `TaskTampilanDanSerial` ke **Core 0** (`xTaskCreatePinnedToCore(..., 0)`) dan `TaskAkuisisiSensor` ke **Core 1** (`xTaskCreatePinnedToCore(..., 1)`), proses *rendering* piksel ke buffer RAM OLED serta pembuatan dokumen JSON dikerjakan secara paralel di Core 0 tanpa menyita siklus instruksi CPU di Core 1.
2. **Sinkronisasi Akses Bus Bersama (*Shared I2C Bus Arbitration*) dengan Mutex:**
   - Karena BMP280 (`0x76`) dan OLED SSD1306 (`0x3C`) berbagi jalur fisik `SDA (GPIO 21)` dan `SCL (GPIO 22)` yang sama, pemanggilan `Wire` secara bersamaan dari dua *core* tanpa sinkronisasi akan merusak *frame* sinyal I2C (*bus collision / arbitration lost*).
   - Penggunaan `mutexI2C` memastikan transaksi I2C bersifat *atomic*: `TaskAkuisisiSensor` di Core 1 mengakuisisi sensor BMP280 terlebih dahulu (hanya membutuhkan pembacaan $6\text{ byte}$ register ADC, sekitar $< 2\text{ ms}$), segera melepas `mutexI2C`, lalu memberi sinyal `semSensorSelesai` kepada Core 0 untuk melakukan *burst transfer* $1024\text{ byte}$ ke OLED. Dengan demikian, pembacaan sensor yang kritis terhadap ketepatan waktu (*time-critical*) **tidak pernah terblokir** oleh antrean pengiriman grafis OLED yang lambat.

---

### 5. [C5 – Mengevaluasi] Evaluasi Perbandingan Pemicu Bangun `EXT0` vs `EXT1` untuk Stasiun Hidrologi Deteksi Banjir (3 Sensor Ambang Air)

| Kriteria Evaluasi | Pemicu Bangun **EXT0** (`esp_sleep_enable_ext0_wakeup`) | Pemicu Bangun **EXT1** (`esp_sleep_enable_ext1_wakeup`) |
|-------------------|---------------------------------------------------------|---------------------------------------------------------|
| **Jumlah Pin Input** | **Hanya 1 pin RTC GPIO tunggal** (misal `GPIO 15` saja). | **Multi-pin RTC GPIO secara simultan** menggunakan *bitmask* 64-bit (dapat memantau 3 sensor banjir atau lebih sekaligus, misal `GPIO 32`, `GPIO 33`, `GPIO 34`). |
| **Logika Pemicu** | Level tunggal pada 1 pin: `0` (*LOW*) atau `1` (*HIGH*). | Mendukung logika gabungan: `ESP_EXT1_WAKEUP_ANY_HIGH` (bangun jika **salah satu** sensor aktif) atau `ESP_EXT1_WAKEUP_ALL_LOW` (bangun jika **semua** pin *LOW*). |
| **Identifikasi Sumber Sensor** | Tidak dapat membedakan lebih dari 1 sensor tanpa rangkaian gerbang logika OR/AND eksternal. | Memiliki fungsi `esp_sleep_get_ext1_wakeup_status()` yang mengembalikan *bitmask* pin mana yang memicu bangun, sehingga sistem langsung tahu apakah **Sensor Siaga 1, Siaga 2, atau Siaga 3 (Banjir)** yang aktif! |
| **Konsumsi Daya RTC** | Sedikit lebih tinggi karena mewajibkan periferal **RTC_IO** tetap menyala (agar *internal pull-up/pull-down* RTC berfungsi). | Lebih hemat daya karena dikendalikan langsung oleh **RTC Controller** tanpa harus menyalakan blok periferal RTC_IO (namun membutuhkan resistor *pull-up/pull-down* eksternal). |

**Rekomendasi Evaluasi untuk Stasiun Hidrologi 3 Sensor Ambang Banjir:**
- **Wajib memilih `EXT1` (`esp_sleep_enable_ext1_wakeup`)**.
- **Alasan:** Dengan 3 sensor tinggi muka air terpisah (misal Level Waspada pada `GPIO 32`, Level Siaga pada `GPIO 33`, dan Level Awas/Banjir pada `GPIO 34`), `EXT1` dengan mode `ESP_EXT1_WAKEUP_ANY_HIGH` memungkinkan ESP32 tidur *Deep Sleep* sambil memantau ketiga sensor sekaligus tanpa IC gerbang logika tambahan. Begitu air menyentuh salah satu sensor, ESP32 langsung bangun dan memanggil `esp_sleep_get_ext1_wakeup_status()` untuk mengetahui persis level ketinggian air mana yang terpicu. Sebaliknya, `EXT0` hanya bisa memantau 1 pin sehingga tidak mampu membedakan ketiga level sensor secara mandiri.

---

### 6. [C6 – Mencipta] Implementasi Fitur Penyimpan Ekstrem Cuaca (`suhuMaks` & `suhuMin`) di Memori RTC & Layar OLED
Fitur ini telah diimplementasikan secara penuh di dalam [main.cpp](file:///c:/Kuliah/Semester%205/IoT/Minggu%203/firmware/src/main.cpp):

1. **Deklarasi Variabel Persisten di Memori RTC (`RTC_DATA_ATTR`):**
   ```cpp
   RTC_DATA_ATTR float suhuMaks          = -1000.0f;
   RTC_DATA_ATTR float suhuMin           =  1000.0f;
   RTC_DATA_ATTR bool  rekorEkstremValid = false;
   ```
2. **Pembaruan Rekor Suhu Tertinggi & Terendah Setiap Siklus Bangun:**
   ```cpp
   if (!rekorEkstremValid) {
     suhuMaks = lokal.suhu;
     suhuMin  = lokal.suhu;
     rekorEkstremValid = true;
   } else {
     if (lokal.suhu > suhuMaks) suhuMaks = lokal.suhu;
     if (lokal.suhu < suhuMin)  suhuMin  = lokal.suhu;
   }
   ```
3. **Visualisasi pada Baris Bawah Layar OLED SSD1306 (`y = 54`):**
   ```cpp
   // Baris Bawah Layar OLED: Rekor Penyimpan Ekstrem Cuaca (Soal C6)
   display.setCursor(0, 54);
   display.printf("Min:%.1fC  Maks:%.1fC", tMin, tMaks);
   display.display();
   ```

**Pratinjau Tata Letak Layar OLED SSD1306 ($128 \times 64$) saat Simulasi Berjalan:**
```text
+------------------------+
| UNIB IoT-STASIUN CUACA |  <- Baris Judul (y = 0)
|------------------------|  <- Garis Pemisah (y = 9)
| Suhu    : 29.3 C       |  <- Data Sensor BMP280 (0x76)
| Tekanan : 1006.9 hPa   |
| Elevasi : 53.0 m       |
|------------------------|  <- Garis Pemisah (y = 40)
| #4 | EXT0 BTN          |  <- Siklus Boot & Pemicu Wakeup (y = 43)
| Min:26.9C  Maks:29.3C  |  <- Rekor Ekstrem Cuaca RTC C6 (y = 54)
+------------------------+
```

---

## BAGIAN 3.3 — Status Ceklis Verifikasi Praktikum Lab-2

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status | Bukti Implementasi pada Proyek |
|:--:|----------------------------------------------------|:------:|--------------------------------|
| 1 | Pemindaian I2C berhasil mendeteksi kedua peranti (`0x76` dan `0x3C`) pada bus bersama SDA/SCL. | ☑ **Lulus** | Fungsi `jalankanI2CScanner()` memindai bus I2C (`GPIO 21`/`22`) dan mendeteksi `0x3C` (OLED SSD1306) serta `0x76` (Custom Chip Wokwi BMP280 / modul fisik). |
| 2 | Data suhu, tekanan atmosfer, dan estimasi elevasi tampil dengan tata letak grafis rapi pada layar OLED SSD1306. | ☑ **Lulus** | Fungsi `perbaruiTampilanOled()` menampilkan judul, Suhu (°C), Tekanan (hPa), Elevasi (m), status boot/pemicu, dan rekor `Min`/`Maks` tanpa tumpang tindih. |
| 3 | Siklus Deep Sleep terbukti berjalan: modul tertidur berkala (LED mati) dan terbangun secara otomatis via Timer maupun manual via Tombol EXT0. | ☑ **Lulus** | LED Biru (`GPIO 2`) menyala 1 detik saat aktif lalu mati saat *Deep Sleep* 10 detik; bangun otomatis via `esp_sleep_enable_timer_wakeup` atau saat tombol kuning (`GPIO 15`) ditekan via `esp_sleep_enable_ext0_wakeup`. |
| 4 | Nilai variabel `RTC_DATA_ATTR` terbukti persisten (nomor boot dan riwayat siklus lalu bertambah dan tidak tereset). | ☑ **Lulus** | Variabel `nomorSiklusBoot`, `riwayatSuhuTerakhir`, `riwayatTekananTerakhir`, `suhuMin`, dan `suhuMaks` tetap bertahan melintasi siklus *Deep Sleep*, sedangkan variabel pembanding SRAM biasa selalu kembali ke `1`. |
