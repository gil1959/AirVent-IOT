# Lab-1 Minggu 2 — Greenhouse Kopi (ESP32, GPIO/ADC/PWM/DHT22/Soil Moisture)

Struktur mengikuti panduan: `firmware/` (platformio.ini, diagram.json, src/main.cpp), `docs/` (laporan).

## Jalankan di VS Code (PlatformIO + Wokwi)
1. Install ekstensi **PlatformIO IDE** dan **Wokwi Simulator** di VS Code.
2. Buka folder `firmware/` (File > Open Folder).
3. Build: ikon centang PlatformIO (atau `pio run`). Tunggu library terunduh.
4. Tekan `F1` > **Wokwi: Start Simulator** (butuh lisensi gratis Wokwi, ikuti prompt).

## Jalankan di wokwi.com (tanpa instalasi)
1. Buat project baru **ESP32**.
2. Salin `src/main.cpp` ke tab `sketch.ino` (atau ubah nama), `diagram.json` ke tab diagram.json, `libraries.txt` ke libraries.txt.
3. Klik Start.

## Cara uji (sesuai panduan)
- **Eksperimen 1:** putar potensiometer. Karena kalibrasi terbalik (2650 mV = 0%, 1100 mV = 100%), 0% ada di knop ~80% (kanan) dan 100% di knop ~33%. Isi Tabel 3.1 dari `adc_raw`, `soil_mv_avg`, `soil_pct`.
- **Eksperimen 2:** ubah `#define GUNAKAN_HISTERESIS` ke `0`, goyang knop di sekitar `soil_pct` 44–46% selama 30 dtk, catat `relay_switches`. Ulangi dengan `1`.
- **Eksperimen 3:** klik DHT22, naikkan suhu 26 > 30 > 33 > 36 > 40 °C, amati `fan_pwm_pct` dan LED biru. Tombol kuning (GPIO 15) = override pompa.
- **C6 (Dry-Run Protection):** biarkan `soil_pct` < 35% (atau tekan tombol override) tanpa menaikkan knop selama >15 dtk. Pompa mati, `"fault":"DRY_RUN_PROTECTION"`, LED biru berkedip. Tekan tombol kuning untuk reset fault. Catatan: pada override saat tanah sudah jenuh, `soil_pct` memang tidak bisa naik sehingga fault juga akan aktif.

## Git
```
git checkout -b feat/lab01-sensor-actuator
git add . && git commit -m "feat: lab01 sensor-actuator + dry-run protection"
git push origin feat/lab01-sensor-actuator
```
