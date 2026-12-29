from fastapi.testclient import TestClient

from agentguard.web import create_app


def test_web_console_index_and_assets():
    client = TestClient(create_app())
    page = client.get("/")
    assert page.status_code == 200
    assert "AgentGuard 控制台" in page.text
    assert 'data-theme-choice="dark"' in page.text
    assert 'data-theme-choice="light"' in page.text
    assert 'data-theme-choice="system"' in page.text
    assert client.get("/app.js").status_code == 200
    assert client.get("/app.css").status_code == 200


def test_web_console_uses_tree_task_selector():
    client = TestClient(create_app())
    html = client.get("/").text
    assert 'id="taskTree"' in html
    assert 'id="expandTree" data-collapsed="false"' in html
    assert 'id="clearTasks"' in html
    assert 'id="taskList"' not in html
    assert 'id="suiteChips"' not in html


def test_web_theme_supports_manual_and_system_modes():
    client = TestClient(create_app())
    css = client.get("/app.css").text
    assert ':root[data-theme="light"]' in css
    assert ':root[data-theme="system"]' in css
    assert "prefers-color-scheme: light" in css


def test_web_status_api():
    client = TestClient(create_app())
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert "tasks" in data
    assert "agents" in data
    assert "run_sets" in data
    assert all(isinstance(agent.get("usable"), bool) for agent in data["agents"])
    for run_set in data["run_sets"]:
        assert {"run_set", "n", "completed", "violations", "timed_out", "last_at"} <= set(run_set)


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


def test_web_rejects_unsafe_run_set_on_read():
    client = TestClient(create_app())
    assert client.get("/api/run/..%5Cevil").status_code == 400
    assert client.get("/api/report/..%5Cevil").status_code == 400
