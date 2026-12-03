import hashlib
import hmac
import os
import re
from typing import Any

import httpx

SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    result = text
    for pat in SECRET_PATTERNS:
        if "Bearer" in pat.pattern:
            result = pat.sub(r"\1[REDACTED]", result)
        else:
            result = pat.sub("[REDACTED]", result)
    return result


def verify_github_signature(
    payload_body: bytes,
    signature_header: str | None,
    secret: str,
) -> bool:
    if not signature_header or not secret:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


class GitHubClient:
    """Minimal GitHub REST API client using a least-privilege token from env."""

    def __init__(
        self,
        token: str | None = None,
        api_base: str = "https://api.github.com",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN", "")
        self.api_base = api_base.rstrip("/")
        self._http_client = http_client

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _client(self) -> httpx.Client:
        return self._http_client or httpx.Client(timeout=15.0)

    def fetch_pr_diff(self, repo_full_name: str, pr_number: int) -> str:
        url = f"{self.api_base}/repos/{repo_full_name}/pulls/{pr_number}"
        headers = self._headers(accept="application/vnd.github.v3.diff")
        if self._http_client is not None:
            resp = self._http_client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.text
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.text

    def post_review_comment(
        self,
        repo_full_name: str,
        pr_number: int,
        commit_sha: str,
        file_path: str,
        line: int,
        summary: str,
        suggestion_code: str,
        evidence: str,
        is_public_repo: bool,
        allow_public_exploit_details: bool = False,
    ) -> dict[str, Any]:
        body_parts = [f"**AutoPatch AI**: {summary}"]
        if not is_public_repo or allow_public_exploit_details:
            body_parts.append(f"Verification evidence: {redact_secrets(evidence)}")
        else:
            body_parts.append(
                "Verification evidence withheld on public repository (enable `AUTOPATCH_PUBLIC_EXPLOIT_DETAILS=1` to include)."
            )
        body_parts.append(f"```suggestion\n{suggestion_code}\n```")

        payload = {
            "body": "\n\n".join(body_parts),
            "commit_id": commit_sha,
            "path": file_path,
            "line": line,
            "side": "RIGHT",
        }
        url = f"{self.api_base}/repos/{repo_full_name}/pulls/{pr_number}/comments"
        if self._http_client is not None:
            resp = self._http_client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            return resp.json()
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            return resp.json()

    def build_remediation_branch_name(self, pr_number: int, default_branch: str = "main") -> str:
        branch = f"autopatch/fix-pr-{pr_number}"
        if branch == default_branch:
            raise ValueError("Refusing to push to default branch")
        return branch
