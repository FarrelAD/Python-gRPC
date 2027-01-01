# Multi-Building Energy Monitoring (OyiVolt MBEM)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![CI Pipeline](https://github.com/OyiVolt/multi-building-energy-monitoring/actions/workflows/ci.yml/badge.svg)](https://github.com/OyiVolt/multi-building-energy-monitoring/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff/ruff)
[![Pyrefly](https://img.shields.io/badge/Type%20Check-Pyrefly%20Strict-6f42c1.svg)](https://pyrefly.org/)

An open-source **Multi-Building Energy Monitoring (MBEM)** proof-of-concept system by **[OyiVolt](https://github.com/OyiVolt)** (IT & Electrical Engineering collaboration), connecting distributed **ESP32 + Peacefair PZEM-004T** sensor nodes, local building **Site** servers, and a **Central** multi-building platform—using **gRPC (HTTP/2)** instead of REST/HTTP for resilient Site-to-Central telemetry transfer and downlink control.

### Proof-of-Concept Scope (Site & Central Topology)

This project models **two separate places/networks** with three physical tiers (`Sensor Node` → `Site` → `Central`):
1. **Site — Building Local Network (`site-network`)**:
   - `ESP32 + PZEM-004T` **sensor nodes** publish electrical telemetry over **MQTT** (`devices/<id>/telemetry`).
   - A local **Site Server** on the **same network** runs **Python FastAPI** (`site_service`) + **PostgreSQL** to ingest and store telemetry data locally, serve a building LAN dashboard, and push readings outbound over **gRPC**.
2. **Central — HQ / Multi-Building Platform (`central-network`)**:
   - A **Central Service** (`central_service`) at company HQ or a remote data center receives telemetry over **gRPC** (`StreamTelemetry` / `ReportReadings`) from multiple Sites and exposes fleet APIs and dashboards to **web / mobile client apps**.

> For the full Site & Central architecture breakdown, dual-Caddy reverse proxy setup, and sequence flows, see **[docs/architecture.md](docs/architecture.md)**.

## Architecture

### Logical / Docker Compose Topology
![OyiVolt MBEM — PZEM-004t Microservices Architecture](docs/assets/logical-architecture.svg)

### Physical Deployment & Network Boundaries
![OyiVolt MBEM — Physical Architecture & Deployment Boundaries](docs/assets/physical-architecture.svg)

> For the full Site & Central architecture breakdown, network isolation (`site-network` vs. `central-network`), physical boundaries, sequence flows, and instructions on editing [`docs/diagrams/logical-architecture.drawio`](docs/diagrams/logical-architecture.drawio) and [`docs/diagrams/physical-architecture.drawio`](docs/diagrams/physical-architecture.drawio), see **[docs/architecture.md](docs/architecture.md)**.

### Key Features & Patterns Explored

- **Site & Central Microservice Architecture**:
  - **Site (`site_service`)**: Local FastAPI backend on the building LAN that embeds a resilient `paho-mqtt` consumer, persists readings to local **PostgreSQL 18**, serves local LAN monitoring (`/api/devices`, `/api/telemetry`, `/api/telemetry/summary`, `/api/telemetry/live` SSE), and pushes telemetry outbound over **gRPC** using **`tenacity`** jittered retries + a PostgreSQL **`synced_at` transactional outbox**.
  - **Central (`central_service`)**: Central FastAPI backend embedding an async **`grpc.aio.Server`** (`:50051`) to receive pushed telemetry from multiple Sites, persisting to its own **PostgreSQL 18** database and serving Web/Mobile client APIs (`/api/devices`, `/api/telemetry`, `/api/telemetry/summary`, `/api/telemetry/live` SSE).
- **Independent PostgreSQL 18 & Alembic Migrations**:
  - Separate Alembic migration trees (`alembic.site.ini` → `migrations/site/` and `alembic.central.ini` → `migrations/central/`), run by `site-migrate` and `central-migrate` init containers.
- **Security & Dual Reverse Proxy**:
  - **gRPC & REST Auth**: `AuthClientInterceptor` + `ServerAuthInterceptor` (`GRPC_AUTH_TOKEN`, `hmac.compare_digest`) for Site → Central gRPC, plus `API_AUTH_TOKEN` (`Authorization: Bearer` / `X-API-Key`) for `/api/*`.
  - **Dual Caddy**: `infrastructure/caddy/Caddyfile.site` (`tls internal` for Site LAN) and `infrastructure/caddy/Caddyfile.central` (public HTTPS + gRPC-over-TLS `h2c://central-service:50051` for Central).
- **Shared Pub/Sub, Health Probes & Packaging**:
  - Bounded in-process [`TelemetryPubSubHub`](src/oyivolt_mbem/core/common/pubsub.py) for SSE and gRPC `Subscribe()`.
  - Production `/health/live` and `/health/ready` probes with `Cache-Control: no-store`, 2s DB ping timeout, graceful shutdown `503` drain, and Site `degraded` (`200 OK`) mode when MQTT or WAN is temporarily unavailable.
  - Single `pyproject.toml` with per-service optional extras (`site`, `central`, `sensor`).
- **Container Orchestration & Site/Central Ansible IaC**:
  - Multi-file Docker Compose (`compose.yaml`, `compose.override.yaml`, `compose.prod.yaml` with `site` / `central` profiles) plus Ansible roles and playbooks in [`infrastructure/ansible/`](infrastructure/ansible/README.md).

### Site-to-Central Transfer Protocol (gRPC over HTTP/2)

Instead of polling or pushing JSON over REST/HTTP between buildings and HQ, Site-to-Central communication uses **gRPC (HTTP/2)** for persistent streaming, transactional outbox catch-up, and bidirectional downlink commands across NAT/firewalls:

| RPC | Type | Direction | Meaning |
|---|---|---|---|
| `ReportReading` | unary-unary | client → server | Site pushes one reading, gets an `Ack` |
| `ReportReadings` | client-streaming | client ⇉ server | Outbox batch catch-up upload, server replies with a `BatchSummary` |
| `Subscribe` | server-streaming | server ⇉ client | Server streams live readings for a device/building |
| `StreamTelemetry` | bidi-streaming | client ⇄ server | Persistent live telemetry stream, ack per reading |
| `GetReadings` | unary-unary | client → server | Query persisted readings history from PostgreSQL / repository |
| `BuildingControl` | bidi-streaming | server ⇄ client | Central platform pushes downlink `BuildingCommand`s; building replies with `CommandAck` |

### Project layout

```text
.
├── .github/
│   └── workflows/               # CI (ci.yml) & manual GHCR/SSH deploy (deploy.yml)
├── docs/
│   ├── architecture.md          # Detailed 2-site architecture, sequence flows & diagram guide
│   ├── assets/                  # Rendered SVGs, icons, and service logos
│   └── diagrams/                # Editable Draw.io (.drawio) architecture sources
├── firmware/
│   └── esp32-pzem004t/          # PlatformIO ESP32 + PZEM-004T v3.0 MQTT sensor node firmware
│       ├── include/             # Sensor node hardware & network config headers
│       ├── lib/                 # Shared telemetry core library
│       ├── src/                 # Firmware main loop & sensor polling
│       ├── test/                # PlatformIO unit tests
│       └── platformio.ini       # PlatformIO build & board configuration
├── frontend/
│   ├── apps/
│   │   ├── central/             # Central Multi-Building web dashboard (React Router)
│   │   └── site/                # Site building LAN web dashboard (React Router)
│   ├── packages/
│   │   └── shared/              # Shared UI components, API client, schemas & mock server
│   └── pnpm-workspace.yaml      # pnpm monorepo workspace configuration
├── infrastructure/
│   ├── ansible/                 # Site & Central VPS/LAN bootstrap & deployment playbooks
│   └── caddy/                   # Dual-site Caddy configs (Caddyfile.site, Caddyfile.central)
├── migrations/
│   ├── central/                 # Central Alembic migrations (alembic.central.ini)
│   └── site/                    # Site Alembic migrations (alembic.site.ini)
├── scripts/
│   └── gen_proto.py             # Regenerate Python protobuf/gRPC stubs from .proto
├── src/
│   └── oyivolt_mbem/            # Main Python package
│       ├── apps/
│       │   ├── central_service/     # Central: FastAPI + embedded grpc.aio.Server
│       │   │   ├── routers/         # REST & SSE endpoints (admin, buildings, devices, health, telemetry)
│       │   │   └── app.py           # FastAPI + gRPC server factory & lifespan
│       │   ├── mqtt_sensor_node/    # Sensor Node: Simulated ESP32 MQTT sensor node
│       │   │   └── app.py           # Sensor reading & MQTT publishing loop
│       │   └── site_service/        # Site: Building LAN FastAPI + MQTT + Outbox + gRPC Push
│       │       ├── routers/         # Local LAN endpoints (devices, health, telemetry)
│       │       ├── app.py           # FastAPI app factory & lifespan
│       │       └── grpc_forwarder.py # tenacity + outbox outbound gRPC push worker
│       ├── core/
│       │   ├── common/              # Shared auth, config, interceptors, MQTT, Pub/Sub, schemas & servicer
│       │   ├── device/              # PZEM-004T hardware physics simulator
│       │   └── storage/             # Base ORM models, repository protocols & async Alembic runner
│       └── proto/
│           └── pzem_004t.proto      # Authoritative Protobuf / gRPC schema (stubs are gitignored)
├── tests/
│   ├── unit/                    # Fast unit & in-process tests (default pytest run)
│   └── integration/             # Docker Testcontainers integration tests (-m integration)
├── alembic.central.ini          # Central Alembic configuration
├── alembic.site.ini             # Site Alembic configuration
├── compose.yaml                 # Core Site & Central stack (Mosquitto, Site & Central Postgres + FastAPI)
├── compose.override.yaml        # Local dev overrides (develop.watch)
├── compose.prod.yaml            # Production overrides (site/central Caddy profiles)
├── Dockerfile                   # Multi-app container build (SERVICE_EXTRAS arg)
├── pyproject.toml               # Poetry dependencies, CLI entry points & tool configs (Ruff, Pyrefly)
└── .env.example                   # Environment variable template
```

## Requirements

- Python 3.14 (`>=3.14,<3.15`)
- [Poetry](https://python-poetry.org/) (project is Poetry-managed)
- Docker & Docker Compose (optional, for containerized run)

## Setup

```bash
cp .env.example .env
poetry install --all-extras
poetry run python scripts/gen_proto.py
poetry run pre-commit install
```

## Running the Applications

### Option A: Running via Poetry locally

Each service exposes a `[project.scripts]` CLI command (`oyivolt-central`, `oyivolt-site`, `oyivolt-sensor`), or can be invoked via `python -m oyivolt_mbem.apps.<service>`.

#### 1. Start the Central Service (Terminal 1)
```bash
poetry run oyivolt-central --grpc-host 0.0.0.0 --grpc-port 50051 --http-host 0.0.0.0 --http-port 8080
```

#### 2. Start the Site Service (Terminal 2)
```bash
poetry run oyivolt-site --host 0.0.0.0 --port 8000 --mqtt-host localhost --mqtt-port 1883 --central-grpc-target localhost:50051
```
Open your browser at `http://localhost:8000/docs` (Site) or `http://localhost:8080/docs` (Central) to test Swagger UI, or send a cURL request to Site:
```bash
curl -X POST "http://localhost:8000/api/telemetry" \
  -H "Content-Type: application/json" \
  -d '{"device_id": "REST-01", "voltage": 230.2, "current": 2.1, "active_power": 483.4, "energy": 1.2, "frequency": 50.0, "power_factor": 0.99}'
```

#### 3. Run the Simulated ESP32 Sensor Node (Terminal 3)
If you have an MQTT broker running (such as Mosquitto on port 1883):
```bash
# Start Simulated ESP32 reading PZEM-004T and publishing over MQTT
poetry run oyivolt-sensor --broker-host localhost --broker-port 1883 --device-id ESP32-PZEM-01 --count 5
```

### Option B: Running with Docker Compose
Spin up the entire microservice topology (Mosquitto MQTT broker, Site server, and Central Multi-Building Platform):
```bash
# Include dev profile to also run the simulated mqtt-sensor-node
docker compose --profile dev up --build

# Or include multi-building profile to simulate 2 buildings (BLDG-01 & BLDG-02) streaming to Central
docker compose --profile dev --profile multi-building up --build
```

### Option C: Real Hardware Sensor Node (ESP32 + PZEM-004T)
For a production-like sensor node setup, flash the PlatformIO firmware in [`firmware/esp32-pzem004t/`](firmware/esp32-pzem004t/README.md) onto an `ESP32-D0WD-V3` wired to a Peacefair PZEM-004T v3.0, and run Docker Compose **without** `--profile dev` (or point both the ESP32 and `site-service` to your authenticated MQTT broker via `.env` and `firmware/esp32-pzem004t/include/edge_config.h`):
```bash
# Start backend stack without the simulated Python sensor node
docker compose up -d

# Build & flash ESP32 firmware
pio run -d firmware/esp32-pzem004t -t upload -t monitor
```

## Running Tests

```bash
# Fast unit & in-process tests in tests/unit/ (default)
poetry run pytest -v --cov=oyivolt_mbem

# Docker container integration tests in tests/integration/ (requires Docker daemon)
poetry run pytest -m integration -v
```

Tests include **45** fast unit/in-process tests in `tests/unit/` and **3** Docker Testcontainers integration test modules in `tests/integration/`:
- **Unit & in-process (`tests/unit/`)**:
  - Sensor physics and energy accumulation ([`test_device.py`](tests/unit/test_device.py))
  - Pydantic settings and environment configuration ([`test_config.py`](tests/unit/test_config.py))
  - All gRPC streaming patterns and `GetReadings` ([`test_telemetry.py`](tests/unit/test_telemetry.py))
  - Cross-host multi-client pub/sub broadcasting & disconnect resilience ([`test_cross_host.py`](tests/unit/test_cross_host.py))
  - Standard gRPC Health Checking (`grpc.health.v1`) & Interceptors ([`test_health_and_interceptors.py`](tests/unit/test_health_and_interceptors.py))
  - Site ↔ Central `site_service` ↔ `central_service` gRPC push, `tenacity` + outbox recovery, client endpoints, health probes, and auth ([`test_two_site_services.py`](tests/unit/test_two_site_services.py))
  - Simulated ESP32 MQTT pub/sub ingestion into `DeviceTelemetryServicer` ([`test_mqtt_pipeline.py`](tests/unit/test_mqtt_pipeline.py))
  - Telemetry repository & storage layer ([`test_storage.py`](tests/unit/test_storage.py))
- **Integration (`tests/integration/`, requires Docker)**:
  - Real Eclipse Mosquitto broker ingestion ([`test_mqtt_broker_integration.py`](tests/integration/test_mqtt_broker_integration.py))
  - Real PostgreSQL 18 + Alembic migrations & repository persistence ([`test_postgres_integration.py`](tests/integration/test_postgres_integration.py))
  - Full Compose-style end-to-end pipeline ([`test_compose_e2e.py`](tests/integration/test_compose_e2e.py))

## Python 3.14 Testing & Docker Builds

The project is pinned to **Python 3.14**.

### 1. Automated Testing with Tox
We use [Tox](https://tox.wiki/) to run isolated test suites against Python 3.14:
```bash
# Run tests against Python 3.14
poetry run tox -e py314

# Run linting or type checking via Tox
poetry run tox -e lint
poetry run tox -e typecheck
```

### 2. Docker Builds
The container runtime defaults to Python 3.14:
```bash
# Default build (Python 3.14)
docker build -t oyivolt-mbem:3.14 .

# Or using Docker Compose:
docker compose build
```

## Code Formatting, Linting & Pre-commit

Ruff is used for ultra-fast linting and code formatting:
```bash
# Check for lint violations
poetry run ruff check src tests scripts migrations

# Automatically apply safe lint fixes
poetry run ruff check --fix src tests scripts migrations

# Check formatting without modifying files
poetry run ruff format --check src tests scripts migrations

# Automatically format the codebase
poetry run ruff format src tests scripts migrations
```

Git pre-commit hooks are configured in `.pre-commit-config.yaml` (running Ruff lint, Ruff format, and Pyrefly type checking):
```bash
poetry run pre-commit run --all-files
```

## Type Checking

Pyrefly runs in `strict` mode against the entire codebase (`preset = "strict"` in `pyproject.toml`):
```bash
poetry run pyrefly check
```

## CI/CD Deployment with GitHub Actions

The repository includes preconfigured GitHub Actions workflows in `.github/workflows/`:

1. **Continuous Integration (`.github/workflows/ci.yml`)**:
   - Triggers on PRs to `main` and reads the Python version from `.python-version` (`3.14`).
   - **Lint, Type Check & Proto Verification**: Runs `ruff check`, `ruff format --check`, `pyrefly check`, and Protobuf stub generation.
   - **Test Suite**: Executes the unit test suite (`poetry run pytest -v --cov=oyivolt_mbem`).
   - **Container Integration Tests (Testcontainers)**: Runs Docker-backed integration tests (`poetry run pytest -m integration -v`).

2. **Manual Deployment to Target Server (`.github/workflows/deploy.yml`)**:
   - Strictly developer-triggered via GitHub Actions **"Run workflow"** (`workflow_dispatch`).
   - Supports parameter selection:
     - `environment`: `staging` or `production`.
     - `run_tests`: Boolean toggle to run or skip pre-deploy checks.
     - `deploy_tag`: Optional specific image tag or commit SHA.
   - **Job 1 (`verify-tests`)**: Runs strict type checks (`pyrefly`) and the automated unit test suite (conditional).
   - **Job 2 (`build-and-push`)**: Validates `compose.yaml` + `compose.prod.yaml`, builds per-service multi-architecture images (`linux/amd64`, `linux/arm64`) with `SERVICE_EXTRAS` (`site`, `central`), and pushes to **GHCR** (`ghcr.io/<owner>/<repo>-site` and `ghcr.io/<owner>/<repo>-central`).
   - **Job 3 (`deploy-remote`)**: Connects via SSH to the remote host, pulls pre-built images with `docker compose -f compose.yaml -f compose.prod.yaml pull`, restarts services with `docker compose -f compose.yaml -f compose.prod.yaml up -d --remove-orphans`, and verifies service health with a live HTTP `/health/ready` probe.

3. **VPS Infrastructure as Code (`infrastructure/ansible/`)**:
   - Provides Ansible playbooks (`bootstrap.yml`, `deploy_site.yml`, `deploy_central.yml`) to provision hosts with Docker and deploy the Site and Central production stacks (`compose.yaml` + `compose.prod.yaml` + `infrastructure/caddy/Caddyfile.{site,central}`). See [`infrastructure/ansible/README.md`](infrastructure/ansible/README.md).

### Target Server GitHub Secrets
To deploy to a remote server, configure these in **Settings -> Secrets and variables -> Actions**:
- `SERVER_HOST`: Remote server IP address or hostname
- `SERVER_USER`: Remote SSH username (e.g. `ubuntu`)
- `SERVER_SSH_KEY`: Private SSH key authorized on the server
- `SERVER_DEPLOY_PATH`: Target directory on the server containing `compose.yaml` and `compose.prod.yaml` (default: `/opt/oyivolt-mbem`)
- `SERVER_PORT`: (Optional) SSH port, defaults to 22

---

## Community & Contributing

Contributions, learning questions, and improvements are warmly welcomed!

- **Contributing Guide**: See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, Protobuf stub generation, and CI checks (`ruff`, `pyrefly`, `pytest`).
- **Code of Conduct**: Please read our [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) to help keep this space welcoming for learners.
- **Security Policy**: Found a vulnerability? See [SECURITY.md](SECURITY.md) for responsible private reporting instructions.
- **Questions & Ideas**: Start a conversation in [GitHub Discussions](https://github.com/OyiVolt/multi-building-energy-monitoring/discussions) or open an issue using our [Issue Templates](https://github.com/OyiVolt/multi-building-energy-monitoring/issues/new/choose).

---

## License & Attribution

This project is open-source and free for anyone to **learn from, study, modify, and build upon** under the **[MIT License](LICENSE)** (`Copyright (c) 2026-2027 OyiVolt`).

### How to Mention or Cite Us

If you use this project in your own implementation, coursework, blog post, video, or research, please keep the copyright notice and credit **OyiVolt**:

- **Quick Mention (Markdown / README / Blog)**:
  ```markdown
  Built with / inspired by [Multi-Building Energy Monitoring (OyiVolt MBEM)](https://github.com/OyiVolt/multi-building-energy-monitoring) by [OyiVolt](https://github.com/OyiVolt) (MIT License).
  ```
- **Academic / Formal Citation**: GitHub automatically generates APA and BibTeX citations via the **"Cite this repository"** button in the sidebar (powered by [`CITATION.cff`](CITATION.cff)):
  ```bibtex
  @software{oyivolt_multi_building_energy_monitoring,
    author  = {OyiVolt and Dinata, Farrel Augusta},
    title   = {Multi-Building Energy Monitoring (OyiVolt MBEM)},
    url     = {https://github.com/OyiVolt/multi-building-energy-monitoring},
    license = {MIT}
  }
  ```
