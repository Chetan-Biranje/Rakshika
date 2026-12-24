## What changed
<!-- Briefly describe the problem and your solution -->

## Checklist
- [ ] Focused, minimal change with no unrelated edits
- [ ] No secrets, tokens, `.env`, or fabricated citations/data
- [ ] Tenant isolation preserved (`tenant_id` scoping)
- [ ] Local checks passed:
  - [ ] `ruff check src tests`
  - [ ] `bandit -r src -ll -q`
  - [ ] `node --check web/app.js`
  - [ ] `pytest`
