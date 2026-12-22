import pytest
from sqlalchemy.pool import NullPool

from estat_common.db import DatabaseHelper
from estat_common.db.engine import _pgbouncer_connect_args

URL = 'postgresql+asyncpg://u:p@localhost:6432/db'


def test_pgbouncer_mode_uses_null_pool():
    helper = DatabaseHelper().configure(URL, pgbouncer=True)
    assert isinstance(helper.engine.pool, NullPool)


def test_pgbouncer_connect_args():
    args = _pgbouncer_connect_args()
    assert args['statement_cache_size'] == 0
    assert args['prepared_statement_cache_size'] == 0
    name_func = args['prepared_statement_name_func']
    assert name_func() != name_func()


def test_direct_mode_keeps_pool():
    helper = DatabaseHelper().configure(URL)
    assert not isinstance(helper.engine.pool, NullPool)


def test_unconfigured_helper_raises():
    with pytest.raises(RuntimeError):
        DatabaseHelper()._factory()
