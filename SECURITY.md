# Security Policy

## Supported Versions

This repository is an active proof-of-concept Multi-Building Energy Monitoring (MBEM) project. Security fixes are applied to the latest state of the `main` and `dev` branches.

| Branch / Version | Supported |
| --- | --- |
| `main` (latest) | Yes |
| `dev` (active development) | Yes |

---

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

If you discover a security issue—such as an authentication bypass in `GRPC_AUTH_TOKEN` / `GRPC_BUILDING_TOKENS` / `API_AUTH_TOKEN`, TLS misconfiguration in Caddy or Mosquitto, or an injection/exposure bug—please report it privately via one of the following:

1. **GitHub Private Vulnerability Reporting** (Security tab -> *Report a vulnerability*, when enabled), or
2. **Email**: send details to **farrel.apeiron@gmail.com** with `[SECURITY] OyiVolt-MBEM` in the subject line.

Please include:
- A description of the vulnerability and its potential impact.
- Steps to reproduce or a minimal proof of concept.
- Affected files or components (e.g., `site_service`, `central_service`, `frontend/`, `infrastructure/caddy/`, `firmware/esp32-pzem004t/`).

You can expect an acknowledgment within a few days and coordinated disclosure once a fix is ready.

---

## Hardware & Lab Safety Note

If you are building the physical edge node described in [`firmware/esp32-pzem004t/README.md`](firmware/esp32-pzem004t/README.md):
- The Peacefair **PZEM-004T v3.0** interfaces with **mains AC voltage (110V–230V AC)** on its high-voltage side.
- Always disconnect mains power before wiring, respect high-voltage / low-voltage isolation boundaries, and use the simulated sensor node (`oyivolt_mbem.apps.mqtt_sensor_node`) if you are learning in software only.
