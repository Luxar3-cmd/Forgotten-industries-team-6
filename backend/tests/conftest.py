import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.db import crear_motor, crear_tablas
from app.main import crear_app

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_json(nombre: str):
    return json.loads((FIXTURES / nombre).read_text())


@pytest.fixture
def motor():
    m = crear_motor("sqlite://")
    crear_tablas(m)
    return m


@pytest.fixture
def cliente_api(motor):
    app = crear_app(Config(), motor=motor)
    with TestClient(app) as c:
        yield c
