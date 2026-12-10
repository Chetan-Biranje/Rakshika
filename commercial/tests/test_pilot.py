"""The pilot accepts only dedicated internal database identities."""
import pytest

from universal_os_commercial.pilot import validate_urls


def urls():
    return (
        "postgresql+psycopg://uos_core:" + "a" * 64 + "@postgres:5432/uos_pilot_core",
        "postgresql+psycopg://uos_authority:" + "b" * 64 + "@authority:5432/uos_pilot_authority",
        "postgresql+psycopg://uos_sandbox:" + "c" * 64 + "@sandbox:5432/uos_pilot_sandbox",
    )


def test_pilot_urls():
    assert len(validate_urls(*urls())) == 3


@pytest.mark.parametrize("index,old,new", [
    (1, "@authority", "@production"),
    (2, "uos_pilot_sandbox", "universal_os"),
    (0, ":5432", ":5433"),
    (1, "b" * 64, "a" * 64),
    (2, "c" * 64, "short"),
    (1, "postgresql+psycopg", "sqlite"),
])
def test_pilot_rejects_unexpected_or_shared_configuration(index, old, new):
    values = list(urls())
    values[index] = values[index].replace(old, new)
    with pytest.raises(ValueError):
        validate_urls(*values)
