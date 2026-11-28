"""Generates small demo data in a temp folder and points the app at it BEFORE the app is imported."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="cs_test_"))
os.environ["CS_DATA_DIR"] = str(TMP)
os.environ["CS_DB_PATH"] = str(TMP / "test.db")
os.environ["CS_SECRET_KEY"] = "test-secret"
os.environ["CS_ADMIN_PASSWORD"] = "admin-pass"
os.environ["CS_ANALYST_PASSWORD"] = "analyst-pass"

sys.argv = ["make_demo_data", "--out", str(TMP), "--users", "40", "--days", "130"]
import runpy  # noqa: E402

runpy.run_path(str(ROOT / "scripts" / "make_demo_data.py"), run_name="__main__")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/auth/login", data={"username": "admin", "password": "admin-pass"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def data_dir():
    return TMP
