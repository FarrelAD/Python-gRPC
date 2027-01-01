# Contributing to Multi-Building Energy Monitoring (OyiVolt MBEM)

Thank you for your interest in **OyiVolt's Multi-Building Energy Monitoring (MBEM)** project! This repository is an open-source proof-of-concept combining IT and Electrical Engineering—built with ESP32 + PZEM-004T sensor nodes, MQTT, FastAPI, PostgreSQL, React Router dashboards, and gRPC (HTTP/2) for Site-to-Central telemetry transfer across distributed buildings. Contributions, bug fixes, documentation improvements, and feature ideas are all welcome.

Please note that this project follows a [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you agree to uphold it.

---

## Getting Started

### Prerequisites

- **Python 3.14** (`>=3.14,<3.15`, see `.python-version`)
- **[Poetry](https://python-poetry.org/)**
- **Docker & Docker Compose** (optional, required for containerized runs and integration tests)

### Local Setup

1. Fork the repository and clone your fork:
   ```bash
   git clone https://github.com/<your-username>/multi-building-energy-monitoring.git
   cd multi-building-energy-monitoring
   ```
2. Copy the environment template and install all dependencies:
   ```bash
   cp .env.example .env
   poetry install --all-groups --all-extras
   ```
3. Generate Protobuf/gRPC stubs from [`src/oyivolt_mbem/proto/pzem_004t.proto`](src/oyivolt_mbem/proto/pzem_004t.proto):
   ```bash
   poetry run python scripts/gen_proto.py
   ```
4. Install pre-commit hooks:
   ```bash
   poetry run pre-commit install
   ```

---

## Development Workflow

1. Create a feature or fix branch from `dev` (or `main` if targeting a hotfix):
   ```bash
   git checkout -b feat/your-topic
   ```
2. Make your changes. If you modify `src/oyivolt_mbem/proto/pzem_004t.proto`, always re-run `poetry run python scripts/gen_proto.py` (generated `*_pb2*.py` files are gitignored and regenerated in CI).
3. Run the same checks that CI runs (`.github/workflows/ci.yml`):
   ```bash
   # Linting & formatting
   poetry run ruff check src tests scripts
   poetry run ruff format --check src tests scripts

   # Strict static type checking (Pyrefly)
   poetry run pyrefly check

   # Unit & in-process tests
   poetry run pytest -v --cov=oyivolt_mbem
   ```
4. If your change affects Docker Compose, Mosquitto, or PostgreSQL/Alembic migrations, also run the integration suite (requires a running Docker daemon):
   ```bash
   poetry run pytest -m integration -v
   ```
5. Commit your changes using clear, conventional-style messages (e.g., `docs: ...`, `feat: ...`, `fix: ...`, `test: ...`) and open a Pull Request.

---

## Questions & Ideas

- **Have a question while exploring?** Open a thread in [GitHub Discussions](https://github.com/OyiVolt/multi-building-energy-monitoring/discussions) (if enabled) or check [`docs/architecture.md`](docs/architecture.md) first.
- **Found a bug or want to propose a feature?** Use the structured templates on the [Issues page](https://github.com/OyiVolt/multi-building-energy-monitoring/issues/new/choose).

---

## Attribution

If you reuse parts of this project in your own work, tutorials, or coursework, please credit the original repository as described in the [README Attribution section](README.md#license--attribution) and [CITATION.cff](CITATION.cff).
