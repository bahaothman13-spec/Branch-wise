"""Connection limits must respect small hosted MySQL plans across workers."""
import pytest

from src.config.database import get_engine_options

URI = "mysql+mysqlconnector://test:unused@db.example.test:3308/test"


def test_filess_pool_limits_leave_room_for_admin_connection():
    options = get_engine_options(URI, {"DB_POOL_SIZE": "2", "DB_MAX_OVERFLOW": "0"})
    assert 2 * (options["pool_size"] + options["max_overflow"]) == 4


@pytest.mark.parametrize("settings", [
    {"DB_POOL_SIZE": "0"}, {"DB_POOL_SIZE": "-1"},
    {"DB_MAX_OVERFLOW": "-1"}, {"DB_POOL_SIZE": "invalid"},
])
def test_invalid_pool_configuration_is_rejected(settings):
    with pytest.raises(ValueError, match="DB_POOL_SIZE"):
        get_engine_options(URI, settings)
