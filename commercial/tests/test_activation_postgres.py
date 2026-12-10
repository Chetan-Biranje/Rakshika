"""Run concurrent settlement reuse against disposable local PostgreSQL only."""
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from universal_os_commercial.activation import Settlement, VerifiedSettlement, record_settlement, register_purchase
from universal_os_commercial.authority_schema import initialize_empty_authority

URL = os.getenv("UOS_AUTHORITY_TEST_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Disposable PostgreSQL authority database required")


def test_concurrent_payment_reference_reuse():
    parsed = make_url(URL)
    if (parsed.get_backend_name() != "postgresql" or parsed.host != "127.0.0.1"
            or parsed.database != "uos_commercial_test" or parsed.username != "uos_test"):
        pytest.fail("Only the isolated local commercial test database is allowed.")
    engine = create_engine(URL)
    try:
        initialize_empty_authority(engine)
        factory = sessionmaker(bind=engine)
        # Beyond 2038: ensure signed timestamp range is compatible with PostgreSQL.
        start = 2208988800
        end = start + 365 * 86400
        with factory.begin() as session:
            for n in range(2):
                register_purchase(session, purchase_id=f"synthetic-{n}", tenant_id=f"tenant-{n}",
                                  plan_id="business", provider="synthetic", merchant="fixture",
                                  order_ref=f"order-{n}", starts_at=start, ends_at=end)
        evidence = VerifiedSettlement("synthetic", "fixture", "order-0", "event-0",
                                      "shared-payment", 499900, "INR", "settled")
        barrier = Barrier(2, timeout=15)

        def settle(n):
            try:
                with factory.begin() as session:
                    barrier.wait()
                    assert record_settlement(session, f"synthetic-{n}", replace(
                        evidence, order_ref=f"order-{n}", event_ref=f"event-{n}",
                    ))
                return "committed"
            except IntegrityError:
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(settle, range(2)))
        assert sorted(outcomes) == ["committed", "rejected"]
        with factory() as session:
            assert session.scalar(select(func.count()).select_from(Settlement)) == 1
    finally:
        engine.dispose()
