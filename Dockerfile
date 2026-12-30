# syntax=docker/dockerfile:1

# Global build argument: pinned to Python 3.14
ARG PYTHON_VERSION=3.14

# =============================================================
# Stage 1: Build & Dependency Resolution Stage
# =============================================================
FROM python:${PYTHON_VERSION}-slim AS builder

WORKDIR /build

# Install build dependencies using BuildKit cache mounts
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential

# Install poetry using BuildKit pip cache
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install poetry

# Bind-mount dependency manifests and install into /build/.venv
RUN --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=poetry.lock,target=poetry.lock \
    --mount=type=cache,target=/root/.cache/pypoetry \
    poetry config virtualenvs.in-project true \
    && poetry install --only main --no-interaction --no-ansi --no-root

COPY scripts/gen_proto.py /build/scripts/gen_proto.py
COPY src /build/src
RUN /build/.venv/bin/python scripts/gen_proto.py

# =============================================================
# Stage 2: Final Lean Production Runtime Stage
# =============================================================
FROM python:${PYTHON_VERSION}-slim AS runtime

WORKDIR /app

# Create a non-root application user with explicit UID/GID before copying files
RUN groupadd --system --gid 1001 appgroup \
    && useradd --system --uid 1001 --gid appgroup --home-dir /app --shell /sbin/nologin appuser

# Copy virtual environment, generated source, and entrypoint with --link and numeric --chown
# to avoid duplicating layers for ownership/permission changes
COPY --from=builder --link --chown=1001:1001 /build/.venv /app/.venv
COPY --from=builder --link --chown=1001:1001 /build/src /app/src
COPY --link --chown=1001:1001 --chmod=755 entrypoint.sh /app/entrypoint.sh

# Set environment variables
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER appuser

EXPOSE 50051 8000

LABEL org.opencontainers.image.source="https://github.com/farrel-apeiron/Python-gRPC"

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["help"]
