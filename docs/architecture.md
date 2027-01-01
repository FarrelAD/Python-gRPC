# Architecture & System Design

## Executive Summary

**Multi-Building Energy Monitoring (`multi-building-energy-monitoring`)** is an [OyiVolt](https://github.com/OyiVolt) IT & Electrical Engineering proof-of-concept implementing a **multi-building IoT electrical telemetry & energy monitoring (MBEM) system** built around **PZEM-004T** AC power meter readings, **MQTT**, **FastAPI**, **PostgreSQL 18**, and **gRPC (HTTP/2)** as the Site-to-Central data transfer protocol.

The architecture models **two physically and network-separated tiers** (multiple **Site** buildings reporting to one **Central** multi-building platform):

1. **Site — Building Local Network (`BLDG-01`, `BLDG-02`, ...)**:
   - Hardware: **ESP32 + Peacefair PZEM-004T** sensor nodes installed at the electrical panel.
   - Site Server (same LAN as ESP32): **Eclipse Mosquitto** MQTT broker (`:1883`), a **Python FastAPI** backend (`site_service`) for local ingestion/APIs, and a local **PostgreSQL 18** database storing all site telemetry.
   - An outbound **gRPC client/forwarder** (`GrpcOutboundForwarder`) maintains persistent HTTP/2 streams to Central: **`ReportReadings`** (client-streaming) to drain the PostgreSQL outbox after outages, **`StreamTelemetry`** (bidi-streaming) for live readings, and **`BuildingControl`** (bidi-streaming) to receive downlink commands behind NAT/firewalls.
   - A periodic **REST sync worker** (`run_site_user_sync`) pulls authorized user snapshots (`GET /api/internal/users-sync`) from Central over HTTPS (`CENTRAL_HTTP_URL`) so building logins remain resilient during WAN outages.
2. **Central — HQ / Multi-Building Platform (`central_service`)**:
   - Central service at company HQ or a remote data center running an embedded **gRPC Server** (`:50051`) with **per-building Bearer tokens** (`GRPC_BUILDING_TOKENS` + `x-building-id`), aggregating fleet telemetry across buildings (`/api/buildings`), dispatching downlink commands (`POST /api/buildings/{building_id}/commands`), and serving REST/SSE APIs to **Web / Mobile client applications**.

> [!NOTE]
> **Dual Reverse Proxy, Auth, Outbox & Separate Migrations**:
> - **Dual Caddy ([`compose.prod.yaml`](../compose.prod.yaml))**: Site uses `site-caddy` ([`infrastructure/caddy/Caddyfile.site`](../infrastructure/caddy/Caddyfile.site), `--profile site`) with `tls internal` for same-origin LAN monitoring, while Central uses `central-caddy` ([`infrastructure/caddy/Caddyfile.central`](../infrastructure/caddy/Caddyfile.central), `--profile central`) for public HTTPS (`central-service:8080`) **and** gRPC-over-TLS (`h2c://central-service:50051`).
> - **Authentication**: Site → Central gRPC uses `GRPC_AUTH_TOKEN` (`authorization: Bearer` metadata validated by `ServerAuthInterceptor` with `hmac.compare_digest`), and `/api/*` endpoints support `API_AUTH_TOKEN` (`Bearer` / `X-API-Key`).
> - **Outbox & Retries**: `site-service` uses `tenacity` jittered exponential backoff + a PostgreSQL `synced_at` outbox so unsent readings survive container restarts.
> - **Separate Migrations**: Site (`alembic.site.ini` → `migrations/site/`) and Central (`alembic.central.ini` → `migrations/central/`) evolve independently.

![OyiVolt MBEM — PZEM-004t Microservices Architecture](assets/logical-architecture.svg)

---

## Physical Architecture & Deployment Boundaries

While the diagram above shows the **logical Docker Compose service topology** (containers, internal DNS aliases, and protocol flows), the diagram below—modeled after **Cisco Packet Tracer's Physical Workspace**—shows **where hardware physically lives** across rooms, racks, physical cabling/RF media, and site boundaries:

![OyiVolt MBEM — Physical Architecture & Deployment Boundaries](assets/physical-architecture.svg)

| Physical Space / Boundary | Physical Hardware & Mounting | Physical Media & Security Perimeter |
|---|---|---|
| **Room 1: Electrical Room (MDP)** | `230V AC Breaker Panel` + `100A Split-Core CT` → `PZEM-004T v3.0` (DIN-rail) → `ESP32-D0WD-V3` (low-voltage junction box) | `230V AC` + CT leads → `4-Pin UART (3.3V)` via `5V→3.3V` level shifter; optocoupler **HV / LV isolation** |
| **Room 2: Corridor / Office Floor** | Ceiling `Wi-Fi AP` + `Facility Operator` laptop/tablet | `2.4 GHz Wi-Fi RF` (802.11n/ac) inside the building |
| **Room 3: Server Closet (MDF Rack)** | `Site Server` (Mini-PC / RPi5 + SSD + UPS) + `Building Switch & NAT Router` + `4G LTE Modem / Gateway` | `Cat6 Ethernet` between AP, Switch/Router, Site Server, and 4G Modem; **NAT / Firewall (zero inbound ports)** |
| **4G LTE Carrier / WAN** | Cellular telecom network linking `BLDG-01`, `BLDG-02`, ... to the Central facility | `4G LTE WAN` cellular uplink across untrusted carrier infrastructure |
| **HQ / Data Center (`Rack-01`)** | `Central Perimeter Firewall` + `Central Server / VPS` (NVMe / RAID) | `Cat6 / SFP+` top-of-rack cabling; UFW allows only `:80 / :443` |
| **Remote User Sites** | HQ Laptop / Mobile devices | `4G/5G Cellular` or public broadband → ISP WAN → Data Center |

---

## Target Site & Central Architecture & Network Isolation

```mermaid
flowchart LR
    subgraph Site["Site: Building Local Network (site-network)"]
        direction LR
        ESP["ESP32 + PZEM-004T<br/>(Sensor Node)"] -->|MQTT :1883| Broker["Eclipse Mosquitto"]
        Broker -->|MQTT| FastAPI["Site Service<br/>+ gRPC Forwarder"]
        FastAPI -->|async SQLAlchemy| PG[("Site PostgreSQL 18<br/>:5432")]
        OC["site-caddy<br/>(LAN HTTPS tls internal)"] -->|"/api/* & /docs"| FastAPI
    end

    subgraph Central["Central: HQ / Multi-Building Platform (central-network)"]
        direction LR
        Ext["Central Service<br/>(gRPC h2c :50051 + FastAPI :8080)"]
        Caddy["central-caddy<br/>(HTTPS + gRPC TLS)"]
        Client["Web / Mobile App"]
        Ext <--> Caddy
        Caddy <-->|HTTPS| Client
    end

    FastAPI ==>|"gRPC Outbound Push (TLS / HTTP/2)<br/>StreamTelemetry · ReportReadings · BuildingControl"| Caddy
    FastAPI -.->|"REST HTTPS (every 60s)<br/>GET /api/internal/users-sync"| Caddy
```

### Service Placement & Responsibilities

| Tier / Network | Service | Port(s) | Role |
|---|---|---|---|
| **Site** (`site-network`) | `esp32-pzem004t` / `mqtt-sensor-node` | — | Reads PZEM-004T metrics and publishes JSON to `devices/<id>/telemetry` over MQTT |
| **Site** (`site-network`) | `mqtt-broker` (`eclipse-mosquitto:2.0`) | `1883` | Local LAN MQTT broker receiving ESP32 telemetry |
| **Site** (`site-network`) | `site-service` | `8000` | Local FastAPI server: ingests MQTT, persists to Site PostgreSQL, exposes local LAN API, and pushes outbound via gRPC |
| **Site** (`site-network`) | `site-migrate` | — | One-shot Alembic init job (`alembic upgrade head`) for Site PostgreSQL |
| **Site** (`site-network`) | `site-postgres` (`postgres:18-alpine`) | `5432` | Site persistence of telemetry readings (`site_postgres_data` volume) |
| **Central** (`central-network`) | `central-service` | `50051`, `8080` | Receives gRPC telemetry streams from Sites and serves REST/SSE endpoints to external clients |
| **Central** (`central-network`) | `central-caddy` (`caddy:2.11-alpine`) | `80`, `443` | Automatic TLS termination and HTTPS reverse proxy for Web / Mobile apps |

---

## Telemetry & Request Sequence Flows (Target 2-Site)

The sequence diagram below shows how telemetry moves from the building's **ESP32** into **local PostgreSQL**, crosses the network boundary via **outbound gRPC**, and reaches **Web / Mobile clients** outside:

```mermaid
sequenceDiagram
    autonumber
    participant ESP32 as "ESP32 + PZEM-004T (Sensor Node)"
    participant Broker as "Mosquitto :1883 (Site)"
    participant LocalAPI as "Site Service (Site)"
    participant PG as "Site PostgreSQL :5432 (Site)"
    participant ExtSvc as "Central Service :50051 (Central)"
    participant Caddy as "Caddy Proxy :443 (Central)"
    participant Client as "Web / Mobile App"

    Note over ESP32,PG: Site — Local Ingestion & Storage
    ESP32->>Broker: "Publish JSON to devices/+/telemetry"
    Broker->>LocalAPI: "Deliver MQTT message"
    LocalAPI->>PG: "INSERT reading (async SQLAlchemy)"
    PG-->>LocalAPI: "Commit OK"

    Note over LocalAPI,ExtSvc: Cross-Network Transfer (Outbound gRPC Streaming, NAT-Friendly)
    LocalAPI->>ExtSvc: "gRPC ReportReadings() outbox catch-up / StreamTelemetry() live bidi stream"
    ExtSvc-->>LocalAPI: "gRPC BatchSummary / per-reading Ack"
    ExtSvc-->>LocalAPI: "gRPC BuildingControl() downlink commands (e.g. SET_SAMPLE_INTERVAL)"
    LocalAPI->>ExtSvc: "gRPC CommandAck"

    Note over LocalAPI,ExtSvc: Cross-Network Control Plane (Periodic REST HTTPS)
    LocalAPI->>ExtSvc: "GET /api/internal/users-sync?building_id=... (every 60s)"
    ExtSvc-->>LocalAPI: "200 OK (UserRecord[] snapshot)"

    Note over Client,ExtSvc: Central — Client Consumption
    Client->>Caddy: "GET /api/telemetry or SSE stream (HTTPS)"
    Caddy->>ExtSvc: "Reverse proxy (HTTP)"
    ExtSvc-->>Caddy: "200 OK (JSON / SSE)"
    Caddy-->>Client: "200 OK (HTTPS)"
```

---

## Protocol Selection Rationale (Hybrid gRPC + REST)

Rather than forcing every cross-site interaction onto gRPC, the platform intentionally splits **Site ↔ Central** communication by workload characteristics:

| Channel | Protocol | Why This Protocol |
|---|---|---|
| **Live Telemetry (`StreamTelemetry`)** | **gRPC** (bidi-streaming, HTTP/2 + Protobuf) | Continuous 1Hz+ sensor readings with per-reading `Ack`s over a single multiplexed HTTP/2 stream; avoids per-reading HTTP request/header overhead. |
| **Outbox Catch-Up (`ReportReadings`)** | **gRPC** (client-streaming, HTTP/2 + Protobuf) | Drains buffered PostgreSQL outbox batches (`100` rows/stream) after 4G LTE WAN outages with compact binary framing. |
| **Downlink Control (`BuildingControl`)** | **gRPC** (bidi-streaming, HTTP/2 + Protobuf) | Outbound-initiated persistent stream lets Central push commands (`PING`, `SET_SAMPLE_INTERVAL`, `THRESHOLD_ALERT`) behind NAT/firewalls with **zero inbound ports**. |
| **User Snapshot Sync (`/api/internal/users-sync`)** | **REST / HTTPS** (`httpx.AsyncClient`) | Low-frequency (every 60s) small JSON payload; avoids Protobuf schema coupling and works natively over standard Caddy HTTPS (`CENTRAL_HTTP_URL`). |
| **ESP32 ↔ Site Broker** | **MQTT** (`:1883`) | Lightweight IoT pub/sub tailored for constrained microcontrollers on the building LAN. |
| **Web / Mobile PWA ↔ Backends** | **REST + SSE** | Browser-native JSON APIs and `EventSource` live updates without requiring gRPC-Web proxies. |

---

## Compose Files & Environment Profiles

- **Site & Central Stack ([`compose.yaml`](../compose.yaml))**: Runs the full stack (`mqtt-broker`, `site-postgres`, `site-migrate`, `site-service`, `central-postgres`, `central-migrate`, `central-service`, and `dev` profile `mqtt-sensor-node`).
- **Local Development ([`compose.override.yaml`](../compose.override.yaml))**: Adds `develop.watch` hot-reload rules.
- **Production ([`compose.prod.yaml`](../compose.prod.yaml))**: Adds tier-scoped Caddy ingress proxies (`--profile site` using [`infrastructure/caddy/Caddyfile.site`](../infrastructure/caddy/Caddyfile.site) on Site; `--profile central` using [`infrastructure/caddy/Caddyfile.central`](../infrastructure/caddy/Caddyfile.central) on Central).

---

## Editing the Architecture Diagram

The architecture diagrams are maintained as editable Draw.io source files alongside their rendered SVGs:

- **Logical / Software Architecture**: [`docs/diagrams/logical-architecture.drawio`](diagrams/logical-architecture.drawio) → [`docs/assets/logical-architecture.svg`](assets/logical-architecture.svg)
- **Physical / Deployment Architecture**: [`docs/diagrams/physical-architecture.drawio`](diagrams/physical-architecture.drawio) → [`docs/assets/physical-architecture.svg`](assets/physical-architecture.svg)
- **Service Logos**: [`docs/assets/logos/`](assets/logos/)

### How to Update

1. Open `docs/diagrams/logical-architecture.drawio` or `docs/diagrams/physical-architecture.drawio` using either:
   - **VS Code**: Install the *Draw.io Integration* extension (`hediet.vscode-drawio`) and open the file directly in your editor.
   - **Web / Desktop**: Open [app.diagrams.net](https://app.diagrams.net/) or Draw.io Desktop and load the `.drawio` file.
2. Make your edits (add services, move boxes, update labels or arrows) and validate with `python .agents/skills/drawio-architecture-style/scripts/validate_drawio.py <file.drawio>`.
3. Export the updated diagram as a light-theme **SVG** with embedded images to `docs/assets/` (e.g. `draw.io.exe --export --format svg --theme light --border 32 --embed-svg-images --output docs/assets/physical-architecture.svg docs/diagrams/physical-architecture.drawio`).
