#include "telemetry_core.h"

#include <ArduinoJson.h>

#include <cmath>
#include <cstdio>
#include <limits>

namespace telemetry_core {

bool isValidReading(const TelemetryReading& reading) {
  return std::isfinite(reading.voltage) && reading.voltage >= 0.0 && reading.voltage <= 1000.0 &&
         std::isfinite(reading.current) && reading.current >= 0.0 &&
         std::isfinite(reading.active_power) && reading.active_power >= 0.0 &&
         std::isfinite(reading.energy) && reading.energy >= 0.0 &&
         std::isfinite(reading.frequency) && reading.frequency >= 45.0 &&
         reading.frequency <= 65.0 && std::isfinite(reading.power_factor) &&
         reading.power_factor >= 0.0 && reading.power_factor <= 1.0;
}

bool buildTelemetryTopic(char* buffer, std::size_t buffer_size, const char* topic_prefix,
                         const char* device_id) {
  if (buffer == nullptr || buffer_size == 0) {
    return false;
  }
  buffer[0] = '\0';
  if (topic_prefix == nullptr || topic_prefix[0] == '\0' || device_id == nullptr ||
      device_id[0] == '\0') {
    return false;
  }

  const int length = std::snprintf(buffer, buffer_size, "%s/%s/telemetry", topic_prefix, device_id);
  if (length < 0 || static_cast<std::size_t>(length) >= buffer_size) {
    buffer[0] = '\0';
    return false;
  }
  return true;
}

int64_t timevalToUnixMs(int64_t seconds, int64_t microseconds) {
  constexpr int64_t earliest_valid_unix_time = 1000000000LL;
  if (seconds < earliest_valid_unix_time || microseconds < 0 || microseconds >= 1000000LL ||
      seconds > (std::numeric_limits<int64_t>::max() - microseconds / 1000) / 1000) {
    return 0;
  }
  return seconds * 1000 + microseconds / 1000;
}

std::size_t serializeTelemetryJson(const TelemetryReading& reading, const char* device_id,
                                   const char* device_type, char* buffer, std::size_t buffer_size) {
  if (buffer == nullptr || buffer_size == 0) {
    return 0;
  }
  buffer[0] = '\0';
  if (device_id == nullptr || device_type == nullptr) {
    return 0;
  }

  JsonDocument document;
  document["device_id"] = device_id;
  document["device_type"] = device_type;
  document["timestamp_unix_ms"] = reading.timestamp_unix_ms;
  document["voltage"] = reading.voltage;
  document["current"] = reading.current;
  document["active_power"] = reading.active_power;
  document["energy"] = reading.energy;
  document["frequency"] = reading.frequency;
  document["power_factor"] = reading.power_factor;

  const std::size_t required_size = measureJson(document);
  if (required_size >= buffer_size) {
    return 0;
  }
  const std::size_t serialized_size = serializeJson(document, buffer, buffer_size);
  if (serialized_size != required_size) {
    buffer[0] = '\0';
    return 0;
  }
  return serialized_size;
}

}  // namespace telemetry_core
