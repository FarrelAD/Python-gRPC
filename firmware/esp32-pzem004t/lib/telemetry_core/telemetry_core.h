#pragma once

#include <cstddef>
#include <cstdint>

namespace telemetry_core {

struct TelemetryReading {
  double voltage;
  double current;
  double active_power;
  double energy;
  double frequency;
  double power_factor;
  int64_t timestamp_unix_ms;
};

bool isValidReading(const TelemetryReading& reading);
bool buildTelemetryTopic(char* buffer, std::size_t buffer_size, const char* topic_prefix,
                         const char* device_id);
int64_t timevalToUnixMs(int64_t seconds, int64_t microseconds);
std::size_t serializeTelemetryJson(const TelemetryReading& reading, const char* device_id,
                                   const char* device_type, char* buffer, std::size_t buffer_size);

}  // namespace telemetry_core
