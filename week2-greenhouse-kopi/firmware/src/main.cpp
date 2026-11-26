// Lab-1 Minggu 2 - Teknologi IoT - Prodi S1 Informatika FT UNIB
// Pengendali Greenhouse Kopi: ADC1 terkalibrasi, Moving Average, Histeresis,
// PWM LEDC, telemetri JSON, + fitur C6: Dry-Run Protection pompa.
#include <Arduino.h>
#include <DHT.h>
#include <ArduinoJson.h>

// --- Definisi Pin Aman ESP32 (Bebas Konflik ADC2 & Strapping GPIO 12) ---
#define PIN_DHT 4
#define TIPE_DHT DHT22
#define PIN_SOIL_ADC1 34      // Input-only ADC1_CH6 (aman saat Wi-Fi aktif)
#define PIN_TOMBOL_MODE 15    // Pushbutton INPUT_PULLUP
#define PIN_RELAY_POMPA 26    // Output relai pompa & LED hijau
#define PIN_PWM_KIPAS 18      // Output PWM kipas / LED biru

// 0 = AMBANG TUNGGAL (lihat chattering), 1 = HISTERESIS (2 ambang)
#define GUNAKAN_HISTERESIS 1

// Kalibrasi dua titik sensor tanah kapasitif (mV)
const int MV_TANAH_KERING = 2650;  // 0% lengas
const int MV_TANAH_BASAH = 1100;   // 100% lengas

// Ambang kendali pompa (%)
const float AMBANG_POMPA_ON = 35.0f;
const float AMBANG_POMPA_OFF = 60.0f;
const float AMBANG_TUNGGAL = 45.0f;

// PWM LEDC (5 kHz, 8-bit)
const int PWM_FREQ_HZ = 5000;
const int PWM_RES_BIT = 8;
const int PWM_KANAL = 0;

// Moving average N = 5
const int UKURAN_FILTER = 5;
uint32_t bufferMv[UKURAN_FILTER] = {0};
int indeksFilter = 0;
bool filterPenuh = false;

// --- C6: Pump Run-Time Safety Cut-Off ---
const unsigned long BATAS_DRY_RUN_MS = 15000;  // 15 detik
const float KENAIKAN_MIN_PCT = 1.0f;           // dianggap "naik" bila >= +1%
const unsigned long LONG_PRESS_MS = 3000;      // tombol apa pun saat fault = reset fault
const unsigned long INTERVAL_KEDIP_MS = 250;
bool faultDryRun = false;
bool pompaBerjalan = false;
unsigned long waktuJendelaPompa = 0;
float pctBasis = 0.0f;
unsigned long waktuKedip = 0;
bool statusKedip = false;

DHT dht(PIN_DHT, TIPE_DHT);
unsigned long waktuTelemetriTerakhir = 0;
unsigned long waktuDebounceTombol = 0;
unsigned long waktuTekan = 0;
bool tombolDitekan = false;
const unsigned long INTERVAL_BACA_MS = 1000;

bool statusPompa = false;
bool modeOverridePaksa = false;
bool tombolSebelumnya = HIGH;
unsigned long seqPaket = 0;
unsigned long hitungTransisiRelai = 0;

void setupPwmKipas() {
#if defined(ESP_ARDUINO_VERSION) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
  ledcAttach(PIN_PWM_KIPAS, PWM_FREQ_HZ, PWM_RES_BIT);
#else
  ledcSetup(PWM_KANAL, PWM_FREQ_HZ, PWM_RES_BIT);
  ledcAttachPin(PIN_PWM_KIPAS, PWM_KANAL);
#endif
}

void tulisPwmKipas(uint8_t duty) {
#if defined(ESP_ARDUINO_VERSION) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
  ledcWrite(PIN_PWM_KIPAS, duty);
#else
  ledcWrite(PWM_KANAL, duty);
#endif
}

uint32_t bacaSoilMilliVoltsTerfilter() {
  uint32_t mvMentah = analogReadMilliVolts(PIN_SOIL_ADC1);
  bufferMv[indeksFilter] = mvMentah;
  indeksFilter = (indeksFilter + 1) % UKURAN_FILTER;
  if (indeksFilter == 0) filterPenuh = true;

  int jumlahSampel = filterPenuh ? UKURAN_FILTER : indeksFilter;
  uint64_t total = 0;
  for (int i = 0; i < jumlahSampel; i++) total += bufferMv[i];
  return (uint32_t)(total / jumlahSampel);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_SOIL_ADC1, INPUT);
  pinMode(PIN_TOMBOL_MODE, INPUT_PULLUP);
  pinMode(PIN_RELAY_POMPA, OUTPUT);
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_SOIL_ADC1, ADC_11db);

  setupPwmKipas();
  dht.begin();
  Serial.println("{\"event\":\"boot\",\"lab\":\"Lab-01 Greenhouse Kopi UNIB\"}");
}

