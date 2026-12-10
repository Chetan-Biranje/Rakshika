"""Bounded authenticated read benchmark for a disposable local PostgreSQL database.

Never run against customer data. Fixture users cannot sign in by password.
"""
import argparse
import asyncio
import json
import math
import os
import time
from collections import Counter, defaultdict
from datetime import date
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, func, insert, select
from sqlalchemy.engine import make_url

from universal_os.auth import create_access_token
from universal_os.config import get_settings
from universal_os.models import (
    FabricationSiteGrant, FabricationWorkOrder, Permission, Role, Tenant, User,
    role_permissions, user_roles,
)

BASE_URL = "http://127.0.0.1:8765"
ORDER_COUNT = 2000
SITE_COUNT = 10


def uid():
    return str(uuid4())


def seed(users):
    settings = get_settings()
    url = make_url(settings.database_url)
    if (os.getenv("UOS_PERF_TEST") != "disposable"
            or url.get_backend_name() != "postgresql"
            or url.host != "127.0.0.1"
            or url.database != "uos_performance_test"):
        raise SystemExit("Use only the explicitly enabled disposable local performance database.")
    engine = create_engine(url)
    identities = []
    try:
        with engine.begin() as conn:
            if conn.scalar(select(func.count()).select_from(Tenant)) != 0:
                raise SystemExit("Performance database must contain no tenants.")
            permission = conn.scalar(select(Permission.id).where(
                Permission.key == "departments:D17:read"))
            if permission is None:
                permission = uid()
                conn.execute(insert(Permission), {"id": permission, "key": "departments:D17:read"})
            for tenant_number in range(2):
                tenant = uid()
                role = uid()
                slug = f"perf-{tenant_number}"
                conn.execute(insert(Tenant), {"id": tenant, "name": slug, "slug": slug})
                conn.execute(insert(Role), {"id": role, "tenant_id": tenant, "name": "Site reader"})
                conn.execute(insert(role_permissions), {"role_id": role, "permission_id": permission})
                accounts, memberships, grants = [], [], []
                for number in range(tenant_number, users, 2):
                    user_id = uid()
                    site = f"SITE-{(number // 2) % SITE_COUNT:02d}"
                    accounts.append({"id": user_id, "tenant_id": tenant,
                                     "email": f"user-{number}@example.invalid",
                                     "display_name": f"Synthetic user {number}",
                                     "password_hash": "disabled-perf-fixture"})
                    memberships.append({"user_id": user_id, "role_id": role})
                    grants.append({"tenant_id": tenant, "user_id": user_id, "site_code": site})
                    identities.append((user_id, tenant, tenant_number, site))
                conn.execute(insert(User), accounts)
                conn.execute(insert(user_roles), memberships)
                conn.execute(insert(FabricationSiteGrant), grants)
                conn.execute(insert(FabricationWorkOrder), [
                    {"id": uid(), "tenant_id": tenant, "reference": f"PERF-{tenant_number}-{n:04d}",
                     "site_code": f"SITE-{n % SITE_COUNT:02d}", "title": "Synthetic order",
                     "planned_date": date(2026, 12, 2), "target_quantity": 10,
                     "created_by": accounts[0]["id"]}
                    for n in range(ORDER_COUNT // 2)
                ])
            conn.exec_driver_sql("ANALYZE")
    finally:
        engine.dispose()
    return identities


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 2)


async def benchmark(identities, concurrency):
    timings = defaultdict(list)
    failures = Counter()
    semaphore = asyncio.Semaphore(concurrency)
    expected_count = ORDER_COUNT // (2 * SITE_COUNT)
    # Expire idle client connections before the server keep-alive deadline.
    # Avoid equal timeout defaults on both sides under runner scheduling delays.
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=min(concurrency, 100),
                         keepalive_expiry=2.0)
    async with httpx.AsyncClient(base_url=BASE_URL, limits=limits, timeout=30,
                                trust_env=False, follow_redirects=False) as client:
        async def request(label, path, headers, validate):
            async with semaphore:
                started = time.perf_counter()
                try:
                    response = await client.get(path, headers=headers)
                    if response.status_code != 200:
                        failures[f"{label}:http_{response.status_code}"] += 1
                    elif not validate(response.json()):
                        failures[f"{label}:scope_or_count_mismatch"] += 1
                except httpx.HTTPError as exc:
                    failures[f"{label}:transport:{type(exc).__name__}"] += 1
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    failures[f"{label}:response_schema:{type(exc).__name__}"] += 1
                finally:
                    timings[label].append((time.perf_counter() - started) * 1000)

        async def visit(identity):
            user_id, tenant, tenant_number, site = identity
            headers = {"Authorization": "Bearer " + create_access_token(user_id=user_id, tenant_id=tenant)}
            prefix = f"PERF-{tenant_number}-"

            def valid_dashboard(body):
                return (set(body["metrics"]) == {"fabrication"}
                        and body["metrics"]["fabrication"]["orders"]["submitted"] == expected_count)

            def valid_orders(body):
                items = body["items"]
                return (len(items) == 20 and body["next_offset"] == 20
                        and all(row["site_code"] == site and row["reference"].startswith(prefix)
                                for row in items))

            await request("dashboard", "/api/v1/operations/dashboard", headers, valid_dashboard)
            await request("orders", "/api/v1/fabrication/work-orders?limit=20", headers, valid_orders)

        start = time.perf_counter()
        await asyncio.gather(*(visit(identity) for identity in identities))
        elapsed = time.perf_counter() - start
    results = {label: {"requests": len(values), "p50_ms": percentile(values, .50),
                       "p95_ms": percentile(values, .95), "p99_ms": percentile(values, .99),
                       "max_ms": round(max(values), 2)}
               for label, values in timings.items()}
    total = sum(len(values) for values in timings.values())
    return {"synthetic_users": len(identities), "synthetic_orders": ORDER_COUNT,
            "max_in_flight": concurrency, "client_keepalive_expiry_seconds": 2.0, "requests": total, "elapsed_seconds": round(elapsed, 2),
            "requests_per_second": round(total / elapsed, 2), "endpoints": results,
            "failures": dict(failures), "failed_requests": sum(failures.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, default=2050)
    parser.add_argument("--concurrency", type=int, default=50)
    parser.add_argument("--p95-ms", type=float, default=3000)
    args = parser.parse_args()
    if not 2 <= args.users <= 2050 or not 1 <= args.concurrency <= args.users:
        parser.error("Use 2–2050 synthetic users and concurrency between 1 and the user count.")
    if not math.isfinite(args.p95_ms) or args.p95_ms <= 0:
        parser.error("Latency threshold must be finite and positive.")
    report = asyncio.run(benchmark(seed(args.users), args.concurrency))
    passed = (report["failed_requests"] == 0 and report["requests"] == args.users * 2
              and all(row["p95_ms"] <= args.p95_ms for row in report["endpoints"].values()))
    report["p95_threshold_ms"] = args.p95_ms
    report["passed"] = passed
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
