#!/bin/sh
set -eu
export DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}"
alembic upgrade head
if [ -n "${BOOTSTRAP_ADMIN_PASSWORD:-}" ]; then
    python - <<'PYTHON'
import os

from sqlalchemy import select

from universal_os.bootstrap_admin import main
from universal_os.db import get_session_factory
from universal_os.models import Tenant

with get_session_factory()() as session:
    exists = session.scalar(select(Tenant.id).where(Tenant.slug == os.environ["BOOTSTRAP_TENANT_SLUG"]))
if exists is None:
    main()
PYTHON
fi
unset BOOTSTRAP_ADMIN_PASSWORD
exec uvicorn scripts.render_preview:app --host 0.0.0.0 --port "${PORT:-10000}"
