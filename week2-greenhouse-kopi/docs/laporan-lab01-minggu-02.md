# Laporan Praktikum Lab-1 Minggu 2 — Teknologi IoT

Nama / NIM / Kelompok: ...

## Tabel 3.1 — Karakterisasi ADC1 & Pemetaan Kelembapan Tanah
| Uji | Kondisi | adc_raw | soil_mv_avg (mV) | soil_pct (%) | Status Pompa |
|---|---|---|---|---|---|
| 1 | Ujung Kering (~0%) | | | | |
| 2 | Agak Kering (~30%) | | | | |
| 3 | Lembap Ideal (~50%) | | | | |
| 4 | Basah Cukup (~70%) | | | | |
| 5 | Jenuh Air (~100%) | | | | |

## Tabel 3.2 — Ambang Tunggal vs Histeresis (30 detik)
| Skema | relay_switches | Analisis |
|---|---|---|
| Mode 0: Ambang Tunggal (45%) | | |
| Mode 1: Histeresis (35%–60%) | | |

## Jawaban C1–C6
**C1.** GPIO 34 adalah pin input-only (GPIO 34–39): tidak punya driver output dan tidak punya resistor pull-up/pull-down internal, sehingga `INPUT_PULLUP` tidak berfungsi dan tidak bisa menggerakkan relai. Pin ini cocok untuk sensor analog ADC1.

**C2.** `analogRead()` mengembalikan kode ADC mentah 0–4095 (12-bit) yang tidak mewakili tegangan secara linear. `analogReadMilliVolts()` mengonversi ke milivolt memakai data kalibrasi eFuse (Vref/two-point) sehingga lebih akurat. ADC ESP32 nonlinear di bawah ±150 mV dan di atas ±2450 mV (atenuasi 11 dB) karena karakteristik SAR ADC yang jenuh/tidak linear di ujung rentang.

**C3.** Rumus: `duty = map(suhu×10, 280, 380, 0, 255)` (pembagian bilangan bulat), `Veff = duty/255 × 3,3 V`.
- 31,5 °C: (315−280)×255/100 = 89 → Veff ≈ 1,15 V → 34,9%.
- 35,2 °C: (352−280)×255/100 = 183 → Veff ≈ 2,37 V → 71,8%.
Bandingkan dengan `fan_pwm_pct` di Serial Monitor: ...

**C4.** Fungsi memasukkan sampel mV ke buffer melingkar, lalu mengembalikan rata-rata jendela geser (saat belum penuh, rata-rata atas sampel yang ada). N=60 pada 1000 ms menurunkan derau (~1/√N) tetapi menambah tunda respons (~(N−1)/2 ≈ 30 detik) dan butuh 60 detik untuk terisi penuh; sistem lambat mendeteksi perubahan nyata dan memperlambat kendali/proteksi.

**C5.** Tanpa histeresis, derau di sekitar ambang membuat relai on/off berulang (lihat Tabel 3.2): kontak mekanis relai 220 V AC cepat aus/arcing, pompa rusak, dan tiap perubahan status memicu pesan MQTT sehingga kuota cloud cepat habis. Deadband yang dipilih tim: ... (tulis berdasarkan data; 35%–60% = 25 poin pada praktikum ini).

**C6.** Lihat `firmware/src/main.cpp` (blok "C6: Dry-Run Protection"). Lampirkan tangkapan layar Serial Monitor yang memuat `"fault":"DRY_RUN_PROTECTION"`.
