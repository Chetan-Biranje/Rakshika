"""Refresh races are verified only on a disposable local PostgreSQL database."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.identity_sessions import RefreshRejected, create_session, rotate_refresh
from universal_os.models import AuthSession, RefreshCredential, Tenant, User

pytestmark = pytest.mark.skipif(
    not os.getenv("UNIVERSAL_OS_TEST_POSTGRES_URL"),
    reason="Dedicated PostgreSQL integration database required",
)


def test_concurrent_refresh_reuse_revokes_entire_family():
    url = os.environ["UNIVERSAL_OS_TEST_POSTGRES_URL"]
    parsed = make_url(url)
    if (parsed.get_backend_name() != "postgresql"
            or parsed.database != "uos_integration_test"
            or parsed.host not in {"localhost", "127.0.0.1", "::1"}):
        pytest.fail("Use only a local disposable PostgreSQL database named uos_integration_test")
    engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = None
    try:
        with factory() as db:
            tenant = Tenant(name="Identity integration", slug="identity-" + uuid4().hex)
            db.add(tenant)
            db.flush()
            tenant_id = tenant.id
            user = User(tenant_id=tenant.id, email="identity@example.test",
                password_hash="unused-fixture", display_name="Integration User")
            db.add(user)
            db.flush()
            record, raw = create_session(db, user)
            session_id = record.id
        barrier = Barrier(2, timeout=10)

        def consume(_):
            with factory() as db:
                barrier.wait()
                try:
                    _, replacement = rotate_refresh(db, raw)
                    return replacement
                except RefreshRejected:
                    return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(consume, range(2)))
        assert sum(value is not None for value in results) == 1
        with factory() as db:
            assert db.get(AuthSession, session_id).revoked_at is not None
            credentials = db.scalars(select(RefreshCredential).where(
                RefreshCredential.session_id == session_id)).all()
            assert len(credentials) == 2
            assert sum(c.used_at is not None for c in credentials) == 1
            with pytest.raises(RefreshRejected):
                rotate_refresh(db, next(value for value in results if value is not None))
    finally:
        try:
            if tenant_id:
                with factory.begin() as db:
                    db.execute(delete(RefreshCredential).where(RefreshCredential.session_id.in_(
                        select(AuthSession.id).where(AuthSession.tenant_id == tenant_id))))
                    db.execute(delete(AuthSession).where(AuthSession.tenant_id == tenant_id))
                    db.execute(delete(User).where(User.tenant_id == tenant_id))
                    db.execute(delete(Tenant).where(Tenant.id == tenant_id))
        finally:
            engine.dispose()
