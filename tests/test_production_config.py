import pytest
from pydantic import ValidationError

from universal_os.config import Settings


def test_production_rejects_example_jwt_secret():
    with pytest.raises(ValidationError, match="strong JWT_SECRET_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql://unused/unused",
            jwt_secret_key="replace-with-a-random-secret-of-at-least-32-characters",
        )
