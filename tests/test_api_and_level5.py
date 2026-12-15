import pytest
from fastapi.testclient import TestClient
from backend import api as api_module
from backend.database import DatabaseManager
from backend.engine import WorkflowEngine


@pytest.fixture()
def client():
    # Geïsoleerde in-memory DB per API-test
    api_module.engine = WorkflowEngine(db=DatabaseManager(database_url="sqlite:///:memory:"), enable_webhooks=False)
    api_module._seed_initial_data()
    return TestClient(api_module.app)


def test_health_and_security_headers(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "HEALTHY"
    assert body["database_connected"] is True
    assert "X-Request-ID" in res.headers
    assert res.headers["X-Content-Type-Options"] == "nosniff"


def test_frontend_renders_cleanly(client: TestClient):
    res = client.get("/")
    assert res.status_code == 200
    assert "Enterprise AI Workflow Manager" in res.text
    assert "MCP 2.0 Playground" in res.text


def test_rbac_enforcement_across_roles(client: TestClient):
    # VIEWER mag wel lezen maar geen workflow aanmaken
    assert client.get("/api/workflows", headers={"X-User-Role": "VIEWER"}).status_code == 200
    create_denied = client.post(
        "/api/workflows",
        headers={"X-User-Role": "VIEWER"},
        json={"title": "Blocked", "description": "No perm", "category": "Ops"},
    )
    assert create_denied.status_code == 403

    # OPERATOR mag workflow starten, maar niet goedkeuren (separation of duties)
    wfs = client.get("/api/workflows", headers={"X-User-Role": "OPERATOR"}).json()
    wf_id = wfs[0]["id"]
    run_res = client.post(
        "/api/runs",
        headers={"X-User-Role": "OPERATOR", "X-User-ID": "op-1"},
        json={"workflow_id": wf_id, "user_id": "op-1", "input_payload": {"amount": 20000}},
    )
    assert run_res.status_code == 200
    run_id = run_res.json()["id"]

    approve_denied = client.post(
        f"/api/runs/{run_id}/approval",
        headers={"X-User-Role": "OPERATOR"},
        json={"reviewer_id": "op-1", "decision": "APPROVED"},
    )
    assert approve_denied.status_code == 403

    # ADMIN mag wel goedkeuren
    approve_ok = client.post(
        f"/api/runs/{run_id}/approval",
        headers={"X-User-Role": "ADMIN", "X-User-ID": "mgr-1"},
        json={"reviewer_id": "mgr-1", "decision": "APPROVED", "reason": "Verified"},
    )
    assert approve_ok.status_code == 200
    assert approve_ok.json()["status"] == "COMPLETED"


def test_audit_verify_and_jsonl_export(client: TestClient):
    verify = client.get("/api/audit-logs/verify", headers={"X-User-Role": "AUDITOR"})
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["checked_entries"] >= 2

    export = client.get("/api/audit-logs/export", headers={"X-User-Role": "AUDITOR"})
    assert export.status_code == 200
    assert "application/x-ndjson" in export.headers["content-type"]
    lines = [line for line in export.text.strip().splitlines() if line]
    assert len(lines) >= 2


def test_mcp_jsonrpc_and_rest_endpoints(client: TestClient):
    # JSON-RPC initialize
    init_res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_res.status_code == 200
    assert init_res.json()["result"]["serverInfo"]["version"] == "2.0.0"

    # JSON-RPC tools/list
    list_res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert len(list_res.json()["result"]["tools"]) == 6

    # JSON-RPC tools/call -> verify_audit_integrity
    call_res = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "verify_audit_integrity", "arguments": {}},
        },
    )
    assert call_res.status_code == 200
    assert call_res.json()["result"]["structuredContent"]["valid"] is True

    # JSON-RPC resources/read
    read_res = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "resources/read",
            "params": {"uri": "workflow://default/metrics"},
        },
    )
    assert read_res.status_code == 200
    assert "workflows_count" in read_res.json()["result"]["contents"][0]["text"]

    # REST MCP execute error handling (non-existent workflow -> 400, not 500)
    bad_exec = client.post(
        "/mcp/execute",
        json={"tool_name": "trigger_governed_workflow", "arguments": {"workflow_id": "missing", "recipient": "X", "amount": 10}},
    )
    assert bad_exec.status_code == 400


def test_certification_readiness_level_5(client: TestClient):
    res = client.get("/api/certification/readiness")
    assert res.status_code == 200
    data = res.json()
    assert data["codebase_readiness"] == "LEVEL_5_READY"
    assert len(data["levels"]) == 5
    for lvl in data["levels"]:
        assert lvl["status"] == "VERIFIED"
        assert all(c["passed"] for c in lvl["checks"])
