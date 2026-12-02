import asyncio
from time import monotonic, sleep

from fastapi.testclient import TestClient

from agentlab.api import create_app
from agentlab.providers.mock import MockProvider


def until(client, path, predicate):
    deadline = monotonic() + 4
    while monotonic() < deadline:
        response = client.get(path)
        assert response.status_code == 200
        value = response.json()
        if predicate(value):
            return value
        sleep(0.01)
    raise AssertionError(f"{path} did not finish")


def test_disabled_tools_are_validated_and_blocked(tmp_path):
    with TestClient(create_app(tmp_path / "web.sqlite3"), base_url="http://127.0.0.1") as client:
        assert client.get("/capabilities").json() == {"providers": ["mock"]}
        payload = {"task": "Calculate 24 * 17", "config": {"enabled_tools": ["shell"]}}
        assert client.post("/runs", json=payload).status_code == 422
        payload["config"]["enabled_tools"] = []
        run = client.post("/runs", json=payload).json()
        trace = until(client, f"/runs/{run['id']}/trace", lambda item: item["status"] != "running")
        assert trace["status"] == "failed"
        assert trace["error"]["code"] == "unknown_tool"
        assert trace["events"][1]["result"]["code"] == "unknown_tool"


def test_benchmark_job_progress_report_and_clear(tmp_path):
    with TestClient(create_app(tmp_path / "web.sqlite3"), base_url="http://127.0.0.1") as client:
        response = client.post("/benchmark-jobs", json={"suite": "basic"})
        assert response.status_code == 202
        path = f"/benchmark-jobs/{response.json()['id']}"
        job = until(client, path, lambda item: item["status"] != "running")
        assert job["status"] == "succeeded" and job["completed"] == job["total"] == 34
        assert client.get(f"/benchmarks/{job['report_id']}").json()["metrics"]["passed"] == 34
        assert client.delete("/history", headers={"Origin": "https://foreign.test"}).status_code == 403
        cleared = client.delete("/history")
        assert cleared.json() == {"runs": 34, "reports": 1}
        assert client.get(path).status_code == 404
        assert client.get("/runs").json() == []
        assert client.get("/benchmarks").json() == []


class WaitingProvider(MockProvider):
    async def respond(self, request):
        await asyncio.Future()


def test_cancel_benchmark_preserves_run_and_skips_report(tmp_path, monkeypatch):
    monkeypatch.setattr("agentlab.api.make_provider", lambda name: WaitingProvider())
    with TestClient(create_app(tmp_path / "web.sqlite3"), base_url="http://127.0.0.1") as client:
        job = client.post("/benchmark-jobs", json={}).json()
        path = f"/benchmark-jobs/{job['id']}"
        until(client, path, lambda item: item["total"] == 34)
        assert client.delete("/history").status_code == 409
        assert client.post("/benchmarks", json={}).status_code == 429
        assert client.delete(path).status_code == 202
        terminal = until(client, path, lambda item: item["status"] == "cancelled")
        assert terminal["completed"] == 0 and terminal["report_id"] is None
        assert client.get("/runs").json()[0]["status"] == "cancelled"
        assert client.get("/benchmarks").json() == []
