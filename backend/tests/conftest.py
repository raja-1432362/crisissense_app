import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["MEDIA_DIR"] = str(_tmp / "media")
os.environ["CRISISSENSE_DEMO"] = "1"
os.environ["GEMINI_API_KEY"] = ""
os.environ["MONGO_URI"] = ""
os.environ["BOOTSTRAP_ADMINS"] = ""
os.environ["RATE_LIMIT_PER_MIN"] = "100000"
os.environ["LOGIN_RATE_LIMIT_PER_MIN"] = "100000"
os.environ["REPORT_RATE_LIMIT_PER_MIN"] = "100000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def login(client, user, pw):
    r = client.post("/api/v1/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def operator(client):
    return login(client, "operator", "operator-demo-pass")


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin", "admin-demo-pass")


@pytest.fixture(scope="session")
def coordinator(client):
    return login(client, "coordinator", "coordinator-demo-pass")


@pytest.fixture(scope="session")
def auditor(client):
    return login(client, "auditor", "auditor-demo-pass")


@pytest.fixture(scope="session")
def supervisor(client):
    return login(client, "supervisor", "supervisor-demo-pass")


@pytest.fixture(scope="session")
def partner(client):
    return login(client, "partner", "partner-demo-pass")


_n = 0


def submit(client, text, **kw):
    global _n
    _n += 1
    body = {"idempotency_key": f"test-key-{_n:06d}", "text": text, **kw}
    r = client.post("/api/v1/reports", json=body)
    assert r.status_code in (200, 201), r.text
    return body, r.json()


def incident_of(client, operator, report_id):
    items = client.get("/api/v1/incidents", headers=operator).json()["items"]
    return next(i for i in items if i["report_id"] == report_id)
