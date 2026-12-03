#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <HTTPClient.h>
#include <WebSocketsClient.h>
#include <WiFi.h>

// Konfigurasi WiFi & Server (sesuaikan dengan IP lokal / tunnel untuk Wokwi)
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* SERVER_HOST = "host.wokwi.internal";
const uint16_t SERVER_PORT = 8000;
const char* NODE_ID = "esp32-bengkulu-01";

// Pinout perangkat sesuai Modul Praktikum Minggu 5
#define DHT_PIN 4
#define DHT_TYPE DHT22
#define WATER_POT_PIN 34
#define PUMP_LED_PIN 26
#define OVERRIDE_BTN_PIN 15

DHT dht(DHT_PIN, DHT_TYPE);
WebSocketsClient webSocket;

unsigned long seqCounter = 1;
unsigned long lastTelemetryMs = 0;
const unsigned long TELEMETRY_INTERVAL_MS = 2000;

bool pumpOn = false;
int lastBtnReading = HIGH;
int stableBtnState = HIGH;
unsigned long lastDebounceMs = 0;
const unsigned long DEBOUNCE_DELAY_MS = 40;

void applyPumpState(bool on) {
  pumpOn = on;
  digitalWrite(PUMP_LED_PIN, pumpOn ? HIGH : LOW);
  Serial.printf("[AKTUATOR] Pompa => %s\n", pumpOn ? "ON" : "OFF");
}

void onWebSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  if (type == WStype_CONNECTED) {
    Serial.printf("[WS] Terhubung ke /ws/device/%s\n", NODE_ID);
  } else if (type == WStype_DISCONNECTED) {
    Serial.println("[WS] Koneksi terputus, mencoba hubung ulang...");
  } else if (type == WStype_TEXT) {
    JsonDocument doc;
    if (!deserializeJson(doc, payload, length) &&
        strcmp(doc["type"] | "", "ACTUATOR_CMD") == 0) {
      applyPumpState(strcmp(doc["pump_state"] | "OFF", "ON") == 0);
      JsonDocument ack;
      ack["type"] = "ACK";
      ack["node_id"] = NODE_ID;
      ack["pump_state"] = pumpOn ? "ON" : "OFF";
      ack["source"] = doc["source"] | "DASHBOARD";
      ack["cmd_id"] = doc["cmd_id"] | "";
      ack["ts_ms"] = doc["ts_ms"];  // salin apa adanya (double epoch ms), jangan dipotong ke int
      String ackStr;
      serializeJson(ack, ackStr);
      webSocket.sendTXT(ackStr);
      Serial.printf("[WS-PUSH] ACK dikirim untuk cmd_id=%s\n", doc["cmd_id"] | "-");
    }
  }
}

void sendTelemetryHttp(float temp, float hum, float waterCm) {
  HTTPClient http;
  http.begin(String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/v1/telemetry");
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(3000);
  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["seq"] = seqCounter;
  doc["temp_c"] = temp;
  doc["hum_pct"] = hum;
  doc["water_level_cm"] = waterCm;
  doc["pump_state"] = pumpOn ? "ON" : "OFF";
  String body;
  serializeJson(doc, body);
  int code = http.POST(body);
  Serial.printf("[HTTP POST #%lu] Kode=%d Payload=%u B\n", seqCounter, code, body.length());
  http.end();
}

void sendTelemetryWs(float temp, float hum, float waterCm) {
  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["seq"] = seqCounter;
  doc["temp_c"] = temp;
  doc["hum_pct"] = hum;
  doc["water_level_cm"] = waterCm;
  doc["pump_state"] = pumpOn ? "ON" : "OFF";
  String body;
  serializeJson(doc, body);
  webSocket.sendTXT(body);
  Serial.printf("[WS SEND #%lu] Payload=%u B\n", seqCounter, body.length());
}

void handleManualOverrideButton() {
  int reading = digitalRead(OVERRIDE_BTN_PIN);
  if (reading != lastBtnReading) {
    lastDebounceMs = millis();
    lastBtnReading = reading;
  }
  if ((millis() - lastDebounceMs) > DEBOUNCE_DELAY_MS) {
    if (reading != stableBtnState) {
      stableBtnState = reading;
      if (stableBtnState == LOW) {
        applyPumpState(!pumpOn);
        Serial.println("[MANUAL OVERRIDE] Tombol GPIO 15 ditekan (non-blocking)");
        if (webSocket.isConnected()) {
          JsonDocument ack;
          ack["type"] = "ACK";
          ack["node_id"] = NODE_ID;
          ack["pump_state"] = pumpOn ? "ON" : "OFF";
          ack["source"] = "MANUAL_OVERRIDE";
          String ackStr;
          serializeJson(ack, ackStr);
          webSocket.sendTXT(ackStr);
        }
      }
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PUMP_LED_PIN, OUTPUT);
  pinMode(OVERRIDE_BTN_PIN, INPUT_PULLUP);
  applyPumpState(false);

  dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Menghubungkan WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.printf("\nWiFi terhubung! IP: %s\n", WiFi.localIP().toString().c_str());

  String wsPath = String("/ws/device/") + NODE_ID;
  webSocket.begin(SERVER_HOST, SERVER_PORT, wsPath);
  webSocket.onEvent(onWebSocketEvent);
  webSocket.setReconnectInterval(3000);
  webSocket.enableHeartbeat(15000, 3000, 2);
}

void loop() {
  webSocket.loop();
  handleManualOverrideButton();

  if (millis() - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = millis();
    float temp = dht.readTemperature();
    float hum = dht.readHumidity();
    if (isnan(temp)) temp = 29.5f;
    if (isnan(hum)) hum = 75.0f;

    int rawPot = analogRead(WATER_POT_PIN);
    float waterCm = (rawPot / 4095.0f) * 250.0f;

    if (seqCounter % 2 == 1) {
      sendTelemetryHttp(temp, hum, waterCm);
    } else {
      sendTelemetryWs(temp, hum, waterCm);
    }
    seqCounter++;
  }
}
