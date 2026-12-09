import os
import sys

import pytest

# Let the tests import app.py from the folder above.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import _drop_checkout_attempts, app, setup_database  # noqa: E402
from db import connect  # noqa: E402


@pytest.fixture
def client(tmp_path):
    """A test version of the shop with its own fresh database."""
    _drop_checkout_attempts.clear()
    app.config["DATABASE"] = str(tmp_path / "test.db")
    app.config["TESTING"] = True
    setup_database()
    with app.test_client() as client:
        yield client


@pytest.fixture
def conn(client):
    """A direct connection to the test database."""
    conn = connect(app.config["DATABASE"])
    yield conn
    conn.close()
