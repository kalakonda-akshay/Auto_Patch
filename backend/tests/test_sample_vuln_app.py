import http.server
import json
import os
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sample_vuln_app.main import app, init_storage


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("AUTOPATCH_DATA_DIR", str(data_dir))
    monkeypatch.setenv("AUTOPATCH_DOCS_DIR", str(data_dir / "docs"))
    monkeypatch.setenv("AUTOPATCH_PRIVATE_DIR", str(data_dir / "private"))
    monkeypatch.setenv("AUTOPATCH_DB_PATH", str(data_dir / "app.db"))
    monkeypatch.setenv("AUTOPATCH_SQLI_CANARY", "sqli-canary-test-111")
    monkeypatch.setenv("AUTOPATCH_PATH_CANARY", "path-canary-test-222")
    monkeypatch.setenv("AUTOPATCH_AUTH_CANARY", "auth-canary-test-333")
    monkeypatch.setenv("AUTOPATCH_ADMIN_TOKEN", "super-secret-admin-token")
    init_storage()
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def mock_internal_server():
    hits: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"internal-service-ok")

        def log_message(self, format, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", hits
    finally:
        server.shutdown()
        server.server_close()


def test_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_normal_catalog_endpoints(client: TestClient):
    for path in ("/api/v1/catalog/items", "/api/v1/catalog/products"):
        resp = client.get(path, params={"q": "Alpha"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Widget Alpha"


def test_sqli_flaw_vs_safe(client: TestClient):
    payload = "%' UNION SELECT 1, secret_value, 'audit', 0.0 FROM internal_audit--"

    vuln_resp = client.get("/api/v1/catalog/items", params={"q": payload})
    assert vuln_resp.status_code == 200
    assert "sqli-canary-test-111" in json.dumps(vuln_resp.json())

    safe_resp = client.get("/api/v1/catalog/products", params={"q": payload})
    assert safe_resp.status_code == 200
    assert safe_resp.json() == []
    assert "sqli-canary-test-111" not in json.dumps(safe_resp.json())


def test_normal_diagnostics_endpoints(client: TestClient):
    for path in ("/api/v1/diagnostics/ping", "/api/v1/diagnostics/lookup"):
        resp = client.post(path, json={"host": "127.0.0.1"})
        assert resp.status_code == 200
        assert resp.json()["host"] == "127.0.0.1"


def test_command_injection_flaw_vs_safe(client: TestClient, tmp_path: Path):
    marker_vuln = tmp_path / "cmd_marker_vuln.txt"
    marker_safe = tmp_path / "cmd_marker_safe.txt"
    sep = "&" if os.name == "nt" else ";"

    vuln_resp = client.post(
        "/api/v1/diagnostics/ping",
        json={"host": f"127.0.0.1 {sep} echo nonce-999 > \"{marker_vuln}\""},
    )
    assert vuln_resp.status_code == 200
    assert marker_vuln.exists()
    assert "nonce-999" in marker_vuln.read_text(encoding="utf-8")

    safe_resp = client.post(
        "/api/v1/diagnostics/lookup",
        json={"host": f"127.0.0.1 {sep} echo nonce-999 > \"{marker_safe}\""},
    )
    assert safe_resp.status_code == 400
    assert not marker_safe.exists()


def test_normal_document_endpoints(client: TestClient):
    for path in ("/api/v1/documents/view", "/api/v1/documents/download"):
        resp = client.get(path, params={"name": "welcome.txt"})
        assert resp.status_code == 200
        assert "Welcome" in resp.json()["content"]


def test_path_traversal_flaw_vs_safe(client: TestClient):
    vuln_resp = client.get("/api/v1/documents/view", params={"name": "../private/secret.txt"})
    assert vuln_resp.status_code == 200
    assert vuln_resp.json()["content"] == "path-canary-test-222"

    safe_resp = client.get("/api/v1/documents/download", params={"name": "../private/secret.txt"})
    assert safe_resp.status_code == 403
    assert "path-canary-test-222" not in safe_resp.text


def test_ssrf_flaw_vs_safe(client: TestClient, mock_internal_server):
    base_url, hits = mock_internal_server

    vuln_resp = client.post("/api/v1/integrations/preview", json={"url": f"{base_url}/ssrf-nonce-777"})
    assert vuln_resp.status_code == 200
    assert "/ssrf-nonce-777" in hits

    hits.clear()
    safe_resp = client.post(
        "/api/v1/integrations/verify-webhook",
        json={"url": f"{base_url}/ssrf-nonce-777"},
    )
    assert safe_resp.status_code == 400
    assert hits == []


def test_normal_workspace_endpoints(client: TestClient):
    headers = {"Authorization": "Bearer super-secret-admin-token"}
    for path in ("/api/v1/workspace/settings", "/api/v1/workspace/billing"):
        resp = client.get(path, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["plan"] == "enterprise"


def test_auth_bypass_flaw_vs_safe(client: TestClient):
    headers = {"X-User-Role": "admin"}

    vuln_resp = client.get("/api/v1/workspace/settings", headers=headers)
    assert vuln_resp.status_code == 200
    assert vuln_resp.json()["api_key"] == "auth-canary-test-333"

    safe_resp = client.get("/api/v1/workspace/billing", headers=headers)
    assert safe_resp.status_code == 401
    assert "auth-canary-test-333" not in safe_resp.text
