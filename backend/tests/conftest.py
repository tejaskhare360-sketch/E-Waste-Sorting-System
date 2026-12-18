from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture
def app(tmp_path: Path):
    database_path = tmp_path / "test.sqlite3"
    return create_app(f"sqlite:///{database_path.as_posix()}")


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
