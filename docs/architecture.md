# Architecture & System Design

## Executive Summary

`Python-gRPC` is an experimental **multi-building IoT electrical telemetry pipeline** built around **PZEM-004T** AC power meter readings, **MQTT**, **FastAPI**, **PostgreSQL 18**, and **gRPC (HTTP/2)**.

The experiment models **two physically and network-separated places** (multiple **Place 1** buildings reporting to one **Place 2** central platform):

1. **Place 1 — Building Local Network (On-Site, `BLDG-01`, `BLDG-02`, ...)**:
   - Hardware: **ESP32 + Peacefair PZEM-004T** sensor nodes installed at the electrical panel.
   - Local Server (same LAN as ESP32): **Eclipse Mosquitto** MQTT broker (`:1883`), a **Python FastAPI** backend for local ingestion/APIs, and a local **PostgreSQL 18** database storing all on-site telemetry.
   - An outbound **gRPC client/forwarder** (`GrpcOutboundForwarder`) maintains persistent HTTP/2 streams to Place 2: **`ReportReadings`** (client-streaming) to drain the PostgreSQL outbox after outages, **`StreamTelemetry`** (bidi-streaming) for live readings, and **`BuildingControl`** (bidi-streaming) to receive downlink commands behind NAT/firewalls.
2. **Place 2 — Central Multi-Building Platform (Outside Network / Cloud)**:
   - Central service outside the building networks running an embedded **gRPC Server** (`:50051`) with **per-building Bearer tokens** (`GRPC_BUILDING_TOKENS` + `x-building-id`), aggregating fleet telemetry across buildings (`/api/buildings`), dispatching downlink commands (`POST /api/buildings/{building_id}/commands`), and serving REST/SSE APIs to **Web / Mobile client applications**.

> [!NOTE]
> **Dual Reverse Proxy, Auth, Outbox & Separate Migrations**:
> - **Dual Caddy ([`compose.prod.yaml`](../compose.prod.yaml))**: Place 1 uses `onsite-caddy` ([`infrastructure/caddy/Caddyfile.onsite`](../infrastructure/caddy/Caddyfile.onsite), `--profile site`) with `tls internal` for same-origin LAN monitoring, while Place 2 uses `caddy` ([`infrastructure/caddy/Caddyfile.external`](../infrastructure/caddy/Caddyfile.external), `--profile external`) for public HTTPS (`external-service:8080`) **and** gRPC-over-TLS (`h2c://external-service:50051`).
> - **Authentication**: Place 1 → Place 2 gRPC uses `GRPC_AUTH_TOKEN` (`authorization: Bearer` metadata validated by `ServerAuthInterceptor` with `hmac.compare_digest`), and `/api/*` endpoints support `API_AUTH_TOKEN` (`Bearer` / `X-API-Key`).
> - **Outbox & Retries**: `onsite-fastapi` uses `tenacity` jittered exponential backoff + a PostgreSQL `synced_at` outbox so unsent readings survive container restarts.
> - **Separate Migrations**: Place 1 (`alembic.onsite.ini` → `migrations/onsite/`) and Place 2 (`alembic.external.ini` → `migrations/external/`) evolve independently.

![Python-gRPC — PZEM-004t Microservices Architecture](assets/architecture.svg)

---

## Target 2-Site Architecture & Network Isolation

```mermaid
flowchart LR
    subgraph Place1["Place 1: Building Local Network (building-local-network)"]
        direction LR
        ESP["ESP32 + PZEM-004T<br/>(Hardware / Simulator)"] -->|MQTT :1883| Broker["Eclipse Mosquitto"]
        Broker -->|MQTT| FastAPI["On-Site FastAPI<br/>+ gRPC Forwarder"]
        FastAPI -->|async SQLAlchemy| PG[("Local PostgreSQL 18<br/>:5432")]
        OC["onsite-caddy<br/>(LAN HTTPS tls internal)"] -->|"/api/* & /docs"| FastAPI
    end

    subgraph Place2["Place 2: Outside Network (external-network)"]
        direction LR
        Ext["External Service<br/>(gRPC h2c :50051 + FastAPI :8080)"]
        Caddy["Caddy Proxy<br/>(HTTPS + gRPC TLS)"]
        Client["Web / Mobile App"]
        Ext <--> Caddy
        Caddy <-->|HTTPS| Client
    end

    FastAPI ==>|"gRPC Outbound Push (TLS / HTTP/2)<br/>ReportReading"| Caddy
```

