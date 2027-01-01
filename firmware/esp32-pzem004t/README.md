# ESP32-D0WD-V3 + PZEM-004T Edge Firmware (PlatformIO)

Real hardware edge node for the OyiVolt MBEM (Multi-Building Energy Monitoring) system. Reads electrical metrics from a **Peacefair PZEM-004T v3.0** over `Serial2` (Modbus RTU) and publishes JSON readings to an authenticated MQTT broker on `devices/<DEVICE_ID>/telemetry`.

## Wiring (ESP32-D0WD-V3 ↔ PZEM-004T v3.0)

| PZEM-004T v3.0 Pin | ESP32 Pin | Notes |
|---|---|---|
| `5V` | `VIN` / `5V` | Powers the PZEM-004T optocouplers |
| `GND` | `GND` | Common ground |
| `TX` | `GPIO 16` (`RX2`) | **Use a 5V→3.3V level shifter or 1kΩ/2kΩ voltage divider** |
| `RX` | `GPIO 17` (`TX2`) | Works at 3.3V or via level shifter |

> **Safety:** Never touch the PZEM-004T PCB while connected to AC mains. ESP32 GPIOs are **3.3V only** (not 5V tolerant).

## Configuration

1. Copy the template header:
   ```powershell
   Copy-Item include/edge_config.example.h include/edge_config.h
   ```
2. Edit `include/edge_config.h` with your Wi-Fi credentials, MQTT broker IP/port, and `MQTT_USERNAME` / `MQTT_PASSWORD`. (`include/edge_config.h` is gitignored.)

## Build, Flash & Monitor (`COM16`)

```powershell
# Build firmware
pio run -d firmware/esp32-pzem004t -e esp32dev

# Flash to ESP32-D0WD-V3 on COM16 and open serial monitor
pio run -d firmware/esp32-pzem004t -e esp32dev -t upload -t monitor
```

## Code Quality & Unit Tests

```powershell
# Host-side C++ unit tests (Unity, no hardware required)
pio test -d firmware/esp32-pzem004t -e native

# Static analysis (cppcheck)
pio check -d firmware/esp32-pzem004t -e esp32dev --fail-on-defect=medium

# Format check (clang-format)
clang-format --dry-run --Werror firmware/esp32-pzem004t/src/main.cpp firmware/esp32-pzem004t/lib/telemetry_core/telemetry_core.h firmware/esp32-pzem004t/lib/telemetry_core/telemetry_core.cpp firmware/esp32-pzem004t/test/test_telemetry_core/test_main.cpp
```

## Payload Contract

Publishes JSON matching [`MQTTReadingPayload`](../../src/oyivolt_mbem/core/common/schemas.py) on `devices/<DEVICE_ID>/telemetry`:

```json
{
  "device_id": "ESP32-PZEM-01",
  "device_type": "PZEM-004T",
  "timestamp_unix_ms": 1735610000000,
  "voltage": 229.8,
  "current": 1.45,
  "active_power": 330.2,
  "energy": 12.4,
  "frequency": 50.0,
  "power_factor": 0.99
}
```

When AC mains is disconnected, the PZEM-004T returns `NaN`. The firmware skips publishing those readings so the on-site backend's `45.0–65.0 Hz` frequency validation does not reject them.
