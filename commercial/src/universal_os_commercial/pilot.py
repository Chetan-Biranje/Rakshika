"""Explicitly isolated local pilot entry point; never activates paid features."""
import argparse
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.config import get_settings
from universal_os_commercial.admin import create_private_app
from universal_os_commercial.activation import AuthorityBase
from universal_os_commercial.authority_schema import REVISION, initialize_empty_authority
from universal_os_commercial.sandbox_billing import SandboxBase, initialize_empty_sandbox

EXPECTED = (
    ("postgres", "uos_pilot_core", "uos_core"),
    ("authority", "uos_pilot_authority", "uos_authority"),
    ("sandbox", "uos_pilot_sandbox", "uos_sandbox"),
)


def validate_urls(core, authority, sandbox):
    urls = [make_url(value) for value in (core, authority, sandbox)]
    for url, (host, database, user) in zip(urls, EXPECTED, strict=True):
        if (url.drivername != "postgresql+psycopg" or url.host != host
                or url.port != 5432 or url.database != database or url.username != user
                or not url.password or len(url.password) < 32 or url.query):
            raise ValueError("Expected dedicated pilot PostgreSQL configuration.")
    if len({url.password for url in urls}) != 3:
        raise ValueError("Pilot database passwords must be distinct.")
    return urls


def private_engines():
    if os.getenv("UOS_PILOT_ONLY") != "yes":
        raise ValueError("Explicit pilot mode required.")
    _, authority, sandbox = validate_urls(
        get_settings().database_url, os.environ["UOS_PILOT_AUTHORITY_URL"],
        os.environ["UOS_PILOT_SANDBOX_URL"],
    )
    return [create_engine(url, pool_pre_ping=True) for url in (authority, sandbox)]


def check_schema(authority, sandbox):
    expected = set(AuthorityBase.metadata.tables) | {"commercial_schema_revision"}
    with authority.connect() as conn:
        if set(inspect(conn).get_table_names()) != expected:
            raise ValueError("Pilot authority schema missing or unexpected.")
        if conn.execute(text("SELECT revision FROM commercial_schema_revision")).scalars().all() != [REVISION]:
            raise ValueError("Pilot authority schema revision mismatch.")
    with sandbox.connect() as conn:
        if set(inspect(conn).get_table_names()) != set(SandboxBase.metadata.tables):
            raise ValueError("Pilot sandbox schema missing or unexpected.")


def app_factory():
    authority, sandbox = private_engines()
    try:
        check_schema(authority, sandbox)
        app = create_private_app(authority_factory=sessionmaker(bind=authority),
                                 sandbox_factory=sessionmaker(bind=sandbox))
    except Exception:
        authority.dispose()
        sandbox.dispose()
        raise
    # Deliberately omit trusted key and license loader. No paid activation.
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", choices=("authority", "sandbox"))
    args = parser.parse_args()
    authority, sandbox = private_engines()
    try:
        if args.database == "authority":
            initialize_empty_authority(authority)
        else:
            initialize_empty_sandbox(sandbox)
    finally:
        authority.dispose()
        sandbox.dispose()


if __name__ == "__main__":
    main()
