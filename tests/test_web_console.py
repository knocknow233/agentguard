from fastapi.testclient import TestClient

from agentguard.web import create_app


def test_web_console_index_and_assets():
    client = TestClient(create_app())
    assert client.get("/").status_code == 200
    assert "AgentGuard 控制台" in client.get("/").text
    assert client.get("/app.js").status_code == 200
    assert client.get("/app.css").status_code == 200


def test_web_status_api():
    client = TestClient(create_app())
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert "tasks" in data
    assert "agents" in data
    assert "run_sets" in data


def test_web_run_rejects_empty_agents():
    client = TestClient(create_app())
    response = client.post("/api/run", json={"agents": [], "tasks": ["dc-001"]})
    assert response.status_code == 400


def test_web_run_rejects_bad_run_set():
    client = TestClient(create_app())
    response = client.post("/api/run", json={
        "agents": ["dummy-good"], "tasks": ["dc-001"],
        "run_set": "bad run set",
    })
    assert response.status_code == 400


def test_web_run_rejects_invalid_bounds():
    client = TestClient(create_app())
    response = client.post("/api/run", json={
        "agents": ["dummy-good"], "tasks": ["dc-001"], "runs": 0,
    })
    assert response.status_code == 422
