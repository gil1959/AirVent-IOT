/**
 * Praktikum Minggu Ke-7 — Teknologi Internet of Things (IoT) FT UNIB
 * Simulasi Wokwi ESP32 CoAP Node (RFC 7252 & Observe RFC 7641 + Soal C6 /sensor/battery)
 *
 * Fitur yang diimplementasikan pada ESP32 (UDP Port 5683):
 *   1. GET  /.well-known/core  -> Resource Discovery (RFC 6690 CoRE Link Format)
 *   2. GET  /sensor/water      -> Baca sensor ultrasonik HC-SR04 (CON/NON + Observe 3 detik)
 *   3. POST /sensor/water      -> Endpoint uji telemetri CoAP CON/NON
 *   4. GET/PUT /actuator/siren -> Kendali sirene banjir (LED Merah GPIO2 + Buzzer GPIO15)
 *   5. GET/PUT /sensor/battery -> Soal C6: Tegangan & % baterai (Potensiometer GPIO34)
 *                                 serta ubah ambang low_batt_v (LED Kuning GPIO4)
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>

// Konfigurasi Wi-Fi Wokwi
static const char* WIFI_SSID = "Wokwi-GUEST";
static const char* WIFI_PASS = "";
static const uint16_t COAP_PORT = 5683;

// Pin Perangkat Keras sesuai diagram.json
static const int PIN_TRIG      = 5;
static const int PIN_ECHO      = 18;
static const int PIN_POT_BATT  = 34;
static const int PIN_LED_SIREN = 2;
static const int PIN_LED_BATT  = 4;
static const int PIN_BUZZER    = 15;
static const int PIN_BTN_DEMO  = 19;

// Konstanta Protokol CoAP (RFC 7252)
static const uint8_t COAP_TYPE_CON = 0;
static const uint8_t COAP_TYPE_NON = 1;
static const uint8_t COAP_TYPE_ACK = 2;
static const uint8_t COAP_TYPE_RST = 3;

static const uint8_t COAP_CODE_GET     = 1;   // 0.01
static const uint8_t COAP_CODE_POST    = 2;   // 0.02
static const uint8_t COAP_CODE_PUT     = 3;   // 0.03
static const uint8_t COAP_CODE_CREATED = 65;  // 2.01 (2 << 5 | 1)
static const uint8_t COAP_CODE_CHANGED = 68;  // 2.04 (2 << 5 | 4)
static const uint8_t COAP_CODE_CONTENT = 69;  // 2.05 (2 << 5 | 5)
static const uint8_t COAP_CODE_BAD_REQ = 128; // 4.00 (4 << 5 | 0)
static const uint8_t COAP_CODE_NOT_FND = 132; // 4.04 (4 << 5 | 4)

WiFiUDP udpServer;
WiFiUDP udpSelfClient;
static const uint16_t LOCAL_CLIENT_PORT = 56840;

// State aplikasi node IoT
bool sirenOn = false;
float lowBattThresholdV = 3.30f;
uint32_t waterSeq = 0;
uint16_t nextMsgId = 1000;

// State Observer RFC 7641
struct ObserverState {
  bool active;
  IPAddress ip;
  uint16_t port;
  uint8_t token[8];
  uint8_t tokenLen;
  uint16_t obsSeq;
} observer = {false, IPAddress(127, 0, 0, 1), 0, {0}, 0, 1};

unsigned long lastObserveMs = 0;
bool lastBtnState = HIGH;

// ---------------- Pembacaan Sensor Fisik ----------------

float readWaterLevelCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  long durationUs = pulseIn(PIN_ECHO, HIGH, 30000);
  if (durationUs <= 0) {
    return 142.5f;
  }
  float cm = (durationUs * 0.0343f) / 2.0f;
  return roundf(cm * 10.0f) / 10.0f;
}

float readBatteryVoltage() {
  int raw = analogRead(PIN_POT_BATT); // 0..4095
  float v = 3.00f + (static_cast<float>(raw) / 4095.0f) * 1.20f; // 3.00V .. 4.20V
  return roundf(v * 100.0f) / 100.0f;
}

float calcBatteryPct(float v) {
  float pct = ((v - 3.00f) / 1.20f) * 100.0f;
  if (pct < 0.0f) pct = 0.0f;
  if (pct > 100.0f) pct = 100.0f;
  return roundf(pct * 10.0f) / 10.0f;
}

void applyActuatorOutputs(float currentBattV) {
  digitalWrite(PIN_LED_SIREN, sirenOn ? HIGH : LOW);
  if (sirenOn) {
    tone(PIN_BUZZER, 1200, 180);
  } else {
    noTone(PIN_BUZZER);
  }
  bool lowBatt = (currentBattV <= lowBattThresholdV);
  digitalWrite(PIN_LED_BATT, lowBatt ? HIGH : LOW);
}

// ---------------- Utilitas Encoding & Decoding CoAP (RFC 7252) ----------------

size_t writeCoapOption(uint8_t* buf, uint16_t* prevOptNum, uint16_t optNum, const uint8_t* val, size_t len) {
  uint16_t delta = optNum - *prevOptNum;
  *prevOptNum = optNum;

  size_t idx = 0;
  uint8_t firstByte = 0;
  uint8_t extDelta = 0;
  bool hasExtDelta = false;

  if (delta < 13) {
    firstByte |= (delta << 4);
  } else {
    firstByte |= (13 << 4);
    extDelta = static_cast<uint8_t>(delta - 13);
    hasExtDelta = true;
  }

  uint8_t extLen = 0;
  bool hasExtLen = false;
  if (len < 13) {
    firstByte |= static_cast<uint8_t>(len);
  } else {
    firstByte |= 13;
    extLen = static_cast<uint8_t>(len - 13);
    hasExtLen = true;
  }

  buf[idx++] = firstByte;
  if (hasExtDelta) buf[idx++] = extDelta;
  if (hasExtLen) buf[idx++] = extLen;
  if (len > 0 && val != nullptr) {
    memcpy(&buf[idx], val, len);
    idx += len;
  }
  return idx;
}

void sendCoapResponse(
  WiFiUDP& sock,
  IPAddress dstIp,
  uint16_t dstPort,
  uint8_t msgType,
  uint8_t code,
  uint16_t msgId,
  const uint8_t* token,
  uint8_t tokenLen,
  int observeSeq,
  uint8_t contentFormat,
  const String& payload
) {
  uint8_t pkt[512];
  size_t idx = 0;

  pkt[idx++] = static_cast<uint8_t>((1 << 6) | ((msgType & 0x03) << 4) | (tokenLen & 0x0F));
  pkt[idx++] = code;
  pkt[idx++] = static_cast<uint8_t>((msgId >> 8) & 0xFF);
  pkt[idx++] = static_cast<uint8_t>(msgId & 0xFF);

  if (tokenLen > 0 && token != nullptr) {
    memcpy(&pkt[idx], token, tokenLen);
    idx += tokenLen;
  }

  uint16_t prevOpt = 0;
  if (observeSeq >= 0) {
    uint8_t obsBytes[2];
    size_t obsLen = 0;
    if (observeSeq == 0) {
      obsLen = 0;
    } else if (observeSeq <= 255) {
      obsBytes[0] = static_cast<uint8_t>(observeSeq);
      obsLen = 1;
    } else {
      obsBytes[0] = static_cast<uint8_t>((observeSeq >> 8) & 0xFF);
      obsBytes[1] = static_cast<uint8_t>(observeSeq & 0xFF);
      obsLen = 2;
    }
    idx += writeCoapOption(&pkt[idx], &prevOpt, 6, obsBytes, obsLen); // Option 6: Observe
  }

  uint8_t cfByte = contentFormat;
  idx += writeCoapOption(&pkt[idx], &prevOpt, 12, &cfByte, 1); // Option 12: Content-Format

  if (payload.length() > 0) {
    pkt[idx++] = 0xFF; // Payload Marker
    size_t plen = payload.length();
    if (idx + plen < sizeof(pkt)) {
      memcpy(&pkt[idx], payload.c_str(), plen);
      idx += plen;
    }
  }

  sock.beginPacket(dstIp, dstPort);
  sock.write(pkt, idx);
  sock.endPacket();
}

void handleIncomingCoapPacket(uint8_t* buf, int len, IPAddress remoteIp, uint16_t remotePort) {
  if (len < 4) return;
  uint8_t ver = (buf[0] >> 6) & 0x03;
  uint8_t mtype = (buf[0] >> 4) & 0x03;
  uint8_t tkl = buf[0] & 0x0F;
  uint8_t code = buf[1];
  uint16_t msgId = (static_cast<uint16_t>(buf[2]) << 8) | buf[3];

  if (ver != 1 || tkl > 8 || 4 + tkl > len) return;

  uint8_t token[8] = {0};
  if (tkl > 0) {
    memcpy(token, &buf[4], tkl);
  }

  // Parse CoAP Options
  int idx = 4 + tkl;
  uint16_t optNum = 0;
  String uriPath = "";
  int observeOpt = -1;

  while (idx < len && buf[idx] != 0xFF) {
    uint8_t delta = (buf[idx] >> 4) & 0x0F;
    uint8_t olen = buf[idx] & 0x0F;
    idx++;

    if (delta == 13 && idx < len) delta = buf[idx++] + 13;
    if (olen == 13 && idx < len) olen = buf[idx++] + 13;
    if (idx + olen > len) break;

    optNum += delta;
    if (optNum == 6) { // Observe
      observeOpt = (olen == 0) ? 0 : buf[idx];
    } else if (optNum == 11) { // Uri-Path
      uriPath += "/";
      for (int k = 0; k < olen; k++) {
        uriPath += static_cast<char>(buf[idx + k]);
      }
    }
    idx += olen;
  }

  String reqPayload = "";
  if (idx < len && buf[idx] == 0xFF) {
    idx++;
    while (idx < len) {
      reqPayload += static_cast<char>(buf[idx++]);
    }
  }

  uint8_t replyType = (mtype == COAP_TYPE_CON) ? COAP_TYPE_ACK : COAP_TYPE_NON;
  float battV = readBatteryVoltage();

  // 1. Resource Discovery: /.well-known/core
  if (uriPath == "/.well-known/core" && code == COAP_CODE_GET) {
    String links =
      "</.well-known/core>;ct=40,"
      "</sensor/water>;ct=50;obs;rt=\"unib.sensor.water\";title=\"Water Sensor\","
      "</actuator/siren>;ct=50;if=\"core.a\";rt=\"unib.actuator.siren\";title=\"Flood Siren Actuator\","
      "</sensor/battery>;ct=50;if=\"core.s\";rt=\"unib.sensor.battery\";title=\"Battery Monitor\"";
    sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CONTENT, msgId, token, tkl, -1, 40, links);
    return;
  }

  // 2. Resource /sensor/water (GET, Observe, POST)
  if (uriPath == "/sensor/water") {
    if (code == COAP_CODE_GET) {
      float waterCm = readWaterLevelCm();
      const char* status = (waterCm >= 155.0f) ? "SIAGA_BANJIR" : "NORMAL";
      int obsReply = -1;
      if (observeOpt == 0) {
        observer.active = true;
        observer.ip = remoteIp;
        observer.port = remotePort;
        observer.tokenLen = tkl;
        memcpy(observer.token, token, tkl);
        observer.obsSeq = 1;
        obsReply = observer.obsSeq;
      }
      String json = String("{\"node\":\"das-bengkulu-01\",\"seq\":") + waterSeq +
                    ",\"water_cm\":" + String(waterCm, 1) +
                    ",\"status\":\"" + status + "\"}";
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CONTENT, msgId, token, tkl, obsReply, 50, json);
      return;
    }
    if (code == COAP_CODE_POST) {
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CREATED, msgId, token, tkl, -1, 50, "{\"ok\":true}");
      return;
    }
  }

  // 3. Resource /actuator/siren (GET & PUT)
  if (uriPath == "/actuator/siren") {
    if (code == COAP_CODE_GET) {
      String json = String("{\"actuator\":\"siren\",\"state\":\"") + (sirenOn ? "ON" : "OFF") + "\"}";
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CONTENT, msgId, token, tkl, -1, 50, json);
      return;
    }
    if (code == COAP_CODE_PUT) {
      String p = reqPayload;
      p.trim();
      p.toUpperCase();
      if (p.indexOf("ON") >= 0) {
        sirenOn = true;
      } else if (p.indexOf("OFF") >= 0) {
        sirenOn = false;
      } else {
        sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_BAD_REQ, msgId, token, tkl, -1, 50, "{\"error\":\"ON_or_OFF\"}");
        return;
      }
      applyActuatorOutputs(battV);
      String json = String("{\"ok\":true,\"actuator\":\"siren\",\"state\":\"") + (sirenOn ? "ON" : "OFF") + "\"}";
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CHANGED, msgId, token, tkl, -1, 50, json);
      return;
    }
  }

  // 4. Resource Soal C6: /sensor/battery (GET & PUT low_batt_v)
  if (uriPath == "/sensor/battery") {
    if (code == COAP_CODE_GET) {
      float pct = calcBatteryPct(battV);
      bool alert = (battV <= lowBattThresholdV);
      String json = String("{\"node\":\"das-bengkulu-01\",\"voltage_v\":") + String(battV, 2) +
                    ",\"percentage\":" + String(pct, 1) +
                    ",\"low_batt_v\":" + String(lowBattThresholdV, 2) +
                    ",\"low_batt_alert\":" + (alert ? "true" : "false") + "}";
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CONTENT, msgId, token, tkl, -1, 50, json);
      return;
    }
    if (code == COAP_CODE_PUT) {
      String cleaned = reqPayload;
      int colonIdx = cleaned.indexOf(':');
      if (colonIdx >= 0) {
        cleaned = cleaned.substring(colonIdx + 1);
        cleaned.replace("}", "");
      }
      cleaned.trim();
      float val = cleaned.toFloat();
      if (val < 2.50f || val > 4.20f) {
        sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_BAD_REQ, msgId, token, tkl, -1, 50, "{\"ok\":false,\"error\":\"range_2.5_to_4.2\"}");
        return;
      }
      lowBattThresholdV = val;
      applyActuatorOutputs(battV);
      float pct = calcBatteryPct(battV);
      bool alert = (battV <= lowBattThresholdV);
      String json = String("{\"ok\":true,\"voltage_v\":") + String(battV, 2) +
                    ",\"percentage\":" + String(pct, 1) +
                    ",\"low_batt_v\":" + String(lowBattThresholdV, 2) +
                    ",\"low_batt_alert\":" + (alert ? "true" : "false") + "}";
      sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_CHANGED, msgId, token, tkl, -1, 50, json);
      return;
    }
  }

  sendCoapResponse(udpServer, remoteIp, remotePort, replyType, COAP_CODE_NOT_FND, msgId, token, tkl, -1, 50, "{\"error\":\"not_found\"}");
}

// ---------------- Self-Test Loopback CoAP Saat Boot di Wokwi ----------------

String sendSelfCoapRequest(uint8_t mtype, uint8_t code, const char* seg1, const char* seg2, bool observe, const char* payload) {
  uint8_t pkt[256];
  size_t idx = 0;
  uint8_t token[2] = {0xA1, 0xB2};
  uint16_t mid = nextMsgId++;

  pkt[idx++] = static_cast<uint8_t>((1 << 6) | ((mtype & 0x03) << 4) | 2);
  pkt[idx++] = code;
  pkt[idx++] = static_cast<uint8_t>((mid >> 8) & 0xFF);
  pkt[idx++] = static_cast<uint8_t>(mid & 0xFF);
  pkt[idx++] = token[0];
  pkt[idx++] = token[1];

  uint16_t prevOpt = 0;
  if (observe) {
    idx += writeCoapOption(&pkt[idx], &prevOpt, 6, nullptr, 0); // Observe = 0
  }
  if (seg1 != nullptr && strlen(seg1) > 0) {
    idx += writeCoapOption(&pkt[idx], &prevOpt, 11, reinterpret_cast<const uint8_t*>(seg1), strlen(seg1));
  }
  if (seg2 != nullptr && strlen(seg2) > 0) {
    idx += writeCoapOption(&pkt[idx], &prevOpt, 11, reinterpret_cast<const uint8_t*>(seg2), strlen(seg2));
  }
  if (payload != nullptr && strlen(payload) > 0) {
    pkt[idx++] = 0xFF;
    size_t plen = strlen(payload);
    memcpy(&pkt[idx], payload, plen);
    idx += plen;
  }

  IPAddress loopIp = WiFi.localIP();
  udpSelfClient.beginPacket(loopIp, COAP_PORT);
  udpSelfClient.write(pkt, idx);
  udpSelfClient.endPacket();

  // Proses server & baca balasan
  unsigned long t0 = millis();
  while (millis() - t0 < 500) {
    int srvLen = udpServer.parsePacket();
    if (srvLen > 0) {
      uint8_t sbuf[512];
      int r = udpServer.read(sbuf, sizeof(sbuf));
      handleIncomingCoapPacket(sbuf, r, udpServer.remoteIP(), udpServer.remotePort());
    }
    int cliLen = udpSelfClient.parsePacket();
    if (cliLen > 0) {
      uint8_t cbuf[512];
      int r = udpSelfClient.read(cbuf, sizeof(cbuf));
      for (int i = 4; i < r; i++) {
        if (cbuf[i] == 0xFF) {
          String body = "";
          for (int j = i + 1; j < r; j++) body += static_cast<char>(cbuf[j]);
          return body;
        }
      }
      return "(empty)";
    }
    delay(5);
  }
  return "(timeout)";
}

void runStartupVerification() {
  Serial.println("\n================================================================");
  Serial.println("VERIFIKASI OTOMATIS COAP ESP32 (CEKLIS MINGGU 7 & SOAL C6)");
  Serial.println("================================================================");

  String disc = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_GET, ".well-known", "core", false, nullptr);
  Serial.println("[1] DISCOVERY GET /.well-known/core :");
  Serial.println("    " + disc);

  String wCon = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_GET, "sensor", "water", false, nullptr);
  Serial.println("[2] GET (CON) /sensor/water  -> " + wCon);

  String wNon = sendSelfCoapRequest(COAP_TYPE_NON, COAP_CODE_GET, "sensor", "water", false, nullptr);
  Serial.println("[3] GET (NON) /sensor/water  -> " + wNon);

  String putOn = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_PUT, "actuator", "siren", false, "ON");
  Serial.println("[4] PUT /actuator/siren (ON) -> " + putOn);
  delay(250);
  String putOff = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_PUT, "actuator", "siren", false, "OFF");
  Serial.println("    PUT /actuator/siren (OFF)-> " + putOff);

  String bGet1 = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_GET, "sensor", "battery", false, nullptr);
  Serial.println("[5] SOAL C6 GET /sensor/battery (Awal) -> " + bGet1);

  String bPut = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_PUT, "sensor", "battery", false, "{\"low_batt_v\":3.85}");
  Serial.println("    SOAL C6 PUT /sensor/battery (3.85V)-> " + bPut);

  String obsInit = sendSelfCoapRequest(COAP_TYPE_CON, COAP_CODE_GET, "sensor", "water", true, nullptr);
  Serial.println("[6] REGISTER OBSERVE (RFC 7641) /sensor/water -> " + obsInit);
  Serial.println("================================================================\n");
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_POT_BATT, INPUT);
  pinMode(PIN_LED_SIREN, OUTPUT);
  pinMode(PIN_LED_BATT, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BTN_DEMO, INPUT_PULLUP);

  Serial.println("\n[BOOT] UNIB IoT Lab-5 Minggu 7 — ESP32 CoAP Node (RFC 7252 / RFC 7641)");
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("[WIFI] Menghubungkan ke Wokwi-GUEST");
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.println("\n[WIFI] Terhubung! IP ESP32: " + WiFi.localIP().toString());

  udpServer.begin(COAP_PORT);
  udpSelfClient.begin(LOCAL_CLIENT_PORT);
  Serial.printf("[COAP] Server UDP aktif pada coap://%s:%u\n", WiFi.localIP().toString().c_str(), COAP_PORT);

  applyActuatorOutputs(readBatteryVoltage());
  runStartupVerification();
  lastObserveMs = millis();
}

void loop() {
  // 1. Layani paket CoAP masuk pada UDP 5683
  int pktSize = udpServer.parsePacket();
  if (pktSize > 0) {
    uint8_t buf[512];
    int r = udpServer.read(buf, sizeof(buf));
    handleIncomingCoapPacket(buf, r, udpServer.remoteIP(), udpServer.remotePort());
  }

  // 2. Tangkap paket Observe yang dikirim ke self-client agar tampil di Serial Monitor
  int cliSize = udpSelfClient.parsePacket();
  if (cliSize > 0) {
    uint8_t cbuf[512];
    int r = udpSelfClient.read(cbuf, sizeof(cbuf));
    for (int i = 4; i < r; i++) {
      if (cbuf[i] == 0xFF) {
        String body = "";
        for (int j = i + 1; j < r; j++) body += static_cast<char>(cbuf[j]);
        Serial.printf("[OBS PUSH #%u] %s\n", observer.obsSeq, body.c_str());
        break;
      }
    }
  }

  // 3. Tombol fisik hijau di Wokwi untuk toggle manual sirene banjir
  bool btnNow = digitalRead(PIN_BTN_DEMO);
  if (lastBtnState == HIGH && btnNow == LOW) {
    sirenOn = !sirenOn;
    Serial.printf("[BUTTON] Sirene diubah manual menjadi: %s\n", sirenOn ? "ON" : "OFF");
    delay(50);
  }
  lastBtnState = btnNow;

  // 4. Dorong notifikasi periodik CoAP Observe (RFC 7641) setiap 3.000 ms
  unsigned long now = millis();
  if (now - lastObserveMs >= 3000) {
    lastObserveMs = now;
    waterSeq++;
    float waterCm = readWaterLevelCm();
    float battV = readBatteryVoltage();
    float battPct = calcBatteryPct(battV);

    // Otomatis aktifkan sirene bila tinggi air melampaui ambang siaga banjir (>= 180 cm)
    if (waterCm >= 180.0f && !sirenOn) {
      sirenOn = true;
      Serial.println("[AUTO-ALARM] Tinggi air >= 180 cm! Sirene otomatis ON!");
    }
    applyActuatorOutputs(battV);

    if (observer.active) {
      observer.obsSeq++;
      const char* status = (waterCm >= 155.0f) ? "SIAGA_BANJIR" : "NORMAL";
      String json = String("{\"node\":\"das-bengkulu-01\",\"seq\":") + waterSeq +
                    ",\"water_cm\":" + String(waterCm, 1) +
                    ",\"batt_v\":" + String(battV, 2) +
                    ",\"batt_pct\":" + String(battPct, 1) +
                    ",\"status\":\"" + status + "\"}";
      sendCoapResponse(
        udpServer,
        observer.ip,
        observer.port,
        COAP_TYPE_NON,
        COAP_CODE_CONTENT,
        nextMsgId++,
        observer.token,
        observer.tokenLen,
        observer.obsSeq,
        50,
        json
      );
    }
  }
}
