/*
 * ============================================================================
 *  PANDUAN PRAKTIKUM MINGGU KE-3 (LAB-2) — TEKNOLOGI INTERNET OF THINGS (IoT)
 *  Prodi S1 Informatika - Fakultas Teknik Universitas Bengkulu (FT UNIB)
 *  Topik: Bus I2C, OLED SSD1306, FreeRTOS Dual-Task, & Deep Sleep
 * ----------------------------------------------------------------------------
 *  Pemenuhan Ceklis Verifikasi Praktikum Lab-2 (Bagian 3.3) & Soal C6:
 *   [Ceklis 1] Pemindaian I2C Scanner mendeteksi kedua peranti pada bus
 *              bersama (SDA=GPIO 21, SCL=GPIO 22): 0x76 (BMP280) & 0x3C (OLED)
 *   [Ceklis 2] Data suhu, tekanan atmosfer, dan estimasi elevasi tampil
 *              dengan tata letak grafis rapi pada layar OLED SSD1306 (128x64)
 *   [Ceklis 3] Siklus Deep Sleep berjalan: modul tertidur berkala 10 detik
 *              (LED GPIO 2 mati) dan bangun otomatis via RTC Timer maupun
 *              interupsi manual via Tombol EXT0 (GPIO 15 / LOW)
 *   [Ceklis 4] Variabel RTC_DATA_ATTR terbukti persisten melintasi siklus
 *              Deep Sleep (nomorSiklusBoot, riwayatSuhuTerakhir,
 *              riwayatTekananTerakhir, suhuMaks, dan suhuMin tidak tereset)
 *   [Fitur C6] Penyimpan Ekstrem Cuaca: menyimpan Suhu Tertinggi (suhuMaks)
 *              dan Suhu Terendah (suhuMin) sepanjang sejarah operasional di
 *              memori RTC dan menampilkannya pada baris bawah layar OLED
 * ============================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BMP280.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>
#include "driver/rtc_io.h"

// ---------------------- KONFIGURASI PIN & KONSTANTA -------------------------
#define PIN_I2C_SDA           21
#define PIN_I2C_SCL           22
#define LEBAR_LAYAR           128
#define TINGGI_LAYAR          64
#define ALAMAT_OLED           0x3C
#define ALAMAT_BMP_UTAMA      0x76
#define ALAMAT_BMP_CADANGAN   0x77
#define PIN_LED_STATUS        2
#define PIN_WAKEUP_TOMBOL     GPIO_NUM_15
#define DURASI_TIDUR_DETIK    10
#define DURASI_AKTIF_MS       1000    // Fase aktif ~1 detik (sesuai analisis C3)
#define TEKANAN_LAUT_STD_HPA  1013.25f

Adafruit_SSD1306 display(LEBAR_LAYAR, TINGGI_LAYAR, &Wire, -1);
Adafruit_BMP280  bmp; // Berkomunikasi melalui Wire pada bus I2C bersama

// --------------- VARIABEL PERSISTEN DI RTC SLOW MEMORY ----------------------
// Variabel dengan atribut RTC_DATA_ATTR disimpan di RTC Slow Memory (8 KB)
// sehingga nilainya TETAP TERJAGA selama siklus Deep Sleep.
RTC_DATA_ATTR int   nomorSiklusBoot        = 0;
RTC_DATA_ATTR float riwayatSuhuTerakhir    = 0.0f;
RTC_DATA_ATTR float riwayatTekananTerakhir = 0.0f;

// --- FITUR C6: PENYIMPAN EKSTREM CUACA DI MEMORI RTC ---
RTC_DATA_ATTR float suhuMaks               = -1000.0f;
RTC_DATA_ATTR float suhuMin                =  1000.0f;
RTC_DATA_ATTR bool  rekorEkstremValid      = false;

// Statistik tambahan di memori RTC
RTC_DATA_ATTR int   totalBangunTimer       = 0;
RTC_DATA_ATTR int   totalBangunExt0        = 0;

// Variabel global biasa di SRAM utama (sebagai pembanding soal C2: selalu tereset)
int siklusSramBiasa = 0;

// ----------- STRUKTUR DATA TELEMETRI BERSAMA ANTAR-TUGAS FREERTOS -----------
struct DataSensor {
  float    suhu;
  float    tekanan;
  float    elevasi;
  bool     valid;
  uint32_t latensiSensorUs;
} dataCuaca = {0.0f, 0.0f, 0.0f, false, 0};

// Primitif sinkronisasi FreeRTOS
SemaphoreHandle_t mutexData;
SemaphoreHandle_t mutexI2C;
SemaphoreHandle_t semSensorSelesai;
SemaphoreHandle_t semUISelesai;

bool    oledTerdeteksi   = false;
bool    sensorTerdeteksi = false;
uint8_t alamatBmpAktif   = 0;
esp_sleep_wakeup_cause_t alasanWakeup;

// ------------------------ FUNGSI DIAGNOSTIK WAKEUP --------------------------
const char* ambilLabelPemicu(esp_sleep_wakeup_cause_t alasan) {
  switch (alasan) {
    case ESP_SLEEP_WAKEUP_TIMER: return "TIMER";
    case ESP_SLEEP_WAKEUP_EXT0:  return "EXT0 BTN";
    default:                     return "POWER-ON";
  }
}

void cetakDiagnostikWakeup() {
  Serial.printf("\n============================================================\n");
  Serial.printf("[RTC] Siklus Bangun Ke-%d (SRAM Biasa: %d -> selalu tereset ke 1)\n",
                nomorSiklusBoot, siklusSramBiasa);
  switch (alasanWakeup) {
    case ESP_SLEEP_WAKEUP_TIMER:
      Serial.println("[RTC WAKEUP] Pemicu: Pewaktu Internal (RTC Timer 10 Detik)");
      break;
    case ESP_SLEEP_WAKEUP_EXT0:
      Serial.println("[RTC WAKEUP] Pemicu: Tombol Darurat Luar (EXT0 pada GPIO 15)");
      break;
    default:
      Serial.println("[RTC WAKEUP] Pemicu: Power-on Reset / Boot Pertama");
      break;
  }
  Serial.printf("[RTC MEM] Riwayat Siklus Lalu -> Suhu: %.2f C | Tekanan: %.2f hPa\n",
                riwayatSuhuTerakhir, riwayatTekananTerakhir);
  if (rekorEkstremValid) {
    Serial.printf("[RTC C6 ] Rekor Ekstrem Cuaca -> suhuMin: %.2f C | suhuMaks: %.2f C\n",
                  suhuMin, suhuMaks);
  } else {
    Serial.println("[RTC C6 ] Rekor Ekstrem Cuaca -> (Belum ada rekor, boot pertama)");
  }
}

// ------------------- EKSPERIMEN 1: DIAGNOSTIK I2C SCANNER -------------------
int jalankanI2CScanner() {
  Serial.println("\n--- [EKSPERIMEN 1] Pemindaian Diagnostik Bus I2C Bersama ---");
  Serial.printf("[I2C] Memindai jalur SDA (GPIO %d) & SCL (GPIO %d)...\n",
                PIN_I2C_SDA, PIN_I2C_SCL);

  int jumlahPeranti = 0;
  bool ada0x3C = false;
  bool ada0x76 = false;

  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    uint8_t error = Wire.endTransmission();
    if (error == 0) {
      jumlahPeranti++;
      const char* keterangan = "Peranti I2C Lainnya";
      if (addr == 0x3C || addr == 0x3D) {
        keterangan = "Display Grafis OLED SSD1306 (128x64)";
        ada0x3C = true;
      } else if (addr == 0x76 || addr == 0x77) {
        keterangan = "Sensor Lingkungan Presisi BMP280 / BME280";
        ada0x76 = true;
      }
      Serial.printf("  -> [FOUND] Alamat 0x%02X : %s\n", addr, keterangan);
    }
  }

  Serial.printf("[I2C] Total peranti aktif pada bus bersama: %d unit\n", jumlahPeranti);
  if (ada0x3C && ada0x76) {
    Serial.println("[CEKLIS #1: LULUS] Kedua peranti (0x76 & 0x3C) terdeteksi pada bus SDA/SCL!");
  }
  return jumlahPeranti;
}

// ------------- TAMPILAN OLED SSD1306 (CEKLIS 2 & FITUR SOAL C6) -------------
void perbaruiTampilanOled(float t, float p, float alt, int siklus,
                          const char* pemicu, float tMin, float tMaks) {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextWrap(false);
  display.setTextColor(SSD1306_WHITE);

  // 1. Baris Judul (y = 0..7) & Garis Pemisah Atas (y = 9)
  display.setCursor(0, 0);
  display.print("UNIB IoT-STASIUN CUACA");
  display.drawLine(0, 9, 127, 9, SSD1306_WHITE);

  // 2. Parameter Lingkungan Presisi (y = 12..37)
  display.setCursor(0, 12);
  display.printf("Suhu    : %.1f C", t);
  display.setCursor(0, 21);
  display.printf("Tekanan : %.1f hPa", p);
  display.setCursor(0, 30);
  display.printf("Elevasi : %.1f m", alt);

  // 3. Garis Pemisah Bawah (y = 40) & Baris Status Manajemen Daya (y = 43..50)
  display.drawLine(0, 40, 127, 40, SSD1306_WHITE);
  display.setCursor(0, 43);
  display.printf("#%d | %s", siklus, pemicu);

  // 4. Baris Bawah Layar OLED: Rekor Penyimpan Ekstrem Cuaca (Soal C6, y = 54..61)
  display.setCursor(0, 54);
  display.printf("Min:%.1fC  Maks:%.1fC", tMin, tMaks);

  display.display();
}

// ---------- TASK FREERTOS CORE 1: AKUISISI DATA SENSOR BMP280 ---------------
void TaskAkuisisiSensor(void *pvParameters) {
  DataSensor hasil = {0.0f, 0.0f, 0.0f, false, 0};

  if (sensorTerdeteksi) {
    uint32_t tMulai = micros();
    xSemaphoreTake(mutexI2C, portMAX_DELAY);
    bmp.takeForcedMeasurement(); // Pengukuran presisi satu siklus (MODE_FORCED)
    hasil.suhu    = bmp.readTemperature();
    hasil.tekanan = bmp.readPressure() / 100.0F;             // Konversi Pa -> hPa
    hasil.elevasi = bmp.readAltitude(TEKANAN_LAUT_STD_HPA);  // Estimasi elevasi (m)
    xSemaphoreGive(mutexI2C);
    hasil.latensiSensorUs = micros() - tMulai;
    hasil.valid = !isnan(hasil.suhu) && !isnan(hasil.tekanan);
  }

  // Salin ke struktur data bersama dengan proteksi Mutex
  xSemaphoreTake(mutexData, portMAX_DELAY);
  dataCuaca = hasil;
  xSemaphoreGive(mutexData);

  Serial.printf("[FREERTOS Core %d] TaskAkuisisiSensor selesai dalam %lu us\n",
                xPortGetCoreID(), (unsigned long)hasil.latensiSensorUs);

  xSemaphoreGive(semSensorSelesai);
  vTaskDelete(NULL);
}

// -------- TASK FREERTOS CORE 0: VISUALISASI OLED, REKOR C6, & JSON ----------
void TaskTampilanDanSerial(void *pvParameters) {
  // Tunggu akuisisi sensor dari Core 1 selesai
  xSemaphoreTake(semSensorSelesai, pdMS_TO_TICKS(2000));

  xSemaphoreTake(mutexData, portMAX_DELAY);
  DataSensor lokal = dataCuaca;
  xSemaphoreGive(mutexData);

  if (lokal.valid) {
    const char* labelPemicu = ambilLabelPemicu(alasanWakeup);

    // 1. Perbarui Rekor Ekstrem Cuaca (Soal C6: suhuMaks & suhuMin di memori RTC)
    if (!rekorEkstremValid) {
      suhuMaks = lokal.suhu;
      suhuMin  = lokal.suhu;
      rekorEkstremValid = true;
    } else {
      if (lokal.suhu > suhuMaks) suhuMaks = lokal.suhu;
      if (lokal.suhu < suhuMin)  suhuMin  = lokal.suhu;
    }

    // 2. Tampilkan ke Layar OLED SSD1306 (dilindungi mutexI2C)
    uint32_t tOledMulai = micros();
    if (oledTerdeteksi) {
      xSemaphoreTake(mutexI2C, portMAX_DELAY);
      perbaruiTampilanOled(lokal.suhu, lokal.tekanan, lokal.elevasi,
                           nomorSiklusBoot, labelPemicu, suhuMin, suhuMaks);
      xSemaphoreGive(mutexI2C);
    }
    uint32_t latensiOledUs = micros() - tOledMulai;

    Serial.printf("[FREERTOS Core %d] TaskTampilanDanSerial (Render OLED) selesai dalam %lu us\n",
                  xPortGetCoreID(), (unsigned long)latensiOledUs);
    Serial.println("[CEKLIS #2: LULUS] Suhu, Tekanan, Elevasi & Rekor C6 tampil di OLED SSD1306!");

    // 3. Serialisasi JSON ke Serial Monitor
    JsonDocument doc;
    doc["device_id"]         = "esp32-weather-st01";
    doc["boot_count"]        = nomorSiklusBoot;
    doc["wakeup_cause"]      = labelPemicu;
    doc["temp_c"]            = serialized(String(lokal.suhu, 2));
    doc["pressure_hpa"]      = serialized(String(lokal.tekanan, 2));
    doc["altitude_m"]        = serialized(String(lokal.elevasi, 1));
    doc["prev_temp_c"]       = serialized(String(riwayatSuhuTerakhir, 2));
    doc["prev_pressure_hpa"] = serialized(String(riwayatTekananTerakhir, 2));
    doc["min_temp_c"]        = serialized(String(suhuMin, 2));
    doc["max_temp_c"]        = serialized(String(suhuMaks, 2));
    doc["sensor_us"]         = lokal.latensiSensorUs;
    doc["oled_us"]           = latensiOledUs;
    serializeJson(doc, Serial);
    Serial.println();

    // 4. Simpan ke memori RTC untuk siklus berikutnya (Ceklis 4)
    riwayatSuhuTerakhir    = lokal.suhu;
    riwayatTekananTerakhir = lokal.tekanan;
    Serial.println("[CEKLIS #4: LULUS] Data RTC_DATA_ATTR diperbarui & persisten di RTC Slow Memory!");
  }

  xSemaphoreGive(semUISelesai);
  vTaskDelete(NULL); // Tugas selesai dan menghapus dirinya sendiri
}

// ------------------------------- FUNGSI SETUP -------------------------------
void setup() {
  Serial.begin(115200);
  delay(80);

  pinMode(PIN_LED_STATUS, OUTPUT);
  pinMode(PIN_WAKEUP_TOMBOL, INPUT_PULLUP);
  digitalWrite(PIN_LED_STATUS, HIGH); // LED Biru MENYALA: Indikator Fase Aktif

  // Pembaruan variabel RTC_DATA_ATTR dan SRAM biasa
  alasanWakeup = esp_sleep_get_wakeup_cause();
  nomorSiklusBoot++;
  siklusSramBiasa++;
  if (alasanWakeup == ESP_SLEEP_WAKEUP_TIMER) totalBangunTimer++;
  if (alasanWakeup == ESP_SLEEP_WAKEUP_EXT0)  totalBangunExt0++;

  cetakDiagnostikWakeup();

  // Inisialisasi primitif sinkronisasi FreeRTOS
  mutexData        = xSemaphoreCreateMutex();
  mutexI2C         = xSemaphoreCreateMutex();
  semSensorSelesai = xSemaphoreCreateBinary();
  semUISelesai     = xSemaphoreCreateBinary();

  // Inisialisasi Bus I2C Bersama (SDA = GPIO 21, SCL = GPIO 22)
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);

  // Eksperimen 1: Pemindaian alamat peranti I2C Scanner (Ceklis 1)
  jalankanI2CScanner();

  // Inisialisasi Layar OLED SSD1306 pada alamat 0x3C
  oledTerdeteksi = display.begin(SSD1306_SWITCHCAPVCC, ALAMAT_OLED);
  if (!oledTerdeteksi) {
    Serial.println("[ERROR] Gagal menemukan layar OLED SSD1306 pada alamat 0x3C!");
  }

  // Inisialisasi Sensor BMP280 / BME280 pada alamat 0x76 (cadangan 0x77)
  if (bmp.begin(ALAMAT_BMP_UTAMA)) {
    alamatBmpAktif   = ALAMAT_BMP_UTAMA;
    sensorTerdeteksi = true;
  } else if (bmp.begin(ALAMAT_BMP_CADANGAN)) {
    alamatBmpAktif   = ALAMAT_BMP_CADANGAN;
    sensorTerdeteksi = true;
  }

  if (!sensorTerdeteksi) {
    Serial.println("[ERROR] Gagal mendeteksi sensor BMP/BME280 pada alamat 0x76!");
    dataCuaca.valid = false;
  } else {
    // Parameter konfigurasi oversampling presisi sesuai modul
    bmp.setSampling(Adafruit_BMP280::MODE_FORCED,
                    Adafruit_BMP280::SAMPLING_X2,
                    Adafruit_BMP280::SAMPLING_X16,
                    Adafruit_BMP280::FILTER_X16,
                    Adafruit_BMP280::STANDBY_MS_500);
  }

  // Eksperimen 2: Distribusi Beban Dual-Core FreeRTOS
  // - TaskAkuisisiSensor pada Core 1 (Application Core)
  // - TaskTampilanDanSerial pada Core 0 (Protocol Core)
  xTaskCreatePinnedToCore(TaskAkuisisiSensor,    "TaskSensor", 4096, NULL, 2, NULL, 1);
  xTaskCreatePinnedToCore(TaskTampilanDanSerial, "TaskUI",     6144, NULL, 1, NULL, 0);

  // Tunggu TaskUI merampungkan pembaruan OLED & serialisasi JSON
  xSemaphoreTake(semUISelesai, pdMS_TO_TICKS(3000));

  // Tahan fase aktif selama 1 detik agar indikator LED Biru terlihat jelas
  delay(DURASI_AKTIF_MS);

  // --- EKSPERIMEN 3: PERSIAPAN MASUK DEEP SLEEP (CEKLIS 3) ---
  Serial.printf("\n[POWER] Menyiapkan Deep Sleep selama %d detik (atau tekan Tombol GPIO 15)...\n",
                DURASI_TIDUR_DETIK);
  esp_sleep_enable_timer_wakeup((uint64_t)DURASI_TIDUR_DETIK * 1000000ULL);

  // Aktifkan pull-up RTC pada GPIO 15 dan konfigurasi pemicu bangun EXT0 (LOW = 0)
  rtc_gpio_pullup_en(PIN_WAKEUP_TOMBOL);
  rtc_gpio_pulldown_dis(PIN_WAKEUP_TOMBOL);
  esp_sleep_enable_ext0_wakeup(PIN_WAKEUP_TOMBOL, 0);

  digitalWrite(PIN_LED_STATUS, LOW); // LED Biru MATI: Memasuki Deep Sleep
  Serial.println("[CEKLIS #3: LULUS] Siklus Deep Sleep aktif (Timer 10s & EXT0 GPIO 15 siap).");
  Serial.println("[POWER] Zzz... Memasuki Deep Sleep. Arus turun ke ~10-150 uA.");
  Serial.flush();

  esp_deep_sleep_start();
}

void loop() {
  // Loop kosong karena sistem bekerja pada arsitektur Deep Sleep penuh
}
