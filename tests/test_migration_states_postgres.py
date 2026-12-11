"""Migration upgrade, downgrade and recovery paths on throwaway PostgreSQL databases.

Each scenario creates its own database named uos_mig_<random> on a local server and drops it
afterwards. Gated on UNIVERSAL_OS_TEST_POSTGRES_URL (same server, local host only).
"""
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not os.getenv("UNIVERSAL_OS_TEST_POSTGRES_URL"),
    reason="Set UNIVERSAL_OS_TEST_POSTGRES_URL to a local disposable PostgreSQL server.",
)
HEAD = "0028_research_drafts"  # update when a newer migration lands


@pytest.fixture
def scratch():
    base = make_url(os.environ["UNIVERSAL_OS_TEST_POSTGRES_URL"])
    if base.get_backend_name() != "postgresql" or base.host not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("Use only a local disposable PostgreSQL server")
    name = "uos_mig_" + uuid4().hex[:12]
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name)
    engine = create_engine(url)
    try:
        yield url.render_as_string(hide_password=False), engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def alembic(url, *args, check=True):
    env = {**os.environ, "DATABASE_URL": url}
    result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env,
                            capture_output=True, text=True)
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


def version(engine):
    with engine.connect() as conn:
        return conn.execute(text("select version_num from alembic_version")).scalar()


def versions(engine):
    with engine.connect() as conn:
        return {row[0] for row in conn.execute(text("select version_num from alembic_version"))}


def tables(engine):
    with engine.connect() as conn:
        return {row[0] for row in conn.execute(text(
            "select table_name from information_schema.tables where table_schema='public'"))}


def test_fresh_install_reaches_single_head(scratch):
    url, engine = scratch
    alembic(url, "upgrade", "head")
    assert version(engine) == HEAD
    assert {"auth_sessions", "refresh_credentials", "attendance_sync_receipts", "work_sites",
            "site_memberships", "attendance_sync_events", "research_drafts"} <= tables(engine)


def test_upgrade_from_main_state_keeps_existing_rows(scratch):
    url, engine = scratch
    alembic(url, "upgrade", "0024_performance_indexes")
    with engine.begin() as conn:
        conn.execute(text("insert into tenants (id, name, slug, is_active, created_at) values ('t-synthetic','Synthetic','synthetic', true, now())"))
    alembic(url, "upgrade", "head")
    assert version(engine) == HEAD
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from tenants where id='t-synthetic'")).scalar() == 1


def test_downgrade_and_upgrade_round_trip(scratch):
    url, engine = scratch
    alembic(url, "upgrade", "head")
    alembic(url, "downgrade", "0024_performance_indexes")
    # The review revision and two merge revisions are undone. The independent branches stay applied.
    assert versions(engine) == {"0024_performance_indexes", "0008_auth_sessions", "0013_site_attendance"}
    alembic(url, "upgrade", "head")
    assert version(engine) == HEAD


def test_database_from_unmerged_pr11_upgrades_without_restamping(scratch):
    url, engine = scratch
    alembic(url, "upgrade", "0008_auth_sessions")
    with engine.begin() as conn:
        conn.execute(text("insert into tenants (id, name, slug, is_active, created_at) values ('t1','T','t1', true, now())"))
        conn.execute(text("insert into users (id, tenant_id, email, password_hash, display_name, is_active, is_superuser, created_at) "
                          "values ('u1','t1','a@example.test','x','A', true, false, now())"))
        conn.execute(text("insert into auth_sessions values ('s1','t1','u1', now(), now() + interval '1 day', null)"))
    alembic(url, "upgrade", "head")
    assert version(engine) == HEAD
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from auth_sessions where id='s1'")).scalar() == 1


def test_database_from_unmerged_pr21_upgrades_without_restamping(scratch):
    url, engine = scratch
    alembic(url, "upgrade", "0013_site_attendance")
    with engine.begin() as conn:
        conn.execute(text("insert into tenants (id, name, slug, is_active, created_at) values ('t1','T','t1', true, now())"))
        conn.execute(text("insert into work_sites values ('w1','t1','WAKAD','Wakad site',18600000,73760000,100,true)"))
    alembic(url, "upgrade", "head")
    assert version(engine) == HEAD
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from work_sites where id='w1'")).scalar() == 1
