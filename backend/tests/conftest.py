"""Hermetic API tests.

No live uvicorn, no real MongoDB and no real email sends:
* the FastAPI app runs in-process through TestClient,
* Mongo is `mongomock-motor` (same async API as motor),
* `lib.hub.send_email` is replaced with an async stub.

`VENTORY_FAST_BOOT=1` keeps the same code paths but trains a small LightGBM and skips
Prophet, so the three stores boot in a couple of seconds.
"""
import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "ventory_test")
os.environ.setdefault("MANAGER_EMAIL", "manager@example.com")
os.environ.setdefault("EMAIL_BASE", "http://email.test")
os.environ.setdefault("EMAIL_API_KEY", "test-key")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:3000")
os.environ.setdefault("APP_TZ", "UTC")
os.environ.setdefault("VENTORY_FAST_BOOT", "1")
os.environ.setdefault("VENTORY_BOOT_CONCURRENCY", "1")
# Isolated warehouse so a running desktop app cannot lock the test catalog.
os.environ.setdefault("VENTORY_WAREHOUSE", tempfile.mkdtemp(prefix="ventory-test-warehouse-"))


@pytest.fixture(scope="session")
def client():
    from mongomock_motor import AsyncMongoMockClient

    import lib.db as dbmod

    mock = AsyncMongoMockClient()
    dbmod.client = mock
    dbmod.db = mock[os.environ["DB_NAME"]]

    import lib.hub as hubmod
    import server

    async def fake_send_email(**_kwargs):
        return "test-email-id"

    hubmod.send_email = fake_send_email

    with TestClient(server.app) as test_client:
        deadline = time.time() + 120
        while time.time() < deadline:
            resp = test_client.get("/api/stores")
            if resp.status_code == 200 and all(s["booted"] for s in resp.json()):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("stores did not boot within 120s")
        yield test_client
