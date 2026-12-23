import os
import tempfile

# Must be set before the app (and its engine) is imported.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["DEMO_MODE"] = "true"
os.environ["DEMO_STAFF_PASSWORD"] = "TestPass#123"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="kobara-test-uploads-")
if os.environ.get("LIVE_AI_TESTS") != "1":
    # Ignore the real key in backend/.env: no network calls, no tokens spent.
    os.environ["AI_API_KEY"] = ""
    os.environ["AI_MODEL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import ratelimit  # noqa: E402
from app.ai import provider as ai_provider  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed.seed import clear_all, seed  # noqa: E402

PASSWORD = "TestPass#123"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        clear_all(db, keep=set())
        seed(db)
        db.commit()
    ratelimit.reset()
    ai_provider.reset_pauses()
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str, password: str = PASSWORD):
    r = client.post("/staff/login", json={"email": email, "password": password})
    if r.status_code == 200:
        client.headers["X-CSRF-Token"] = client.cookies.get("kobara_csrf")
    return r


@pytest.fixture
def admin(client):
    assert login(client, "admin@kobara.demo").status_code == 200
    return client


@pytest.fixture
def agent(client):
    assert login(client, "agent@kobara.demo").status_code == 200
    return client
