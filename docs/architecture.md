# Architecture & System Design

## Executive Summary

`Python-gRPC` is a multi-tier IoT telemetry pipeline simulating **PZEM-004t** AC power meter readings from edge microcontrollers through an **Eclipse Mosquitto** MQTT broker into an async **gRPC Collector** backed by **PostgreSQL 18**. External web, mobile, and dashboard consumers interact with the system through a **FastAPI REST-to-gRPC Gateway**, fronted by a **Caddy** HTTPS reverse proxy in production.

![Python-gRPC — PZEM-004t Microservices Architecture](assets/architecture.svg)

---

## Layered Architecture & Network Isolation

Docker Compose isolates traffic across two bridge networks defined in [`compose.yaml`](../compose.yaml):

| Tier | Network | Service | Port(s) | Role |
|---|---|---|---|---|
| **Edge** | `edge-tier-network` | `mqtt-sensor-node` (`dev`/`staging` profile) | — | Simulates ESP32 + PZEM-004T publishing JSON over MQTT |
| **Edge / Bridge** | `edge-tier-network` + `cloud-tier-network` | `mqtt-broker` (`eclipse-mosquitto:2.0`) | `1883` | Receives `devices/+/telemetry` messages and fans out to subscribers |
| **Cloud** | `cloud-tier-network` + `edge-tier-network` | `collector-service` (`apps/collector`) | `50051` | Embeds resilient `paho-mqtt` consumer, gRPC HTTP/2 server, and Pub/Sub hub |
| **Cloud (Init)** | `cloud-tier-network` | `collector-migrate` | — | One-shot Alembic init job (`alembic upgrade head`) before collector starts |
| **Persistence** | `cloud-tier-network` | `postgres` (`postgres:18-alpine`) | `5432` | Stores telemetry readings (`postgres_data` volume) via async SQLAlchemy + `psycopg` |
| **Gateway** | `cloud-tier-network` | `rest-gateway` (`apps/rest_gateway`) | `8000` | FastAPI REST-to-gRPC gateway (`/api/telemetry`, `/health/live`, `/health/ready`) |
| **Ingress (Prod)** | `cloud-tier-network` | `caddy` (`caddy:2.9-alpine` in `compose.prod.yaml`) | `80`, `443` | Automatic TLS termination and reverse proxy to `rest-gateway:8000` |

### Environment Profiles

- **Base (`compose.yaml`)**: Defines all core services, health checks, and `edge-tier` / `cloud-tier` network isolation.
- **Local Development (`compose.override.yaml`)**: Adds `develop.watch` hot-reload rules for `collector-service`, `rest-gateway`, and `mqtt-sensor-node`.
- **Production (`compose.prod.yaml`)**: Binds `rest-gateway` to `127.0.0.1:8000` and exposes public HTTPS traffic exclusively through `caddy` using [`Caddyfile`](../Caddyfile).

---

## Telemetry & Request Sequence Flows

The following sequence diagram illustrates both the **IoT ingestion path** (edge to database) and the **REST-to-gRPC query/command path** (consumer to collector):

```mermaid
sequenceDiagram
    autonumber
    participant ESP32 as "ESP32 Sensor (mqtt_sensor_node)"
    participant Broker as "Eclipse Mosquitto (:1883)"
    participant Collector as "Collector Service (:50051)"
    participant PG as "PostgreSQL 18 (:5432)"
    participant Caddy as "Caddy Proxy (:443)"
    participant GW as "REST Gateway (:8000)"
    participant Client as "Web / Mobile Client"

    Note over ESP32,PG: Asynchronous IoT Telemetry Ingestion Path
    ESP32->>Broker: "Publish JSON to devices/+/telemetry"
    Broker->>Collector: "Deliver MQTT message (paho-mqtt)"
    Collector->>PG: "INSERT reading (async SQLAlchemy)"
    PG-->>Collector: "Commit OK"
    Collector-->>Collector: "Broadcast to live gRPC Subscribe() streams"

    Note over Client,PG: Synchronous REST-to-gRPC Query Path
    Client->>Caddy: "GET /api/telemetry (HTTPS)"
    Caddy->>GW: "Reverse proxy (HTTP :8000)"
    GW->>Collector: "gRPC GetReadings() over HTTP/2"
    Collector->>PG: "SELECT readings history"
    PG-->>Collector: "Rows"
    Collector-->>GW: "gRPC GetReadingsResponse"
    GW-->>Caddy: "200 OK (JSON)"
    Caddy-->>Client: "200 OK (HTTPS)"
```

---

## Editing the Architecture Diagram

The architecture diagram is maintained as an editable Draw.io source file alongside its rendered SVG:

- **Editable Source**: [`docs/diagrams/architecture.drawio`](diagrams/architecture.drawio)
- **Rendered Output**: [`docs/assets/architecture.svg`](assets/architecture.svg)
- **Service Logos**: [`docs/assets/logos/`](assets/logos/)

### How to Update

1. Open `docs/diagrams/architecture.drawio` using either:
   - **VS Code**: Install the *Draw.io Integration* extension (`hediet.vscode-drawio`) and open the file directly in your editor.
   - **Web / Desktop**: Open [app.diagrams.net](https://app.diagrams.net/) or Draw.io Desktop and load `docs/diagrams/architecture.drawio`.
2. Make your edits (add services, move boxes, update labels or arrows).
3. Export the updated diagram as an **SVG** with embedded images to `docs/assets/architecture.svg` (in Draw.io: `File -> Export as -> SVG...`, ensuring **Include a copy of my diagram** is unchecked or **Embed Images** is enabled so logos render on GitHub).
