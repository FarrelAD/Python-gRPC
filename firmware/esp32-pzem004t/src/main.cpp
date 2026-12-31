/**
 * ESP32-D0WD-V3 + Peacefair PZEM-004T v3.0 MQTT Edge Telemetry Node.
 *
 * Reads AC electrical metrics over UART2 (Modbus RTU) and publishes JSON
 * payloads matching `python_grpc.apps.collector.schemas.MQTTReadingPayload`
 * to `devices/<DEVICE_ID>/telemetry`.
 */

#include <Arduino.h>
#include <ArduinoJson.h>
#include <PZEM004Tv30.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <cmath>
#include <cstring>
#include <ctime>

#if __has_include("edge_config.h")
#include "edge_config.h"
#else
#include "edge_config.example.h"
#warning "Using edge_config.example.h; copy include/edge_config.example.h to include/edge_config.h with your credentials."
#endif

#if MQTT_USE_TLS
#include <WiFiClientSecure.h>
static WiFiClientSecure netClient;
#else
static WiFiClient netClient;
#endif

static PubSubClient mqttClient(netClient);
static PZEM004Tv30 pzem(Serial2, PZEM_RX_PIN, PZEM_TX_PIN);

static char telemetryTopic[96];
static unsigned long lastPublishMs = 0;
static unsigned long lastReconnectAttemptMs = 0;

namespace {

int64_t getUnixTimestampMs() {
  struct timeval tv;
  if (gettimeofday(&tv, nullptr) != 0 || tv.tv_sec < 1700000000L) {
    // NTP not synced yet; collector accepts 0 as unset timestamp.
    return 0;
  }
  return static_cast<int64_t>(tv.tv_sec) * 1000LL +
         static_cast<int64_t>(tv.tv_usec / 1000L);
}

void ensureWiFiConnected() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }
  Serial.printf("[WiFi] Connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.printf("\n[WiFi] Connected, IP=%s\n", WiFi.localIP().toString().c_str());
}

bool reconnectMqtt() {
  const bool hasAuth = std::strlen(MQTT_USERNAME) > 0;
  Serial.printf("[MQTT] Connecting to %s:%d as %s...\n", MQTT_BROKER_HOST,
                MQTT_BROKER_PORT, DEVICE_ID);

  bool connected = false;
  if (hasAuth) {
    connected = mqttClient.connect(DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD);
  } else {
    connected = mqttClient.connect(DEVICE_ID);
  }

  if (connected) {
    Serial.println("[MQTT] Connected.");
  } else {
    Serial.printf("[MQTT] Connect failed, rc=%d\n", mqttClient.state());
  }
  return connected;
}

void publishTelemetry() {
  const float voltage = pzem.voltage();
  const float current = pzem.current();
  const float activePower = pzem.power();
  const float energy = pzem.energy();
  const float frequency = pzem.frequency();
  const float powerFactor = pzem.pf();

  if (std::isnan(voltage) || std::isnan(current) || std::isnan(activePower) ||
      std::isnan(energy) || std::isnan(frequency) || std::isnan(powerFactor)) {
    Serial.println(
        "[PZEM] Sensor returned NaN (check AC mains & UART wiring); skipping publish.");
    return;
  }

  JsonDocument doc;
  doc["device_id"] = DEVICE_ID;
  doc["device_type"] = "PZEM-004T";
  doc["timestamp_unix_ms"] = getUnixTimestampMs();
  doc["voltage"] = voltage;
  doc["current"] = current;
  doc["active_power"] = activePower;
  doc["energy"] = energy;
  doc["frequency"] = frequency;
  doc["power_factor"] = powerFactor;

  char payload[256];
  const size_t len = serializeJson(doc, payload, sizeof(payload));
  if (len == 0 || len >= sizeof(payload)) {
    Serial.println("[MQTT] JSON serialization overflow; skipping publish.");
    return;
  }

  if (mqttClient.publish(telemetryTopic, payload)) {
    Serial.printf("[MQTT] Published to %s: V=%.1fV I=%.2fA P=%.1fW F=%.1fHz PF=%.2f\n",
                  telemetryTopic, voltage, current, activePower, frequency,
                  powerFactor);
  } else {
    Serial.println("[MQTT] Publish failed.");
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== ESP32-D0WD-V3 + PZEM-004T MQTT Sensor Node ===");

  std::snprintf(telemetryTopic, sizeof(telemetryTopic), "%s/%s/telemetry",
                MQTT_TOPIC_PREFIX, DEVICE_ID);

  ensureWiFiConnected();
  configTime(0, 0, NTP_SERVER);

#if MQTT_USE_TLS
#ifdef MQTT_CA_CERT
  netClient.setCACert(MQTT_CA_CERT);
#else
  netClient.setInsecure();
#endif
#endif

  mqttClient.setServer(MQTT_BROKER_HOST, MQTT_BROKER_PORT);
  mqttClient.setBufferSize(512);
}

void loop() {
  ensureWiFiConnected();

  if (!mqttClient.connected()) {
    const unsigned long now = millis();
    if (now - lastReconnectAttemptMs >= 5000UL) {
      lastReconnectAttemptMs = now;
      if (reconnectMqtt()) {
        lastReconnectAttemptMs = 0;
      }
    }
  } else {
    mqttClient.loop();

    const unsigned long now = millis();
    if (now - lastPublishMs >= PUBLISH_INTERVAL_MS) {
      lastPublishMs = now;
      publishTelemetry();
    }
  }
}
