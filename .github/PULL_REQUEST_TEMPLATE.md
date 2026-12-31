## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related Issue

<!-- Link any related issue or discussion (e.g., Fixes #123). -->

## Type of Change

- [ ] Bug fix
- [ ] New feature / learning example
- [ ] Refactoring / cleanup
- [ ] Documentation / diagram update
- [ ] Infrastructure / CI / Docker

## Verification Checklist

Please confirm you have run the relevant checks before requesting review:

- [ ] Regenerated Protobuf stubs (`poetry run python scripts/gen_proto.py`) if `.proto` files changed
- [ ] Linter passes (`poetry run ruff check src tests scripts`)
- [ ] Formatter check passes (`poetry run ruff format --check src tests scripts`)
- [ ] Strict type check passes (`poetry run pyrefly check`)
- [ ] Unit tests pass (`poetry run pytest -v --cov=oyivolt_mbem`)
- [ ] Updated `README.md` / `docs/` if behavior, env vars, or architecture changed
