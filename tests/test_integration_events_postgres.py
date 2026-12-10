"""Real PostgreSQL concurrency test against the disposable CI database only."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.api.integration_event_routes import claim
from universal_os.automation.integration_events import enqueue_notification
from universal_os.models import IntegrationEvent, Tenant, User

pytestmark = pytest.mark.skipif(
    not os.getenv("UNIVERSAL_OS_TEST_POSTGRES_URL"),
    reason="Dedicated PostgreSQL integration database required",
)


def test_outbox_claim_concurrent_consumers_and_rollback():
    url = os.environ["UNIVERSAL_OS_TEST_POSTGRES_URL"]
    parsed = make_url(url)
    if (parsed.get_backend_name() != "postgresql"
            or parsed.database != "uos_integration_test"
            or parsed.host not in {"localhost", "127.0.0.1", "::1"}):
        pytest.fail("Use only the disposable local uos_integration_test database")
    engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = None
    try:
        with factory.begin() as session:
            tenant = Tenant(name="Synthetic outbox tenant", slug="outbox-" + uuid4().hex)
            session.add(tenant)
            session.flush()
            tenant_id = tenant.id
            workers = []
            for _ in range(4):
                user = User(tenant_id=tenant_id, email=uuid4().hex + "@example.com",
                            display_name="Synthetic consumer", password_hash="unused-fixture",
                            is_superuser=True)
                session.add(user)
                session.flush()
                workers.append(user.id)
            enqueue_notification(session, user, "fabrication.order.submit")
        with factory() as session:
            enqueue_notification(session, session.get(User, workers[0]), "fabrication.order.start")
            session.flush()
            session.rollback()
        barrier = Barrier(len(workers), timeout=15)

        def consume(worker_id):
            with factory() as session:
                user = session.get(User, worker_id)
                barrier.wait()
                return claim(user=user, session=session)["event"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(consume, workers))
        claimed = [row for row in results if row is not None]
        assert len(claimed) == 1
        assert claimed[0]["attempt"] == 1
        with factory() as session:
            events = session.scalars(select(IntegrationEvent).where(
                IntegrationEvent.tenant_id == tenant_id)).all()
            assert len(events) == 1
            assert events[0].status == "leased"
            assert events[0].id == claimed[0]["id"]
            assert events[0].action == "fabrication.order.submit"
    finally:
        try:
            if tenant_id is not None:
                with factory.begin() as session:
                    session.execute(delete(IntegrationEvent).where(IntegrationEvent.tenant_id == tenant_id))
                    session.execute(delete(User).where(User.tenant_id == tenant_id))
                    session.execute(delete(Tenant).where(Tenant.id == tenant_id))
        finally:
            engine.dispose()
