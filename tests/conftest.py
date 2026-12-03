import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.chdir(RAIZ)  # pricing_pipeline usa rutas relativas a la raíz del repositorio


@pytest.fixture
def cliente_api(tmp_path, monkeypatch):
    monkeypatch.setenv("BOLCASE_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("BOLCASE_API_KEY", raising=False)
    from backend.api import app

    with TestClient(app) as c:
        yield c
