import asyncio
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from agentlab.api import create_app
from agentlab.providers.mock import MockProvider
from agentlab.storage import Store


def poll(client, url, condition):
    deadline = monotonic() + 2
    while monotonic() < deadline:
        response = client.get(url)
        assert response.status_code == 200
        value = response.json()
        if condition(value):
            return value
        sleep(0.01)
    pytest.fail("Experiment did not reach the expected state")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "runs.sqlite3"), base_url="http://127.0.0.1") as instance:
        yield instance


def test_create_run_history_and_trace(client):
    assert client.get("/health").json()["status"] == "ok"
    response = client.post("/runs", json={"task": "Calculate 24 * 17"})
    assert response.status_code == 202
    url = f"/runs/{response.json()['id']}"
    run = poll(client, url, lambda record: record["status"] != "running")
    assert run["status"] == "succeeded"
    assert run["output"] == "408"
    assert client.get("/runs?limit=1").json()[0]["id"] == run["id"]
    assert client.get(url + "/trace").json()["events"][1]["name"] == "calculator"


def test_benchmark_results_are_persisted(client):
    response = client.post("/benchmarks", json={"suite": "basic"})
    assert response.status_code == 201
    report = response.json()
    assert report["metrics"]["passed"] == 34
    assert client.get(f"/benchmarks/{report['id']}").json() == report
    assert client.get("/benchmarks").json()[0]["id"] == report["id"]


def test_validations_hide_inputs_and_refuse_unconfigured_provider(client):
    response = client.post("/runs", json={"task": "x", "api_key": "private"})
    assert response.status_code == 422
    assert "private" not in response.text
    assert client.post("/runs", json={"task": "x", "config": {"max_steps": 101}}).status_code == 422
    assert client.post("/runs", json={"task": " "}).status_code == 422
    assert client.post("/runs", json={"task": "x", "provider": "openai-compatible"}).status_code == 403
    assert client.post("/runs", content="body").status_code == 415
    assert client.get("/runs/not-a-uuid").status_code == 422
    assert client.get("/runs/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/runs?offset=99999999999999999999").status_code == 422


def test_web_origin_and_host_validation(client):
    assert client.post("/runs", json={"task": "x"}, headers={"Origin": "https://elsewhere.test"}).status_code == 403
    assert client.get("/health", headers={"Host": "elsewhere.test"}).status_code == 400


class Waiting(MockProvider):
    async def respond(self, request):
        await asyncio.Future()


def test_cancel_run_and_persist_terminal_state(client, monkeypatch):
    monkeypatch.setattr("agentlab.api.make_provider", lambda name: Waiting())
    response = client.post("/runs", json={"task": "Wait"})
    url = f"/runs/{response.json()['id']}"
    assert client.delete(url).status_code == 202
    run = poll(client, url + "/trace", lambda record: record["status"] == "cancelled")
    assert run["error"]["code"] == "cancelled"
    assert client.delete(url).json()["status"] == "cancelled"


def test_api_shutdown_records_interrupted_run(tmp_path, monkeypatch):
    monkeypatch.setattr("agentlab.api.make_provider", lambda name: Waiting())
    path = tmp_path / "runs.sqlite3"
    with TestClient(create_app(path), base_url="http://localhost") as client:
        identifier = client.post("/runs", json={"task": "Wait"}).json()["id"]
    assert Store(path).get_run(identifier)["status"] == "cancelled"
