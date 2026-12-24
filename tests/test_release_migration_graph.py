"""Release migration graph must remain unambiguous before deployment."""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_release_migrations_have_one_head():
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    scripts = ScriptDirectory.from_config(config)
    heads = scripts.get_heads()
    assert len(heads) == 1, f"Resolve migration branches before release: {heads}"
    revisions = list(scripts.walk_revisions())
    assert len({item.revision for item in revisions}) == len(revisions)
