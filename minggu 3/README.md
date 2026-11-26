# Praktikum Minggu 3 (Lab-2) — Bus I2C, OLED SSD1306, FreeRTOS & Deep Sleep

Proyek ini telah disiapkan secara lengkap dan terkompilasi penuh untuk **Wokwi Simulator di VS Code** maupun perangkat keras fisik **DOIT ESP32 DevKit V1**, mencakup seluruh **4 poin Ceklis Verifikasi Praktikum Lab-2 (Bagian 3.3)** serta **Tabel Pengamatan 3.1, 3.2, dan Jawaban Analisis C1–C6 (termasuk modifikasi kode C6)**.

---

## Struktur Proyek
Anda dapat membuka **langsung folder `Minggu 3` ini** maupun subfolder **`firmware/`** di VS Code:
```text
Minggu 3/
├── platformio.ini             # Konfigurasi PlatformIO di root (mengarah ke firmware/src)
├── diagram.json               # Rangkaian Wokwi Simulator di root
├── wokwi.toml                 # Konfigurasi Wokwi + Custom Chip BMP280 (0x76)
├── chips/
│   ├── bmp280.chip.wasm       # Biner WebAssembly Custom Chip Bosch BMP280 (I2C 0x76)
│   └── bmp280.chip.json       # Pinout & slider interaktif Suhu/Tekanan Wokwi
├── firmware/
│   ├── platformio.ini         # Konfigurasi PlatformIO sesuai Listing 1 modul
│   ├── diagram.json           # Rangkaian Wokwi Simulator
│   ├── wokwi.toml             # Konfigurasi Wokwi untuk subfolder firmware/
│   ├── chips/                 # Salinan Custom Chip BMP280 untuk subfolder firmware/
│   └── src/
│       └── main.cpp           # Kode sumber utama terpadu (Ceklis 1-4 + Fitur Soal C6)
└── LAPORAN_PRAKTIKUM_LAB2.md  # Tabel 3.1, Tabel 3.2, Jawaban Analisis C1-C6 & Ceklis 3.3
```

---

## Cara Menjalankan di VS Code (Wokwi Simulator)
1. Pastikan ekstensi **PlatformIO IDE** dan **Wokwi Simulator** sudah terpasang di VS Code.
2. **Biner firmware sudah dikompilasi** (`firmware/.pio/build/esp32doit-devkit-v1/firmware.bin`). Jika ingin melakukan *build* ulang, tekan `Ctrl+Alt+B` atau klik ikon **✓ (PlatformIO: Build)** di bilah bawah VS Code.
3. Buka berkas [diagram.json](file:///c:/Kuliah/Semester%205/IoT/Minggu%203/diagram.json) di VS Code, lalu klik tombol **Start Simulation (▶)** (atau tekan `F1` → **Wokwi: Start Simulator**).
   *(Jika pertama kali menggunakan Wokwi di VS Code, tekan `F1` → **Wokwi: Request a New License** terlebih dahulu).*
4. **Mengubah Suhu/Tekanan & Menguji Tombol EXT0 saat Simulasi:**
   - **Klik komponen BMP280 (`bmp1`)** di kanvas Wokwi untuk menggeser slider **Temperature (°C)** dan **Pressure (hPa)**. Bahkan jika slider tidak digeser, custom chip BMP280 otomatis memberikan variasi cuaca mikro antar-siklus *boot* agar perubahan riwayat `RTC_DATA_ATTR` serta rekor `suhuMin`/`suhuMaks` langsung terlihat.
   - Saat **LED Biru (GPIO 2) mati** (fase *Deep Sleep* 10 detik), klik **tombol kuning `EXT0 WAKE (GPIO 15)`** untuk membangunkan ESP32 secara paksa melalui interupsi `EXT0`.

---

## Pemetaan Pemenuhan Ceklis Verifikasi 3.3 & Soal C6

| Poin | Kriteria Verifikasi Asisten | Implementasi & Bukti pada Proyek |
|:----:|-----------------------------|----------------------------------|
| **Ceklis 1** | Pemindaian I2C berhasil mendeteksi kedua peranti (`0x76` dan `0x3C`) pada bus bersama SDA/SCL. | Fungsi `jalankanI2CScanner()` memindai bus I2C (`GPIO 21` SDA, `GPIO 22` SCL) setiap bangun dan mencetak deteksi **`0x3C` (OLED SSD1306)** serta **`0x76` (BMP280)** beserta baris `[CEKLIS #1: LULUS]`. *(Catatan: Karena Wokwi bawaan tidak memiliki part native `wokwi-bmp280`, proyek ini dilengkapi Custom Chip WebAssembly `chip-bmp280` di alamat I2C `0x76` ber-Chip ID `0x58` yang kompatibel 100% dengan pustaka `Adafruit_BMP280`).* |
| **Ceklis 2** | Data suhu, tekanan atmosfer, dan estimasi elevasi tampil dengan tata letak grafis rapi pada layar OLED SSD1306. | Layar OLED ($128 \times 64$) menampilkan judul `UNIB IoT-STASIUN CUACA`, nilai `Suhu (C)`, `Tekanan (hPa)`, `Elevasi (m)`, baris siklus `#N \| PEMICU`, serta baris rekor `Min` & `Maks` di bagian bawah. |
| **Ceklis 3** | Siklus Deep Sleep terbukti berjalan: modul tertidur berkala (LED mati) dan terbangun otomatis via Timer maupun manual via Tombol EXT0. | LED Biru (`GPIO 2`) menyala selama fase aktif ($1\text{ detik}$) lalu mati total saat *Deep Sleep* ($10\text{ detik}$). Modul bangun otomatis lewat *RTC Timer* (`TIMER`) atau seketika saat tombol kuning `GPIO 15` ditekan (`EXT0 BTN`). |
| **Ceklis 4** | Nilai variabel `RTC_DATA_ATTR` terbukti persisten (nomor boot dan riwayat siklus lalu bertambah dan tidak tereset). | Variabel `nomorSiklusBoot`, `riwayatSuhuTerakhir`, `riwayatTekananTerakhir`, `suhuMin`, dan `suhuMaks` tetap terjaga di *RTC Slow Memory*, dibandingkan langsung dengan `siklusSramBiasa` di SRAM yang selalu tereset ke `1`. |
| **Soal C6** | Fitur **Penyimpan Ekstrem Cuaca** (`suhuMaks` & `suhuMin`) di memori RTC dan tampil di baris bawah layar OLED. | Variabel `RTC_DATA_ATTR float suhuMaks` & `suhuMin` diperbarui setiap siklus bangun dan ditampilkan pada koordinat `y = 54` OLED (`Min:xx.xC  Maks:yy.yC`) serta disertakan pada keluaran JSON. |
