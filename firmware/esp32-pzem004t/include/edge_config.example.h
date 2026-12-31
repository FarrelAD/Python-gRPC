#pragma once

// Copy this file to `include/config.h` and fill in your local credentials.
// `include/config.h` is gitignored so secrets are never committed.

// Wi-Fi credentials
#define WIFI_SSID "your-wifi-ssid"
#define WIFI_PASSWORD "your-wifi-password"

// MQTT broker on the same network as the collector
#define MQTT_BROKER_HOST "192.168.1.100"
#define MQTT_BROKER_PORT 1883
#define MQTT_USERNAME "telemetry"
#define MQTT_PASSWORD "change-me"

// Set to 1 to enable TLS (e.g., port 8883) and provide MQTT_CA_CERT below
#define MQTT_USE_TLS 0
// static const char MQTT_CA_CERT[] PROGMEM = R"EOF(
// -----BEGIN CERTIFICATE-----
// ...
// -----END CERTIFICATE-----
// )EOF";

// Edge device identity & MQTT topic prefix (devices/<DEVICE_ID>/telemetry)
#define DEVICE_ID "ESP32-PZEM-01"
#define MQTT_TOPIC_PREFIX "devices"

// PZEM-004T v3.0 UART pins (ESP32-D0WD-V3 Serial2 default: RX=16, TX=17)
#define PZEM_RX_PIN 16
#define PZEM_TX_PIN 17

// Telemetry publishing interval and NTP time sync
#define PUBLISH_INTERVAL_MS 1000UL
#define NTP_SERVER "pool.ntp.org"
