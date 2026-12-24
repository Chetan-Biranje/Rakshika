# Contributing to Rakshika

Thank you for helping improve **Rakshika**! Contributions are open to everyone — code, documentation, UI/UX polish, tests, and security reviews.

## Development Workflow

The `main` branch is protected. All changes go through Pull Requests with passing CI checks:

1. Fork the repository and create a branch from `main`:
   ```bash
   git checkout -b feat/short-description
   ```
2. Set up the local environment:
   ```bash
   python -m venv .venv
   # Activate venv, then:
   python -m pip install -e ".[dev]"
   ```
3. Make focused, minimal, readable changes.
4. Verify before pushing:
   ```bash
   ruff check src tests
   bandit -r src -ll -q
   node --check web/app.js
   node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs
   pytest tests/test_public_register.py tests/test_rakshika_feed.py tests/test_rakshika_research.py tests/test_rakshika_power_features.py tests/test_google_oauth.py tests/test_security_ai_storage_hardening.py -v
   ```
5. Open a Pull Request explaining **what** changed, **why**, and **which checks you ran**.

## Guidelines

- **Never commit secrets** (`.env`, API keys, tokens, database URLs, or personal data).
- **Preserve tenant isolation** — every workspace query must stay scoped to `tenant_id`.
- **No fabricated citations or mock data** presented as real research output.
- **Keep the UI calm and accessible** — matte contrast, clear typography, responsive layout, keyboard friendly.
- Required CI checks on `main`: `test`, `postgres-migrations`, `compose-smoke`, `performance-smoke`.

## Security Reports

Please do **not** open public issues for security vulnerabilities. Follow [SECURITY.md](SECURITY.md) instead.

## License

By contributing, you agree that your contributions will be licensed under the [Apache License 2.0](LICENSE).
