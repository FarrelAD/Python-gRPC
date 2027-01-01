# Multi-Building Energy Monitoring — Python gRPC & ESP32 Lab

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![CI Pipeline](https://github.com/OyiVolt/multi-building-energy-grpc/actions/workflows/ci.yml/badge.svg)](https://github.com/OyiVolt/multi-building-energy-grpc/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff/ruff)
[![Pyrefly](https://img.shields.io/badge/Type%20Check-Pyrefly%20Strict-6f42c1.svg)](https://pyrefly.org/)

An open-source **multi-building electrical energy monitoring** research & learning lab by **[OyiVolt](https://github.com/OyiVolt)** (IT & Electrical Engineering collaboration), exploring **gRPC in Python** (`grpc.aio`) with distributed **ESP32 + Peacefair PZEM-004T** edge nodes.

### Experiment Context (2-Site Topology)

This project models **two separate places/networks**:
1. **Place 1 — Building Local Network (On-Site)**:
   - `ESP32 + PZEM-004T` hardware publishes electrical telemetry over **MQTT** (`devices/<id>/telemetry`).
   - A local server on the **same network** runs **Python FastAPI** + **PostgreSQL** to ingest and store telemetry data on-site, and pushes readings outbound over **gRPC**.
2. **Place 2 — Outside Network (External / Cloud Service)**:
   - An external service outside the building network receives telemetry over **gRPC** (`StreamTelemetry` / `ReportReading`) from Place 1 and exposes it to **web / mobile client apps**.

> For the full 2-site architecture breakdown, dual-Caddy reverse proxy setup, and sequence flows, see **[docs/architecture.md](docs/architecture.md)**.

## Architecture

### Logical / Docker Compose Topology
![OyiVolt MBEM — PZEM-004t Microservices Architecture](docs/assets/logical-architecture.svg)

### Physical Deployment & Network Boundaries
![OyiVolt MBEM — Physical Architecture & Deployment Boundaries](docs/assets/physical-architecture.svg)

> For the full 2-site architecture breakdown, network isolation (`building-local-network` vs. `external-network`), physical boundaries, sequence flows, and instructions on editing [`docs/diagrams/logical-architecture.drawio`](docs/diagrams/logical-architecture.drawio) and [`docs/diagrams/physical-architecture.drawio`](docs/diagrams/physical-architecture.drawio), see **[docs/architecture.md](docs/architecture.md)**.

### Key Features & Patterns Explored

- **2-Site Microservice Architecture**:
  - **Place 1 (`onsite_fastapi`)**: Local FastAPI backend on the building LAN that embeds a resilient `paho-mqtt` consumer, persists readings to local **PostgreSQL 18**, serves local LAN monitoring (`/api/devices`, `/api/telemetry`, `/api/telemetry/summary`, `/api/telemetry/live` SSE), and pushes telemetry outbound over **gRPC** using **`tenacity`** jittered retries + a PostgreSQL **`synced_at` transactional outbox**.
  - **Place 2 (`external_service`)**: External FastAPI backend embedding an async **`grpc.aio.Server`** (`:50051`) to receive pushed telemetry from Place 1, persisting to its own **PostgreSQL 18** database and serving Web/Mobile client APIs (`/api/devices`, `/api/telemetry`, `/api/telemetry/summary`, `/api/telemetry/live` SSE).
- **Independent PostgreSQL 18 & Alembic Migrations**:
  - Separate Alembic migration trees (`alembic.onsite.ini` → `migrations/onsite/` and `alembic.external.ini` → `migrations/external/`), run by `onsite-migrate` and `external-migrate` init containers.
- **Security & Dual Reverse Proxy**:
  - **gRPC & REST Auth**: `AuthClientInterceptor` + `ServerAuthInterceptor` (`GRPC_AUTH_TOKEN`, `hmac.compare_digest`) for Place 1 → Place 2 gRPC, plus `API_AUTH_TOKEN` (`Authorization: Bearer` / `X-API-Key`) for `/api/*`.
  - **Dual Caddy**: `infrastructure/caddy/Caddyfile.onsite` (`tls internal` for Place 1 LAN) and `infrastructure/caddy/Caddyfile.external` (public HTTPS + gRPC-over-TLS `h2c://external-service:50051` for Place 2).
- **Shared Pub/Sub, Health Probes & Packaging**:
  - Bounded in-process [`TelemetryPubSubHub`](src/oyivolt_mbem/core/common/pubsub.py) for SSE and gRPC `Subscribe()`.
  - Production `/health/live` and `/health/ready` probes with `Cache-Control: no-store`, 2s DB ping timeout, graceful shutdown `503` drain, and Place 1 `degraded` (`200 OK`) mode when MQTT or WAN is temporarily unavailable.
  - Single `pyproject.toml` with per-service optional extras (`onsite`, `external`, `sensor`).
- **Container Orchestration & 2-Site Ansible IaC**:
  - Multi-file Docker Compose (`compose.yaml`, `compose.override.yaml`, `compose.prod.yaml` with `site` / `external` profiles) plus Ansible roles and playbooks in [`infrastructure/ansible/`](infrastructure/ansible/README.md).

### The six gRPC RPCs

| RPC | Type | Direction | Meaning |
|---|---|---|---|
| `ReportReading` | unary-unary | client → server | Place 1 pushes one reading, gets an `Ack` |
| `ReportReadings` | client-streaming | client ⇉ server | Outbox batch catch-up upload, server replies with a `BatchSummary` |
| `Subscribe` | server-streaming | server ⇉ client | Server streams live readings for a device/building |
| `StreamTelemetry` | bidi-streaming | client ⇄ server | Persistent live telemetry stream, ack per reading |
| `GetReadings` | unary-unary | client → server | Query persisted readings history from PostgreSQL / repository |
| `BuildingControl` | bidi-streaming | server ⇄ client | Central platform pushes downlink `BuildingCommand`s; building replies with `CommandAck` |

### File layout

```
src/oyivolt_mbem/              # OyiVolt MBEM (Multi-Building Energy Monitoring) package
  proto/                       # protobuf schema + generated stubs (gitignored)
    pzem_004t.proto            # schema (authoritative)
    pzem_004t_pb2.py           # generated by scripts/gen_proto.py
    pzem_004t_pb2_grpc.py      # generated by scripts/gen_proto.py
  core/                        # shared core domain and infrastructure
    common/
      auth.py                  # FastAPI Bearer / X-API-Key dependency
      config.py                # HTTP/2 keepalive & channel options
      interceptors.py          # tracing, metrics, and gRPC Bearer auth interceptors
      mqtt.py                  # resilient paho-mqtt subscriber (retry/TLS)
      pubsub.py                # shared bounded in-process TelemetryPubSubHub
      schemas.py               # shared Pydantic v2 domain & health schemas
      servicer.py              # shared DeviceTelemetryServicer
    device/
      pzem_004t.py             # PZEM004TDevice hardware physics simulator
    storage/
      in_memory.py             # InMemoryTelemetryRepository (for unit tests)
      migrations_runner.py     # shared async Alembic runner
      models.py                # TelemetryReadingMixin & base ORM model
      repository.py            # TelemetryRepository Protocol & BasePostgresTelemetryRepository
  apps/                        # autonomous deployable applications
    onsite_fastapi/            # Place 1: Building LAN FastAPI + MQTT + Outbox + gRPC Push
      app.py                   # FastAPI app factory, CORS, lifespan & CLI
      config.py                # OnsiteSettings (pydantic-settings)
      dependencies.py          # FastAPI Depends() helpers
      grpc_forwarder.py        # tenacity + outbox outbound gRPC push worker
      hub.py                   # ingestion & local Pub/Sub wiring
      models.py                # OnsiteBase & OnsiteTelemetryReadingModel (synced_at)
      repository.py            # OnsitePostgresRepository (list_unsynced / mark_synced)
      routers/                 # health, devices, telemetry APIRouters
      __main__.py              # CLI entry point (oyivolt-onsite / python -m oyivolt_mbem.apps.onsite_fastapi)
    external_service/          # Place 2: External FastAPI + Embedded gRPC Server
      app.py                   # FastAPI app factory, embedded grpc.aio.Server, lifespan & CLI
      config.py                # ExternalSettings (pydantic-settings)
      dependencies.py          # FastAPI Depends() helpers
      models.py                # ExternalBase & ExternalTelemetryReadingModel
      repository.py            # ExternalPostgresRepository
      routers/                 # health, devices, telemetry APIRouters
      __main__.py              # CLI entry point (oyivolt-external / python -m oyivolt_mbem.apps.external_service)
    mqtt_sensor_node/          # Edge-tier: Simulated ESP32 MQTT Sensor Node
      app.py                   # sensor reading & MQTT JSON publishing loop
      __main__.py              # CLI entry point (oyivolt-sensor / python -m oyivolt_mbem.apps.mqtt_sensor_node)
migrations/                    # Separate Alembic database migrations
  onsite/                      # Place 1 migrations (alembic.onsite.ini)
  external/                    # Place 2 migrations (alembic.external.ini)
docs/                          # Architecture & technical documentation
  architecture.md              # Detailed architecture, sequence flows & editing guide
  assets/
    logical-architecture.svg      # Self-contained rendered logical architecture diagram
    logos/                        # Service logos used in documentation diagrams
  diagrams/
    logical-architecture.drawio   # Editable Draw.io logical architecture diagram
scripts/
  gen_proto.py                 # regenerate protobuf stubs from .proto
tests/
  unit/                        # fast unit & in-process tests (default pytest run)
    test_config.py
    test_cross_host.py
    test_device.py
    test_health_and_interceptors.py
    test_mqtt_pipeline.py
    test_storage.py
    test_telemetry.py
    test_two_site_services.py
  integration/                 # Docker Testcontainers integration tests (-m integration)
    test_compose_e2e.py
    test_mqtt_broker_integration.py
    test_postgres_integration.py
infrastructure/
  ansible/                     # 2-site VPS/LAN bootstrap & deploy roles/playbooks
  caddy/                       # Dual-site Caddy configs (Caddyfile.onsite, Caddyfile.external)
alembic.onsite.ini             # Place 1 Alembic configuration
alembic.external.ini           # Place 2 Alembic configuration
Dockerfile                     # multi-app container build (SERVICE_EXTRAS arg)
compose.yaml                   # 2-site stack (Mosquitto, Place 1 & Place 2 Postgres + FastAPI)
compose.override.yaml          # local dev overrides (develop.watch)
compose.prod.yaml              # production overrides (site/external Caddy profiles)
.env.example                   # environment variable template
.python-version                # pinned Python version (3.14)
.pre-commit-config.yaml        # Ruff & Pyrefly pre-commit hooks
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

Each service exposes a `[project.scripts]` CLI command (`oyivolt-external`, `oyivolt-onsite`, `oyivolt-sensor`), or can be invoked via `python -m oyivolt_mbem.apps.<service>`.

#### 1. Start the Place 2 External Service (Terminal 1)
```bash
poetry run oyivolt-external --grpc-host 0.0.0.0 --grpc-port 50051 --http-host 0.0.0.0 --http-port 8080
```

#### 2. Start the Place 1 On-Site FastAPI Server (Terminal 2)
```bash
poetry run oyivolt-onsite --host 0.0.0.0 --port 8000 --mqtt-host localhost --mqtt-port 1883 --external-grpc-target localhost:50051
```
Open your browser at `http://localhost:8000/docs` (Place 1) or `http://localhost:8080/docs` (Place 2) to test Swagger UI, or send a cURL request to Place 1:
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
Spin up the entire microservice topology (Mosquitto MQTT broker, Place 1 On-Site server, and Place 2 Central Multi-Building Platform):
```bash
# Include dev profile to also run the simulated mqtt-sensor-node
docker compose --profile dev up --build

# Or include multi-building profile to simulate 2 buildings (BLDG-01 & BLDG-02) streaming to Place 2
docker compose --profile dev --profile multi-building up --build
```

### Option C: Real Hardware Edge Node (ESP32 + PZEM-004T)
For a production-like edge setup, flash the PlatformIO firmware in [`firmware/esp32-pzem004t/`](firmware/esp32-pzem004t/README.md) onto an `ESP32-D0WD-V3` wired to a Peacefair PZEM-004T v3.0, and run Docker Compose **without** `--profile dev` (or point both the ESP32 and `onsite-fastapi` to your authenticated MQTT broker via `.env` and `firmware/esp32-pzem004t/include/edge_config.h`):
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
  - 2-Site `onsite_fastapi` ↔ `external_service` gRPC push, `tenacity` + outbox recovery, client endpoints, health probes, and auth ([`test_two_site_services.py`](tests/unit/test_two_site_services.py))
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
   - **Job 2 (`build-and-push`)**: Validates `compose.yaml` + `compose.prod.yaml`, builds per-service multi-architecture images (`linux/amd64`, `linux/arm64`) with `SERVICE_EXTRAS` (`onsite`, `external`), and pushes to **GHCR** (`ghcr.io/<owner>/<repo>-onsite` and `ghcr.io/<owner>/<repo>-external`).
   - **Job 3 (`deploy-remote`)**: Connects via SSH to the remote host, pulls pre-built images with `docker compose -f compose.yaml -f compose.prod.yaml pull`, restarts services with `docker compose -f compose.yaml -f compose.prod.yaml up -d --remove-orphans`, and verifies service health with a live HTTP `/health/ready` probe.

3. **VPS Infrastructure as Code (`infrastructure/ansible/`)**:
   - Provides Ansible playbooks (`bootstrap.yml` and `deploy.yml`) to provision a fresh VPS with Docker and deploy the Place 2 production stack (`compose.yaml` + `compose.prod.yaml` + `infrastructure/caddy/Caddyfile.external`). See [`infrastructure/ansible/README.md`](infrastructure/ansible/README.md).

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
- **Questions & Ideas**: Start a conversation in [GitHub Discussions](https://github.com/OyiVolt/multi-building-energy-grpc/discussions) or open an issue using our [Issue Templates](https://github.com/OyiVolt/multi-building-energy-grpc/issues/new/choose).

---

## License & Attribution

This project is open-source and free for anyone to **learn from, study, modify, and build upon** under the **[MIT License](LICENSE)** (`Copyright (c) 2026-2027 OyiVolt`).

### How to Mention or Cite Us

If you use this project in your own implementation, coursework, blog post, video, or research, please keep the copyright notice and credit **OyiVolt**:

- **Quick Mention (Markdown / README / Blog)**:
  ```markdown
  Built with / inspired by [Multi-Building Energy Monitoring (Python gRPC & ESP32 Lab)](https://github.com/OyiVolt/multi-building-energy-grpc) by [OyiVolt](https://github.com/OyiVolt) (MIT License).
  ```
- **Academic / Formal Citation**: GitHub automatically generates APA and BibTeX citations via the **"Cite this repository"** button in the sidebar (powered by [`CITATION.cff`](CITATION.cff)):
  ```bibtex
  @software{oyivolt_multi_building_energy_grpc,
    author  = {OyiVolt and Dinata, Farrel Augusta},
    title   = {Multi-Building Energy Monitoring — Python gRPC & ESP32 Lab},
    url     = {https://github.com/OyiVolt/multi-building-energy-grpc},
    license = {MIT}
  }
  ```
