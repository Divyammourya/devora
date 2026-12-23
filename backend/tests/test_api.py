"""End-to-end API: project creation, indexing, task run, persistence."""

from __future__ import annotations


async def test_health(client):
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_create_and_list_projects(client):
    created = await client.post("/api/projects", json={"name": "Demo App"})
    assert created.status_code == 201
    body = created.json()
    assert body["slug"] == "demo-app"

    listing = await client.get("/api/projects")
    assert [p["id"] for p in listing.json()] == [body["id"]]


async def test_index_empty_project(client):
    project = (await client.post("/api/projects", json={"name": "Empty"})).json()
    index = await client.get(f"/api/projects/{project['id']}/index")
    assert index.status_code == 200
    payload = index.json()
    assert payload["stack"]["file_count"] == 0
    assert payload["tree"] == []


async def test_file_write_and_read(client):
    project = (await client.post("/api/projects", json={"name": "Files"})).json()
    write = await client.put(
        f"/api/projects/{project['id']}/files",
        json={"path": "src/app.py", "content": "x = 1\n"},
    )
    assert write.status_code == 200
    read = await client.get(
        f"/api/projects/{project['id']}/files", params={"path": "src/app.py"}
    )
    assert read.json()["content"] == "x = 1\n"


async def test_run_task_persists_plan_and_tool_calls(client):
    project = (await client.post("/api/projects", json={"name": "Runner"})).json()
    task = (
        await client.post("/api/tasks", json={"project_id": project["id"], "goal": "Say hi"})
    ).json()

    run = await client.post(f"/api/tasks/{task['id']}/run")
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "completed"

    detail = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert detail["status"] == "completed"
    assert detail["plan"][0]["title"] == "Create hello.py"
    assert detail["tool_calls"][0]["tool_name"] == "write_file"
    assert detail["tool_calls"][0]["status"] == "ok"
    assert any(m["role"] == "user" for m in detail["messages"])


async def test_run_task_without_provider_config_returns_503(client, settings):
    """An unconfigured model must fail loudly, not silently succeed."""
    import httpx

    from devora.api.container import Container
    from devora.main import create_app

    broken = Container(settings, provider=None)
    broken._provider = None  # force lazy build
    settings.model = ""  # no model id configured
    app = create_app(settings, broken)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        project = (await http.post("/api/projects", json={"name": "NoProv"})).json()
        task = (
            await http.post("/api/tasks", json={"project_id": project["id"], "goal": "x"})
        ).json()
        response = await http.post(f"/api/tasks/{task['id']}/run")
    assert response.status_code == 503
    assert "DEVORA_MODEL" in response.json()["detail"]


async def test_missing_project_returns_404(client):
    assert (await client.get("/api/projects/999")).status_code == 404
    assert (await client.get("/api/tasks/999")).status_code == 404
