import hashlib
import hmac
import json
import time
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app, manager
from app.webhooks.github import GitHubClient, redact_secrets


@pytest.fixture(autouse=True)
def reset_manager():
    manager.runs.clear()
    manager.seen_deliveries.clear()
    manager.subscribers.clear()


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_webhook_signature_and_dedup(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "top-secret")
    payload = {
        "action": "opened",
        "pull_request": {
            "number": 77,
            "title": "Add search endpoint",
            "user": {"login": "alice"},
            "head": {"ref": "feat/search", "sha": "deadbeef"},
            "base": {"ref": "main"},
        },
        "repository": {"full_name": "acme/repo", "private": True},
    }
    raw = json.dumps(payload).encode("utf-8")

    with TestClient(app) as client:
        bad = client.post(
            "/webhooks/github",
            content=raw,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "deliv-1",
                "X-Hub-Signature-256": "sha256=invalid",
            },
        )
        assert bad.status_code == 401

        good_headers = {
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "deliv-1",
            "X-Hub-Signature-256": _sign(raw, "top-secret"),
        }
        ok = client.post("/webhooks/github", content=raw, headers=good_headers)
        assert ok.status_code == 202
        assert ok.json()["status"] == "queued"

        dup = client.post("/webhooks/github", content=raw, headers=good_headers)
        assert dup.status_code == 202
        assert dup.json()["status"] == "duplicate_ignored"


def test_secret_redaction_and_public_repo_guard():
    cleaned = redact_secrets("token=ghp_12345678901234567890123456 auth=Bearer secret-token-xyz")
    assert "ghp_" not in cleaned
    assert "secret-token-xyz" not in cleaned
    assert "[REDACTED]" in cleaned

    mock_http = MagicMock(spec=httpx.Client)
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"id": 1}
    mock_http.post.return_value = mock_resp

    gh = GitHubClient(token="ghp_testtoken1234567890123456", http_client=mock_http)
    gh.post_review_comment(
        repo_full_name="acme/public",
        pr_number=5,
        commit_sha="abc",
        file_path="app.py",
        line=10,
        summary="Use parameterized SQL",
        suggestion_code="conn.execute('SELECT ?', (q,))",
        evidence="Canary leaked via UNION SELECT",
        is_public_repo=True,
        allow_public_exploit_details=False,
    )
    posted_body = mock_http.post.call_args.kwargs["json"]["body"]
    assert "UNION SELECT" not in posted_body
    assert "withheld on public repository" in posted_body
    assert gh.build_remediation_branch_name(5, "main") == "autopatch/fix-pr-5"


def test_demo_run_sse_and_approve():
    with TestClient(app) as client:
        trig = client.post(
            "/api/runs/demo-trigger",
            json={"pr_number": 131, "outcome": "AWAITING_REVIEW"},
        )
        assert trig.status_code == 202
        run_id = trig.json()["run_id"]

        for _ in range(30):
            r = client.get(f"/api/runs/{run_id}").json()
            if r["outcome"] == "AWAITING_REVIEW":
                break
            time.sleep(0.05)

        with client.stream("GET", f"/api/runs/{run_id}/events") as stream:
            lines = [line for line in stream.iter_lines() if line.startswith("data: ")]
        assert len(lines) >= 5
        last_evt = json.loads(lines[-1][6:])
        assert last_evt["outcome"] == "AWAITING_REVIEW"

        approved = client.post(f"/api/runs/{run_id}/approve")
        assert approved.status_code == 200
        assert approved.json()["committed"] is True
        assert approved.json()["outcome"] == "PATCH_VERIFIED"
        assert approved.json()["remediation_branch"] == "autopatch/fix-pr-131"