### Service Placement & Responsibilities

| Place / Network | Service | Port(s) | Role |
|---|---|---|---|
| **Place 1** (`building-local-network`) | `esp32-pzem004t` / `mqtt-sensor-node` | — | Reads PZEM-004T metrics and publishes JSON to `devices/<id>/telemetry` over MQTT |
| **Place 1** (`building-local-network`) | `mqtt-broker` (`eclipse-mosquitto:2.0`) | `1883` | Local LAN MQTT broker receiving ESP32 telemetry |
| **Place 1** (`building-local-network`) | `onsite-fastapi` | `8000` | Local FastAPI server: ingests MQTT, persists to local PostgreSQL, exposes local LAN API, and pushes outbound via gRPC |
| **Place 1** (`building-local-network`) | `onsite-migrate` | — | One-shot Alembic init job (`alembic upgrade head`) for Place 1's PostgreSQL |
| **Place 1** (`building-local-network`) | `onsite-postgres` (`postgres:18-alpine`) | `5432` | On-site persistence of telemetry readings (`postgres_data` volume) |
| **Place 2** (`external-network`) | `external-service` | `50051`, `8080` | Receives gRPC telemetry streams from Place 1 and serves REST/SSE endpoints to external clients |
| **Place 2** (`external-network`) | `caddy` (`caddy:2.9-alpine`) | `80`, `443` | Automatic TLS termination and HTTPS reverse proxy for Web / Mobile apps |

---

## Telemetry & Request Sequence Flows (Target 2-Site)

The sequence diagram below shows how telemetry moves from the building's **ESP32** into **local PostgreSQL**, crosses the network boundary via **outbound gRPC**, and reaches **Web / Mobile clients** outside:

```mermaid
sequenceDiagram
    autonumber
    participant ESP32 as "ESP32 + PZEM-004T (Place 1)"
    participant Broker as "Mosquitto :1883 (Place 1)"
    participant LocalAPI as "On-Site FastAPI (Place 1)"
    participant PG as "Local PostgreSQL :5432 (Place 1)"
    participant ExtSvc as "External Service :50051 (Place 2)"
    participant Caddy as "Caddy Proxy :443 (Place 2)"
    participant Client as "Web / Mobile App"

    Note over ESP32,PG: Place 1 — On-Site Ingestion & Local Storage
    ESP32->>Broker: "Publish JSON to devices/+/telemetry"
    Broker->>LocalAPI: "Deliver MQTT message"
    LocalAPI->>PG: "INSERT reading (async SQLAlchemy)"
    PG-->>LocalAPI: "Commit OK"

    Note over LocalAPI,ExtSvc: Cross-Network Transfer (Outbound gRPC Streaming, NAT-Friendly)
    LocalAPI->>ExtSvc: "gRPC ReportReadings() outbox catch-up / StreamTelemetry() live bidi stream"
    ExtSvc-->>LocalAPI: "gRPC BatchSummary / per-reading Ack"
    ExtSvc-->>LocalAPI: "gRPC BuildingControl() downlink commands (e.g. SET_SAMPLE_INTERVAL)"
    LocalAPI->>ExtSvc: "gRPC CommandAck"

    Note over Client,ExtSvc: Place 2 — External Client Consumption
    Client->>Caddy: "GET /api/telemetry or SSE stream (HTTPS)"
    Caddy->>ExtSvc: "Reverse proxy (HTTP)"
    ExtSvc-->>Caddy: "200 OK (JSON / SSE)"
    Caddy-->>Client: "200 OK (HTTPS)"
```

---

## Compose Files & Environment Profiles

- **2-Site Stack ([`compose.yaml`](../compose.yaml))**: Runs the full 2-site implementation (`mqtt-broker`, `onsite-postgres`, `onsite-migrate`, `onsite-fastapi`, `external-postgres`, `external-migrate`, `external-service`, and `dev` profile `mqtt-sensor-node`).
- **Local Development ([`compose.override.yaml`](../compose.override.yaml))**: Adds `develop.watch` hot-reload rules.
- **Production ([`compose.prod.yaml`](../compose.prod.yaml))**: Adds site-scoped Caddy ingress proxies (`--profile site` using [`infrastructure/caddy/Caddyfile.onsite`](../infrastructure/caddy/Caddyfile.onsite) on Place 1; `--profile external` using [`infrastructure/caddy/Caddyfile.external`](../infrastructure/caddy/Caddyfile.external) on Place 2).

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
