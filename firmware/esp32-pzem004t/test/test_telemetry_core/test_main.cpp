#include <ArduinoJson.h>
#include <unity.h>

#include <cmath>
#include <limits>

#include "telemetry_core.h"

using telemetry_core::buildTelemetryTopic;
using telemetry_core::isValidReading;
using telemetry_core::serializeTelemetryJson;
using telemetry_core::TelemetryReading;
using telemetry_core::timevalToUnixMs;

void setUp() {}
void tearDown() {}

static TelemetryReading makeValidReading() {
  return TelemetryReading{
      229.8, 1.45, 330.2, 12.4, 50.0, 0.99, 1735610000123LL,
  };
}

void test_valid_reading_is_accepted() {
  const TelemetryReading r = makeValidReading();
  TEST_ASSERT_TRUE(isValidReading(r));
}

void test_nan_fields_are_rejected() {
  const double qnan = std::numeric_limits<double>::quiet_NaN();
  for (int field = 0; field < 6; ++field) {
    TelemetryReading r = makeValidReading();
    switch (field) {
      case 0:
        r.voltage = qnan;
        break;
      case 1:
        r.current = qnan;
        break;
      case 2:
        r.active_power = qnan;
        break;
      case 3:
        r.energy = qnan;
        break;
      case 4:
        r.frequency = qnan;
        break;
      default:
        r.power_factor = qnan;
        break;
    }
    TEST_ASSERT_FALSE(isValidReading(r));
  }
}

void test_out_of_range_values_are_rejected() {
  TelemetryReading r = makeValidReading();
  r.frequency = 44.9;
  TEST_ASSERT_FALSE(isValidReading(r));

  r = makeValidReading();
  r.frequency = 65.1;
  TEST_ASSERT_FALSE(isValidReading(r));

  r = makeValidReading();
  r.voltage = 1000.1;
  TEST_ASSERT_FALSE(isValidReading(r));

  r = makeValidReading();
  r.current = -0.1;
  TEST_ASSERT_FALSE(isValidReading(r));

  r = makeValidReading();
  r.active_power = -1.0;
  TEST_ASSERT_FALSE(isValidReading(r));

  r = makeValidReading();
  r.power_factor = 1.01;
  TEST_ASSERT_FALSE(isValidReading(r));
}

void test_build_telemetry_topic() {
  char topic[64];
  TEST_ASSERT_TRUE(buildTelemetryTopic(topic, sizeof(topic), "devices", "ESP32-PZEM-01"));
  TEST_ASSERT_EQUAL_STRING("devices/ESP32-PZEM-01/telemetry", topic);

  char tiny[10];
  TEST_ASSERT_FALSE(buildTelemetryTopic(tiny, sizeof(tiny), "devices", "ESP32-PZEM-01"));
  TEST_ASSERT_FALSE(buildTelemetryTopic(topic, sizeof(topic), "", "ESP32-PZEM-01"));
}

void test_timeval_to_unix_ms() {
  TEST_ASSERT_EQUAL_INT64(0, timevalToUnixMs(1000L, 0L));
  TEST_ASSERT_EQUAL_INT64(1735610000123LL, timevalToUnixMs(1735610000L, 123456L));
}

void test_serialize_telemetry_json_matches_contract() {
  const TelemetryReading r = makeValidReading();
  char buf[256];
  const size_t len = serializeTelemetryJson(r, "ESP32-PZEM-01", "PZEM-004T", buf, sizeof(buf));
  TEST_ASSERT_GREATER_THAN_UINT32(0, static_cast<uint32_t>(len));

  JsonDocument parsed;
  const DeserializationError err = deserializeJson(parsed, buf);
  TEST_ASSERT_EQUAL(DeserializationError::Ok, err.code());
  TEST_ASSERT_EQUAL_STRING("ESP32-PZEM-01", parsed["device_id"].as<const char*>());
  TEST_ASSERT_EQUAL_STRING("PZEM-004T", parsed["device_type"].as<const char*>());
  TEST_ASSERT_EQUAL_INT64(1735610000123LL, parsed["timestamp_unix_ms"].as<int64_t>());
  TEST_ASSERT_DOUBLE_WITHIN(0.01, 229.8, parsed["voltage"].as<double>());
  TEST_ASSERT_DOUBLE_WITHIN(0.01, 1.45, parsed["current"].as<double>());
  TEST_ASSERT_DOUBLE_WITHIN(0.01, 330.2, parsed["active_power"].as<double>());
  TEST_ASSERT_DOUBLE_WITHIN(0.01, 12.4, parsed["energy"].as<double>());
  TEST_ASSERT_DOUBLE_WITHIN(0.01, 50.0, parsed["frequency"].as<double>());
  TEST_ASSERT_DOUBLE_WITHIN(0.001, 0.99, parsed["power_factor"].as<double>());

  char tiny[16];
  TEST_ASSERT_EQUAL_UINT32(0, static_cast<uint32_t>(serializeTelemetryJson(
                                  r, "ESP32-PZEM-01", "PZEM-004T", tiny, sizeof(tiny))));
}

int main(int argc, char** argv) {
  (void)argc;
  (void)argv;
  UNITY_BEGIN();
  RUN_TEST(test_valid_reading_is_accepted);
  RUN_TEST(test_nan_fields_are_rejected);
  RUN_TEST(test_out_of_range_values_are_rejected);
  RUN_TEST(test_build_telemetry_topic);
  RUN_TEST(test_timeval_to_unix_ms);
  RUN_TEST(test_serialize_telemetry_json_matches_contract);
  return UNITY_END();
}
