# Simulasi Wokwi ESP32 CoAP Node — Minggu 7 (Pendukung Fisik Node IoT)

Folder ini berisi simulasi perangkat keras node IoT **DAS Air Bengkulu (`das-bengkulu-01`)** berbasis **ESP32 + PlatformIO + Wokwi** yang mengimplementasikan server & klien **CoAP (RFC 7252 & Observe RFC 7641)** langsung di atas UDP port `5683`, selaras dengan seluruh resource pada `coap_server.py`:

1. `GET /.well-known/core` — CoRE Link Format Resource Discovery (RFC 6690)
2. `GET / POST /sensor/water` — Pembacaan sensor ultrasonik **HC-SR04** (TRIG `GPIO5`, ECHO `GPIO18`) + **RFC 7641 Observe Push** otomatis setiap **3 detik**
3. `GET / PUT /actuator/siren` — Kendali sirene peringatan banjir `ON` / `OFF` (**LED Merah `GPIO2`** + **Buzzer `GPIO15`** + tombol fisik `GPIO19`)
4. `GET / PUT /sensor/battery` (**Soal C6**) — Pembacaan tegangan baterai (`3.00 V – 4.20 V`) & persentase daya (`0–100%`) dari **Potensiometer (`GPIO34`)**, perubahan ambang `low_batt_v` via `PUT`, serta penyalaan **LED Kuning (`GPIO4`)** saat tegangan berada di bawah `low_batt_v`.

## Cara Menjalankan di VS Code (Wokwi Extension)
1. Pastikan ekstensi **Wokwi Simulator** sudah aktif di VS Code.
2. Firmware sudah dikompilasi ke `.pio/build/esp32dev/firmware.bin` dan `.pio/build/esp32dev/firmware.elf` (untuk kompilasi ulang jalankan `pio run` di dalam folder ini).
3. Buka berkas `diagram.json`, lalu klik tombol **Start Simulation (Play)**.
4. Amati pada **Serial Monitor**:
   - Pengujian otomatis saat boot (`GET /.well-known/core`, `GET CON/NON /sensor/water`, `PUT /actuator/siren`, dan `GET/PUT /sensor/battery` Soal C6).
   - Notifikasi `[OBS PUSH]` setiap 3 detik saat Anda menggeser slider jarak **HC-SR04** atau memutar knob **Potensiometer Baterai**.
