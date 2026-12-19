import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(autouse=True)
def client():
    with TestClient(app) as test_client:
        test_client.post("/reset")
        yield test_client


@pytest.fixture
def call(client):
    def run(tool, caller_id, role, **args):
        return client.post(f"/tools/{tool}", json={"caller_id": caller_id, "role": role, "args": args}).json()

    return run


def code(response):
    assert response["ok"] is False, response
    return response["error"]["code"]