void loop() {
  unsigned long sekarang = millis();

  // 1. Tombol: normal = toggle override; saat fault = reset fault
  bool bacaTombol = digitalRead(PIN_TOMBOL_MODE);
  if (bacaTombol == LOW && tombolSebelumnya == HIGH && (sekarang - waktuDebounceTombol > 60)) {
    waktuDebounceTombol = sekarang;
    waktuTekan = sekarang;
    tombolDitekan = true;
  }
  if (bacaTombol == HIGH && tombolSebelumnya == LOW && tombolDitekan) {
    tombolDitekan = false;
    unsigned long lamaTekan = sekarang - waktuTekan;
    Serial.printf("{\"event\":\"button\",\"held_ms\":%lu}\n", lamaTekan);
    if (faultDryRun) {
      // Saat fault: tombol apa pun (singkat/lama) mereset fault
      faultDryRun = false;
      modeOverridePaksa = false;
      pompaBerjalan = false;
      Serial.println("{\"event\":\"fault_reset\",\"fault\":\"NONE\"}");
    } else if (lamaTekan > 30) {
      modeOverridePaksa = !modeOverridePaksa;
      Serial.printf("{\"event\":\"mode_change\",\"manual_override\":%s}\n",
                    modeOverridePaksa ? "true" : "false");
    }
  }
  tombolSebelumnya = bacaTombol;

  // 1b. Kedipan peringatan saat fault (non-blocking, LED biru GPIO 18)
  if (faultDryRun && (sekarang - waktuKedip >= INTERVAL_KEDIP_MS)) {
    waktuKedip = sekarang;
    statusKedip = !statusKedip;
    tulisPwmKipas(statusKedip ? 255 : 0);
  }

  // 2. Akuisisi sensor & kendali berkala (1000 ms)
  if (sekarang - waktuTelemetriTerakhir >= INTERVAL_BACA_MS) {
    waktuTelemetriTerakhir = sekarang;

    int adcRaw = analogRead(PIN_SOIL_ADC1);
    uint32_t soilMv = bacaSoilMilliVoltsTerfilter();
    float soilPct = (float)(MV_TANAH_KERING - (int)soilMv) * 100.0f
                    / (float)(MV_TANAH_KERING - MV_TANAH_BASAH);
    soilPct = constrain(soilPct, 0.0f, 100.0f);

    float suhuUdara = dht.readTemperature();
    float lembapUdara = dht.readHumidity();
    if (isnan(suhuUdara) || isnan(lembapUdara)) {
      Serial.println("{\"error\":\"Pembacaan DHT22 gagal\"}");
      return;
    }

    // Evaluasi pompa: fault > override > histeresis / ambang tunggal
    bool pompaSebelum = statusPompa;
    if (faultDryRun) {
      statusPompa = false;
    } else if (modeOverridePaksa) {
      statusPompa = true;
    } else {
#if GUNAKAN_HISTERESIS == 1
      if (soilPct < AMBANG_POMPA_ON) statusPompa = true;
      else if (soilPct >= AMBANG_POMPA_OFF) statusPompa = false;
#else
      statusPompa = (soilPct < AMBANG_TUNGGAL);
#endif
    }

    // C6: Dry-Run Protection (berlaku untuk mode otomatis maupun manual)
    if (!faultDryRun && statusPompa) {
      if (!pompaBerjalan) {
        pompaBerjalan = true;
        waktuJendelaPompa = sekarang;
        pctBasis = soilPct;
      } else if (soilPct >= pctBasis + KENAIKAN_MIN_PCT) {
        pctBasis = soilPct;              // ada kemajuan -> mulai jendela baru
        waktuJendelaPompa = sekarang;
      } else if (sekarang - waktuJendelaPompa > BATAS_DRY_RUN_MS) {
        faultDryRun = true;
        statusPompa = false;
        modeOverridePaksa = false;
        pompaBerjalan = false;
        Serial.println("{\"event\":\"fault\",\"fault\":\"DRY_RUN_PROTECTION\"}");
      }
    } else {
      pompaBerjalan = false;
    }

    if (statusPompa != pompaSebelum) hitungTransisiRelai++;
    digitalWrite(PIN_RELAY_POMPA, statusPompa ? HIGH : LOW);

    // PWM kipas proporsional suhu (28.0 C -> 0%, 38.0 C -> 100%)
    int nilaiDuty = map((long)(suhuUdara * 10.0f), 280, 380, 0, 255);
    nilaiDuty = constrain(nilaiDuty, 0, 255);
    if (!faultDryRun) tulisPwmKipas((uint8_t)nilaiDuty);  // saat fault, LED biru dipakai berkedip
    float fanPct = (nilaiDuty * 100.0f) / 255.0f;

    // Telemetri JSON
    JsonDocument doc;
    doc["device_id"] = "esp32-kopi-gh01";
    doc["seq"] = ++seqPaket;
    doc["adc_raw"] = adcRaw;
    doc["soil_mv_avg"] = soilMv;
    doc["soil_pct"] = serialized(String(soilPct, 1));
    doc["temp_c"] = serialized(String(suhuUdara, 1));
    doc["air_hum_pct"] = serialized(String(lembapUdara, 1));
    doc["pump_on"] = statusPompa;
    doc["relay_switches"] = hitungTransisiRelai;
    doc["fan_pwm_pct"] = serialized(String(fanPct, 1));
    doc["ctrl_mode"] = modeOverridePaksa ? "MANUAL" :
                       (GUNAKAN_HISTERESIS ? "HYSTERESIS" : "SINGLE_THR");
    doc["fault"] = faultDryRun ? "DRY_RUN_PROTECTION" : "NONE";

    serializeJson(doc, Serial);
    Serial.println();
  }
}
