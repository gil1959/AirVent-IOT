#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

// ============================================================================
// KONFIGURASI JARINGAN, BROKER & ISOLASI TOPIK (Lab-4 Minggu 6 FT UNIB)
// ============================================================================
// Jika berjalan di Wokwi Cloud tanpa Wokwi Gateway lokal, gunakan broker publik
// "broker.hivemq.com" dan WAJIB ubah GROUP_ID agar tidak bentrok dengan kelompok lain.
// Jika menggunakan Wokwi Gateway / perangkat fisik di LAN, arahkan ke IP broker lokal.
const char* WIFI_SSID     = "Wokwi-GUEST";
const char* WIFI_PASSWORD = "";

const char* MQTT_BROKER   = "broker.hivemq.com";
const int   MQTT_PORT     = 1883;

const char* GROUP_ID      = "kelompok-15"; // ID Kelompok 15
const char* NODE_ID       = "esp32-kopi-01";

// ============================================================================
// KONFIGURASI PIN PERANGKAT KERAS
// ============================================================================
#define PIN_DHT       4
#define DHT_TYPE      DHT22
#define PIN_SOIL_POT  34
#define PIN_PUMP_LED  26

// Ambang batas kering otomatis (Tugas C6)
const float SOIL_DRY_THRESHOLD_PCT = 30.0f;

// Interval non-blocking
const unsigned long TELEMETRY_INTERVAL_MS = 3000;
const unsigned long RECONNECT_INTERVAL_MS = 5000;
const unsigned long ALERT_COOLDOWN_MS     = 5000;

DHT dht(PIN_DHT, DHT_TYPE);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

// Topik MQTT terstruktur
String topicTelemetry;
String topicStatus;
String topicCmdPump;
String topicAlert;

bool pumpState = false;
bool autoDryActive = false;
unsigned long lastTelemetryMs = 0;
unsigned long lastReconnectMs = 0;
unsigned long lastAlertMs = 0;

void setPumpState(bool on, const char* source) {
  pumpState = on;
  digitalWrite(PIN_PUMP_LED, on ? HIGH : LOW);
  Serial.printf("[PUMP] Status=%s | Sumber=%s\n", on ? "ON" : "OFF", source);
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String msg;
  msg.reserve(length);
  for (unsigned int i = 0; i < length; i++) {
    msg += static_cast<char>(payload[i]);
  }
  msg.trim();

  Serial.printf("[MQTT RX] topic=%s | payload=%s\n", topic, msg.c_str());

  if (String(topic) == topicCmdPump) {
    String upperMsg = msg;
    upperMsg.toUpperCase();
    if (upperMsg == "ON" || upperMsg.indexOf("\"ON\"") >= 0) {
      setPumpState(true, "MQTT_CMD");
    } else if (upperMsg == "OFF" || upperMsg.indexOf("\"OFF\"") >= 0) {
      // Jika tanah tidak dalam kondisi darurat kering, izinkan mematikan pompa
      if (!autoDryActive) {
        setPumpState(false, "MQTT_CMD");
      } else {
        Serial.println("[PUMP] Perintah OFF ditahan karena kondisi darurat kering (<30%) masih aktif!");
      }
    }
  }
}

void connectWifiNonBlocking() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("[WiFi] Menghubungkan ke %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long startWait = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startWait < 10000) {
    delay(250);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] Terhubung! IP=%s\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("\n[WiFi] Gagal terhubung, akan dicoba ulang.");
  }
}

bool reconnectMqttNonBlocking() {
  String clientId = String("unib-") + GROUP_ID + "-" + NODE_ID;
  String lwtMsg = String("{\"node_id\":\"") + NODE_ID + "\",\"status\":\"offline\",\"reason\":\"lwt\"}";

  // Daftarkan LWT pada paket CONNECT (willQoS=1, willRetain=true)
  if (mqtt.connect(clientId.c_str(), topicStatus.c_str(), 1, true, lwtMsg.c_str())) {
    String onlineMsg = String("{\"node_id\":\"") + NODE_ID + "\",\"status\":\"online\"}";
    mqtt.publish(topicStatus.c_str(), onlineMsg.c_str(), true); // Status ONLINE Retained
    mqtt.subscribe(topicCmdPump.c_str(), 1);                    // Subscribe ulang saat reconnect!
    Serial.printf("[MQTT] Terhubung sebagai %s | Subscribed: %s\n", clientId.c_str(), topicCmdPump.c_str());
    return true;
  }
  Serial.printf("[MQTT] Gagal konek, rc=%d\n", mqtt.state());
  return false;
}

