"""Explicit initial private schema migration; never run automatically at API startup."""
from sqlalchemy import inspect, text

from universal_os_commercial.activation import AuthorityBase

REVISION = "commercial_0002"


def initialize_empty_authority(engine):
    """Create only on a dedicated empty PostgreSQL database (SQLite for tests).

    Execute once as a reviewed administrative migration. Refuse nonempty
    databases, including the shared application database. Further schema
    evolution needs a separate reviewed migration; do not use create_all as
    an upgrade mechanism.
    """
    if engine.dialect.name not in {"postgresql", "sqlite"}:
        raise ValueError("Unsupported authority database.")
    with engine.begin() as connection:
        inspector = inspect(connection)
        if inspector.get_table_names() or inspector.get_view_names():
            raise ValueError("Authority initialization requires an empty database.")
        AuthorityBase.metadata.create_all(connection)
        connection.execute(text(
            "CREATE TABLE commercial_schema_revision (revision VARCHAR(40) PRIMARY KEY)"
        ))
        connection.execute(text("INSERT INTO commercial_schema_revision (revision) VALUES (:revision)"),
                           {"revision": REVISION})