float readSoilMoisturePct() {
  int raw = analogRead(PIN_SOIL_POT); // 0..4095 pada ESP32 ADC 12-bit
  float pct = (static_cast<float>(raw) / 4095.0f) * 100.0f;
  if (pct < 0.0f) pct = 0.0f;
  if (pct > 100.0f) pct = 100.0f;
  return pct;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PUMP_LED, OUTPUT);
  digitalWrite(PIN_PUMP_LED, LOW);
  dht.begin();

  String baseTopic = String("unib/") + GROUP_ID + "/kebun-kopi/" + NODE_ID;
  topicTelemetry = baseTopic + "/telemetry";
  topicStatus    = baseTopic + "/status";
  topicCmdPump   = baseTopic + "/cmd/pump";
  topicAlert     = baseTopic + "/alert";

  connectWifiNonBlocking();

  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setBufferSize(512); // Wajib >= 512 B (bawaan PubSubClient hanya 256 B)
  mqtt.setKeepAlive(10);
  mqtt.setCallback(mqttCallback);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWifiNonBlocking();
  }

  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) {
    unsigned long now = millis();
    if (now - lastReconnectMs >= RECONNECT_INTERVAL_MS) {
      lastReconnectMs = now;
      reconnectMqttNonBlocking();
    }
  }

  if (mqtt.connected()) {
    mqtt.loop();
  }

  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;

    float tempC = dht.readTemperature();
    float humPct = dht.readHumidity();
    if (isnan(tempC) || isnan(humPct)) {
      tempC = 26.5f;
      humPct = 75.0f;
    }
    float soilPct = readSoilMoisturePct();

    // ========================================================================
    // MODIFIKASI C6: Peringatan Kering Otomatis & Kendali Pompa Lokal
    // Jika soil_moisture_pct < 30.0, nyalakan pompa lokal & kirim JSON ke .../alert (retain=false)
    // ========================================================================
    if (soilPct < SOIL_DRY_THRESHOLD_PCT) {
      autoDryActive = true;
      if (!pumpState) {
        setPumpState(true, "AUTO_DRY_PROTECTION");
      }
      if (mqtt.connected() && (now - lastAlertMs >= ALERT_COOLDOWN_MS)) {
        lastAlertMs = now;
        char alertPayload[256];
        snprintf(
          alertPayload,
          sizeof(alertPayload),
          "{\"node_id\":\"%s\",\"alert\":\"SOIL_TOO_DRY\",\"soil_moisture_pct\":%.2f,\"threshold_pct\":%.1f,\"pump\":\"ON\",\"action\":\"local_auto_irrigation\"}",
          NODE_ID,
          soilPct,
          SOIL_DRY_THRESHOLD_PCT
        );
        mqtt.publish(topicAlert.c_str(), alertPayload, false); // retain=false
        Serial.printf("[ALERT] PUB (retain=false) -> %s | %s\n", topicAlert.c_str(), alertPayload);
      }
    } else {
      autoDryActive = false;
    }

    if (mqtt.connected()) {
      char telePayload[256];
      snprintf(
        telePayload,
        sizeof(telePayload),
        "{\"node_id\":\"%s\",\"temperature_c\":%.2f,\"humidity_pct\":%.2f,\"soil_moisture_pct\":%.2f,\"pump\":\"%s\"}",
        NODE_ID,
        tempC,
        humPct,
        soilPct,
        pumpState ? "ON" : "OFF"
      );
      mqtt.publish(topicTelemetry.c_str(), telePayload, false);
      Serial.printf("[TELEMETRY] PUB -> %s | %s\n", topicTelemetry.c_str(), telePayload);
    }
  }
}
